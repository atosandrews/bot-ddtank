package script

import (
	"fmt"
	"strings"
	"testing"

	lua "github.com/yuin/gopher-lua"
)

// Luta de mentira para o motor da Tribo Piatan (tribo-piatan/lua/instances/tribo.lua): terreno e física de verdade,
// comandos anotados em CMD e aceitos na hora; andar devolve o destino, como o servidor.
const luaTribo = `
	package.path = "../../../../tribo-piatan/lua/?.lua;../../lua/?.lua;" .. package.path
	package.preload["data.items"] = function()
		return {["7000"] = {id = 7000, name = "Arma", category_id = 7, properties = {[1] = "1"}}}
	end
	package.preload["data.weapons"] = function()
		return {["7000"] = {id = 7000, min_angle = 10, max_angle = 70, common = 1, special = 3, added_damage = 1, multi = 1}}
	end
	package.preload["rewards"] = function()
		return {new = function() return {complete = true, observe = function() end, step = function() return true end} end}
	end
	RELOGIO, CMD, ULTIMO = 100, {}, 0
	local function comando(nome, depois)
		return function(args)
			ULTIMO = ULTIMO + 1
			CMD[#CMD + 1] = {nome = nome, args = args or {}}
			if depois then depois(args or {}) end
			return ULTIMO
		end
	end
	EU = {id = 1, player_id = 11, name = "conta", team = 1, position = {x = 200, y = 500}, hp = 30000, max_hp = 30000, alive = true,
		energy = 365, power_ratio = 1, dander = 0, weapon_id = 7000, shoot_count = 1,
		controls = {known = true, right_prop_enabled = true, lock_right_prop = false, lock_state = false, frozen = false, lock_spell_kill = false}}
	CHEFE = {id = 9, name = "Solaan", team = 2, position = {x = 900, y = 500}, hp = 90000, max_hp = 90000, alive = true}
	ATORES = {EU, CHEFE}
	MAPA, REVISAO = 1126, 1
	session = {now = function() RELOGIO = RELOGIO + 0.00001; return RELOGIO end, info = function() return {valid = true, can_send = true} end,
		report = function(r) ESTADO = tostring(r.phase) .. " " .. tostring(r.reason) end}
	player = {state = function() return {id = 11} end, inventory = function() return {} end}
	room = {state = function() return {id = 1, players = {{id = 11}}} end}
	actions = {get = function(id) return {status = "sent", name = "x"} end}
	fight = {
		state = function() return {generation = 1, turn_revision = REVISAO, map_id = MAPA, phase = "active", actors = ATORES,
			turn = {actor_id = 1, number = 5}} end,
		self = function() return EU end, wind = function() return {current = true, value = 0} end,
		cards = function() return {} end,
		face = comando("face"), shoot_tag = comando("shoot_tag"), shoot = comando("shoot"), pass = comando("pass"),
		pow = comando("pow", function() RESP = {subcommand = 20, living_id = 1, special = true} end),
		use_prop = comando("use_prop", function(a) RESP = {subcommand = 32, living_id = 1, bag_type = -2, place = -2, template_id = a.template_id} end),
		move_start = comando("move_start", function(a) if ANDA ~= false then EU.destination = {x = a.x, y = a.y} end end),
		load_progress = comando("load_progress"),
	}
	GRUPO = {settle = function() return true end, is_leader = function() return true end, check_members = function() return true end,
		observe = function() end, status = function() return {} end}
	package.preload["instances.party"] = function() return {new = function() return GRUPO end} end
	local T = require("instances.tribo").new({map_id = 5, party = {}})
	function CHAO(x)
		for y = 0, 799 do if require("terrain").solid({map_id = MAPA, x = x, y = y}) then return y end end
	end
	function POR(ator, x) ator.position = {x = x, y = CHAO(x)}; ator.destination = nil end
	function JOGAR()
		for i = 1, 400 do
			RELOGIO = RELOGIO + 0.1
			T.on_tick()
			if RESP then
				local r = RESP; RESP = nil
				if r.subcommand == 20 then EU.special = true; EU.ball_id = 3 end
				T.on_packet({direction = "ServerToClient", status = "decoded", code = 91, fields = r})
			end
			if CMD[#CMD] and CMD[#CMD].nome == "shoot" then break end
		end
		local out = {}
		for _, c in ipairs(CMD) do
			if c.nome == "use_prop" then out[#out + 1] = "item" .. c.args.template_id
			elseif c.nome == "move_start" then out[#out + 1] = "anda" .. c.args.x
			elseif c.nome == "shoot" then out[#out + 1] = "tiro"; TIRO = c.args
			elseif c.nome == "face" then out[#out + 1] = "vira" .. c.args.direction
			elseif c.nome == "pow" then out[#out + 1] = "pow" end
		end
		return table.concat(out, " ")
	end
	MOTOR = T
`

func jogarTribo(t *testing.T, preparo string) (string, *lua.LState) {
	t.Helper()
	L := lua.NewState()
	t.Cleanup(L.Close)
	if err := L.DoString(luaTribo + preparo + "\nSAIDA = JOGAR()"); err != nil {
		t.Fatal(err)
	}
	return L.GetGlobal("SAIDA").String() + " | " + L.GetGlobal("ESTADO").String(), L
}

const (
	itemTridente = "item10003"
	itemMaisUm   = "item10002"
	itemMais50   = "item10004"
)

func TestTriboSoolanEsquerdaUsaTridente(t *testing.T) {
	saida, _ := jogarTribo(t, `POR(EU, 300); POR(CHEFE, 800)`)
	if strings.Contains(saida, "anda") || !strings.Contains(saida, itemTridente+" "+itemMaisUm+" "+itemMais50) ||
		!strings.Contains(saida, "vira1") || !strings.Contains(saida, "tiro") {
		t.Fatal(saida)
	}
}

func TestTriboSoolanDireitaSemTridente(t *testing.T) {
	saida, _ := jogarTribo(t, `POR(EU, 1250); POR(CHEFE, 800)`)
	if strings.Contains(saida, itemTridente) || strings.Contains(saida, "anda") || !strings.Contains(saida, itemMaisUm+" "+itemMais50) ||
		!strings.Contains(saida, "vira-1") || !strings.Contains(saida, "tiro") {
		t.Fatal(saida)
	}
}

func TestTriboSoolanPertoAndaAntesDeTudo(t *testing.T) {
	for _, dx := range []int{-200, -40, 0, 40, 200} {
		saida, L := jogarTribo(t, fmt.Sprintf(`POR(CHEFE, 750); POR(EU, %d)`, 750+dx))
		if !strings.HasPrefix(saida, "anda") || !strings.Contains(saida, "tiro") {
			t.Fatalf("dx=%d: %s", dx, saida)
		}
		if err := L.DoString(`D = math.abs(EU.destination.x - 750); G = math.abs(EU.destination.x - EU.position.x)`); err != nil {
			t.Fatal(err)
		}
		d, g := int(lua.LVAsNumber(L.GetGlobal("D"))), int(lua.LVAsNumber(L.GetGlobal("G")))
		// Chega a 350 px, ou gasta a energia toda (365 / 1,15 = 317 px) se não der.
		if d < 350 && g < 317 {
			t.Fatalf("dx=%d: ficou a %d px andando só %d: %s", dx, d, g, saida)
		}
		if dx < 0 && strings.Contains(saida, "vira-1") || dx > 0 && strings.Contains(saida, "vira1 ") {
			t.Fatalf("dx=%d: atirou para o lado errado: %s", dx, saida)
		}
	}
}

// Perto da borda, foge para o lado que termina mais longe do chefe.
func TestTriboSoolanPertoDaBorda(t *testing.T) {
	saida, L := jogarTribo(t, `POR(CHEFE, 150); POR(EU, 100)`)
	if err := L.DoString(`X = EU.destination and EU.destination.x or -1`); err != nil {
		t.Fatal(err)
	}
	if x := int(lua.LVAsNumber(L.GetGlobal("X"))); x < 350 {
		t.Fatalf("foi para x=%d: %s", x, saida)
	}
}

func TestTriboSoolanSemEnergiaAtiraDeOndeEsta(t *testing.T) {
	saida, _ := jogarTribo(t, `POR(CHEFE, 750); POR(EU, 700); EU.energy = 5`)
	if strings.Contains(saida, "anda") || !strings.Contains(saida, "tiro") {
		t.Fatal(saida)
	}
}

// Servidor não aceita andar: segue e atira, sem travar o turno.
func TestTriboSoolanAndarIgnorado(t *testing.T) {
	saida, _ := jogarTribo(t, `ANDA = false; POR(CHEFE, 750); POR(EU, 500)`)
	if !strings.HasPrefix(saida, "anda") || !strings.Contains(saida, "tiro") {
		t.Fatal(saida)
	}
}

func TestTriboSoolanPowSemTridente(t *testing.T) {
	saida, _ := jogarTribo(t, `POR(EU, 300); POR(CHEFE, 800); EU.dander = 200`)
	if !strings.Contains(saida, "pow") || strings.Contains(saida, itemTridente) || !strings.Contains(saida, itemMaisUm) || !strings.Contains(saida, "tiro") {
		t.Fatal(saida)
	}
}

// Mobs, totem e Ervilha por perto: o alvo continua sendo o Soolan.
func TestTriboSoolanIgnoraOsOutros(t *testing.T) {
	saida, L := jogarTribo(t, `
		MOB = {id = 20, name = "Arauna", team = 2, hp = 900, max_hp = 900, alive = true}
		POR(EU, 300); POR(CHEFE, 900); POR(MOB, 700); ATORES[3] = MOB`)
	if err := L.DoString(`
		local tr = require("trajectory")
		local r = tr.simulate({map_id = 1126, projectile_id = 1, wind = 0, shot = TIRO, max_steps = 300,
			target = {x = CHEFE.position.x, y = CHEFE.position.y - 18, radius = 20}})
		R = r.status`); err != nil {
		t.Fatal(err)
	}
	if L.GetGlobal("R").String() != "target" {
		t.Fatalf("%s: %s", L.GetGlobal("R"), saida)
	}
}

// Uma conta logo à frente não fica na trajetória do tiro; no mesmo ponto, não atrapalha.
func TestTriboNaoAcertaOutraConta(t *testing.T) {
	for _, dx := range []int{0, 60, 120, 300} {
		saida, L := jogarTribo(t, fmt.Sprintf(`
			AMIGO = {id = 2, player_id = 12, name = "amiga", team = 1, hp = 20000, max_hp = 20000, alive = true}
			POR(EU, 300); POR(CHEFE, 900); POR(AMIGO, 300 + %d); ATORES[3] = AMIGO`, dx))
		if err := L.DoString(`
			local tr = require("trajectory")
			local r = tr.simulate({map_id = 1126, projectile_id = 1, wind = 0, shot = TIRO, max_steps = 300,
				target = {x = AMIGO.position.x, y = AMIGO.position.y - 18, radius = 24}})
			R = r.status .. string.format(" %.0f,%.0f tiro %s/%s de %s,%s amiga %s", r.x, r.y, TIRO.angle, TIRO.force, TIRO.x, TIRO.y, AMIGO.position.y)`); err != nil {
			t.Fatal(err)
		}
		if dx > 60 && strings.HasPrefix(L.GetGlobal("R").String(), "target") {
			t.Fatalf("dx=%d: acertou a amiga: %s %s", dx, L.GetGlobal("R"), saida)
		}
		// A 60 px não há trajetória limpa: anda até o ponto da outra conta antes dos itens.
		if !strings.Contains(saida, "tiro") || strings.HasPrefix(saida, "anda360 ") != (dx == 60) {
			t.Fatalf("dx=%d: %s", dx, saida)
		}
	}
}

func TestTriboMedeAFuria(t *testing.T) {
	_, L := jogarTribo(t, `POR(EU, 300); POR(CHEFE, 800)`)
	if err := L.DoString(`
		MOTOR.on_packet({direction = "ServerToClient", status = "decoded", code = 91, fields = {subcommand = 59, living_id = 9, text = "A fúria de Piatan!"}})
		EU.hp = 0
		MOTOR.on_packet({direction = "ServerToClient", status = "decoded", code = 91, fields = {subcommand = 6}})
		M = tribo_medidas()`); err != nil {
		t.Fatal(err)
	}
	if m := L.GetGlobal("M").String(); !strings.Contains(m, "Piatan") || !strings.Contains(m, "d=-500 hp=30000") || !strings.Contains(m, "depois: 11 d=-500 hp=0") {
		t.Fatal(m)
	}
}
