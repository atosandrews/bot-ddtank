package script

import (
	"fmt"
	"os"
	"strings"
	"testing"

	lua "github.com/yuin/gopher-lua"
)

// 08/12: a Tribo roda um ddbot sem mail.list. O remoto.py instala um mail.list "externo" (SHIM_MAIL)
// e, a cada consulta do coordenador, entrega a lista lida do socket do login. Aqui o shim vem do
// próprio remoto.py e a entrega segue o mesmo formato de lua_cartas().
func shimMail(t *testing.T) string {
	t.Helper()
	b, err := os.ReadFile("../../../../correio/coordenador/remoto.py")
	if err != nil {
		t.Fatal(err)
	}
	s := string(b)
	i := strings.Index(s, `SHIM_MAIL = """`)
	if i < 0 {
		t.Fatal("SHIM_MAIL não achado no remoto.py")
	}
	s = s[i+len(`SHIM_MAIL = """`):]
	return s[:strings.Index(s, `"""`)]
}

func luaCartas(cartas []*cartaFalsa) string {
	var linhas []string
	for _, c := range cartas {
		if c.recebida || !strings.Contains(strings.ToLower(c.titulo), "mochila cheia") {
			continue
		}
		linhas = append(linhas, fmt.Sprintf("{id=%d,title=%q,type=0,mail_type=0,attachments={{template_id=%d,count=%d,limited=false,Limitado=false}}}",
			c.id, c.titulo, c.template, c.count))
	}
	return "correio_cartas_ext = {usada = false, motivo = \"\", cartas = {" + strings.Join(linhas, ",\n") + "}}\nreturn #correio_cartas_ext.cartas"
}

func TestCorreioCartasExternasTribo(t *testing.T) {
	m := carregarMochila(t)
	L := m.estado(t)
	defer L.Close()
	var cartas []*cartaFalsa
	for i := 0; i < 60; i++ {
		cartas = append(cartas, &cartaFalsa{id: 1000 + i, template: 11002, count: 1, titulo: "Mochila cheia"})
	}
	cartas = append(cartas, &cartaFalsa{id: 3000, template: 11002, count: 1, titulo: "Presente do evento"})
	ligarCorreioFalso(t, L, m, cartas)
	L.SetGlobal("mail", lua.LNil) // como no ddbot aprovado da Tribo
	shim := shimMail(t)
	avaliar := func(fonte string) lua.LValue {
		fn, err := L.LoadString(fonte)
		if err != nil {
			t.Fatalf("lua inválido: %v", err)
		}
		L.Push(fn)
		if err := L.PCall(0, 1, nil); err != nil {
			t.Fatal(err)
		}
		v := L.Get(-1)
		L.Pop(1)
		return v
	}
	if avaliar(shim) != lua.LFalse {
		t.Fatal("antes de qualquer pedido o shim não deve pedir lista")
	}
	if err := L.DoString(`C = require("correio").new({instancia = "pintinho"}); correio_iniciar({simular = false})`); err != nil {
		t.Fatal(err)
	}
	entregas := 0
	for i := 0; i < 80000; i++ {
		m.relogio += 0.25
		if i%80 == 0 { // coordenador consulta a cada ~20 s
			if avaliar(shim) == lua.LTrue {
				entregas++
				avaliar(luaCartas(cartas))
			}
		}
		if err := L.DoString(`C:tick()`); err != nil {
			t.Fatal(err)
		}
		if f := L.GetField(L.GetGlobal("C"), "fase").String(); f == "concluido" || f == "erro" {
			break
		}
	}
	status := statusCorreio(t, L)
	if f := L.GetField(L.GetGlobal("C"), "fase").String(); f != "concluido" {
		t.Fatalf("fase = %s\n%s", f, status)
	}
	for _, c := range cartas {
		if strings.HasPrefix(c.titulo, "Mochila") != c.recebida {
			t.Fatalf("carta %d (%s) recebida=%v\n%s", c.id, c.titulo, c.recebida, status)
		}
	}
	if entregas == 0 || entregas > 20 {
		t.Fatalf("entregas da lista = %d", entregas)
	}
	if !strings.Contains(status, "cartas do correio recebidas: 60") {
		t.Fatalf("status sem as 60 cartas:\n%s", status)
	}
	for _, item := range m.itens {
		if item["template_id"] == 11002 {
			t.Fatalf("sobrou pedra da lista na mochila: %v", item)
		}
	}
	t.Logf("60 cartas com mail.list externo, lista entregue %d vezes", entregas)
}

// Bot com mail nativo: o shim não troca nada nem pede lista.
func TestCorreioCartasExternasRespeitaNativo(t *testing.T) {
	m := carregarMochila(t)
	L := m.estado(t)
	defer L.Close()
	ligarCorreioFalso(t, L, m, nil)
	antes := L.GetGlobal("mail")
	if err := L.DoString("r = (function() " + shimMail(t) + " end)()"); err != nil {
		t.Fatal(err)
	}
	if L.GetGlobal("r") != lua.LFalse || L.GetGlobal("mail") != antes {
		t.Fatal("o shim mexeu no mail nativo")
	}
}
