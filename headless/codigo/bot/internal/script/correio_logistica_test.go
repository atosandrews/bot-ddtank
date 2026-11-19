package script

import (
	"testing"

	lua "github.com/yuin/gopher-lua"
)

// Logística da rodada valendo: farm pausado entre lutas, fila de cartas por conta,
// e nova tentativa de arrumar a mochila quando o jogo recusa.
func TestCorreioFilaEPausaDoFarm(t *testing.T) {
	m := carregarMochila(t)
	L := m.estado(t)
	defer L.Close()

	// Luta falsa controlada pelo teste.
	luta := "idle"
	fight := L.NewTable()
	fight.RawSetString("state", L.NewFunction(func(L *lua.LState) int {
		st := L.NewTable()
		st.RawSetString("phase", lua.LString(luta))
		L.Push(st)
		return 1
	}))
	L.SetGlobal("fight", fight)

	// A atos3 (117364) é a 4ª da fila: só manda cartas depois de 3 janelas de 5 minutos.
	if err := L.DoString(`C = require("correio").new({instancia = "pintinho", ordem = {14065, 116432, 116433, 117364}})
		correio_iniciar({simular = false})`); err != nil {
		t.Fatal(err)
	}
	pausado := func() bool {
		if err := L.DoString(`P = C:farmPausado()`); err != nil {
			t.Fatal(err)
		}
		return L.GetGlobal("P") == lua.LTrue
	}
	rodar := func(segundos float64) {
		for fim := m.relogio + segundos; m.relogio < fim; {
			m.relogio += 0.25
			if err := L.DoString(`C:tick()`); err != nil {
				t.Fatal(err)
			}
		}
	}

	// No meio de uma luta: o farm continua (a luta termina) e o correio não mexe em nada.
	luta = "active"
	if pausado() {
		t.Fatal("farm pausado no meio de uma luta")
	}
	rodar(60)
	if len(m.vendidos)+len(m.enviados) != 0 {
		t.Fatalf("correio agiu durante a luta: vendidos=%d enviados=%d", len(m.vendidos), len(m.enviados))
	}

	// Luta acabou: farm pausa, vende e arruma, mas ainda não é a vez das cartas.
	luta = "idle"
	if !pausado() {
		t.Fatal("farm não pausou entre lutas")
	}
	rodar(14 * 60)
	if len(m.vendidos) == 0 {
		t.Fatal("não vendeu as pérolas")
	}
	if len(m.enviados) != 0 {
		t.Fatalf("mandou %d cartas antes da vez da conta", len(m.enviados))
	}

	// Chegou a vez (15 min): manda tudo e termina; o farm continua pausado até a janela acabar.
	rodar(3 * 60)
	if f := L.GetField(L.GetGlobal("C"), "fase").String(); f != "concluido" || len(m.enviados) == 0 {
		t.Fatalf("fase = %s enviados = %d; status:\n%s", f, len(m.enviados), statusCorreio(t, L))
	}
	if !pausado() {
		t.Fatal("farm voltou antes do fim da janela da última conta")
	}
	rodar(4 * 60) // passa de 20 min (4 contas x 5 min)
	if pausado() {
		t.Fatal("farm não voltou depois da janela")
	}
}

// Simulação nunca pausa o farm nem espera a fila.
func TestCorreioSimulacaoNaoPausaFarm(t *testing.T) {
	m := carregarMochila(t)
	L := m.estado(t)
	defer L.Close()
	if err := L.DoString(`C = require("correio").new({instancia = "pintinho", ordem = {14065, 116432, 116433, 117364}})
		correio_iniciar({simular = true}); P = C:farmPausado()`); err != nil {
		t.Fatal(err)
	}
	if L.GetGlobal("P") == lua.LTrue {
		t.Fatal("simulação pausou o farm")
	}
}

// Parar à mão libera o farm na hora.
func TestCorreioPararLiberaFarm(t *testing.T) {
	m := carregarMochila(t)
	L := m.estado(t)
	defer L.Close()
	if err := L.DoString(`C = require("correio").new({instancia = "pintinho", ordem = {117364, 1, 2, 3}})
		correio_iniciar({simular = false}); A = C:farmPausado(); correio_parar(); B = C:farmPausado()`); err != nil {
		t.Fatal(err)
	}
	if L.GetGlobal("A") != lua.LTrue || L.GetGlobal("B") == lua.LTrue {
		t.Fatalf("pausado antes=%v depois de parar=%v", L.GetGlobal("A"), L.GetGlobal("B"))
	}
}

// O jogo recusa arrumar algumas vezes: o correio tenta de novo e as pilhas se juntam.
func TestCorreioArrumarTentaDeNovo(t *testing.T) {
	m := carregarMochila(t)
	L := m.estado(t)
	defer L.Close()
	jogador := L.GetGlobal("player").(*lua.LTable)
	original := jogador.RawGetString("organize_inventory")
	recusas := 0
	jogador.RawSetString("organize_inventory", L.NewFunction(func(L *lua.LState) int {
		if recusas < 5 {
			recusas++
			L.RaiseError("command unavailable: inventory organization requires an idle reward or room boundary")
			return 0
		}
		L.Push(original)
		L.Push(L.Get(1))
		L.Call(1, 1)
		return 1
	}))
	if err := L.DoString(`C = require("correio").new({instancia = "pintinho"}); correio_iniciar({simular = false})`); err != nil {
		t.Fatal(err)
	}
	for i := 0; i < 5000; i++ {
		m.relogio += 0.25
		if err := L.DoString(`C:tick()`); err != nil {
			t.Fatal(err)
		}
		if f := L.GetField(L.GetGlobal("C"), "fase").String(); f == "concluido" || f == "erro" {
			break
		}
	}
	if recusas != 5 {
		t.Fatalf("recusas = %d", recusas)
	}
	if n := len(m.enviados); n > 25 {
		t.Fatalf("mandou %d cartas: a mochila não foi arrumada depois das recusas", n)
	}
	if s := statusCorreio(t, L); len(s) == 0 {
		t.Fatal("sem status")
	}
}
