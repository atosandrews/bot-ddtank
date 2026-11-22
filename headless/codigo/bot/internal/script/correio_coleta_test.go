package script

import (
	"strings"
	"testing"

	lua "github.com/yuin/gopher-lua"
)

var listaChamadas int

type cartaFalsa struct {
	id, template, count int
	titulo              string
	recebida            bool
	soPorPosicao        bool // ignora o tipo 0 ("todos"); só o tipo 1 entrega (Olimpíadas, 22/11)
}

// Correio de mentira: mail.list() devolve "pending" na 1ª chamada; receber anexo põe o item na
// primeira posição livre da bolsa 1 (0..95) ou não faz nada se a mochila estiver cheia.
func ligarCorreioFalso(t *testing.T, L *lua.LState, m *mochilaFalsa, cartas []*cartaFalsa) (maxItens *int) {
	t.Helper()
	maior := 0
	maxItens = &maior
	chamadas := 0
	correio := L.NewTable()
	correio.RawSetString("list", L.NewFunction(func(L *lua.LState) int {
		chamadas++
		listaChamadas++
		lista := L.NewTable()
		if chamadas == 1 {
			L.Push(lista)
			L.Push(lua.LString("pending"))
			return 2
		}
		for _, c := range cartas {
			row := L.NewTable()
			row.RawSetString("id", lua.LNumber(c.id))
			row.RawSetString("title", lua.LString(c.titulo))
			anexos := L.NewTable()
			if !c.recebida {
				a := L.NewTable()
				a.RawSetString("template_id", lua.LNumber(c.template))
				a.RawSetString("count", lua.LNumber(c.count))
				anexos.Append(a)
			}
			row.RawSetString("attachments", anexos)
			lista.Append(row)
		}
		L.Push(lista)
		L.Push(lua.LString(""))
		return 2
	}))
	L.SetGlobal("mail", correio)
	jogador := L.GetGlobal("player").(*lua.LTable)
	jogador.RawSetString("get_mail_attachment", L.NewFunction(func(L *lua.LState) int {
		a := L.CheckTable(1)
		id := int(lua.LVAsNumber(a.RawGetString("mail_id")))
		kind := int(lua.LVAsNumber(a.RawGetString("kind")))
		if kind < 0 || kind > 5 {
			t.Fatalf("kind fora de 0..5: %d", kind)
		}
		for _, c := range cartas {
			if c.id != id || c.recebida {
				continue
			}
			if kind > 1 || (kind == 0 && c.soPorPosicao) {
				continue // o jogo ignora: nada muda na mochila
			}
			ocupadas := map[int]bool{}
			for _, item := range m.itens {
				if item["bag_type"] == 1 {
					ocupadas[item["place"].(int)] = true
				}
			}
			for place := 0; place < 96; place++ {
				if !ocupadas[place] {
					m.itens = append(m.itens, map[string]any{"bag_type": 1, "place": place, "template_id": c.template, "count": c.count, "bound": false})
					c.recebida = true
					m.revisao++
					m.bolsas[1]++
					break
				}
			}
			n := 0
			for _, item := range m.itens {
				if item["bag_type"] == 1 {
					n++
				}
			}
			if n > maior {
				maior = n
			}
		}
		L.Push(lua.LNumber(7))
		return 1
	}))
	return
}

func TestCorreioColetaMochilaCheia(t *testing.T) {
	m := carregarMochila(t)
	L := m.estado(t)
	defer L.Close()
	var cartas []*cartaFalsa
	for i := 0; i < 120; i++ { // pedras da lista do Pintinho: vão para a Coppelia
		cartas = append(cartas, &cartaFalsa{id: 1000 + i, template: 11002, count: 1, titulo: "Mochila cheia"})
	}
	for i := 0; i < 5; i++ { // item fora da lista: recebe e fica na conta
		cartas = append(cartas, &cartaFalsa{id: 2000 + i, template: 9999, count: 1, titulo: "Mochila cheia"})
	}
	for i := 0; i < 4; i++ { // ignoram o tipo 0, só saem anexo por anexo
		cartas = append(cartas, &cartaFalsa{id: 1500 + i, template: 11002, count: 2, titulo: "Mochila cheia", soPorPosicao: true})
	}
	for i := 0; i < 3; i++ { // outras cartas: nunca mexe
		cartas = append(cartas, &cartaFalsa{id: 3000 + i, template: 11002, count: 1, titulo: "Presente do evento"})
	}
	maior := ligarCorreioFalso(t, L, m, cartas)
	listaChamadas = 0
	// Conta as leituras da mochila (cada uma monta tabelas com todos os itens no bot de verdade).
	leituras, ticks := 0, 0
	jogador := L.GetGlobal("player").(*lua.LTable)
	original := jogador.RawGetString("inventory")
	jogador.RawSetString("inventory", L.NewFunction(func(L *lua.LState) int {
		leituras++
		L.Push(original)
		L.Call(0, 1)
		return 1
	}))
	inicio := m.relogio
	if err := L.DoString(`C = require("correio").new({instancia = "pintinho"}); correio_iniciar({simular = false})`); err != nil {
		t.Fatal(err)
	}
	for i := 0; i < 60000; i++ {
		m.relogio += 0.25
		if err := L.DoString(`C:tick()`); err != nil {
			t.Fatal(err)
		}
		ticks++
		if f := L.GetField(L.GetGlobal("C"), "fase").String(); f == "concluido" || f == "erro" {
			break
		}
	}
	// Só lê a mochila quando ela muda: bem menos leituras que ticks.
	if leituras*2 > ticks {
		t.Fatalf("leu a mochila %d vezes em %d ticks", leituras, ticks)
	}
	t.Logf("mochila lida %d vezes em %d ticks", leituras, ticks)
	status := statusCorreio(t, L)
	if f := L.GetField(L.GetGlobal("C"), "fase").String(); f != "concluido" {
		t.Fatalf("fase = %s\n%s", f, status)
	}
	for _, c := range cartas {
		if strings.HasPrefix(c.titulo, "Mochila") && !c.recebida {
			t.Fatalf("carta %d não foi recebida\n%s", c.id, status)
		}
		if !strings.HasPrefix(c.titulo, "Mochila") && c.recebida {
			t.Fatalf("mexeu na carta %d (%s)", c.id, c.titulo)
		}
	}
	if *maior > 96 {
		t.Fatalf("mochila passou de 96: %d", *maior)
	}
	pedras := 0
	for _, item := range m.itens {
		if item["template_id"] == 11002 {
			t.Fatalf("sobrou pedra da lista na mochila: %v", item)
		}
		if item["template_id"] == 9999 {
			pedras += item["count"].(int)
		}
	}
	if pedras != 5 {
		t.Fatalf("itens fora da lista deviam ficar na conta: %d", pedras)
	}
	// A lista do site é lida poucas vezes (antes era a cada tick e enchia a memória).
	if listaChamadas > 15 {
		t.Fatalf("leu a lista de cartas %d vezes", listaChamadas)
	}
	t.Logf("129 cartas em %.0f s simulados, lista lida %d vezes", m.relogio-inicio, listaChamadas)
	if !strings.Contains(status, "cartas do correio recebidas: 129") {
		t.Fatalf("status sem a contagem de cartas:\n%s", status)
	}
}

// Mochila cheia de itens que ficam na conta: a coleta para sozinha, sem ficar em círculo.
func TestCorreioColetaParaSemEspaco(t *testing.T) {
	m := carregarMochila(t)
	var resto []map[string]any
	for _, item := range m.itens { // a bolsa 1 só com itens que ficam na conta
		if item["bag_type"] != 1 {
			resto = append(resto, item)
		}
	}
	m.itens = resto
	for place := 0; place < 96; place++ {
		m.itens = append(m.itens, map[string]any{"bag_type": 1, "place": place, "template_id": 50000 + place, "count": 1, "bound": false})
	}
	L := m.estado(t)
	defer L.Close()
	var cartas []*cartaFalsa
	for i := 0; i < 50; i++ {
		cartas = append(cartas, &cartaFalsa{id: 1000 + i, template: 60000 + i, count: 1, titulo: "Mochila cheia"})
	}
	ligarCorreioFalso(t, L, m, cartas)
	if err := L.DoString(`C = require("correio").new({instancia = "pintinho"}); correio_iniciar({simular = false})`); err != nil {
		t.Fatal(err)
	}
	for i := 0; i < 60000; i++ {
		m.relogio += 0.25
		if err := L.DoString(`C:tick()`); err != nil {
			t.Fatal(err)
		}
		if f := L.GetField(L.GetGlobal("C"), "fase").String(); f == "concluido" || f == "erro" {
			break
		}
	}
	if f := L.GetField(L.GetGlobal("C"), "fase").String(); f != "concluido" {
		t.Fatalf("fase = %s\n%s", f, statusCorreio(t, L))
	}
	if s := statusCorreio(t, L); !strings.Contains(s, "cartas ficaram no correio") {
		t.Fatalf("devia avisar que parou por falta de espaço:\n%s", s)
	}
}
