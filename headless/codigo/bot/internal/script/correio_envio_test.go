package script

import (
	"strings"
	"testing"

	lua "github.com/yuin/gopher-lua"
)

func estadoCorreio(t *testing.T, L *lua.LState) string {
	t.Helper()
	if err := L.DoString(`__e = correio_estado()`); err != nil {
		t.Fatal(err)
	}
	return L.GetGlobal("__e").String()
}

// 22/11 às 22h: o jogo ignorou as cartas de 6 contas e o correio desistiu em 24 s (0 enviados).
// Agora espera e tenta de novo; quando o jogo volta a aceitar, manda tudo.
func TestCorreioEnvioIgnoradoUmTempo(t *testing.T) {
	m := carregarMochila(t)
	m.ignorarEnviosAte = 150 // 2,5 min ignorando as cartas
	L := rodarCorreio(t, m, `correio_iniciar({simular = false})`)
	defer L.Close()
	status := statusCorreio(t, L)
	if fase := L.GetField(L.GetGlobal("C"), "fase").String(); fase != "concluido" {
		t.Fatalf("fase = %s\n%s", fase, status)
	}
	if m.ignorados == 0 || len(m.enviados) == 0 {
		t.Fatalf("ignorados=%d enviados=%d", m.ignorados, len(m.enviados))
	}
	if e := estadoCorreio(t, L); !strings.Contains(e, "sobrou=0") {
		t.Fatalf("sobrou item da lista: %s\n%s", e, status)
	}
	if strings.Contains(status, "ficou na mochila") {
		t.Fatalf("relatório diz que ficou item:\n%s", status)
	}
	t.Logf("ignorou %d cartas, depois mandou %d", m.ignorados, len(m.enviados))
}

// Se o jogo nunca aceitar, para com erro depois de 5 min sem progresso e o relatório lista o que ficou.
func TestCorreioEnvioSempreIgnoradoRelataSobra(t *testing.T) {
	m := carregarMochila(t)
	m.ignorarEnviosAte = -1
	L := rodarCorreio(t, m, `correio_iniciar({simular = false})`)
	defer L.Close()
	status := statusCorreio(t, L)
	if fase := L.GetField(L.GetGlobal("C"), "fase").String(); fase != "erro" {
		t.Fatalf("fase = %s\n%s", fase, status)
	}
	if !strings.Contains(status, "sem progresso por 5 min") || !strings.Contains(status, "ficou na mochila: ") {
		t.Fatalf("relatório sem motivo ou sem a sobra:\n%s", status)
	}
	if e := estadoCorreio(t, L); strings.Contains(e, "sobrou=0") {
		t.Fatalf("estado devia contar a sobra: %s", e)
	}
	// Não pode martelar o jogo: com a espera crescente, poucas tentativas em 5 min.
	if m.ignorados > 20 {
		t.Fatalf("tentou %d vezes em 5 min", m.ignorados)
	}
}

// A espera pela luta das 22h (até ~9 min no Pintinho) não pode gastar os 5 min de paciência:
// saindo de uma luta de 8 min com as cartas ignoradas por mais 4 min, ainda manda tudo.
func TestCorreioEsperaDaLutaNaoGastaPaciencia(t *testing.T) {
	m := carregarMochila(t)
	m.ignorarEnviosAte = m.relogio + 8*60 + 240
	// Sem pérolas para vender: o 1º comando depois da luta já é uma carta (ignorada).
	var resto []map[string]any
	for _, item := range m.itens {
		if id := item["template_id"].(int); id < 311300 || id > 311399 {
			resto = append(resto, item)
		}
	}
	m.itens = resto
	L := m.estado(t)
	defer L.Close()
	if err := L.DoString(`
		local t0 = session.now()
		fight = {state = function()
		    if session.now() < t0 + 8 * 60 then return {phase = "active"} end
		    return {phase = "ended"}
		end}
		C = require("correio").new({instancia = "pintinho"})
		correio_iniciar({simular = false})
	`); err != nil {
		t.Fatal(err)
	}
	for i := 0; i < 10000; i++ {
		m.relogio += 0.25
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
	if m.ignorados == 0 || strings.Contains(status, "ficou na mochila") {
		t.Fatalf("ignorados=%d\n%s", m.ignorados, status)
	}
}
