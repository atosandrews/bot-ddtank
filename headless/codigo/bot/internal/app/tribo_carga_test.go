package app

import (
	"context"
	"io"
	"os"
	"path/filepath"
	"testing"
	"time"

	"ddbot/bot/internal/game"
	"ddbot/bot/internal/game/value"
	"ddbot/bot/internal/script"
)

// O script do grupo da Tribo carrega no bot de verdade com a biblioteca Lua inteira (base + Tribo, como na imagem)
// e aguenta as primeiras voltas de cada conta, sem rede.
func TestTriboCarregaComBibliotecaReal(t *testing.T) {
	raiz := t.TempDir()
	for _, origem := range []string{"../../lua", "../../../../tribo-piatan/lua"} {
		if err := filepath.WalkDir(origem, func(p string, e os.DirEntry, err error) error {
			if err != nil || e.IsDir() {
				return err
			}
			rel, _ := filepath.Rel(origem, p)
			destino := filepath.Join(raiz, rel)
			if err := os.MkdirAll(filepath.Dir(destino), 0o755); err != nil {
				return err
			}
			dados, err := os.ReadFile(p)
			if err != nil {
				return err
			}
			return os.WriteFile(destino, dados, 0o644)
		}); err != nil {
			t.Fatal(err)
		}
	}
	options, err := loadLibrary(Config{LuaDirectory: raiz})
	if err != nil {
		t.Fatal(err)
	}
	fonte, err := os.ReadFile("../../../../tribo-piatan/tribo-grupo.lua")
	if err != nil {
		t.Fatal(err)
	}
	for _, id := range []int32{82688, 82614, 5882, 1733} {
		session := game.NewSession(1, true)
		next := session.Snapshot()
		next.Player.ID = value.Of(id)
		if err := session.Commit(next); err != nil {
			t.Fatal(err)
		}
		rt, err := script.NewRuntimeWithOptions(session, fonte, io.Discard, 15*time.Second, options)
		if err != nil {
			t.Fatalf("conta %d: %v", id, err)
		}
		for i := 0; i < 5; i++ {
			if err := rt.Tick(context.Background()); err != nil {
				t.Fatalf("conta %d: %v", id, err)
			}
		}
		rt.Close()
	}
}
