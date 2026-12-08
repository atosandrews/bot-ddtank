package script

import (
	"sort"
	"strings"
	"testing"
)

// 08/12 (pedido do usuário): na Tribo vai tudo à Coppelia menos as pérolas, que são vendidas. Pérolas de
// atributo - Dano (comum e Super) e a Super Pérola de atributo - Armadura nível 4 vão à Coppelia; Olhar Furioso
// masculino e feminino vão os dois. Equipado, Limitado e Voar ficam.
func TestCorreioTriboMandaTudoMenosPerolas(t *testing.T) {
	m := &mochilaFalsa{revisao: 1, bolsas: map[int]int{0: 1, 1: 1}}
	item := func(bag, place, template, count int, bound bool) {
		m.itens = append(m.itens, map[string]any{"bag_type": bag, "place": place, "template_id": template, "count": count, "bound": bound, "unico": bound})
	}
	item(1, 0, 311324, 3, false)    // Super Pérola de ataque - Bomba atómica nível 3: vende
	item(1, 1, 313406, 1, false)    // Pérola de atributo - Armadura nível 4: vende
	item(1, 2, 313312, 1, false)    // Super Pérola de atributo - Armadura nível 3: vende
	item(1, 3, 313405, 2, false)    // Pérola de atributo - Dano nível 4: manda
	item(1, 4, 313311, 1, false)    // Super Pérola de atributo - Dano nível 3: manda
	item(1, 5, 313412, 1, false)    // Super Pérola de atributo - Armadura nível 4: manda
	item(1, 6, 11024, 5, false)     // Pedra de fortalecimento nível 5: manda
	item(1, 7, 99999, 1, false)     // item que nunca apareceu: manda ("tudo")
	item(1, 8, 100100, 40, true)    // Limitado: fica
	item(1, 9, 10016, 1, false)     // Voar: fica
	item(0, 40, 20112, 30, false)   // Baú de Cartão do Chefe (mochila de equipamentos): manda
	item(0, 41, 62792, 1, false)    // Olhar Furioso: manda
	item(0, 42, 62793, 1, false)    // Olhar Furioso (o outro): manda
	item(0, 5, 9224, 1, false)      // equipado: fica
	item(0, 43, 7055, 1, false)     // Super - Fogo de Zeus: manda
	item(0, 44, 17002, 1, false)    // Verdadeiro - Dom de anjo (não equipado): manda
	item(1, 10, 35130304, 1, false) // Germine verde 3 estrelas: manda
	item(0, 6, 17002, 1, false)     // Verdadeiro - Dom de anjo equipado: fica
	L := m.estado(t)
	defer L.Close()
	if err := L.DoString(`C = require("correio").new({instancia = "tribo"}); correio_iniciar({simular = false})`); err != nil {
		t.Fatal(err)
	}
	for i := 0; i < 4000; i++ {
		m.relogio += 0.25
		if err := L.DoString(`C:tick()`); err != nil {
			t.Fatal(err)
		}
		if f := L.GetField(L.GetGlobal("C"), "fase").String(); f == "concluido" || f == "erro" {
			break
		}
	}
	if f := L.GetField(L.GetGlobal("C"), "fase").String(); f != "concluido" {
		t.Fatalf("fase=%s\n%s", f, statusCorreio(t, L))
	}
	sort.Strings(m.vendidos)
	if strings.Join(m.vendidos, ",") != "311324,313312,313406" {
		t.Fatalf("vendidos=%v", m.vendidos)
	}
	if len(m.cartas) != 11 {
		t.Fatalf("cartas=%d %v", len(m.cartas), m.cartas)
	}
	todas := strings.Join(m.cartas, ";")
	for _, nome := range []string{"Super - Fogo de Zeus", "Verdadeiro - Dom de anjo", "Germine verde 3 estrelas", "Olhar Furioso"} {
		if !strings.Contains(todas, "Coppelia|"+nome) {
			t.Fatalf("não mandou %s: %v", nome, m.cartas)
		}
	}
	for _, c := range m.cartas {
		if !strings.HasPrefix(c, "Coppelia|") {
			t.Fatalf("carta para outro destino: %s", c)
		}
	}
	sobra := map[int]bool{}
	for _, it := range m.itens {
		sobra[it["template_id"].(int)] = true
	}
	if len(m.itens) != 4 || len(sobra) != 4 || !sobra[100100] || !sobra[10016] || !sobra[9224] || !sobra[17002] {
		t.Fatalf("devia sobrar só Limitado, Voar e equipado: %v", m.itens)
	}
}
