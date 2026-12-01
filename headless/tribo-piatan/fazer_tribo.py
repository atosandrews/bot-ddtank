"""Gera lua/instances/tribo.lua a partir do motor do Pintinho (que não é alterado).

Uso: python -I fazer_tribo.py            (grava lua/instances/tribo.lua ao lado deste arquivo)
Cada troca exige um ponto de encaixe único; se o motor do Pintinho mudar, o gerador para e avisa.
"""
import re
from pathlib import Path

AQUI = Path(__file__).resolve().parent
src = (AQUI.parent / "pintinho" / "lua" / "instances" / "pintinho.lua").read_bytes().decode("utf-8").replace("\r\n", "\n")


def troca(velho, novo, n=1):
    global src
    c = src.count(velho)
    assert c == n, (c, velho)
    src = src.replace(velho, novo)


def bloco(inicio, fim, novo):
    """Troca do texto 'inicio' até antes de 'fim'."""
    global src
    assert src.count(inicio) == 1, (src.count(inicio), inicio)
    i = src.index(inicio)
    j = src.index(fim, i)
    src = src[:i] + novo + src[j:]


# ---------------------------------------------------------------- cabeçalho, nomes e configuração
bloco("-- Pintinho Corre", "local M = {}\n", """-- Tribo Piatan (Difícil = 2). GERADO por fazer_tribo.py a partir do motor do Pintinho: não editar à mão.
-- As 4 contas atacam. Regras do usuário e medidas dos vídeos: ESPECIFICACAO.md.
""")
troca("pintinho_stop_after_run", "tribo_stop_after_run")
troca("pintinho_status", "tribo_status", 2)
troca("Unknown Pintinho option", "Unknown Tribo option")
troca("Pintinho / Difícil", "Tribo Piatan / Difícil", 2)
bloco('        room_name = "Pintinho",', "        fly_projectile = 3,", '''        room_name = "Tribo",
        password = "tribo",
        -- Número da instância: ainda não confirmado (descobrir com a sonda); vem sempre das opções.
        map_id = 0,
        difficulty = 2,
        stage_maps = {1122, 1123, 1124, 1126},
        stage_order = {1122, 1123, 1124, 1126},
        trident_maps = {},
        cluster_maps = {["1122"] = {radius = 100}},
        -- Estágios 1 e 4: tridente + (+1) + Max. Estágio 3: +1 + Max. "Max" = a energia que sobra em dano (tecla 9).
        stage_extra_props = {
            ["1122"] = {from_turn = 1, trident = true, "extra_attack"},
            ["1123"] = {from_turn = 1, trident = false, "extra_attack"},
            ["1124"] = {from_turn = 1, trident = false, "extra_attack"},
            ["1126"] = {from_turn = 1, trident = true, "extra_attack"},
        },
        -- Estágio 4: tridente só à esquerda do chefe; com o POW cheio, +1 + Max + POW, sem tridente.
        left_trident_maps = {["1126"] = "Solaan"},
        pow_maps = {["1126"] = true},
        -- Estágio 4: colado no chefe é morte na "fúria de Piatan". Fica a "radius" px ou mais (345-355 px sobreviveram
        -- no vídeo de 01/12; menos que isso não está provado). Anda antes dos itens; sem energia, anda o que der.
        keep_away = {["1126"] = {target = "Solaan", radius = 350, min_step = 10, edge = 40, settle = 2.5}},
        target_first = {},
        target_last = {},
        -- Estágio 4: só o Soolan (a missão diz "Sohnlein"): mobs, totens e Ervilha não contam.
        target_only = {["1126"] = "Solaan"},
        fly_maps = {},
        fly_prop = 10016,
        walk_back = {},
        full_maps = {["1122"] = 1, ["1124"] = 1, ["1126"] = 1},
        stuck_turns = {["1122"] = 20},
        close_kill = {},
        -- Aliado até "ally_overlap" px: mesmo ponto, o tiro não o acerta (usuário). Mais longe: a trajetória não pode passar
        -- a menos de "ally_radius" px dele antes do alvo.
        ally_overlap = 12,
        ally_radius = 25,
''')

# ---------------------------------------------------------------- tridente por lado e POW
troca('''    local function uses_trident(map_id)
        if config.trident_maps[tostring(map_id)] then return true end
''', '''    local function enemy_named(pattern)
        for _, actor in ipairs(fight.state().actors) do
            local hp = actor.pending_hp
            if hp == nil then hp = actor.hp end
            if not actor.player_id and name_rank(actor.name, {pattern}) and actor.alive ~= false and hp and hp > 0 then
                return actor.destination or actor.position, actor
            end
        end
        return nil
    end

    -- Posição desta conta no turno: depois de andar, a do destino pedido.
    local function own_x()
        if state.walk_sent and state.walk_sent.key == state.turn_key then return state.walk_sent.x end
        local me = fight.self()
        return me and me.position and me.position.x
    end

    local function wants_pow(map_id)
        if not config.pow_maps[tostring(map_id)] then return false end
        local me = fight.self()
        return me ~= nil and (me.special == true or (me.dander or 0) >= 200)
    end

    local function uses_trident(map_id)
        if config.trident_maps[tostring(map_id)] then return true end
        if wants_pow(map_id) then return false end
        local left_of = config.left_trident_maps[tostring(map_id)]
        if left_of then
            local boss, x = enemy_named(left_of), own_x()
            if not boss or not x or x >= boss.x then return false end
        end
''')
troca("            local known = {extra_attack_2 = extra_attack_2, max_damage = max_damage}",
      "            local known = {extra_attack = extra_attack, extra_attack_2 = extra_attack_2, max_damage = max_damage}")

# ---------------------------------------------------------------- mira: não acertar as outras contas
troca('''    local function better_shot(candidate, current)''', '''    -- A trajetória passa perto de outra conta antes de chegar ao alvo?
    local function hits_ally(model, shot, allies, destination)
        if #allies == 0 then return false end
        local radians = math.rad(shot.angle)
        local point = {x = shot.x, y = shot.y, vx = trunc(shot.force * math.cos(radians)), vy = trunc(shot.force * math.sin(radians))}
        local reach = (destination.radius + 20) ^ 2
        for _ = 1, config.max_steps do
            local next_point = trajectory.step(point, model)
            local contact = terrain.trace({map_id = model.map_id, x = point.x, y = point.y, to_x = next_point.x, to_y = next_point.y})
            for _, ally in ipairs(allies) do
                if segment_distance_squared(ally.x, ally.y, point, contact) <= config.ally_radius ^ 2 then return true end
            end
            if segment_distance_squared(destination.x, destination.y, point, contact) <= reach then return false end
            if contact.hit or next_point.x < 0 or next_point.x > model.width or next_point.y > model.height then return false end
            point = next_point
        end
        return false
    end

    local function better_shot(candidate, current)''')
troca('''        local nearby = {}
        local inputs = {''', '''        local nearby, allies = {}, {}
        local inputs = {''')
troca('''            if actor.id ~= self.id and actor.alive ~= false and hp and hp > 0 and position
                and (position.x - self.position.x) ^ 2''', '''            local ally = actor.player_id ~= nil and actor.team == self.team
            local overlap = ally and position and math.abs(position.x - self.position.x) <= config.ally_overlap
            if actor.id ~= self.id and ally and not overlap and actor.alive ~= false and hp and hp > 0 and position then
                allies[#allies + 1] = {x = position.x, y = position.y - config.aim_height}
                inputs[#inputs + 1] = "a" .. actor.id .. ":" .. position.x .. ":" .. position.y
            end
            if actor.id ~= self.id and not ally and actor.alive ~= false and hp and hp > 0 and position
                and (position.x - self.position.x) ^ 2''')
troca('''                        if safe then
                            local solution = {shot = shot,''', '''                        if safe and not allow_risk then
                            safe = aim_compute(job.clearance, "ally:" .. shot_key(shot), function()
                                if hits_ally(model, shot, allies, destination) then return false end
                                if not use_trident then return true end
                                local multi = trajectory.model({map_id = fight_state.map_id, projectile_id = weapon.multi, wind = wind})
                                return not hits_ally(multi, {x = shot.x, y = shot.y, force = trunc(shot.force * 0.9), angle = shot.angle - 5}, allies, destination)
                                    and not hits_ally(multi, {x = shot.x, y = shot.y, force = trunc(shot.force * 1.1), angle = shot.angle + 5}, allies, destination)
                            end)
                        end
                        if safe then
                            local solution = {shot = shot,''')

# ---------------------------------------------------------------- estágio 4: sair de perto do chefe antes de atirar
troca('''            local spent = 2 * math.abs(state.walk_sent.x - state.walk_sent.from)''',
      '''            local spent = (self.power_ratio or 2) * math.abs(state.walk_sent.x - state.walk_sent.from)''')
troca('''        local candidates = target_candidates(self, fight_state)
        local shift = stuck_shift(fight_state)''', '''        local away = config.keep_away[tostring(fight_state.map_id)]
        local boss = away and enemy_named(away.target)
        if boss and not (state.walk_sent and state.walk_sent.key == key) and state.away_done ~= key then
            local distance = math.abs(boss.x - self.position.x)
            local width = catalog.map({id = fight_state.map_id}).width
            local ratio = self.power_ratio or 2
            local energy = type(self.energy) == "number" and self.energy or 0
            local reach = math.floor(energy / math.max(ratio * 1.15, 0.1))  -- folga: o terreno inclinado gasta mais
            if distance >= away.radius or not fight_state.turn.number or (state.walk_retries or 0) > 3 then
                state.away_done = key
            else
                -- Lado que termina mais longe do chefe com a energia e o mapa que há (embaixo dele, qualquer um).
                local best
                for _, side in ipairs({-1, 1}) do
                    local goal = boss.x + side * away.radius
                    goal = math.max(away.edge, math.min(width - away.edge, goal))
                    local step = math.min(reach, math.abs(goal - self.position.x))
                    local nx = self.position.x + (goal < self.position.x and -step or step)
                    local final = math.abs(boss.x - nx)
                    if not best or final > best.final or (final == best.final and step < best.step) then
                        best = {x = nx, step = step, final = final, direction = nx < self.position.x and -1 or 1}
                    end
                end
                local hit = terrain.trace({map_id = fight_state.map_id, x = best.x, y = 0, to_x = best.x,
                    to_y = catalog.map({id = fight_state.map_id}).height})
                if best.step < away.min_step or best.final <= distance or not hit.hit then
                    state.away_done = key
                    state.away_note = string.format("stayed at %d px (energy %s)", distance, tostring(self.energy))
                else
                    send(fight.move_start, {moving = true, move_type = 0, x = best.x, y = math.floor(hit.y),
                        direction = best.direction, is_living = true, turn_number = fight_state.turn.number})
                    state.walk_action = state.last_action
                    state.walk_sent = {key = key, x = best.x, y = math.floor(hit.y), from = self.position.x, at = now(), energy = self.energy}
                    state.away_note = string.format("walking from %d px to %d px (x %d -> %d, energy %s, ratio %s)",
                        distance, best.final, self.position.x, best.x, tostring(self.energy), tostring(self.power_ratio))
                    state.reason = "Walking away from the boss before shooting"
                    return
                end
            end
        elseif boss and state.walk_sent and state.walk_sent.key == key and state.away_done ~= key then
            -- Com o destino aceito pelo servidor, mira a partir dele; sem resposta, segue depois de "settle" s.
            if state.player_position_source ~= "walk_destination" and now() - state.walk_sent.at < away.settle then
                state.reason = "Waiting for the walk to be accepted"
                return
            end
            state.away_done = key
            if state.player_position_source ~= "walk_destination" and self.position.x == state.walk_sent.from then
                state.away_note = (state.away_note or "") .. " -> server did not move"
                state.walk_sent = nil
            end
        end

        local candidates = target_candidates(self, fight_state)
        local shift = stuck_shift(fight_state)''')
troca('''            state.turn_started = now()
            state.aim_cache = {}''', '''            state.turn_started = now()
            state.walk_retries = 0
            state.aim_cache = {}''')

troca("    local function cronometrar(texto)", "    local measures = {}  -- ver observe_boss\n\n    local function cronometrar(texto)")
# Sem tiro de tridente limpo (outra conta na frente): tenta sem tridente antes de arriscar.
troca("            if full then profiles = {true}; full_trident = true end\n", "")
troca("        angles = {25, 35, 45, 60, 75},", "        angles = {25, 35, 45, 55, 60, 65, 70, 75},")

# ---------------------------------------------------------------- outra conta grudada na frente: alinhar com ela
troca('''        if not solution then
            for _, candidate in ipairs(candidates) do
                local found, result = pcall(aim, self, candidate, fight_state, nil, state.trident_requested or full_trident, true)''', '''        -- Usuário (01/12): contas um pouco na frente uma da outra se acertam; no mesmo ponto, não. Sem tiro limpo, anda até
        -- o ponto da conta mais perto na direção do alvo (uma vez por turno, antes dos itens).
        if not solution and state.align_key ~= key and not state.prop_plan and not state.trident_requested
            and not (state.walk_sent and state.walk_sent.key == key) and fight_state.turn.number and candidates[1] then
            state.align_key = key
            local side = candidates[1].position.x < self.position.x and -1 or 1
            local best
            for _, actor in ipairs(fight_state.actors) do
                local hp = actor.pending_hp
                if hp == nil then hp = actor.hp end
                local p = actor.destination or actor.position
                if actor.id ~= self.id and actor.player_id and actor.team == self.team and actor.alive ~= false
                    and hp and hp > 0 and p then
                    local ahead = (p.x - self.position.x) * side
                    if ahead > config.ally_overlap and ahead <= config.align_max and (not best or ahead < best.ahead) then
                        best = {ahead = ahead, x = p.x, y = p.y}
                    end
                end
            end
            local cost = best and best.ahead * (self.power_ratio or 2) * 1.15
            if best and type(self.energy) == "number" and self.energy >= cost
                and not (boss and away and math.abs(boss.x - best.x) < away.radius) then
                send(fight.move_start, {moving = true, move_type = 0, x = best.x, y = best.y,
                    direction = side, is_living = true, turn_number = fight_state.turn.number})
                state.walk_action = state.last_action
                state.walk_sent = {key = key, x = best.x, y = best.y, from = self.position.x, at = now(), energy = self.energy}
                state.align_note = string.format("aligned from x=%d to x=%d", self.position.x, best.x)
                state.reason = "Aligning with another account before shooting"
                return
            end
        end
        if not solution then
            for _, candidate in ipairs(candidates) do
                local found, result = pcall(aim, self, candidate, fight_state, nil, state.trident_requested or full_trident, true)''')
troca('''        local away = config.keep_away[tostring(fight_state.map_id)]
''', '''        if state.align_key == key and state.walk_sent and state.walk_sent.key == key
            and state.player_position_source ~= "walk_destination" and now() - state.walk_sent.at < 2.5 then
            state.reason = "Waiting for the walk to be accepted"
            return
        end
        local away = config.keep_away[tostring(fight_state.map_id)]
''')
troca("        ally_overlap = 12,", "        ally_overlap = 12,\n        align_max = 100,")

# ---------------------------------------------------------------- medir o alcance do golpe do chefe
troca('''    local function on_packet(packet)
        if state.phase == "incomplete"''', '''    -- Distância de cada conta ao chefe quando ele fala (a "fúria de Piatan" é a candidata ao hit kill) e quem estava vivo
    -- no turno seguinte: serve para achar o alcance. Só registra.
    local function observe_boss(packet)
        local current = fight.state()
        local away = config.keep_away[tostring(current.map_id)]
        if not away or packet.status ~= "decoded" or packet.code ~= 91 then return end
        local sub = packet.fields.subcommand
        local function accounts()
            local out = {}
            local boss = enemy_named(away.target)
            for _, actor in ipairs(current.actors) do
                if actor.player_id then
                    local p = actor.destination or actor.position
                    out[#out + 1] = string.format("%s d=%s hp=%s", tostring(actor.player_id),
                        boss and p and tostring(p.x - boss.x) or "?", tostring(actor.hp))
                end
            end
            return table.concat(out, "; ")
        end
        if sub == 59 and type(packet.fields.text) == "string" then
            for _, actor in ipairs(current.actors) do
                if actor.id == packet.fields.living_id and name_rank(actor.name, {away.target}) then
                    table.insert(measures, 1, string.sub(packet.fields.text, 1, 60) .. " | " .. accounts())
                    measures.pending = true
                    measures[41] = nil
                end
            end
        elseif sub == 6 and measures.pending then
            measures.pending = false
            measures[1] = measures[1] .. " | depois: " .. accounts()
        end
    end

    local function on_packet(packet)
        pcall(observe_boss, packet)
        if state.phase == "incomplete"''')
troca("    function tribo_status()\n", "    function tribo_medidas()\n        return table.concat(measures, \"\\n\")\n    end\n\n    function tribo_status()\n")

assert not re.search(r"[Pp]intinho(?!s)", re.sub(r"--.*", "", src)), re.findall(r".*[Pp]intinho.*", re.sub(r"--.*", "", src))
destino = AQUI / "lua" / "instances" / "tribo.lua"
destino.parent.mkdir(parents=True, exist_ok=True)
destino.write_bytes(src.encode("utf-8"))
print(destino.name, src.count("\n"), "linhas")
