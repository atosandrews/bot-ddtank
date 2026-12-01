package script

import "testing"

// 30/11: Pequena Bola Amarela (1325 e 1425) vai à Coppelia no Pintinho. O Limitado e o equipado ficam; nunca é vendido.
func TestCorreioBolaAmarela(t *testing.T) {
	const instancia = "pintinho"
	for nome, id := range map[string]int{"1325": 1325, "1425": 1425} {
		t.Run(nome, func(t *testing.T) {
			m := &mochilaFalsa{revisao: 1, bolsas: map[int]int{0: 1, 1: 1}}
			for place, count := range []int{1, 1, 1, 1} {
				m.itens = append(m.itens, map[string]any{"bag_type": 0, "place": 128 + place, "template_id": id, "count": count, "bound": place == 3, "unico": place == 3})
			}
			m.itens = append(m.itens, map[string]any{"bag_type": 0, "place": 5, "template_id": id, "count": 1, "bound": false})
			L := m.estado(t)
			defer L.Close()
			if err := L.DoString(`C = require("correio").new({instancia = "` + instancia + `"}); correio_iniciar({simular = false})`); err != nil {
				t.Fatal(err)
			}
			for i := 0; i < 2000; i++ {
				m.relogio += 0.25
				if err := L.DoString(`C:tick()`); err != nil {
					t.Fatal(err)
				}
				if f := L.GetField(L.GetGlobal("C"), "fase").String(); f == "concluido" || f == "erro" {
					break
				}
			}
			if f := L.GetField(L.GetGlobal("C"), "fase").String(); f != "concluido" || len(m.vendidos) != 0 {
				t.Fatalf("fase=%s vendidos=%v\n%s", f, m.vendidos, statusCorreio(t, L))
			}
			if len(m.cartas) != 1 {
				t.Fatalf("devia mandar os 3 numa carta (a mochila falsa junta): %v sobrou %v %s", m.cartas, m.itens, statusCorreio(t, L))
			}
			for _, c := range m.cartas {
				if c != "Coppelia|Pequena Bola Amarela" {
					t.Fatalf("carta errada: %s", c)
				}
			}
			if len(m.itens) != 2 {
				t.Fatalf("deviam sobrar só o Limitado e o equipado: %v", m.itens)
			}
		})
	}
}
