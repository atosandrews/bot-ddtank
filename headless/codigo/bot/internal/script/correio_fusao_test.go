package script

import (
	"strings"
	"testing"

	lua "github.com/yuin/gopher-lua"
)

// Ferreiro de mentira (26/11): imita a fusão do jogo para testar a fase "fundir" do correio.lua.
// Espaços 1..4 da bolsa 12; a prévia diz o item seguinte da cadeia com `chance`%; a fusão troca os 4
// pelo resultado na posição 5 da bolsa 12. semResultado: o jogo some com os 4 e não entrega nada.
type ferreiroFalso struct {
	chance       int
	semResultado bool
	revisao      int
	previa       int // template da última prévia (0 = vazia)
	fusoes       int
	livre        int
	falham       map[int]bool // fusões (1, 2, ...) que falham: o jogo consome os 4 e não entrega nada
	falhas       int
}

var proximoNivel = map[int]int{9106: 9206, 9206: 9306, 9306: 9406, 8104: 8204, 8204: 8304}

func (m *mochilaFalsa) ligarFerreiro(L *lua.LState, f *ferreiroFalso) {
	jogador := L.GetGlobal("player").(*lua.LTable)
	espacos := func() (int, bool) {
		tpl := 0
		n := 0
		for _, item := range m.itens {
			p := item["place"].(int)
			if item["bag_type"] == 12 && p >= 1 && p <= 4 {
				if tpl != 0 && item["template_id"] != tpl {
					return 0, false
				}
				tpl = item["template_id"].(int)
				n++
			}
		}
		return tpl, n == 4
	}
	jogador.RawSetString("move_goods", L.NewFunction(func(L *lua.LState) int {
		a := L.CheckTable(1)
		de := int(lua.LVAsNumber(a.RawGetString("from_bag")))
		pos := int(lua.LVAsNumber(a.RawGetString("from_place")))
		para := int(lua.LVAsNumber(a.RawGetString("to_bag")))
		destino := int(lua.LVAsNumber(a.RawGetString("to_place")))
		if destino < 0 {
			destino = 500 + f.livre
			f.livre++
		}
		for _, item := range m.itens {
			if item["bag_type"] == de && item["place"] == pos {
				item["bag_type"], item["place"] = para, destino
				m.revisao++
				m.bolsas[de]++
				break
			}
		}
		L.Push(lua.LNumber(5))
		return 1
	}))
	jogador.RawSetString("item_fusion", L.NewFunction(func(L *lua.LState) int {
		op := int(lua.LVAsNumber(L.CheckTable(1).RawGetString("operation")))
		tpl, cheio := espacos()
		if op == 0 {
			f.previa = 0
			if cheio {
				f.previa = proximoNivel[tpl]
			}
			f.revisao++
		} else if cheio && f.chance > 0 && proximoNivel[tpl] != 0 {
			var resto []map[string]any
			for _, item := range m.itens {
				p := item["place"].(int)
				if item["bag_type"] == 12 && p >= 1 && p <= 4 {
					continue
				}
				resto = append(resto, item)
			}
			m.itens = resto
			f.fusoes++
			if f.falham[f.fusoes] {
				f.falhas++
			} else if !f.semResultado {
				m.itens = append(m.itens, map[string]any{"bag_type": 12, "place": 5, "template_id": proximoNivel[tpl], "count": 1, "bound": false, "unico": true})
			}
			m.revisao++
		}
		L.Push(lua.LNumber(6))
		return 1
	}))
	jogador.RawSetString("fusion_preview", L.NewFunction(func(L *lua.LState) int {
		t := L.NewTable()
		t.RawSetString("revision", lua.LNumber(f.revisao))
		t.RawSetString("bound", lua.LFalse)
		res := L.NewTable()
		if f.previa != 0 {
			r := L.NewTable()
			r.RawSetString("template_id", lua.LNumber(f.previa))
			r.RawSetString("rate", lua.LNumber(f.chance))
			res.Append(r)
		}
		t.RawSetString("results", res)
		L.Push(t)
		return 1
	}))
}

// Mochila da atos3 mais anéis e socos na mochila de equipamentos (bolsa 0, posição >= 31).
func mochilaComAneis(t *testing.T, aneis1, aneis2, socos1 int) *mochilaFalsa {
	m := carregarMochila(t)
	m.bolsas[12] = 1
	place := 100
	add := func(tpl, n int, bound bool) {
		for i := 0; i < n; i++ {
			m.itens = append(m.itens, map[string]any{"bag_type": 0, "place": place, "template_id": tpl, "count": 1, "bound": bound, "unico": true})
			place++
		}
	}
	add(9106, aneis1, false)
	add(9206, aneis2, false)
	add(8104, socos1, false)
	add(9106, 1, true) // Limitado: nunca entra na fusão nem vai à Coppelia
	return m
}

func rodarOlimpiadas(t *testing.T, m *mochilaFalsa, f *ferreiroFalso, iniciar string) *lua.LState {
	t.Helper()
	L := m.estado(t)
	if f != nil {
		m.ligarFerreiro(L, f)
	}
	if err := L.DoString(`C = require("correio").new({instancia = "olimpiadas"}); ` + iniciar); err != nil {
		t.Fatal(err)
	}
	for i := 0; i < 8000; i++ {
		m.relogio += 0.25
		if err := L.DoString(`C:tick()`); err != nil {
			t.Fatal(err)
		}
		if fase := L.GetField(L.GetGlobal("C"), "fase").String(); fase == "concluido" || fase == "erro" {
			break
		}
	}
	return L
}

func contarEnviados(m *mochilaFalsa) map[string]int {
	n := map[string]int{}
	for _, id := range m.enviados {
		n[id]++
	}
	return n
}

// 9 Anel+1 e 3 Anel+2 e 4 Soco+1: funde 2x (+1 -> +2), depois 1x (+2 -> +3) e 1x Soco; manda o resto.
func TestCorreioFusaoOlimpiadas(t *testing.T) {
	m := mochilaComAneis(t, 9, 3, 4)
	f := &ferreiroFalso{chance: 100}
	L := rodarOlimpiadas(t, m, f, `correio_iniciar({simular = false})`)
	status := statusCorreio(t, L)
	if fase := L.GetField(L.GetGlobal("C"), "fase").String(); fase != "concluido" {
		t.Fatalf("fase = %s; status:\n%s", fase, status)
	}
	if f.fusoes != 4 {
		t.Fatalf("fusões = %d, want 4 (2 de +1, 1 de +2, 1 de Soco); status:\n%s", f.fusoes, status)
	}
	got := contarEnviados(m)
	want := map[string]int{"9106": 1, "9206": 1, "9306": 1, "8204": 1}
	for id, n := range want {
		if got[id] != n {
			t.Fatalf("enviados %s = %d, want %d; todos: %v\n%s", id, got[id], n, got, status)
		}
	}
	if got["8104"] != 0 {
		t.Fatalf("mandou Soco+1 sem fundir: %v", got)
	}
	for _, item := range m.itens {
		if item["bag_type"] == 12 {
			t.Fatalf("ficou item no Ferreiro: %v", item)
		}
		if item["template_id"] == 9106 && item["bound"] != true {
			t.Fatalf("sobrou Anel+1 que devia ir: %v", item)
		}
	}
	limitado := false
	for _, item := range m.itens {
		if item["template_id"] == 9106 && item["bound"] == true {
			limitado = true
		}
	}
	if !limitado {
		t.Fatal("o Anel Limitado sumiu")
	}
	if !strings.Contains(status, "fundido: 4 Anel de Chamas+1 -> 1 Anel de Chamas+2") || !strings.Contains(status, "fundido: 4 Anel de Chamas+2 -> 1 Anel de Chamas+3") {
		t.Fatalf("relatório sem as fusões:\n%s", status)
	}
}

// 28/11: prévia abaixo de 100% também funde. A 1ª fusão falha (o jogo consome os 4 e não entrega nada):
// vai ao relatório e a fusão continua; a 2ª dá certo e o Anel+2 vai à Coppelia.
func TestCorreioFusaoChanceBaixaFundeMesmoAssim(t *testing.T) {
	m := mochilaComAneis(t, 8, 0, 0)
	f := &ferreiroFalso{chance: 80, falham: map[int]bool{1: true}}
	L := rodarOlimpiadas(t, m, f, `correio_iniciar({simular = false})`)
	status := statusCorreio(t, L)
	if fase := L.GetField(L.GetGlobal("C"), "fase").String(); fase != "concluido" || f.fusoes != 2 || f.falhas != 1 {
		t.Fatalf("fase = %s fusões = %d falhas = %d (want 2 e 1); status:\n%s", fase, f.fusoes, f.falhas, status)
	}
	got := contarEnviados(m)
	if got["9206"] != 1 || got["9106"] != 0 {
		t.Fatalf("devia mandar 1 Anel+2 e nenhum Anel+1: %v\n%s", got, status)
	}
	for _, linha := range []string{
		"fusão falhou: 4 Anel de Chamas+1 -> 1 Anel de Chamas+2 (chance 80%)",
		"fundido: 4 Anel de Chamas+1 -> 1 Anel de Chamas+2",
	} {
		if !strings.Contains(status, linha) {
			t.Fatalf("falta %q no relatório:\n%s", linha, status)
		}
	}
	if strings.Contains(status, "resultado não confirmado") {
		t.Fatalf("falha da fusão abaixo de 100%% não pode parar a fusão:\n%s", status)
	}
}

// Prévia com 0%: não funde e manda os anéis como estão.
func TestCorreioFusaoChanceZeroNaoFunde(t *testing.T) {
	m := mochilaComAneis(t, 4, 0, 0)
	f := &ferreiroFalso{chance: 0}
	L := rodarOlimpiadas(t, m, f, `correio_iniciar({simular = false})`)
	status := statusCorreio(t, L)
	if fase := L.GetField(L.GetGlobal("C"), "fase").String(); fase != "concluido" || f.fusoes != 0 {
		t.Fatalf("fase = %s fusões = %d; status:\n%s", fase, f.fusoes, status)
	}
	if got := contarEnviados(m); got["9106"] != 4 {
		t.Fatalf("devia mandar os 4 Anel+1 sem fundir: %v\n%s", got, status)
	}
	if !strings.Contains(status, "não feita: prévia Anel de Chamas+2 0%") {
		t.Fatalf("relatório sem o aviso da prévia:\n%s", status)
	}
}

// Fusão sem resultado: para de fundir na hora (não arrisca mais anéis) e manda o resto.
func TestCorreioFusaoSemResultadoDesiste(t *testing.T) {
	m := mochilaComAneis(t, 8, 0, 0)
	f := &ferreiroFalso{chance: 100, semResultado: true}
	L := rodarOlimpiadas(t, m, f, `correio_iniciar({simular = false})`)
	status := statusCorreio(t, L)
	if fase := L.GetField(L.GetGlobal("C"), "fase").String(); fase != "concluido" || f.fusoes != 1 {
		t.Fatalf("fase = %s fusões = %d (want 1); status:\n%s", fase, f.fusoes, status)
	}
	if got := contarEnviados(m); got["9106"] != 4 {
		t.Fatalf("devia mandar os 4 Anel+1 restantes: %v\n%s", got, status)
	}
	if !strings.Contains(status, "resultado não confirmado") {
		t.Fatalf("relatório sem o aviso:\n%s", status)
	}
}

// Simulação: mostra as fusões em cascata e não mexe em nada.
func TestCorreioFusaoSimulacao(t *testing.T) {
	m := mochilaComAneis(t, 9, 3, 4)
	f := &ferreiroFalso{chance: 100}
	L := rodarOlimpiadas(t, m, f, `correio_iniciar({simular = true})`)
	s := statusCorreio(t, L)
	if f.fusoes != 0 || len(m.enviados) != 0 {
		t.Fatalf("simulação mexeu: fusões=%d enviados=%v", f.fusoes, m.enviados)
	}
	for _, linha := range []string{
		"plano: fundir 4 em 1 Anel de Chamas+1 -> Anel de Chamas+2 x2",
		"plano: fundir 4 em 1 Anel de Chamas+2 -> Anel de Chamas+3 x1",
		"plano: fundir 4 em 1 Soco do Capeta+1 -> Soco do Capeta+2 x1",
	} {
		if !strings.Contains(s, linha) {
			t.Fatalf("falta %q no plano:\n%s", linha, s)
		}
	}
}

// Instância sem fusão (Pintinho) não mexe no Ferreiro.
func TestCorreioSemFusaoNoPintinho(t *testing.T) {
	m := mochilaComAneis(t, 4, 0, 0)
	L := m.estado(t)
	f := &ferreiroFalso{chance: 100}
	m.ligarFerreiro(L, f)
	if err := L.DoString(`C = require("correio").new({instancia = "pintinho"}); correio_iniciar({simular = false})`); err != nil {
		t.Fatal(err)
	}
	for i := 0; i < 5000; i++ {
		m.relogio += 0.25
		if err := L.DoString(`C:tick()`); err != nil {
			t.Fatal(err)
		}
		if fase := L.GetField(L.GetGlobal("C"), "fase").String(); fase == "concluido" || fase == "erro" {
			break
		}
	}
	if f.fusoes != 0 || f.revisao != 0 {
		t.Fatalf("Pintinho mexeu no Ferreiro: fusões=%d prévias=%d", f.fusoes, f.revisao)
	}
}
