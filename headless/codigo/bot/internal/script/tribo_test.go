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
		use_deputy_weapon = comando("use_deputy_weapon", function()
			if DOM ~= false then RESP = {subcommand = 84}; EU.energy = EU.energy - 110 end
		end),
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
			if CMD[#CMD] and (CMD[#CMD].nome == "shoot" or CMD[#CMD].nome == "pass") then break end
		end
		local out = {}
		for _, c in ipairs(CMD) do
			if c.nome == "use_prop" then out[#out + 1] = "item" .. c.args.template_id
			elseif c.nome == "move_start" then out[#out + 1] = "anda" .. c.args.x
			elseif c.nome == "shoot" then out[#out + 1] = "tiro"; TIRO = c.args
			elseif c.nome == "face" then out[#out + 1] = "vira" .. c.args.direction
			elseif c.nome == "use_deputy_weapon" then out[#out + 1] = "dom"
			elseif c.nome == "pass" then out[#out + 1] = "passa"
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
		saida, L := jogarTribo(t, fmt.Sprintf(`POR(CHEFE, 750); POR(EU, %d); `+espalha, 750+dx))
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
	saida, L := jogarTribo(t, `POR(CHEFE, 150); POR(EU, 100); `+espalha)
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
	saida, _ := jogarTribo(t, `ANDA = false; POR(CHEFE, 750); POR(EU, 500); `+espalha)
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

// ---------------------------------------------------------------- estágio 1

func TestTriboEstagio1GrupoComTridente(t *testing.T) {
	saida, L := jogarTribo(t, `MAPA = 1122; CHEFE.hp = 0; CHEFE.alive = false; POR(EU, 250)
		for i, x in ipairs({700, 1000, 1030, 1060, 1300}) do
			local m = {id = 20 + i, name = "Arauna", team = 2, hp = 2000, max_hp = 2000, alive = true}
			POR(m, x); ATORES[#ATORES + 1] = m
		end`)
	if !strings.HasPrefix(saida, itemTridente+" "+itemMaisUm+" "+itemMais50) || !strings.Contains(saida, "tiro") {
		t.Fatal(saida)
	}
	// O tiro cai no grupo de 3 (1000 a 1060), não no mob sozinho mais perto (700).
	if err := L.DoString(`
		local tr = require("trajectory")
		local melhor = 1e9
		for _, x in ipairs({1000, 1030, 1060}) do
			local r = tr.simulate({map_id = 1122, projectile_id = 1, wind = 0, shot = TIRO, max_steps = 300, target = {x = x, y = CHAO(x) - 18, radius = 12}})
			if r.status == "target" then melhor = 0 end
		end
		R = melhor`); err != nil {
		t.Fatal(err)
	}
	if lua.LVAsNumber(L.GetGlobal("R")) != 0 {
		t.Fatal(saida)
	}
}

// ---------------------------------------------------------------- estágio 3

const irmaos = `
	MAPA = 1124; CHEFE.hp = 0; CHEFE.alive = false
	ESQ = {id = 31, name = "Irmão Xamã", team = 2, hp = 30000, max_hp = 30000, alive = true, position = {x = 235, y = 600}}
	DIR = {id = 32, name = "Irmãozinho Xamã", team = 2, hp = 30000, max_hp = 30000, alive = true, position = {x = 1365, y = 600}}
	ATORES[3] = ESQ; ATORES[4] = DIR
	EU.position = {x = 700, y = CHAO(700)}
	for i = 2, 4 do
		ATORES[#ATORES + 1] = {id = i, player_id = 10 + i, name = "c" .. i, team = 1, hp = 20000, max_hp = 20000, alive = true, position = {x = 600 + 80 * i, y = CHAO(600 + 80 * i)}}
	end
	-- Uma rodada antes: cada conta tira "dano" de um irmão; depois jogam os inimigos.
	local estado_real = fight.state
	VEZ = 1
	fight.state = function() local s = estado_real(); s.turn = {actor_id = VEZ, number = 5}; return s end
	function PASSO(vez, irmao, dano)
		VEZ = vez; REVISAO = REVISAO + 1
		EU.alive = true
		MOTOR.on_tick()
		if irmao then irmao.hp = irmao.hp - dano; MOTOR.on_tick() end
	end
`

func TestTriboIrmaosBateNoDeMaisVida(t *testing.T) {
	saida, _ := jogarTribo(t, irmaos+`ESQ.hp = 20000; DIR.hp = 29000`)
	if !strings.Contains(saida, "vira1") || strings.Contains(saida, itemTridente) || !strings.HasPrefix(saida, itemMaisUm+" "+itemMais50) || !strings.Contains(saida, "tiro") {
		t.Fatal(saida)
	}
}

func TestTriboIrmaosNaoMataUmSozinho(t *testing.T) {
	// Esta conta tira 8 mil; o da esquerda está com 5 mil, mas as outras 3 já jogaram: bate no da direita.
	saida, _ := jogarTribo(t, irmaos+`
		PASSO(31); PASSO(1, ESQ, 8000); PASSO(32); PASSO(2, DIR, 8000); PASSO(3, DIR, 8000); PASSO(4, ESQ, 8000)
		ESQ.hp = 5000; DIR.hp = 12000; VEZ = 99; MOTOR.on_tick()
		VEZ = 1; REVISAO = REVISAO + 1; CMD = {}`)
	if !strings.Contains(saida, "vira1") || !strings.Contains(saida, "tiro") {
		t.Fatal(saida)
	}
}

func TestTriboIrmaosAcabaOsDoisNaMesmaRodada(t *testing.T) {
	// Rodada anterior: cada conta tirou 8 mil. Agora ela é a primeira, esquerda com 5 mil e direita com 12 mil:
	// as outras 3 (24 mil x 0,8) dão conta do da direita, então mata o da esquerda.
	saida, _ := jogarTribo(t, irmaos+`
		PASSO(31); PASSO(1, ESQ, 8000); PASSO(2, DIR, 8000); PASSO(3, DIR, 8000); PASSO(4, ESQ, 8000); PASSO(32); PASSO(31)
		ESQ.hp = 5000; DIR.hp = 12000; MOTOR.on_tick()
		VEZ = 1; REVISAO = REVISAO + 1; CMD = {}`)
	if !strings.Contains(saida, "vira-1") || !strings.Contains(saida, "tiro") {
		t.Fatal(saida)
	}
}

func TestTriboIrmaosUmJaMorreu(t *testing.T) {
	saida, _ := jogarTribo(t, irmaos+`DIR.hp = 0; DIR.alive = false`)
	if !strings.Contains(saida, "vira-1") || !strings.Contains(saida, "tiro") {
		t.Fatal(saida)
	}
}

// ---------------------------------------------------------------- estágio 2

const ervilha = `
	MAPA = 1123; CHEFE.hp = 0; CHEFE.alive = false
	PLANTA = {id = 41, name = "Ervilha Mágica", team = 1, hp = 6000, max_hp = 12000, alive = true}
	AIRAN = {id = 42, name = "Airan", team = 2, hp = 3000, max_hp = 3000, alive = true}
	MOB = {id = 43, name = "Arauna", team = 2, hp = 3000, max_hp = 3000, alive = true}
	POR(EU, 1250); POR(PLANTA, 1000); POR(AIRAN, 200); POR(MOB, 500)
	ATORES[3] = PLANTA; ATORES[4] = AIRAN; ATORES[5] = MOB
	function MORTO() AIRAN.hp = 0; AIRAN.alive = false end
	-- Outra conta já voou: está na frente da planta, do lado dos mobs e antes deles.
	function GUARDA() AMIGA = {id = 2, player_id = 12, name = "amiga", team = 1, hp = 20000, max_hp = 20000, alive = true}
		POR(AMIGA, 800); ATORES[#ATORES + 1] = AMIGA end
	function OUTRO_TURNO() REVISAO = REVISAO + 1; CMD = {}; EU.energy = 365; EU.destination = nil; EU.ball_id = nil end
`

func TestTriboErvilhaAiranVivoBateNele(t *testing.T) {
	saida, _ := jogarTribo(t, ervilha)
	if strings.Contains(saida, "dom") || strings.Contains(saida, itemTridente) || !strings.HasPrefix(saida, itemMaisUm+" "+itemMais50) ||
		!strings.Contains(saida, "vira-1") || !strings.Contains(saida, "tiro") {
		t.Fatal(saida)
	}
}

// 02/12 (usuário): a primeira conta a jogar depois do Airan voa para a frente da planta; depois, só Dom de anjo.
func TestTriboErvilhaPrimeiroVoaDepoisSoDom(t *testing.T) {
	saida, L := jogarTribo(t, ervilha+`MORTO()`)
	if !strings.HasPrefix(saida, "item10016 vira-1 tiro") {
		t.Fatal("1º turno devia voar: " + saida)
	}
	turno := func() string {
		t.Helper()
		if err := L.DoString(`OUTRO_TURNO(); SAIDA = JOGAR()`); err != nil {
			t.Fatal(err)
		}
		return L.GetGlobal("SAIDA").String()
	}
	if err := L.DoString(`POR(EU, 760)`); err != nil { // pousou na frente da planta
		t.Fatal(err)
	}
	if s := turno(); !strings.HasPrefix(s, "dom vira1 tiro") {
		t.Fatal("2º turno devia ser Dom, de frente para a planta: " + s)
	}
	if s := turno(); s != "passa" {
		t.Fatal("3º turno devia passar (Dom recarregando): " + s)
	}
	if s := turno(); !strings.HasPrefix(s, "dom vira1 tiro") {
		t.Fatal("4º turno devia ser Dom: " + s)
	}
}

// Outra conta já está na frente da planta: esta não voa, só joga o Dom.
func TestTriboErvilhaOutraJaVoouSoDom(t *testing.T) {
	saida, _ := jogarTribo(t, ervilha+`MORTO(); GUARDA()`)
	if !strings.HasPrefix(saida, "dom vira-1 tiro") || strings.Contains(saida, "item10016") {
		t.Fatal(saida)
	}
}

// Depois de voar, não voa de novo, nem com mob entre ela e a planta.
func TestTriboErvilhaSoVoaUmaVez(t *testing.T) {
	saida, L := jogarTribo(t, ervilha+`MORTO()`)
	if !strings.HasPrefix(saida, "item10016") {
		t.Fatal(saida)
	}
	if err := L.DoString(`OUTRO_TURNO(); POR(EU, 1250); POR(MOB, 1100); SAIDA = JOGAR()`); err != nil {
		t.Fatal(err)
	}
	if s := L.GetGlobal("SAIDA").String(); strings.Contains(s, "item10016") || !strings.HasPrefix(s, "dom") {
		t.Fatal("2º turno devia ser Dom: " + s)
	}
}

func notaDoVoo(t *testing.T, L *lua.LState) string {
	t.Helper()
	if err := L.DoString(`NOTA = tostring(tribo_status().fly_note)`); err != nil {
		t.Fatal(err)
	}
	return L.GetGlobal("NOTA").String()
}

// Mob colado na planta (100 px) e entre ela e a conta: o voo pousa do outro lado dela, a 240 px.
func TestTriboErvilhaMobNaFrenteVoaAntesDoDom(t *testing.T) {
	saida, L := jogarTribo(t, ervilha+`MORTO(); POR(MOB, 1100)`)
	if strings.Contains(saida, "dom") || !strings.HasPrefix(saida, "item10016") || !strings.Contains(saida, "tiro") {
		t.Fatal(saida)
	}
	if nota := notaDoVoo(t, L); !strings.Contains(nota, "to x=760 ") || !strings.Contains(nota, "blocked") {
		t.Fatal(nota)
	}
}

// Pouso antes do mob mais perto da planta (80 px dele), nunca colado nela.
func TestTriboErvilhaPousoAntesDoMob(t *testing.T) {
	saida, L := jogarTribo(t, ervilha+`MORTO(); POR(EU, 300); POR(MOB, 1300)`)
	if !strings.HasPrefix(saida, "item10016") {
		t.Fatal("devia voar: " + saida)
	}
	if nota := notaDoVoo(t, L); !strings.Contains(nota, "to x=1220 ") {
		t.Fatal(nota)
	}
}

// Mobs colados dos dois lados: não há onde pousar sem ficar colado na planta, então não voa.
func TestTriboErvilhaSemLugarNaoVoa(t *testing.T) {
	saida, _ := jogarTribo(t, ervilha+`MORTO(); POR(MOB, 1050)
		OUTRO_MOB = {id = 44, name = "Arauna", team = 2, hp = 3000, max_hp = 3000, alive = true}
		POR(OUTRO_MOB, 950); ATORES[6] = OUTRO_MOB`)
	if strings.Contains(saida, "item10016") {
		t.Fatal(saida)
	}
}

// Sem confirmação do jogo, passa a vez: um tiro comum na planta tiraria vida dela.
func TestTriboErvilhaDomSemConfirmacaoNaoAtira(t *testing.T) {
	saida, _ := jogarTribo(t, ervilha+`MORTO(); GUARDA(); DOM = false`)
	if !strings.HasPrefix(saida, "dom passa") || strings.Contains(saida, "tiro") {
		t.Fatal(saida)
	}
}

// Planta posta no meio do caminho do tiro no Airan: o bot escolhe outro tiro, que não passa por ela.
func TestTriboErvilhaTiroNaoAcertaAPlanta(t *testing.T) {
	_, L := jogarTribo(t, ervilha)
	if err := L.DoString(`
		local tr = require("trajectory")
		local m = tr.model({map_id = 1123, projectile_id = 1, wind = 0})
		local a = math.rad(TIRO.angle)
		local p = {x = TIRO.x, y = TIRO.y, vx = TIRO.force * math.cos(a), vy = TIRO.force * math.sin(a)}
		for _ = 1, 25 do p = tr.step(p, m) end
		PX, PY = math.floor(p.x), math.floor(p.y) + 18
		ANTES = TIRO
		OUTRO_TURNO(); PLANTA.position = {x = PX, y = PY}; JOGAR()
		R = tr.simulate({map_id = 1123, projectile_id = 1, wind = 0, shot = TIRO, max_steps = 300,
			target = {x = PX, y = PY - 18, radius = 24}}).status .. " " .. math.abs(PX - EU.position.x)`); err != nil {
		t.Fatal(err)
	}
	if r := L.GetGlobal("R").String(); strings.HasPrefix(r, "target") {
		t.Fatal(r)
	}
}

// ---------------------------------------------------------------- PACTO na configuração da sala

func TestTriboSalaMarcaUltimoEstagioSoQuandoPode(t *testing.T) {
	for _, pode := range []bool{true, false} {
		L := lua.NewState()
		defer L.Close()
		if err := L.DoString(luaTribo + fmt.Sprintf(`
			local pediu = 0
			room.setup = function(a) ULTIMO = ULTIMO + 1; FLAG = a.flag_2; OUTRA = a.flag_1; SETUPS = (SETUPS or 0) + 1; return ULTIMO end
			room.state = function() return {id = 1, started = false, players = {{id = 11}}} end
			fight.state = function() return {generation = 1, turn_revision = 1, phase = "unknown", actors = {}} end
			GRUPO.prepare_leader = function() return false, "esperando" end
			local M = require("instances.tribo").new({map_id = 5, party = {}, pact = {take = function() pediu = pediu + 1; return %t end, started = function() end}})
			for _ = 1, 30 do RELOGIO = RELOGIO + 0.2; M.on_tick() end
			PEDIU = pediu`, pode)); err != nil {
			t.Fatal(err)
		}
		if lua.LVAsBool(L.GetGlobal("FLAG")) != pode || lua.LVAsBool(L.GetGlobal("OUTRA")) || lua.LVAsNumber(L.GetGlobal("SETUPS")) != 1 ||
			lua.LVAsNumber(L.GetGlobal("PEDIU")) != 1 {
			t.Fatalf("pode=%t flag=%v setups=%v pediu=%v %s", pode, L.GetGlobal("FLAG"), L.GetGlobal("SETUPS"), L.GetGlobal("PEDIU"), L.GetGlobal("ESTADO"))
		}
	}
}

// Sem o PACTO nas opções a sala sai como a dos outros bots.
func TestTriboSalaSemPacto(t *testing.T) {
	L := lua.NewState()
	defer L.Close()
	if err := L.DoString(luaTribo + `
		room.setup = function(a) ULTIMO = ULTIMO + 1; FLAG = a.flag_2; return ULTIMO end
		room.state = function() return {id = 1, started = false, players = {{id = 11}}} end
		fight.state = function() return {generation = 1, turn_revision = 1, phase = "unknown", actors = {}} end
		for _ = 1, 30 do RELOGIO = RELOGIO + 0.2; MOTOR.on_tick() end`); err != nil {
		t.Fatal(err)
	}
	if L.GetGlobal("FLAG") != lua.LFalse {
		t.Fatal(L.GetGlobal("FLAG"), L.GetGlobal("ESTADO"))
	}
}
