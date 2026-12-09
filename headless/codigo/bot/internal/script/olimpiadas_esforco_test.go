package script

import (
	"os"
	"strconv"
	"strings"
	"testing"

	lua "github.com/yuin/gopher-lua"
)

// Derrota da Olimpíadas em 09/12 08:56 (mapa 1168): Zeconfusso num ponto baixo (396,1085), sem trajetória que
// acertasse a Mesa dos Juízes; o tiro de "melhor esforço" saiu igual por 5 turnos sem tirar vida. Luta de mentira
// com terreno e física de verdade, como em tribo_test.go. OLIMPIADAS_LUA troca a pasta do motor (ex.: a versão antiga).
const luaOlimpiadas = `
	package.path = PASTA .. "/?.lua;../../../../olimpiadas/lua/?.lua;../../lua/?.lua;" .. package.path
	package.preload["data.items"] = function()
		return {["7000"] = {id = 7000, name = "Arma", category_id = 7, properties = {[1] = "1"}}}
	end
	package.preload["data.weapons"] = function()
		return {["7000"] = {id = 7000, min_angle = 10, max_angle = 90, common = 1, special = 3, added_damage = 1, multi = 1}}
	end
	package.preload["rewards"] = function()
		return {new = function() return {complete = true, observe = function() end, step = function() return true end,
			status = function() return {} end} end}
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
	EU = {id = 1, player_id = 11, name = "Zeconfusso", team = 1, position = {x = 396, y = 1085}, hp = 22403, max_hp = 22403, alive = true,
		energy = 240, power_ratio = 1, dander = 0, weapon_id = 7000, shoot_count = 1,
		controls = {known = true, right_prop_enabled = true, lock_right_prop = false, lock_state = false, frozen = false, lock_spell_kill = false}}
	CHEFE = {id = 193, name = "Grupo de Fans (Direito)", team = 2, position = {x = 801, y = 976}, hp = 14017, max_hp = 40000, alive = true, direction = 1}
	MESA = {id = 262, name = "Mesa dos Juízes", team = 2, position = {x = 606, y = 991}, hp = 1500, max_hp = 1500, alive = true}
	ATORES = {EU, CHEFE, MESA}
	MAPA, REVISAO = 1168, 1
	session = {now = function() RELOGIO = RELOGIO + 0.00001; return RELOGIO end, info = function() return {valid = true, can_send = true} end,
		report = function(r) ESTADO = tostring(r.phase) .. " " .. tostring(r.reason) end}
	player = {state = function() return {id = 11} end, inventory = function() return {} end}
	room = {state = function() return {id = 1, players = {{id = 11}}} end}
	actions = {get = function(id) return {status = "sent", name = "x"} end}
	fight = {
		state = function() return {generation = 1, turn_revision = REVISAO, map_id = MAPA, phase = "active", actors = ATORES,
			turn = {actor_id = 1, number = 20 + REVISAO}} end,
		self = function() return EU end, wind = function() return {current = true, value = 0} end,
		cards = function() return {} end,
		face = comando("face"), shoot_tag = comando("shoot_tag"), shoot = comando("shoot"), pass = comando("pass"),
		pow = comando("pow", function() RESP = {subcommand = 20, living_id = 1, special = true} end),
		use_prop = comando("use_prop", function(a) RESP = {subcommand = 32, living_id = 1, bag_type = -2, place = -2, template_id = a.template_id} end),
		move_start = comando("move_start", function(a) EU.destination = {x = a.x, y = a.y} end),
		load_progress = comando("load_progress"),
		use_deputy_weapon = comando("use_deputy_weapon"),
	}
	GRUPO = {settle = function() return true end, is_leader = function() return true end, check_members = function() return true end,
		observe = function() end, status = function() return {} end}
	package.preload["instances.party"] = function() return {new = function() return GRUPO end} end
	local T = require("instances.olimpiadas").new({party = {}, attack_policy = "leader"})
	function JOGAR()
		CMD = {}
		TIRO = nil
		for i = 1, 600 do
			RELOGIO = RELOGIO + 0.1
			T.on_tick()
			if RESP then
				local r = RESP; RESP = nil
				if r.subcommand == 20 then EU.special = true; EU.ball_id = 3 end
				T.on_packet({direction = "ServerToClient", status = "decoded", code = 91, fields = r})
			end
			if CMD[#CMD] and (CMD[#CMD].nome == "shoot" or CMD[#CMD].nome == "pass") then break end
		end
		for _, c in ipairs(CMD) do if c.nome == "shoot" then TIRO = c.args end end
		if not TIRO then return "sem tiro: " .. tostring(ESTADO) end
		return string.format("%d:%d", TIRO.angle, TIRO.force)
	end
	function PROXIMO_TURNO(dano_na_mesa)
		MESA.hp = MESA.hp - dano_na_mesa
		REVISAO = REVISAO + 1
		RELOGIO = RELOGIO + 5
	end
`

func olimpiadasTurnos(t *testing.T, pasta string, danos []int) []string {
	t.Helper()
	L := lua.NewState()
	t.Cleanup(L.Close)
	L.SetGlobal("PASTA", lua.LString(pasta))
	if err := L.DoString(luaOlimpiadas); err != nil {
		t.Fatal(err)
	}
	var tiros []string
	for i := 0; i <= len(danos); i++ {
		if i > 0 {
			if err := L.DoString("PROXIMO_TURNO(" + strconv.Itoa(danos[i-1]) + ")"); err != nil {
				t.Fatal(err)
			}
		}
		if err := L.DoString("SAIDA = JOGAR()"); err != nil {
			t.Fatal(err)
		}
		tiros = append(tiros, L.GetGlobal("SAIDA").String())
	}
	return tiros
}

func pastaOlimpiadas() string {
	if p := os.Getenv("OLIMPIADAS_LUA"); p != "" {
		return p
	}
	return "../../../../olimpiadas/lua-maquina"
}

func TestOlimpiadasMelhorEsforcoSemDanoMudaOTiro(t *testing.T) {
	tiros := olimpiadasTurnos(t, pastaOlimpiadas(), []int{0, 0, 0})
	t.Log("tiros (ângulo:força) com a Mesa sem perder vida:", tiros)
	for _, s := range tiros {
		if strings.HasPrefix(s, "sem tiro") {
			t.Fatalf("turno sem tiro: %v", tiros)
		}
	}
	vistos := map[string]bool{}
	for _, s := range tiros {
		if vistos[s] {
			t.Fatalf("tiro repetido depois de não tirar vida: %v", tiros)
		}
		vistos[s] = true
	}
}

func TestOlimpiadasMelhorEsforcoComDanoRepete(t *testing.T) {
	tiros := olimpiadasTurnos(t, pastaOlimpiadas(), []int{300})
	t.Log("tiros com a Mesa perdendo vida:", tiros)
	if tiros[0] != tiros[1] {
		t.Fatalf("tiro que acertou deveria se repetir: %v", tiros)
	}
}
