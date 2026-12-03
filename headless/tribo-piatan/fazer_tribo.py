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
        -- Número da instância: vem sempre das opções (3, no script do grupo).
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
        keep_away = {["1126"] = {target = "Solaan", radius = 350, min_step = 10, edge = 40, settle = 2.5,
            after_scatter = true, jump = 150}},
        target_first = {},
        target_last = {},
        -- Estágio 4: só o Soolan (a missão diz "Sohnlein"): mobs, totens e Ervilha não contam.
        target_only = {["1123"] = "Airan", ["1124"] = "Xam", ["1126"] = "Solaan"},
        -- Estágio 2: "plant" não pode ser atingida pelo tiro comum; o Dom de anjo (arma secundária, projétil 64, 110 de
        -- energia, volta depois de 2 turnos) a cura. Voo: pousa na frente dela, do lado dos mobs. O voo cai 120-250 px antes
        -- do ponto mirado (Pintinho), por isso mira "fly_ahead" px adiante: calibrar no jogo.
        -- 02/12 (usuário): mob entre a conta e a planta pega o Dom. O pouso fica antes do mob mais perto da planta
        -- ("mob_gap" px dele) e nunca colado nela ("plant_gap" px ou mais); sem espaço, pousa do outro lado da planta.
        plant_maps = {["1123"] = {plant = "Ervilha", enemy = "Airan", projectile = 64, energy = 110, cooldown = 2,
            confirm = 2.5, fly_ahead = 240, fly_energy = 150, plant_gap = 100, mob_gap = 80}},
        -- Estágio 3: os dois irmãos têm de morrer na mesma rodada das 4 contas.
        brother_maps = {["1124"] = {pattern = "Xam", sure = 0.8}},
        fly_maps = {},
        fly_prop = 10016,
        walk_back = {},
        full_maps = {["1122"] = 1, ["1123"] = 1, ["1124"] = 1, ["1126"] = 1},
        stuck_turns = {["1122"] = 20},
        -- 03/12: no estágio 1 sobravam inimigos que não perdiam mais vida (mesmo id, mesma vida, parados) e as contas
        -- gastavam ~20 turnos neles. Depois de "unhurt_skip" tiros mirados neles sem a vida mudar, saem da lista
        -- (se não sobrar outro, continuam). Um que nasce tem id novo ou vida diferente e conta do zero.
        -- 03/12 (medido): com 2 o estágio 1 caiu para ~3,5 min; 1 basta, porque um vivo pulado por engano só fica para
        -- depois dos outros (sozinho, volta a ser alvo).
        unhurt_skip = {["1122"] = 1},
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

# ---------------------------------------------------------------- estágio 2: a Ervilha conta como aliada no tiro comum
troca('''            local ally = actor.player_id ~= nil and actor.team == self.team
''', '''            local ally = actor.player_id ~= nil and actor.team == self.team
            local plant_rules = config.plant_maps[tostring(fight_state.map_id)]
            if plant_rules and actor.id ~= target.id and name_rank(actor.name, {plant_rules.plant}) then ally = true end
''')
# Dom de anjo só na luta da Ervilha: ela entra na lista de inimigos? Não: nunca é alvo do tiro comum.
troca('''            if actor.team and actor.team ~= self.team and position
                and actor.alive ~= false and hp and hp > 0 then''', '''            local plant_rules = config.plant_maps[tostring(fight_state.map_id)]
            local is_plant = plant_rules and name_rank(actor.name, {plant_rules.plant})
            if actor.team and actor.team ~= self.team and position and not is_plant
                and actor.alive ~= false and hp and hp > 0 then''')

# ---------------------------------------------------------------- estágio 3: qual irmão
troca('''        table.sort(candidates, function(a, b)
            if a.last ~= b.last then return a.last < b.last end''', '''        local brothers = config.brother_maps[tostring(fight_state.map_id)]
        if brothers and #candidates == 2 then
            local chosen = pick_brother(self, fight_state, candidates[1], candidates[2], brothers)
            if chosen == candidates[2] then candidates[1], candidates[2] = candidates[2], candidates[1] end
            return candidates
        end

        table.sort(candidates, function(a, b)
            if a.last ~= b.last then return a.last < b.last end''')
troca('''    local function target_candidates(self, fight_state, ignore_only)
''', '''    -- Quem já jogou desde o último turno de inimigo e quanto cada conta tirou dos irmãos no último turno dela.
    local function observe_damage()
        local current = fight.state()
        local rules = config.brother_maps[tostring(current.map_id)]
        if not rules or current.phase ~= "active" or not current.turn then return end
        local key = current.generation .. ":" .. current.map_id
        local watch = state.damage_watch
        if not watch or watch.key ~= key then
            watch = {key = key, dealt = {}, acted = {}, hp = {}}
            state.damage_watch = watch
        end
        local kinds = {}
        for _, actor in ipairs(current.actors) do
            kinds[tostring(actor.id)] = actor
            if not actor.player_id and name_rank(actor.name, {rules.pattern}) and type(actor.hp) == "number" then
                local before = watch.hp[tostring(actor.id)]
                if before and actor.hp < before and watch.actor then
                    watch.gain = (watch.gain or 0) + before - actor.hp
                end
                watch.hp[tostring(actor.id)] = actor.hp
            end
        end
        local turn = current.turn_revision
        if watch.turn ~= turn then
            local last = watch.actor and kinds[tostring(watch.actor)]
            if last and last.player_id then
                watch.dealt[tostring(last.id)] = watch.gain or 0
                watch.acted[tostring(last.id)] = true
            end
            watch.turn, watch.actor, watch.gain = turn, current.turn.actor_id, 0
            local now_actor = kinds[tostring(current.turn.actor_id)]
            if not now_actor or not now_actor.player_id then watch.acted = {} end
        end
    end

    -- Regra do usuário: os dois morrem na mesma rodada das 4 contas (se um sobra, o outro volta com pouca vida). Só mata
    -- um quando as contas que ainda jogam nesta rodada dão conta do outro; senão, bate no de mais vida.
    function pick_brother(self, fight_state, a, b, rules)
        local watch = state.damage_watch or {dealt = {}, acted = {}}
        local hp = {}
        local rest, known = 0, true
        for _, actor in ipairs(fight_state.actors) do
            local value = actor.pending_hp
            if value == nil then value = actor.hp end
            if actor.id == a.id then hp.a = value or 0 elseif actor.id == b.id then hp.b = value or 0 end
            if actor.player_id and actor.team == self.team and actor.id ~= self.id and actor.alive ~= false
                and (value or 0) > 0 and not watch.acted[tostring(actor.id)] then
                rest = rest + (watch.dealt[tostring(actor.id)] or 0)
            end
        end
        local mine = watch.dealt[tostring(self.id)] or 0
        local low, high = a, b
        local low_hp, high_hp = hp.a, hp.b
        if hp.b < hp.a then low, high, low_hp, high_hp = b, a, hp.b, hp.a end
        local chosen, why
        if mine > 0 and low_hp <= mine and high_hp <= rest * rules.sure then
            -- Dá para acabar os dois nesta rodada: mata o que ESTA conta consegue, deixando o resto para as outras.
            chosen, why = low, "finish"
            if high_hp <= mine and low_hp <= rest * rules.sure then chosen, why = high, "finish the bigger one" end
        else
            chosen, why = high, "bring the bigger one down"
        end
        state.brother_note = string.format("%s: %s (hp %d/%d, mine %d, rest %d)", why, tostring(chosen.id), low_hp, high_hp, mine, rest)
        return chosen
    end

    local function target_candidates(self, fight_state, ignore_only)
''')
troca('''    local function enemy_named(pattern)''', '''    local pick_brother

    local function enemy_named(pattern)''')
troca('''            if state.phase ~= "paused" then advance() end''', '''            pcall(observe_damage)
            if state.phase ~= "paused" then advance() end''')

# ---------------------------------------------------------------- estágio 2: Dom de anjo, voo e passar a vez
troca('''        if state.align_key == key and state.walk_sent''', '''        local plant_rules = config.plant_maps[tostring(fight_state.map_id)]
        if plant_rules and plant_turn(self, fight_state, key, plant_rules) then return end
        if state.align_key == key and state.walk_sent''')
troca('''    local function attack(fight_state)
''', '''    local function pass_turn(key, reason)
        if state.passed_turn ~= key then
            send(fight.pass, {argument = 0})
            state.passed_turn = key
        end
        state.reason = reason
        return true
    end

    local function fire(key, solution, mode)
        local elapsed = math.min(127, math.floor(now() - state.turn_started))
        send(fight.face, {direction = solution.direction})
        send(fight.shoot_tag, {started = true, shot_type = elapsed})
        send(fight.shoot, solution.shot)
        state.shot_action = state.last_action
        state.shot_followup = false
        state.fired_turn = key
        state.followup_sent = true
        state.shot = solution.shot
        state.attack_mode = mode
        return true
    end

    -- Mira com a outra conta fora do caminho; sem trajetória limpa, aceita o risco (nada aqui machuca aliado).
    local function heal_aim(self, spot, fight_state, projectile)
        local found, result = pcall(aim, self, spot, fight_state, projectile, false)
        if found then return result end
        if type(result) == "table" and result.code == "formigueiro_aim_pending" then error(result, 0) end
        found, result = pcall(aim, self, spot, fight_state, projectile, false, true)
        if found and result.direct then return result end
        if type(result) == "table" and result.code == "formigueiro_aim_pending" then error(result, 0) end
        return nil
    end

    -- Pouso do voo do estágio 2: do lado do mob mais perto da planta, antes dele ("mob_gap" px) e a "plant_gap" px ou
    -- mais da planta; sem esse espaço, do outro lado da planta, com a mesma regra. Sem lugar: nil.
    local function plant_landing(plant_x, mob_xs, width, rules)
        local near = {}
        for _, x in ipairs(mob_xs) do
            local side = x > plant_x and 1 or -1
            local d = math.abs(x - plant_x)
            if not near[side] or d < near[side] then near[side] = d end
        end
        local front = nil
        for _, side in ipairs({-1, 1}) do
            if near[side] and (not front or near[side] < near[front]) then front = side end
        end
        if not front then return nil end
        for _, side in ipairs({front, -front}) do
            local d = rules.fly_ahead
            if near[side] then d = math.min(d, near[side] - rules.mob_gap) end
            local x = math.max(40, math.min(width - 40, plant_x + side * d))
            if math.abs(x - plant_x) >= rules.plant_gap then return x, front end
        end
        return nil
    end

    -- Estágio 2 (usuário, 02/12): com o Airam roxo vivo, bate nele (devolve false: segue o ataque comum). Morto, a
    -- primeira conta a jogar voa para a frente da planta (só ela); depois todas só jogam o Dom de anjo na Ervilha sempre
    -- que recarregar, até o fim; nunca atacam os mobs.
    function plant_turn(self, fight_state, key, rules)
        local map = tostring(fight_state.map_id)
        local turn = state.my_turns[map] or 0
        if state.deputy_sent ~= key and state.plant_fly ~= key and enemy_named(rules.enemy) then return false end
        if state.fired_turn == key or state.passed_turn == key then return true end
        local plant, plant_x = nil, nil
        local mob_xs, player_xs = {}, {}
        for _, actor in ipairs(fight_state.actors) do
            local hp = actor.pending_hp
            if hp == nil then hp = actor.hp end
            local p = actor.destination or actor.position
            if p and actor.alive ~= false and hp and hp > 0 then
                if actor.player_id then player_xs[#player_xs + 1] = p.x
                elseif name_rank(actor.name, {rules.plant}) then plant, plant_x = actor, p
                else mob_xs[#mob_xs + 1] = p.x end
            end
        end
        if not plant then return pass_turn(key, "Waiting for the plant") end
        local energy = self.energy or self.max_energy or 0
        local ready = not state.deputy_turn or turn - state.deputy_turn >= rules.cooldown
        local stage = fight_state.generation .. ":" .. map
        local blocked = false
        for _, x in ipairs(mob_xs) do
            if (x - self.position.x) * (x - plant_x.x) < 0 then blocked = true end
        end
        local controls = self.controls or {}
        local can_fly = (state.plant_fly == key or energy >= rules.fly_energy) and controls.known and controls.right_prop_enabled
            and not controls.lock_right_prop and not controls.lock_state and not controls.frozen
        local land = state.plant_land and state.plant_land.key == key and state.plant_land.x or nil
        local front = nil
        if not land and state.plant_fly ~= key then
            land, front = plant_landing(plant_x.x, mob_xs, catalog.map({id = fight_state.map_id}).width, rules)
        end
        -- Só uma conta voa (usuário, 02/12): a primeira a jogar depois que o Airan morre. Já há alguém na frente da
        -- planta (do lado do mob mais perto, antes dele), então ninguém mais voa: todas só jogam o Dom.
        local guarded = false
        if front then
            local near = nil
            for _, x in ipairs(mob_xs) do
                if (x - plant_x.x) * front > 0 and (not near or math.abs(x - plant_x.x) < near) then near = math.abs(x - plant_x.x) end
            end
            for _, x in ipairs(player_xs) do
                local d = (x - plant_x.x) * front
                if d > 0 and (not near or d < near) then guarded = true end
            end
        end
        local fly_now = state.plant_fly == key
        if not fly_now and land and can_fly and state.deputy_sent ~= key and state.plant_flown ~= stage then
            fly_now = not guarded
        end
        if blocked and not fly_now then state.deputy_note = "mob between me and the plant at turn " .. turn end
        if fly_now then
            if state.fly_prop_sent == "failed" then return pass_turn(key, "Fly prop was refused") end
            if not state.fly_prop_sent then
                send(fight.use_prop, {bag_type = 1, place = -1, template_id = config.fly_prop})
                state.fly_prop_sent = key
                state.fly_action = state.last_action
                state.plant_fly = key
                state.plant_land = {key = key, x = land}
                state.reason = "Flying: fly prop requested"
                return true
            end
            local land_x = state.plant_land and state.plant_land.x or land
            local hit = terrain.trace({map_id = fight_state.map_id, x = land_x, y = 0, to_x = land_x, to_y = 2000})
            state.plant_flown = stage
            local solution = hit.hit and heal_aim(self, {id = -1, position = {x = land_x, y = math.floor(hit.y)}}, fight_state, config.fly_projectile)
            if not solution then return pass_turn(key, "No fly trajectory") end
            state.fly_note = string.format("plant fly from x=%d to x=%d (plant %d)%s", self.position.x, land_x, plant_x.x,
                blocked and " blocked" or "")
            state.reason = "Flying in front of the plant"
            return fire(key, solution, "plant_fly")
        end
        if state.deputy_sent == key or (ready and energy >= rules.energy and state.deputy_failed ~= key) then
            if state.deputy_sent ~= key then
                -- Só usa com trajetória calculada: sem ela, guarda o Dom para o próximo turno.
                local spot = {id = plant.id, position = {x = plant_x.x, y = plant_x.y}}
                if not heal_aim(self, spot, fight_state, rules.projectile) then
                    state.deputy_failed = key
                    return pass_turn(key, "No trajectory for the angel weapon")
                end
                send(fight.use_deputy_weapon)
                state.deputy_action = state.last_action
                state.deputy_sent, state.deputy_at, state.deputy_ok = key, now(), nil
                state.reason = "Waiting for the angel weapon confirmation"
                return true
            end
            -- Sem confirmação do servidor não atira: um tiro comum na planta tiraria vida dela.
            if state.deputy_ok ~= key and self.ball_id ~= rules.projectile then
                if now() - state.deputy_at < rules.confirm then
                    state.reason = "Waiting for the angel weapon confirmation"
                    return true
                end
                state.deputy_note = "angel weapon unconfirmed at turn " .. turn
                return pass_turn(key, "Angel weapon was not confirmed")
            end
            local spot = {id = plant.id, position = {x = plant_x.x, y = plant_x.y}}
            local solution = heal_aim(self, spot, fight_state, rules.projectile)
            if not solution then return pass_turn(key, "No trajectory for the angel weapon") end
            state.deputy_turn = turn
            state.reason = "Healing the plant"
            return fire(key, solution, "angel")
        end
        return pass_turn(key, "Angel weapon is recharging")
    end

    local function attack(fight_state)
''')
troca('''    local pick_brother

''', '''    local pick_brother, plant_turn

''')
# Recusa do comando da arma secundária (estado desatualizado): tenta de novo no mesmo turno.
troca('''            -- Andar recusado (normalmente stale_state''', '''            if #state.pending == 1 and state.deputy_action and id == state.deputy_action
                and (result.status == "rejected" or result.status == "cancelled") then
                state.deputy_retries = (state.deputy_retries or 0) + 1
                state.deputy_sent = nil
                if state.deputy_retries > 3 then state.deputy_failed = state.turn_key end
                state.deputy_action = nil
                state.pending = {}
                state.retry_at = now() + config.retry_delay
                state.reason = "Angel weapon was not written; retrying"
                return false
            end

            -- Andar recusado (normalmente stale_state''')
troca('''            state.walk_retries = 0
            state.aim_cache = {}''', '''            state.walk_retries = 0
            state.deputy_retries = 0
            state.aim_cache = {}''')

# ---------------------------------------------------------------- PACTO: direto ao último estágio
troca("        attack_policy = \"all\",\n", "        attack_policy = \"all\",\n        -- PACTO (grupo): {take = função, started = função(map_id)}; sem isto a opção nunca é marcada.\n        pact = false,\n")
troca('''            state.setup_requested_at = now()
            send(room.setup, {''', '''            state.setup_requested_at = now()
            -- Uma decisão por sala: o reenvio de uma configuração não escrita repete a mesma.
            if state.pact_run == nil then state.pact_run = config.pact and config.pact.take() == true or false end
            send(room.setup, {''')
troca("level_limits = 0, flag_1 = false, flag_2 = false,", "level_limits = 0, flag_1 = false, flag_2 = state.pact_run == true,")
troca('''            state.phase = "fighting"
            if state.collection_map''', '''            state.phase = "fighting"
            if state.pact_run and not state.pact_seen then
                state.pact_seen = true
                config.pact.started(fight_state.map_id)
            end
            if state.collection_map''')
troca("            my_turns = state.my_turns, fly_note", "            pact_run = state.pact_run, fight_phase = fight.state().phase,\n            deputy_note = state.deputy_note, brother_note = state.brother_note, away_note = state.away_note, unhurt_note = state.unhurt_note, align_note = state.align_note,\n            my_turns = state.my_turns, fly_note")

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

    local function observe_deputy(packet)
        -- Só o servidor confirma o Dom (o pacote 91 que o próprio cliente manda não vale; achado do Codex, 02/12).
        if packet.direction ~= "ServerToClient" or packet.code ~= 91
            or type(packet.fields) ~= "table" or not state.deputy_sent then return end
        local rules = config.plant_maps[tostring(fight.state().map_id)]
        local me = fight.self()
        if not rules or not me then return end
        local sub, living = packet.fields.subcommand, packet.fields.living_id
        if (sub == 84 and (living == nil or living == me.id))
            or (sub == 20 and living == me.id and packet.fields.ball_id == rules.projectile) then
            state.deputy_ok = state.deputy_sent
        end
    end

    local function on_packet(packet)
        pcall(observe_boss, packet)
        pcall(observe_deputy, packet)
        if state.phase == "incomplete"''')

# ---------------------------------------------------------------- estágio 1: inimigo que não perde vida (03/12)
troca("                    id = actor.id, max_hp = actor.max_hp, position = {x = position.x, y = position.y},",
      "                    id = actor.id, hp = hp, max_hp = actor.max_hp, position = {x = position.x, y = position.y},")
troca('''        local brothers = config.brother_maps[tostring(fight_state.map_id)]
        if brothers and #candidates == 2 then''', '''        local unhurt = config.unhurt_skip[tostring(fight_state.map_id)]
        if unhurt and state.unhurt and state.unhurt.map == tostring(fight_state.map_id) then
            -- Tiros desta conta sem a vida mudar. Fica com quem tem menos: um vivo que errei uma vez não perde para o
            -- morto-vivo mais perto (os dois "sem dano" → vai no que tem menos tiros sem efeito).
            local least = nil
            for _, c in ipairs(candidates) do
                local w = state.unhurt.ids[tostring(c.id)]
                c.unhurt = (w and w.hp == c.hp) and (w.misses + 1) or 0
                if c.unhurt < unhurt then c.unhurt = 0 end
                if not least or c.unhurt < least then least = c.unhurt end
            end
            local rest, stuck = {}, {}
            for _, c in ipairs(candidates) do
                if c.unhurt > least then stuck[#stuck + 1] = c else rest[#rest + 1] = c end
            end
            state.unhurt_note = nil
            if #stuck > 0 and #rest > 0 then
                local ids = {}
                for _, c in ipairs(stuck) do ids[#ids + 1] = string.format("%s(%s)", tostring(c.id), tostring(c.hp)) end
                state.unhurt_note = "skipping unhurt " .. table.concat(ids, " ")
                candidates = rest
            end
        end

        local brothers = config.brother_maps[tostring(fight_state.map_id)]
        if brothers and #candidates == 2 then''')
troca('''        state.fired_turn = key
        state.target_id = target.id
''', '''        if config.unhurt_skip[tostring(fight_state.map_id)] then
            -- Mesmo alvo com a mesma vida do tiro anterior: aquele tiro não tirou nada.
            local map = tostring(fight_state.map_id)
            if not state.unhurt or state.unhurt.map ~= map or state.unhurt.generation ~= fight_state.generation then
                state.unhurt = {map = map, generation = fight_state.generation, ids = {}}
            end
            local w = state.unhurt.ids[tostring(target.id)]
            if w and w.hp == target.hp then
                w.misses = w.misses + 1
            else
                state.unhurt.ids[tostring(target.id)] = {hp = target.hp, misses = 0}
            end
        end
        state.fired_turn = key
        state.target_id = target.id
''')
# ---------------------------------------------------------------- vida certa depois do tiro (03/12)
# Com tridente o pacote do tiro lista os projéteis fora da ordem em que acertaram, e o ddbot (projectShot) deixava a vida
# do último da lista: inimigo morto ficava com pending_hp > 0 e as contas miravam nele por minutos (estágio 1). O ddbot já
# foi corrigido (menor vida), mas a imagem da Tribo é fixa: o motor refaz a conta e corrige o que o ddbot mostra, só
# enquanto o pending_hp ainda é o que aquele tiro deixou.
troca('''    require("data.projectiles")
    require("data.weapons")
''', '''    require("data.projectiles")
    require("data.weapons")

    local real_fight = fight
    local shot_hp = {ids = {}}
    local function fix_hp(s)
        if type(s) ~= "table" or type(s.actors) ~= "table" then return s end
        if shot_hp.map ~= s.map_id or shot_hp.generation ~= s.generation then return s end
        for _, actor in ipairs(s.actors) do
            local o = shot_hp.ids[actor.id]
            if o and actor.pending_hp ~= nil and actor.pending_hp == o.seen then actor.pending_hp = o.hp end
        end
        return s
    end
    local fight = setmetatable({
        state = function() return fix_hp(real_fight.state()) end,
    }, {__index = function(_, key) return real_fight[key] end})

    local function observe_shot_hp(packet)
        local f = packet.fields
        if packet.direction ~= "ServerToClient" or packet.code ~= 91 or packet.status ~= "decoded"
            or type(f) ~= "table" or f.subcommand ~= 2 or type(f.projectiles) ~= "table" then return end
        local s = real_fight.state()
        if shot_hp.map ~= s.map_id or shot_hp.generation ~= s.generation then
            shot_hp = {map = s.map_id, generation = s.generation, ids = {}}
        end
        local found = {}
        for _, p in ipairs(f.projectiles) do
            for _, a in ipairs(type(p) == "table" and p.actions or {}) do
                local id, hp, at = a.target_id, a.hp, a.time or 0
                if (a.type == 5 or a.type == 11) and type(id) == "number" and type(hp) == "number" then
                    local r = found[id]
                    if not r then
                        found[id] = {hp = hp, time = at, cured = a.type == 11, seen = hp}
                    else
                        r.seen = hp     -- o ddbot antigo fica com o último da lista
                        r.cured = r.cured or a.type == 11
                        if r.cured then
                            if at >= r.time then r.hp, r.time = hp, at end
                        elseif hp < r.hp then
                            r.hp, r.time = hp, at
                        end
                    end
                end
            end
        end
        -- Ataque do pet no mesmo tiro (03/12, gravado no estágio 1): o ddbot antigo aplica a vida do pet POR ÚLTIMO, por
        -- cima do projétil que matou (pet deixou 7 em 2044 e o projétil em -3374). Pet também é dano: entra na menor vida.
        for _, t in ipairs(type(f.pet_targets) == "table" and f.pet_targets or {}) do
            local id, hp = type(t) == "table" and t.target_id, type(t) == "table" and t.hp
            if type(id) == "number" and type(hp) == "number" then
                local r = found[id]
                if not r then
                    found[id] = {hp = hp, time = 0, cured = false, seen = hp}
                else
                    r.seen = hp
                    if not r.cured and hp < r.hp then r.hp = hp end
                end
            end
        end
        for id, r in pairs(found) do shot_hp.ids[id] = {hp = r.hp, seen = r.seen} end
    end
''')
troca("        pcall(observe_boss, packet)\n", "        pcall(observe_shot_hp, packet)\n        pcall(gravar_pacote, packet)\n        pcall(observe_boss, packet)\n")

# ---------------------------------------------------------------- gravador do estágio 1 (diagnóstico, 03/12)
# Mortos-vivos continuam aparecendo mesmo com a vida refeita depois do tiro: guarda os pacotes de luta (código 91) do
# estágio 1, só na conta dona da sala (todas recebem os mesmos), para achar o que mata o inimigo sem o bot ver.
# tribo_pacotes(n) devolve os gravados depois do número n. Só leitura: não muda nenhuma jogada.
troca("    local function on_packet(packet)\n", '''    local gravados, grav_seq = {}, 0
    local function ser(v, depth)
        local t = type(v)
        if t == "table" then
            if depth > 5 then return "{...}" end
            local parts, n = {}, 0
            for k, x in pairs(v) do
                n = n + 1
                if n > 60 then parts[#parts + 1] = "..."; break end
                parts[#parts + 1] = tostring(k) .. "=" .. ser(x, depth + 1)
            end
            table.sort(parts)
            return "{" .. table.concat(parts, ",") .. "}"
        elseif t == "string" then
            return string.format("%q", v:sub(1, 80))
        end
        return tostring(v)
    end
    function gravar_pacote(packet)
        if packet.direction ~= "ServerToClient" or packet.code ~= 91 then return end
        if party and not party:is_leader() then return end
        local s = real_fight.state()
        if s.map_id ~= 1122 then return end
        local f = packet.fields
        local sub = type(f) == "table" and f.subcommand or nil
        if sub == 241 then return end
        grav_seq = grav_seq + 1
        local corpo = packet.status == "decoded" and ser(f, 0) or ser(packet, 0)
        if (sub == 2 or sub == 6) and packet.status == "decoded" then
            -- tiro inteiro, compacto (o tridente passa de 2500 caracteres): tipo/alvo/vida de cada ação,
            -- e depois a vida que o motor enxerga em cada inimigo (vida/pendente).
            local ps = {}
            for _, p in ipairs(f.projectiles or {}) do
                local as = {}
                for _, a in ipairs(p.actions or {}) do
                    if a.target_id ~= nil then
                        as[#as + 1] = tostring(a.type) .. "/" .. tostring(a.target_id) .. "/" .. tostring(a.hp)
                    end
                end
                ps[#ps + 1] = "P" .. tostring(p.template_id) .. "[" .. table.concat(as, " ") .. "]"
            end
            local vis = {}
            for _, a in ipairs(fight.state().actors or {}) do
                if not a.player_id then
                    vis[#vis + 1] = tostring(a.id) .. ":" .. tostring(a.hp) .. "/" .. tostring(a.pending_hp)
                end
            end
            corpo = "living=" .. tostring(f.living_id) .. " pets=" .. ser(f.pet_targets, 0) .. " "
                .. table.concat(ps, " ") .. " | VISTO " .. table.concat(vis, " ")
        end
        gravados[#gravados + 1] = {grav_seq, string.format("%d %.2f g%s r%s st=%s sub=%s %s", grav_seq, session.now(),
            tostring(s.generation), tostring(s.turn_revision), tostring(packet.status), tostring(sub), corpo):sub(1, 6000)}
        if #gravados > 300 then table.remove(gravados, 1) end
    end
    function tribo_pacotes(desde)
        local out = {}
        for _, g in ipairs(gravados) do
            if g[1] > (desde or 0) then out[#out + 1] = g[2] end
        end
        return table.concat(out, "\\n")
    end

    local function on_packet(packet)
''')

troca("    function tribo_status()\n", "    function tribo_medidas()\n        return table.concat(measures, \"\\n\")\n    end\n\n    function tribo_status()\n")

# ---------------------------------------------------------------- estágio 4: andar só depois da skill que espalha (03/12)
# Regra do usuário: no Soolan é só bater com tudo; andar só quando ele usa a skill que muda as contas de lugar ("Onde
# poderá se esconder? Fique do meu lado!"). Antes o bot andava em TODO turno a menos de 350 px, perdendo tempo e energia.
# Janela: da fala "esconder" até a "fúria de Piatan". Reserva: se a conta aparece longe de onde atirou (>150 px) sem ter
# andado, foi espalhada e a fala não foi reconhecida: abre a janela também.
troca("        pcall(gravar_pacote, packet)\n", "        pcall(gravar_pacote, packet)\n        pcall(observe_scatter, packet)\n")
troca("    local function on_packet(packet)\n", '''    local function observe_scatter(packet)
        local f = packet.fields
        if packet.direction ~= "ServerToClient" or packet.code ~= 91 or packet.status ~= "decoded"
            or type(f) ~= "table" or f.subcommand ~= 59 or type(f.text) ~= "string" then return end
        local s = real_fight.state()
        local away = config.keep_away[tostring(s.map_id)]
        if not away or not away.after_scatter then return end
        -- Só o chefe (mob no estágio 1 também fala em "esconder").
        local _, boss = enemy_named(away.target)
        if not boss or boss.id ~= f.living_id then return end
        if string.find(f.text, "Fique do meu lado", 1, true) or string.find(f.text, "esconder", 1, true) then
            state.scatter = {map = s.map_id, generation = s.generation, by = "say"}
        elseif string.find(f.text, "ria de Piatan", 1, true) then
            state.scatter = nil
        end
    end

    local function on_packet(packet)
''')
troca('''        state.shot_followup = false
        state.fired_turn = key
        state.followup_sent = true
        state.shot = solution.shot
''', '''        state.shot_followup = false
        state.fired_turn = key
        state.followup_sent = true
        state.shot = solution.shot
        do
            local s = real_fight.state()
            state.fire_pos = {map = s.map_id, generation = s.generation, x = solution.shot.x}
        end
''')
troca('''        local boss = away and enemy_named(away.target)
        if boss and not (state.walk_sent and state.walk_sent.key == key) and state.away_done ~= key then''', '''        local scatter_on = away and away.after_scatter and state.scatter and state.scatter.map == fight_state.map_id
            and state.scatter.generation == fight_state.generation
        if away and away.after_scatter and not scatter_on and state.fired_turn ~= key then
            local last = state.fire_pos
            if last and last.map == fight_state.map_id and last.generation == fight_state.generation
                and math.abs(self.position.x - last.x) > away.jump then
                state.scatter = {map = fight_state.map_id, generation = fight_state.generation, by = "jump"}
                scatter_on = true
            end
        end
        state.scatter_note = away and away.after_scatter and (scatter_on and ("scatter by " .. state.scatter.by) or "no scatter: just hit") or nil
        local boss = away and (not away.after_scatter or scatter_on) and enemy_named(away.target)
        if boss and not (state.walk_sent and state.walk_sent.key == key) and state.away_done ~= key then''')
troca('''        state.shot_sent_at = now()
        cronometrar(''', '''        state.shot_sent_at = now()
        state.fire_pos = {map = fight_state.map_id, generation = fight_state.generation, x = self.position.x}
        cronometrar(''')
troca("away_note = state.away_note, unhurt_note", "away_note = state.away_note, scatter_note = state.scatter_note, unhurt_note")

assert not re.search(r"[Pp]intinho(?!s)", re.sub(r"--.*", "", src)), re.findall(r".*[Pp]intinho.*", re.sub(r"--.*", "", src))
# ================================================================ script do grupo, a partir do da Olimpíadas
motor = src
src = (AQUI.parent / "olimpiadas" / "olimpiadas-forte.lua").read_bytes().decode("utf-8").replace("\r\n", "\n")
bloco("-- Olimpíadas Boom", "-- Recuperação:", """-- Tribo Piatan (Difícil). GERADO por fazer_tribo.py a partir do script da Olimpíadas: não editar à mão.
-- As 4 contas atacam. O dono da sala muda por pacto_definir() (pacto.py): cada conta vai 2 vezes por dia direto ao último
-- estágio como dona; depois o dono fixo (o primeiro da lista) segue as lutas normais.
local AQUECIMENTO = 5
local AQUECIMENTO_LIDER = 20
-- IDs no jogo (lidos em 01/12 do cache do jogo no PC: lista de login e contatos), com a dona fixa primeiro:
-- guguboy, billygirl, CLTCasado, destruidorOO.
local CONTAS = {82688, 82614, 5882, 1733}
-- Instância 3: a imagem de seleção image/map/portugal/3/ do jogo traz "Tribo Piatan" (2, 6 e 7 batem com os outros bots).
local MAPA = 3
assert(#CONTAS == 4 and MAPA > 0, "Tribo Piatan: preencher CONTAS e MAPA")
local party = {leader_id = CONTAS[1], members = CONTAS}

""")
src = src.replace("olimpiadas", "tribo").replace("Olimpiadas", "Tribo").replace("a Olimpíadas", "a Tribo")
bloco("        -- Só a forte atira", "        geracao = geracao + 1", """        instance = require("instances.tribo").new({party = party, attack_policy = "all", map_id = MAPA,
            pact = {take = pacto_usar, started = pacto_comecou}})
""")
troca("""local function ready()
""", """-- ===== PACTO =====
-- livre: vezes grátis informadas pelo servidor (pacote 67 desta conta). Só marca com livre > 0; depois de marcar, espera o
-- contador baixar. Se a luta começar fora do último estágio ou a partida acabar sem o contador baixar, para de usar até
-- o próximo login: nunca arrisca cobrança.
local pacto = {livre = nil, aguardando = nil, quebrado = nil, usos = 0, ativo = false, destravada = false}
local ULTIMO_MAPA = 1126
local MAX_USOS_DIA = 2       -- além do contador, trava própria por login e por dia zerado
local dono_pedido = nil

local function pacto_observar(packet)
    if packet.code ~= 67 or type(packet.fields) ~= "table" then return end
    local eu = player.state().id
    if not eu or packet.client_id ~= eu then return end
    local n = packet.fields.free_boss_count
    if type(n) ~= "number" then return end
    if pacto.livre and n > pacto.livre then pacto.usos = 0 end   -- virou o dia
    if pacto.aguardando and n < pacto.aguardando then pacto.aguardando = nil end
    pacto.livre = n
end

function pacto_usar()
    if not pacto.ativo or pacto.quebrado or pacto.aguardando then return false end
    if not pacto.livre or pacto.livre <= 0 or pacto.usos >= MAX_USOS_DIA then return false end
    if player.state().id ~= party.leader_id then return false end
    pacto.aguardando = pacto.livre
    pacto.usos = pacto.usos + 1
    return true
end

function pacto_comecou(mapa)
    if mapa ~= ULTIMO_MAPA then pacto.quebrado = "a luta começou no mapa " .. tostring(mapa) end
end

-- Partida terminada e o contador não baixou: não usa mais.
local function pacto_conferir(s)
    if pacto.aguardando and s.phase == "home" and s.pact_run == nil and (s.completed_runs or 0) > (pacto.partidas or 0) then
        pacto.quebrado = "o contador não baixou depois de usar"
        pacto.aguardando = nil
    end
    pacto.partidas = s.completed_runs or 0
end

-- Para o pacto.py (fora do jogo). Nunca devolve senha.
function pacto_estado()
    local s = instance and tribo_status and tribo_status() or {}
    return string.format("id=%s livre=%s quebrado=%s aguardando=%s dono=%s pedido=%s ativo=%s destravada=%s fase=%s pausado=%s",
        tostring(player.state().id), tostring(pacto.livre), pacto.quebrado and "1" or "0", tostring(pacto.aguardando),
        tostring(party.leader_id), tostring(dono_pedido), pacto.ativo and "1" or "0", pacto.destravada and "1" or "0",
        tostring(s.phase), farm_pausado() and "1" or "0")
end

function pacto_motivo() return tostring(pacto.quebrado) end

function pacto_definir(id, ativo)
    for _, conta in ipairs(CONTAS) do
        if conta == id then
            if id ~= party.leader_id then dono_pedido = id else dono_pedido = nil end
            pacto.ativo_pedido = ativo == true
            if not dono_pedido then pacto.ativo = pacto.ativo_pedido end
            return "ok"
        end
    end
    return "conta desconhecida"
end

function pacto_destravar(senha)
    if type(senha) ~= "string" or senha == "" then return "sem senha" end
    local ok = pcall(player.unlock_bag, {password = senha})
    pacto.destravada = ok
    return ok and "ok" or "recusado"
end

-- Troca de dono só entre partidas (fora de luta e com a recompensa entregue): sai da sala e recomeça com o novo dono.
local function trocar_dono()
    if not dono_pedido then return false end
    local s = instance and tribo_status and tribo_status() or {}
    local fase_luta = fight.state().phase
    local livre = not instance or ((s.phase == "home" or s.phase == "configuring" or s.phase == "creating")
        and fase_luta ~= "active" and fase_luta ~= "loading" and fase_luta ~= "created" and fase_luta ~= "mission_ended")
    if not livre then return false end
    if room.state().id then
        if not pacto.saindo or session.now() - pacto.saindo > 10 then
            pcall(room.leave)
            pacto.saindo = session.now()
        end
        return true
    end
    pacto.saindo = nil
    party.leader_id = dono_pedido
    dono_pedido = nil
    pacto.ativo = pacto.ativo_pedido == true
    if instance then recriar("pacto: dono da sala agora é " .. tostring(party.leader_id)) end
    return true
end

local function ready()
""")
troca("""        local current = ready()
        if current then current.on_tick() end
""", """        if trocar_dono() then return end
        local current = ready()
        if current then current.on_tick() end
""")
troca("""    marcar_inicio_da_luta(s)
    if PARADOS""", """    marcar_inicio_da_luta(s)
    pacto_conferir(s)
    if PARADOS""")
troca("""local function verificar()
""", """local pacto_conferir

local function verificar()
""")
troca("local function pacto_conferir(s)", "function pacto_conferir(s)")
troca("""        anotar_carteira(packet)
""", """        anotar_carteira(packet)
        pcall(pacto_observar, packet)
""")
troca("""        -- Na pausa do correio o farm não ouve""", """        if dono_pedido and pacto.saindo then return end
        -- Na pausa do correio o farm não ouve""")
grupo = src
(AQUI / "tribo-grupo.lua").write_bytes(grupo.encode("utf-8"))
src = motor
destino = AQUI / "lua" / "instances" / "tribo.lua"
destino.parent.mkdir(parents=True, exist_ok=True)
destino.write_bytes(src.encode("utf-8"))
print(destino.name, src.count("\n"), "linhas")
