package script

import (
	"maps"
	"reflect"
	"strconv"
	"strings"
	"testing"

	lua "github.com/yuin/gopher-lua"
)

// Spies count even calls hidden by Lua pcall, without changing inventory or
// contacting a relay. The organizer spy catches entering its step before any
// organize_inventory command would be sent.
func correioMutationSpies(t *testing.T, m *mochilaFalsa) (*lua.LState, map[string]int) {
	t.Helper()
	L := m.estado(t)
	t.Cleanup(L.Close)
	calls := map[string]int{}
	player := L.GetGlobal("player").(*lua.LTable)
	for _, name := range []string{"sell_item", "send_mail", "unlock_bag", "organize_inventory", "get_mail_attachment"} {
		key := "player." + name
		player.RawSetString(name, L.NewFunction(func(L *lua.LState) int {
			calls[key]++
			L.Push(lua.LNumber(1))
			return 1
		}))
	}
	L.PreloadModule("inventory", func(L *lua.LState) int {
		module := L.NewTable()
		module.RawSetString("new", L.NewFunction(func(L *lua.LState) int {
			calls["inventory.new"]++
			organizer := L.NewTable()
			organizer.RawSetString("step", L.NewFunction(func(L *lua.LState) int {
				calls["inventory.step"]++
				L.Push(lua.LTrue)
				return 1
			}))
			L.Push(organizer)
			return 1
		}))
		L.Push(module)
		return 1
	})
	return L, calls
}

func assertCorreioUnchanged(t *testing.T, m *mochilaFalsa, before []map[string]any, revision int, bags map[int]int, calls map[string]int) {
	t.Helper()
	for name, count := range calls {
		if count != 0 {
			t.Errorf("%s called %d times", name, count)
		}
	}
	if !reflect.DeepEqual(m.itens, before) || m.revisao != revision || !reflect.DeepEqual(m.bolsas, bags) {
		t.Error("mail simulation changed inventory or its revisions")
	}
}

func copyCorreioInventory(m *mochilaFalsa) []map[string]any {
	items := make([]map[string]any, len(m.itens))
	for i, item := range m.itens {
		items[i] = maps.Clone(item)
	}
	return items
}

func TestCorreioTickWithoutStartNeverCallsMutators(t *testing.T) {
	m := carregarMochila(t)
	before, revision, bags := copyCorreioInventory(m), m.revisao, maps.Clone(m.bolsas)
	L, calls := correioMutationSpies(t, m)
	if err := L.DoString(`C = require("correio").new({instancia = "pintinho", senha = "fixture-private-bag-pass"})`); err != nil {
		t.Fatal(err)
	}
	for i := 0; i < 200; i++ {
		m.relogio += 1
		if err := L.DoString(`C:tick()`); err != nil {
			t.Fatal(err)
		}
	}
	if phase := L.GetField(L.GetGlobal("C"), "fase").String(); phase != "parado" {
		t.Errorf("phase without start = %s, want parado", phase)
	}
	if strings.Contains(statusCorreio(t, L), "fixture-private-bag-pass") {
		t.Error("status exposed the bag password")
	}
	assertCorreioUnchanged(t, m, before, revision, bags, calls)
}

func TestCorreioSafeSimulationDefaultsAndPassword(t *testing.T) {
	const password = "fixture-private-bag-pass"
	for _, instance := range []string{"formigueiro", "pintinho", "olimpiadas"} {
		for _, start := range []struct {
			name, code string
		}{
			{"no options", `correio_iniciar()`},
			{"empty options", `correio_iniciar({})`},
			{"password without mode", `correio_iniciar({senha = "` + password + `"})`},
			{"explicit simulation with password", `correio_iniciar({simular = true, senha = "` + password + `"})`},
		} {
			t.Run(instance+"/"+start.name, func(t *testing.T) {
				m := carregarMochila(t)
				if instance == "olimpiadas" {
					// The atos3 snapshot has no pearl from the Olympics sale list.
					// Add one in a free slot to exercise both simulated plans.
					m.itens = append(m.itens, map[string]any{"bag_type": 1, "place": 81, "template_id": 311221, "count": 1, "bound": false})
				}
				before, revision, bags := copyCorreioInventory(m), m.revisao, maps.Clone(m.bolsas)
				L, calls := correioMutationSpies(t, m)
				if err := L.DoString(`C = require("correio").new({instancia = ` + strconv.Quote(instance) + `}); START = ` + start.code); err != nil {
					t.Fatal(err)
				}
				if message := L.GetGlobal("START").String(); !strings.Contains(message, "simulação") || strings.Contains(message, password) {
					t.Error("start did not report simulation safely")
				}
				for i := 0; i < 5000; i++ {
					m.relogio += 0.25
					if err := L.DoString(`C:tick()`); err != nil {
						t.Fatal(err)
					}
					if strings.Contains(statusCorreio(t, L), password) {
						t.Fatal("status exposed the bag password")
					}
					phase := L.GetField(L.GetGlobal("C"), "fase").String()
					if phase == "concluido" || phase == "erro" {
						break
					}
				}
				if phase := L.GetField(L.GetGlobal("C"), "fase").String(); phase != "concluido" {
					t.Errorf("simulation phase = %s, want concluido", phase)
				}
				status := statusCorreio(t, L)
				if !strings.Contains(status, "plano: vender") || !strings.Contains(status, "plano: mandar") {
					t.Error("simulation did not complete both sale and mail plans")
				}
				assertCorreioUnchanged(t, m, before, revision, bags, calls)
			})
		}
	}
}

func TestCorreioAcceptedStartResetsSchedulerCycle(t *testing.T) {
	m := carregarMochila(t)
	before, revision, bags := copyCorreioInventory(m), m.revisao, maps.Clone(m.bolsas)
	L, calls := correioMutationSpies(t, m)
	if err := L.DoString(`
C = require("correio").new({instancia = "pintinho"})
correio_iniciar({simular = true})
__correio_agendador_cycle = "cycle-a"
`); err != nil {
		t.Fatal(err)
	}
	for i := 0; i < 5000; i++ {
		m.relogio += 0.25
		if err := L.DoString(`C:tick()`); err != nil {
			t.Fatal(err)
		}
		if phase := L.GetField(L.GetGlobal("C"), "fase").String(); phase == "concluido" || phase == "erro" {
			break
		}
	}
	if phase := L.GetField(L.GetGlobal("C"), "fase").String(); phase != "concluido" {
		t.Fatalf("cycle A phase = %s, want concluido", phase)
	}
	if token := L.GetGlobal("__correio_agendador_cycle").String(); token != "cycle-a" {
		t.Fatalf("completed cycle A token = %s, want cycle-a", token)
	}
	if err := L.DoString(`START_B = correio_iniciar({simular = true})`); err != nil {
		t.Fatal(err)
	}
	if message := L.GetGlobal("START_B").String(); !strings.HasPrefix(message, "iniciado (") {
		t.Fatalf("cycle B start = %s, want accepted start", message)
	}
	if token := L.GetGlobal("__correio_agendador_cycle"); token != lua.LNil {
		t.Fatalf("accepted cycle B retained old scheduler token: %s", token)
	}
	if err := L.DoString(`
__correio_agendador_cycle = "cycle-b"
REJECTED = correio_iniciar({simular = false})
`); err != nil {
		t.Fatal(err)
	}
	if message := L.GetGlobal("REJECTED").String(); !strings.HasPrefix(message, "já rodando:") {
		t.Errorf("start during cycle B = %s, want rejected start", message)
	}
	if token := L.GetGlobal("__correio_agendador_cycle").String(); token != "cycle-b" {
		t.Errorf("rejected start changed cycle B token to %s", token)
	}
	if mode := L.GetField(L.GetGlobal("C"), "simular"); mode != lua.LTrue {
		t.Error("rejected start changed cycle B simulation mode")
	}
	assertCorreioUnchanged(t, m, before, revision, bags, calls)
}
