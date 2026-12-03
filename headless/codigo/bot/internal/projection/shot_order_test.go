package projection

import (
	"testing"

	"ddbot/bot/internal/game"
)

func acao(kind, alvo, hp, tempo int32) map[string]any {
	return map[string]any{"type": kind, "target_id": alvo, "hp": hp, "time": tempo}
}

func aplicarTiro(t *testing.T, projeteis ...[]map[string]any) *game.Session {
	t.Helper()
	return aplicarTiroComPet(t, []map[string]any{}, projeteis...)
}

func aplicarTiroComPet(t *testing.T, pet []map[string]any, projeteis ...[]map[string]any) *game.Session {
	t.Helper()
	session := game.NewSession(1, false)
	lista := []map[string]any{}
	for _, acoes := range projeteis {
		lista = append(lista, map[string]any{"actions": acoes})
	}
	fields := map[string]any{"subcommand": uint8(2), "wind_tenths": int32(0), "projectiles": lista,
		"wind_display_flag": true, "wind_display_bytes": []int8{0, 0, 0},
		"pet_targets": pet}
	if _, err := NewProjector(session).Apply("ServerToClient", Header{Code: 91}, Decoded{Status: "decoded", Fields: fields}); err != nil {
		t.Fatal(err)
	}
	return session
}

// 03/12: tridente; o projétil que matou vem antes na lista. Antes ficava a vida do outro (5526) e o morto virava alvo.
func TestTiroComVariosProjeteisFicaAVidaDoGolpeQueMatou(t *testing.T) {
	s := aplicarTiro(t,
		[]map[string]any{acao(5, 87, 0, 900)},
		[]map[string]any{acao(5, 87, 5526, 600), acao(5, 58, 512, 650)})
	a := s.Snapshot().Fight.Actors
	if a[87].PendingHP == nil || *a[87].PendingHP != 0 || *a[58].PendingHP != 512 {
		t.Fatalf("87=%v 58=%v", *a[87].PendingHP, *a[58].PendingHP)
	}
}

// Com cura no mesmo alvo vale a ação mais tardia.
func TestTiroComCuraValeAUltimaAcao(t *testing.T) {
	s := aplicarTiro(t,
		[]map[string]any{acao(11, 7, 9000, 800)},
		[]map[string]any{acao(5, 7, 4000, 500)})
	if got := *s.Snapshot().Fight.Actors[7].PendingHP; got != 9000 {
		t.Fatalf("vida = %d", got)
	}
	s = aplicarTiro(t,
		[]map[string]any{acao(5, 7, 4000, 900)},
		[]map[string]any{acao(11, 7, 9000, 500)})
	if got := *s.Snapshot().Fight.Actors[7].PendingHP; got != 4000 {
		t.Fatalf("vida = %d", got)
	}
}

// Um projétil só, várias ações: como antes, a menor vida.
func TestTiroUmProjetil(t *testing.T) {
	s := aplicarTiro(t, []map[string]any{acao(5, 3, 1500, 300), acao(5, 3, 700, 400), acao(2, 0, 0, 100)})
	if got := *s.Snapshot().Fight.Actors[3].PendingHP; got != 700 {
		t.Fatalf("vida = %d", got)
	}
}

// 03/12, tiro gravado no estágio 1 da Tribo: o pet acertou 7 (2044) e 8 (3090) e os projéteis mataram os dois. O pet era
// aplicado por último e os dois ficavam "vivos". Pet também é dano: vale a menor vida; alvo só do pet fica com a do pet.
func TestTiroComPetNaoRessuscitaOMorto(t *testing.T) {
	pet := []map[string]any{{"target_id": int32(4), "hp": int32(12406)}, {"target_id": int32(7), "hp": int32(2044)},
		{"target_id": int32(8), "hp": int32(3090)}, {"target_id": int32(30), "hp": int32(800)}}
	s := aplicarTiroComPet(t, pet,
		[]map[string]any{acao(5, 4, 15565, 960), acao(5, 8, 4624, 960), acao(5, 9, -4813, 960)},
		[]map[string]any{acao(5, 7, -3374, 960)},
		[]map[string]any{acao(5, 4, 3271, 840), acao(5, 8, -2407, 840)})
	a := s.Snapshot().Fight.Actors
	for id, want := range map[int32]int32{4: 3271, 7: -3374, 8: -2407, 9: -4813, 30: 800} {
		if a[id].PendingHP == nil || *a[id].PendingHP != want {
			t.Fatalf("%d = %v, queria %d", id, a[id].PendingHP, want)
		}
	}
}
