package script

import (
	"os"
	"strconv"
	"strings"
	"testing"

	lua "github.com/yuin/gopher-lua"
)

// Mochila de mentira para testar lua/correio.lua sem jogo: itens reais da atos3 (19/11/2026),
// comandos removem o item e avançam a revisão, como o servidor confirmaria.
type mochilaFalsa struct {
	itens    []map[string]any
	revisao  int
	bolsas   map[int]int // revisão por bolsa, para o organizador
	relogio  float64
	vendidos []string
	enviados []string
	cartas   []string
	// retiradaVira: código com que o item retirado do Caldeirão aparece na mochila (0 = o mesmo).
	retiradaVira int
	retiradas    int
	// ignorarEnviosAte: até este instante o jogo ignora as cartas (como às 22h de 22/11, com as 12
	// contas juntas). Negativo = ignora sempre.
	ignorarEnviosAte float64
	ignorados        int
}

func carregarMochila(t *testing.T) *mochilaFalsa {
	t.Helper()
	data, err := os.ReadFile("testdata/correio_atos3.txt")
	if err != nil {
		t.Fatal(err)
	}
	m := &mochilaFalsa{revisao: 1, bolsas: map[int]int{0: 1, 1: 1}}
	for _, linha := range strings.Fields(string(data)) {
		p := strings.Split(linha, ":")
		n := make([]int, 4)
		for i := range n {
			if n[i], err = strconv.Atoi(p[i]); err != nil {
				t.Fatal(err)
			}
		}
		m.itens = append(m.itens, map[string]any{"bag_type": n[0], "place": n[1], "template_id": n[2], "count": n[3], "bound": false})
	}
	return m
}

func (m *mochilaFalsa) remover(bag, place int) (map[string]any, bool) {
	for i, item := range m.itens {
		if item["bag_type"] == bag && item["place"] == place {
			m.itens = append(m.itens[:i], m.itens[i+1:]...)
			m.revisao++
			m.bolsas[bag]++
			return item, true
		}
	}
	return nil, false
}

func (m *mochilaFalsa) estado(t *testing.T) *lua.LState {
	t.Helper()
	L := lua.NewState()
	for _, nome := range []string{"correio", "correio_listas", "inventory"} {
		fonte, err := os.ReadFile("../../lua/" + nome + ".lua")
		if err != nil {
			t.Fatal(err)
		}
		src := string(fonte)
		L.PreloadModule(nome, func(L *lua.LState) int {
			fn, err := L.LoadString(src)
			if err != nil {
				L.RaiseError("%v", err)
			}
			L.Push(fn)
			L.Call(0, 1)
			return 1
		})
	}
	tabela := func(v map[string]any) *lua.LTable {
		tb := L.NewTable()
		for k, x := range v {
			switch y := x.(type) {
			case int:
				tb.RawSetString(k, lua.LNumber(y))
			case bool:
				tb.RawSetString(k, lua.LBool(y))
			}
		}
		return tb
	}
	sessao := L.NewTable()
	sessao.RawSetString("now", L.NewFunction(func(L *lua.LState) int { L.Push(lua.LNumber(m.relogio)); return 1 }))
	L.SetGlobal("session", sessao)
	jogador := L.NewTable()
	jogador.RawSetString("state", L.NewFunction(func(L *lua.LState) int {
		st := tabela(map[string]any{"id": 117364, "inventory_uncertain": false, "inventory_revision": m.revisao})
		br := L.NewTable()
		for bag, rev := range m.bolsas {
			br.RawSetString(strconv.Itoa(bag), lua.LNumber(rev))
		}
		st.RawSetString("bag_revisions", br)
		L.Push(st)
		return 1
	}))
	jogador.RawSetString("inventory", L.NewFunction(func(L *lua.LState) int {
		lista := L.NewTable()
		for _, item := range m.itens {
			lista.Append(tabela(item))
		}
		L.Push(lista)
		return 1
	}))
	jogador.RawSetString("sell_item", L.NewFunction(func(L *lua.LState) int {
		a := L.CheckTable(1)
		item, ok := m.remover(int(lua.LVAsNumber(a.RawGetString("bag_type"))), int(lua.LVAsNumber(a.RawGetString("place"))))
		if ok {
			m.vendidos = append(m.vendidos, strconv.Itoa(item["template_id"].(int)))
		}
		L.Push(lua.LNumber(1))
		return 1
	}))
	jogador.RawSetString("send_mail", L.NewFunction(func(L *lua.LState) int {
		a := L.CheckTable(1)
		if m.ignorarEnviosAte < 0 || m.relogio < m.ignorarEnviosAte {
			m.ignorados++
			L.Push(lua.LNumber(2))
			return 1
		}
		item, ok := m.remover(int(lua.LVAsNumber(a.RawGetString("bag_type"))), int(lua.LVAsNumber(a.RawGetString("place"))))
		if ok {
			m.enviados = append(m.enviados, strconv.Itoa(item["template_id"].(int)))
			m.cartas = append(m.cartas, lua.LVAsString(a.RawGetString("nickname"))+"|"+lua.LVAsString(a.RawGetString("title")))
		}
		L.Push(lua.LNumber(2))
		return 1
	}))
	// Arrumar: junta as pilhas iguais da bolsa na primeira posição de cada item (como o servidor).
	jogador.RawSetString("organize_inventory", L.NewFunction(func(L *lua.LState) int {
		bag := int(lua.LVAsNumber(L.CheckTable(1).RawGetString("bag_type")))
		primeiro := map[int]map[string]any{}
		var resto []map[string]any
		for _, item := range m.itens {
			// "unico": equipamento (anéis), que o jogo nunca empilha.
			if item["bag_type"] != bag || (bag == 0 && item["place"].(int) < 31) || item["unico"] == true {
				resto = append(resto, item)
				continue
			}
			id := item["template_id"].(int)
			if p, ok := primeiro[id]; ok && p["bound"] == item["bound"] {
				p["count"] = p["count"].(int) + item["count"].(int)
				continue
			}
			primeiro[id] = item
			resto = append(resto, item)
		}
		m.itens = resto
		m.revisao++
		m.bolsas[bag]++
		L.Push(lua.LNumber(9))
		return 1
	}))
	acoes := L.NewTable()
	acoes.RawSetString("get", L.NewFunction(func(L *lua.LState) int {
		L.Push(tabela(map[string]any{}))
		L.GetTop()
		t := L.Get(-1).(*lua.LTable)
		t.RawSetString("status", lua.LString("sent"))
		return 1
	}))
	L.SetGlobal("actions", acoes)
	// Caldeirão: tira a quantidade das posições da bolsa 52 e cria uma pilha na bolsa 1.
	jogador.RawSetString("cauldron_withdraw", L.NewFunction(func(L *lua.LState) int {
		a := L.CheckTable(1)
		id := int(lua.LVAsNumber(a.RawGetString("template_id")))
		falta := int(lua.LVAsNumber(a.RawGetString("count")))
		pedido := falta
		var resto []map[string]any
		for _, item := range m.itens {
			if item["bag_type"] == 52 && item["template_id"] == id && falta > 0 {
				c := item["count"].(int)
				if c <= falta {
					falta -= c
					continue
				}
				item["count"] = c - falta
				falta = 0
			}
			resto = append(resto, item)
		}
		m.itens = resto
		novo := id
		if m.retiradaVira != 0 {
			novo = m.retiradaVira
		}
		m.itens = append(m.itens, map[string]any{"bag_type": 1, "place": 900 + m.retiradas, "template_id": novo, "count": pedido - falta, "bound": false})
		m.retiradas++
		m.revisao++
		L.Push(lua.LNumber(4))
		return 1
	}))
	jogador.RawSetString("unlock_bag", L.NewFunction(func(L *lua.LState) int { L.Push(lua.LNumber(3)); return 1 }))
	L.SetGlobal("player", jogador)
	return L
}

func rodarCorreio(t *testing.T, m *mochilaFalsa, iniciar string) *lua.LState {
	t.Helper()
	return rodarCorreioCom(t, m, `{instancia = "pintinho"}`, iniciar)
}

// 08/12: o evento do Caldeirão está desligado por padrão; os testes dele ligam a Abóbora pela opção evento.
const comAbobora = `{instancia = "pintinho", evento = {["1212140002"] = "Abóbora"}}`

func rodarCorreioCom(t *testing.T, m *mochilaFalsa, opcoes, iniciar string) *lua.LState {
	t.Helper()
	L := m.estado(t)
	if err := L.DoString(`C = require("correio").new(` + opcoes + `); ` + iniciar); err != nil {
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
	return L
}

func TestCorreioPintinhoAtos3(t *testing.T) {
	m := carregarMochila(t)
	// Um item Limitado da lista nunca pode ser enviado.
	for _, item := range m.itens {
		if item["template_id"] == 11002 && item["place"] == 27 {
			item["bound"] = true
		}
	}
	L := rodarCorreio(t, m, `correio_iniciar({simular = false})`)
	if fase := L.GetField(L.GetGlobal("C"), "fase").String(); fase != "concluido" {
		t.Fatalf("fase = %s; status:\n%s", fase, statusCorreio(t, L))
	}
	if len(m.vendidos) != 25 {
		t.Fatalf("vendidos = %d %v, want 25 pérolas de ataque", len(m.vendidos), m.vendidos)
	}
	for _, id := range m.vendidos {
		if !strings.HasPrefix(id, "3113") {
			t.Fatalf("vendeu %s, que não é Pérola de ataque", id)
		}
	}
	proibidos := map[string]bool{"313305": true} // Pérola de atributo - Dano nível 3: vai para a Coppelia
	enviados := map[string]bool{}
	for _, id := range m.enviados {
		enviados[id] = true
	}
	if !proibidos["313305"] || !enviados["313305"] {
		t.Fatalf("Pérola de Dano devia ir para a Coppelia: %v", m.enviados)
	}
	for _, carta := range m.cartas {
		if !strings.HasPrefix(carta, "Coppelia|") {
			t.Fatalf("carta para destino errado: %s", carta)
		}
	}
	// Itens da lista do Pintinho presentes na mochila da atos3 (pedras, Brocos, baús, pílula, Nv2, roupas, Selo, Dano).
	daLista := map[string]bool{}
	for _, id := range strings.Fields("11002 11004 11006 11008 11010 11012 11014 11016 11021 11022 11023 11035 " +
		"20126 20127 20128 20129 100100 40002 1324 5422 1067154 313305") {
		daLista[id] = true
	}
	for _, item := range m.itens {
		id := strconv.Itoa(item["template_id"].(int))
		equipado := item["bag_type"] == 0 && item["place"].(int) < 31
		switch {
		case item["bound"] == true:
			// Limitado fica.
		case equipado:
			// Equipado fica.
		case strings.HasPrefix(id, "3113") || daLista[id]:
			t.Fatalf("sobrou item da lista na mochila: %v", item)
		}
	}
	// Equipados e o Limitado continuam lá.
	for _, place := range []int{0, 1, 2, 4, 5, 6, 7, 8, 9, 10, 13} {
		if _, ok := m.remover(0, place); !ok {
			t.Fatalf("item equipado na posição %d sumiu", place)
		}
	}
	if _, ok := m.remover(1, 27); !ok {
		t.Fatal("item Limitado foi enviado")
	}
	if len(m.enviados) > 25 {
		t.Fatalf("enviou %d cartas; depois de arrumar deviam ser ~23", len(m.enviados))
	}
	t.Logf("vendidos=%d enviados=%d (cartas)", len(m.vendidos), len(m.enviados))
}

func TestCorreioSimulacaoNaoMexe(t *testing.T) {
	m := carregarMochila(t)
	antes := len(m.itens)
	L := rodarCorreio(t, m, `correio_iniciar({simular = true})`)
	if len(m.vendidos)+len(m.enviados) != 0 || len(m.itens) != antes {
		t.Fatalf("simulação mexeu na mochila: vendidos=%v enviados=%v", m.vendidos, m.enviados)
	}
	s := statusCorreio(t, L)
	if !strings.Contains(s, "plano: vender") || !strings.Contains(s, "plano: mandar") {
		t.Fatalf("simulação sem plano:\n%s", s)
	}
}

func statusCorreio(t *testing.T, L *lua.LState) string {
	t.Helper()
	if err := L.DoString(`STATUS = correio_status()`); err != nil {
		t.Fatal(err)
	}
	return L.GetGlobal("STATUS").String()
}

// Abóboras do Caldeirão (bolsa 52) do Pintinho: retira tudo em pilhas de até 999 e manda à Coppelia.
func TestCorreioAbobora(t *testing.T) {
	m := carregarMochila(t)
	for place := 0; place < 700; place++ {
		m.itens = append(m.itens, map[string]any{"bag_type": 52, "place": place, "template_id": 1212140002, "count": 2, "bound": false})
	}
	L := rodarCorreioCom(t, m, comAbobora, `correio_iniciar({simular = false})`)
	if fase := L.GetField(L.GetGlobal("C"), "fase").String(); fase != "concluido" {
		t.Fatalf("fase = %s; status:\n%s", fase, statusCorreio(t, L))
	}
	total := 0
	for _, item := range m.itens {
		if item["template_id"] == 1212140002 {
			t.Fatalf("sobrou abóbora: %v", item)
		}
	}
	for _, id := range m.enviados {
		if id == "1212140002" {
			total++
		}
	}
	if m.retiradas != 2 || total != 2 {
		t.Fatalf("1400 abóboras deviam sair em 2 retiradas e 2 cartas: retiradas=%d cartas=%d", m.retiradas, total)
	}
}

// Se o item retirado aparece com outro código, para em erro em vez de retirar de novo.
func TestCorreioCaldeiraoItemDesconhecidoPara(t *testing.T) {
	m := carregarMochila(t)
	m.retiradaVira = 5
	for place := 0; place < 700; place++ {
		m.itens = append(m.itens, map[string]any{"bag_type": 52, "place": place, "template_id": 1212140002, "count": 2, "bound": false})
	}
	L := rodarCorreioCom(t, m, comAbobora, `correio_iniciar({simular = false})`)
	if fase := L.GetField(L.GetGlobal("C"), "fase").String(); fase != "erro" || m.retiradas != 1 {
		t.Fatalf("fase = %s retiradas = %d; status:\n%s", fase, m.retiradas, statusCorreio(t, L))
	}
}

func TestCorreioSimulacaoMostraCaldeirao(t *testing.T) {
	m := carregarMochila(t)
	m.itens = append(m.itens, map[string]any{"bag_type": 52, "place": 0, "template_id": 1212140002, "count": 3, "bound": false})
	L := rodarCorreioCom(t, m, comAbobora, `correio_iniciar({simular = true})`)
	if s := statusCorreio(t, L); m.retiradas != 0 || !strings.Contains(s, "retirar do Caldeirão e mandar Abóbora x3") {
		t.Fatalf("retiradas=%d status:\n%s", m.retiradas, s)
	}
}

// 08/12: com o evento desligado, abóbora no Caldeirão não é retirada nem mandada.
func TestCorreioCaldeiraoDesligado(t *testing.T) {
	m := carregarMochila(t)
	m.itens = append(m.itens, map[string]any{"bag_type": 52, "place": 0, "template_id": 1212140002, "count": 3, "bound": false})
	L := rodarCorreio(t, m, `correio_iniciar({simular = false})`)
	if fase := L.GetField(L.GetGlobal("C"), "fase").String(); fase != "concluido" || m.retiradas != 0 {
		t.Fatalf("fase=%s retiradas=%d; status:\n%s", fase, m.retiradas, statusCorreio(t, L))
	}
	for _, id := range m.enviados {
		if id == "1212140002" {
			t.Fatal("mandou abóbora com o evento desligado")
		}
	}
}
