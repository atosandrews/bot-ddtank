package script

import (
	"strings"
	"testing"

	lua "github.com/yuin/gopher-lua"
)

// Lista de cartas que falha nas primeiras leituras (fakeddt1 e Santorini, 30/11).
func rodarListaFalhando(t *testing.T, falhas int) (status, fase string, recebidas, leituras int) {
	t.Helper()
	m := carregarMochila(t)
	L := m.estado(t)
	defer L.Close()
	var cartas []*cartaFalsa
	for i := 0; i < 5; i++ {
		cartas = append(cartas, &cartaFalsa{id: 1000 + i, template: 11002, count: 1, titulo: "Mochila cheia"})
	}
	ligarCorreioFalso(t, L, m, cartas)
	correio := L.GetGlobal("mail").(*lua.LTable)
	original := correio.RawGetString("list")
	correio.RawSetString("list", L.NewFunction(func(L *lua.LState) int {
		leituras++
		if leituras <= falhas {
			L.Push(L.NewTable())
			L.Push(lua.LString("request_failed"))
			return 2
		}
		L.Push(original)
		L.Call(0, 2)
		return 2
	}))
	if err := L.DoString(`C = require("correio").new({instancia = "pintinho"}); correio_iniciar({simular = false})`); err != nil {
		t.Fatal(err)
	}
	for i := 0; i < 20000; i++ {
		m.relogio += 0.25
		if err := L.DoString(`C:tick()`); err != nil {
			t.Fatal(err)
		}
		fase = L.GetField(L.GetGlobal("C"), "fase").String()
		if fase == "concluido" || fase == "erro" {
			break
		}
	}
	for _, c := range cartas {
		if c.recebida {
			recebidas++
		}
	}
	return statusCorreio(t, L), fase, recebidas, leituras
}

func TestCorreioListaFalhaDuasVezesERecupera(t *testing.T) {
	status, fase, recebidas, _ := rodarListaFalhando(t, 2)
	if fase != "concluido" || recebidas != 5 || strings.Contains(status, "indisponível") {
		t.Fatalf("fase %s, recebidas %d\n%s", fase, recebidas, status)
	}
}

func TestCorreioListaSempreFalhandoTerminaEAvisa(t *testing.T) {
	status, fase, recebidas, leituras := rodarListaFalhando(t, 1<<30)
	if fase != "concluido" || recebidas != 0 || leituras != 3 || strings.Count(status, "lista de cartas indisponível") != 1 {
		t.Fatalf("fase %s, recebidas %d, leituras %d\n%s", fase, recebidas, leituras, status)
	}
}
