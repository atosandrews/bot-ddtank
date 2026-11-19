package script

import (
	"strings"
	"testing"

	lua "github.com/yuin/gopher-lua"
)

// Logística das 22h: o coordenador pausa o farm, o correio nunca age no meio de uma luta,
// a pausa expira sozinha e liberar devolve o farm na hora.
func TestCorreioPausaComandada(t *testing.T) {
	m := carregarMochila(t)
	L := m.estado(t)
	defer L.Close()
	luta := "idle"
	fight := L.NewTable()
	fight.RawSetString("state", L.NewFunction(func(L *lua.LState) int {
		st := L.NewTable()
		st.RawSetString("phase", lua.LString(luta))
		L.Push(st)
		return 1
	}))
	L.SetGlobal("fight", fight)
	if err := L.DoString(`C = require("correio").new({instancia = "pintinho"})`); err != nil {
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
	estado := func() string {
		if err := L.DoString(`E = correio_estado()`); err != nil {
			t.Fatal(err)
		}
		return L.GetGlobal("E").String()
	}

	if pausado() {
		t.Fatal("farm pausado sem ninguém pedir")
	}
	// Pausa no meio de uma luta: a luta continua até o fim.
	luta = "active"
	if err := L.DoString(`correio_pausar(600)`); err != nil {
		t.Fatal(err)
	}
	if pausado() || !strings.Contains(estado(), "luta=1") {
		t.Fatalf("pausou no meio da luta: %s", estado())
	}
	luta = "idle"
	if !pausado() || !strings.Contains(estado(), "luta=0 pausado=1") {
		t.Fatalf("não pausou entre lutas: %s", estado())
	}

	// A conta roda o correio; durante uma luta nada acontece.
	if err := L.DoString(`correio_iniciar({simular = false})`); err != nil {
		t.Fatal(err)
	}
	luta = "active"
	rodar(30)
	if len(m.vendidos)+len(m.enviados) != 0 {
		t.Fatal("correio agiu durante a luta")
	}
	luta = "idle"
	rodar(300)
	if !strings.HasPrefix(estado(), "fase=concluido") || len(m.vendidos) == 0 || len(m.enviados) == 0 {
		t.Fatalf("não concluiu: %s", estado())
	}
	// Concluído, mas a pausa do coordenador ainda vale; liberar devolve o farm.
	if !pausado() {
		t.Fatal("farm voltou antes do coordenador liberar")
	}
	if err := L.DoString(`correio_liberar()`); err != nil {
		t.Fatal(err)
	}
	if pausado() {
		t.Fatal("liberar não devolveu o farm")
	}

	// Se o coordenador cair, a pausa expira sozinha (e nunca passa de 90 min).
	if err := L.DoString(`correio_pausar(99999)`); err != nil {
		t.Fatal(err)
	}
	m.relogio += 90*60 + 1
	if pausado() {
		t.Fatal("pausa passou de 90 minutos")
	}
}

// Simulação nunca pausa o farm sozinha.
func TestCorreioSimulacaoNaoPausaFarm(t *testing.T) {
	m := carregarMochila(t)
	L := m.estado(t)
	defer L.Close()
	if err := L.DoString(`C = require("correio").new({instancia = "pintinho"})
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
	if err := L.DoString(`C = require("correio").new({instancia = "pintinho"})
		correio_pausar(); correio_iniciar({simular = false}); A = C:farmPausado(); correio_parar(); B = C:farmPausado()`); err != nil {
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
}

// Rodada rápida: preparar vende e arruma e para em "pronto" sem mandar; correio_mandar libera as cartas.
func TestCorreioPrepararDepoisMandar(t *testing.T) {
	m := carregarMochila(t)
	L := m.estado(t)
	defer L.Close()
	if err := L.DoString(`C = require("correio").new({instancia = "pintinho"})
		correio_iniciar({simular = false, preparar = true}); A = correio_mandar()`); err != nil {
		t.Fatal(err)
	}
	if !strings.HasPrefix(L.GetGlobal("A").String(), "não pronto") {
		t.Fatalf("mandar antes de preparar: %s", L.GetGlobal("A").String())
	}
	tick := func(n int) {
		for i := 0; i < n; i++ {
			m.relogio += 0.25
			if err := L.DoString(`C:tick()`); err != nil {
				t.Fatal(err)
			}
		}
	}
	tick(2000)
	if f := L.GetField(L.GetGlobal("C"), "fase").String(); f != "pronto" {
		t.Fatalf("fase = %s, esperava pronto", f)
	}
	if len(m.vendidos) == 0 || len(m.enviados) != 0 {
		t.Fatalf("preparar deve vender e não mandar: vendidos=%d enviados=%d", len(m.vendidos), len(m.enviados))
	}
	if err := L.DoString(`P = C:farmPausado()`); err != nil || L.GetGlobal("P") != lua.LTrue {
		t.Fatal("farm devia ficar pausado enquanto a conta espera a vez das cartas")
	}
	if err := L.DoString(`B = correio_mandar()`); err != nil || L.GetGlobal("B").String() != "mandando" {
		t.Fatalf("mandar: %v %s", err, L.GetGlobal("B").String())
	}
	tick(3000)
	if f := L.GetField(L.GetGlobal("C"), "fase").String(); f != "concluido" || len(m.enviados) == 0 {
		t.Fatalf("fase = %s enviados = %d", f, len(m.enviados))
	}
}
