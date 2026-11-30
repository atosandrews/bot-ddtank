package script

import "testing"

// 30/11: o Baú das Nações (evento, 1067212) vai à Coppelia nos 3 bots. O Limitado fica e nenhum é vendido.
func TestCorreioBauDasNacoes(t *testing.T) {
	for _, instancia := range []string{"pintinho", "formigueiro", "olimpiadas"} {
		t.Run(instancia, func(t *testing.T) {
			m := &mochilaFalsa{revisao: 1, bolsas: map[int]int{0: 1, 1: 1}}
			for place, count := range []int{50, 1, 4, 1} {
				m.itens = append(m.itens, map[string]any{"bag_type": 1, "place": place, "template_id": 1067212, "count": count, "bound": place == 3, "unico": place == 3})
			}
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
			if len(m.cartas) == 0 {
				t.Fatal("não mandou o Baú das Nações")
			}
			for _, c := range m.cartas {
				if c != "Coppelia|Baú das Nações" {
					t.Fatalf("carta errada: %s", c)
				}
			}
			if len(m.itens) != 1 || m.itens[0]["bound"] != true {
				t.Fatalf("devia sobrar só o Limitado: %v", m.itens)
			}
		})
	}
}
