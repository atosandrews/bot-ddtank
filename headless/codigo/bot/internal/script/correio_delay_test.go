package script

import (
	"testing"

	lua "github.com/yuin/gopher-lua"
)

// Check observable command times, including attempts that fail before an
// inventory update. The existing fake clock avoids sleeping or using the game.
func TestCorreioIntervaloEntreCartas(t *testing.T) {
	for _, tc := range []struct {
		nome       string
		comando    string
		simular    bool
		itens      int
		tentativas int
		enviados   int
		fase       string
	}{
		{
			nome:    "confirmadas",
			comando: `return enviar_original(opcoes)`,
			itens:   3, tentativas: 3, enviados: 3, fase: "concluido",
		},
		{
			nome:    "recusadas",
			comando: `error("recusa simulada")`,
			// Desde 22/11 não desiste em 3 falhas: tenta com espera crescente por 5 min (-1 = 3 ou mais).
			itens: 3, tentativas: -1, fase: "erro",
		},
		{
			nome: "sem_confirmacao",
			// The write is accepted but the inventory never changes. Its next
			// attempt must retain the normal confirmation timeout and spacing.
			comando: `return 2`,
			itens:   1, tentativas: -1, fase: "erro",
		},
		{
			nome:    "simulacao",
			comando: `error("a simulacao nao deve enviar")`,
			simular: true, itens: 3, fase: "concluido",
		},
	} {
		t.Run(tc.nome, func(t *testing.T) {
			m := &mochilaFalsa{revisao: 1, bolsas: map[int]int{0: 1, 1: 1}}
			// Different templates preserve separate letters after organizing.
			ids := []int{11002, 11004, 11006}
			for i := 0; i < tc.itens; i++ {
				m.itens = append(m.itens, map[string]any{
					"bag_type": 1, "place": i, "template_id": ids[i],
					"count": 1, "bound": false,
				})
			}
			L := m.estado(t)
			defer L.Close()
			simular := "false"
			if tc.simular {
				simular = "true"
			}
			if err := L.DoString(`
				tempos_envio = {}
				local enviar_original = player.send_mail
				player.send_mail = function(opcoes)
				    table.insert(tempos_envio, session.now())
				    ` + tc.comando + `
				end
				C = require("correio").new({instancia = "pintinho"})
				correio_iniciar({simular = ` + simular + `})
			`); err != nil {
				t.Fatal(err)
			}
			fase := ""
			for i := 0; i < 2400; i++ {
				m.relogio += 0.25
				if err := L.DoString(`C:tick()`); err != nil {
					t.Fatal(err)
				}
				fase = L.GetField(L.GetGlobal("C"), "fase").String()
				if fase == "concluido" || fase == "erro" {
					break
				}
			}
			if fase != tc.fase {
				t.Fatalf("fase = %s, want %s; status:\n%s", fase, tc.fase, statusCorreio(t, L))
			}
			tempos := L.GetGlobal("tempos_envio").(*lua.LTable)
			if tc.tentativas >= 0 && tempos.Len() != tc.tentativas {
				t.Fatalf("tentativas = %d, want %d", tempos.Len(), tc.tentativas)
			}
			if tc.tentativas < 0 && (tempos.Len() < 3 || tempos.Len() > 20) {
				t.Fatalf("tentativas = %d, want entre 3 e 20 (espera crescente)", tempos.Len())
			}
			for i := 2; i <= tempos.Len(); i++ {
				anterior := float64(tempos.RawGetInt(i - 1).(lua.LNumber))
				atual := float64(tempos.RawGetInt(i).(lua.LNumber))
				if atual-anterior < 1 {
					t.Errorf("tentativas %d e %d separadas por %.2fs; want >= 1s", i-1, i, atual-anterior)
				}
				if tc.nome == "sem_confirmacao" && atual-anterior <= 8 {
					t.Errorf("repetiu sem aguardar confirmacao: %.2fs; want > 8s", atual-anterior)
				}
			}
			if len(m.enviados) != tc.enviados {
				t.Fatalf("enviados = %d, want %d", len(m.enviados), tc.enviados)
			}
			for _, carta := range m.cartas {
				if len(carta) < len("Coppelia|") || carta[:len("Coppelia|")] != "Coppelia|" {
					t.Fatalf("destino alterado: %s", carta)
				}
			}
			if tc.simular && (len(m.itens) != tc.itens || len(m.vendidos) != 0 || m.retiradas != 0) {
				t.Fatal("simulacao alterou o inventario")
			}
		})
	}
}
