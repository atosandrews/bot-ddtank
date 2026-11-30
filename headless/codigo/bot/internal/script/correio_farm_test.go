package script

import (
	"os"
	"testing"

	lua "github.com/yuin/gopher-lua"
)

// Os 3 scripts de farm com um farm e um correio de mentira: durante a pausa do correio o farm
// não recebe ticks nem pacotes (é pelos pacotes que o líder começa outra luta); quando a pausa
// acaba, o farm é recriado do zero.
func TestFarmPausaDoCorreio(t *testing.T) {
	scripts := map[string]string{
		"pintinho":    "../../../../pintinho/pintinho-forte.lua",
		"formigueiro": "../../../../formigueiro-grupo.lua",
		"olimpiadas":  "../../../../olimpiadas/olimpiadas-forte.lua",
	}
	for nome, caminho := range scripts {
		t.Run(nome, func(t *testing.T) {
			fonte, err := os.ReadFile(caminho)
			if err != nil {
				t.Fatal(err)
			}
			L := lua.NewState()
			defer L.Close()
			err = L.DoString(`
				RELOGIO = 100; PAUSADO = false; CRIADOS = 0; TICKS = 0; PACOTES = 0
				session = {now = function() return RELOGIO end}
				player = {state = function() return {id = 80728, inventory_revision = 1} end,
				          inventory = function() return {} end}
				local function farm()
					CRIADOS = CRIADOS + 1
					return {on_tick = function() TICKS = TICKS + 1 end, on_action = function() end,
					        on_packet = function() PACOTES = PACOTES + 1 end, on_close = function() end}
				end
				for _, n in ipairs({"instances.pintinho", "instances.formigueiro", "instances.olimpiadas"}) do
					package.preload[n] = function() return {new = farm} end
				end
				package.preload["correio"] = function()
					return {new = function() return {tick = function() end, farmPausado = function() return PAUSADO end,
						observar = function() VISTOS = (VISTOS or 0) + 1; error("erro no registro") end} end}
				end
				pintinho_status = function() return {} end
				formigueiro_status = pintinho_status; olimpiadas_status = pintinho_status
			`)
			if err != nil {
				t.Fatal(err)
			}
			fn, err := L.LoadString(string(fonte))
			if err != nil {
				t.Fatal(err)
			}
			L.Push(fn)
			if err := L.PCall(0, 1, nil); err != nil {
				t.Fatal(err)
			}
			L.SetGlobal("SCRIPT", L.Get(-1))
			num := func(n string) int { return int(lua.LVAsNumber(L.GetGlobal(n))) }
			passo := func() {
				if err := L.DoString(`RELOGIO = RELOGIO + 1; SCRIPT.on_tick(); SCRIPT.on_packet({code = 94, direction = "ServerToClient"})`); err != nil {
					t.Fatal(err)
				}
			}
			for i := 0; i < 5; i++ {
				passo()
			}
			if num("CRIADOS") != 1 || num("TICKS") == 0 || num("PACOTES") == 0 {
				t.Fatalf("farm normal: criados=%d ticks=%d pacotes=%d", num("CRIADOS"), num("TICKS"), num("PACOTES"))
			}
			ticks, pacotes := num("TICKS"), num("PACOTES")
			L.SetGlobal("PAUSADO", lua.LTrue)
			for i := 0; i < 20; i++ {
				passo()
			}
			if num("TICKS") != ticks || num("PACOTES") != pacotes {
				t.Fatalf("farm recebeu tick/pacote na pausa: ticks %d->%d pacotes %d->%d", ticks, num("TICKS"), pacotes, num("PACOTES"))
			}
			// 30/11: o registro do correio vê os pacotes também na pausa (25 passos), e erro nele não derruba o farm.
			if num("VISTOS") != 25 {
				t.Fatalf("registro viu %d pacotes", num("VISTOS"))
			}
			L.SetGlobal("PAUSADO", lua.LFalse)
			passo()
			passo()
			if num("CRIADOS") != 2 || num("TICKS") == ticks {
				t.Fatalf("farm não recomeçou do zero: criados=%d", num("CRIADOS"))
			}
		})
	}
}
