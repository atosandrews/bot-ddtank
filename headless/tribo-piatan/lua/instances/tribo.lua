-- Tribo Piatan (Difícil = 2). GERADO por fazer_tribo.py a partir do motor do Pintinho: não editar à mão.
-- As 4 contas atacam. Regras do usuário e medidas dos vídeos: ESPECIFICACAO.md.
local M = {}

function M.new(options)
    options = options or {}
    local catalog = require("catalog")
    local terrain = require("terrain")
    local trajectory = require("trajectory")
    local rewards = require("rewards")
    local damage_props = {
        require("data.items.resources.danos_acrescentados_em_50_10004"),
        require("data.items.resources.danos_acrescentados_em_40_10005"),
        require("data.items.resources.danos_acrescentados_em_30_10006"),
        require("data.items.resources.danos_acrescentados_em_20_10007"),
        require("data.items.resources.danos_acrescentados_em_10_10008"),
    }
    local trident = require("data.items.resources.missil_tridente_10003")
    local extra_attack = require("data.items.resources.ataque_de_1_vez_complementar_10002")
    local extra_attack_2 = require("data.items.resources.ataque_de_2_vezes_complementares_10001")
    local max_damage = require("data.items.resources.danos_acrescentados_ao_maximo_10000")

    require("data.projectiles")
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

    local config = {
        room_name = "Tribo",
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
        align_max = 100,
        ally_radius = 25,
        fly_projectile = 3,
        aim_height = 18,
        aim_radius = 12,
        max_steps = 300,
        angles = {25, 35, 45, 55, 60, 65, 70, 75},
        buff_timeout = 3,
        fallback_wind = 0,
        final_cards = 3,
        extra_card_timeout = 3,
        extra_retry_runs = 10,
        -- Espera entre o aviso de tiro do servidor e o tiro extra (+1/+2 ataques). Era 1 s fixo.
        followup_delay = 0.3,
        retry_delay = 0.1,
        room_retry_limit = 5,
        room_retry_max_delay = 1,
        start_timeout = 15,
        single_shot_clearance = 120,
        self_clearance = 180,
        nearby_actor_radius = 40,
        attack_policy = "all",
        -- PACTO (grupo): {take = função, started = função(map_id)}; sem isto a opção nunca é marcada.
        pact = false,
    }

    for key, value in pairs(options) do
        if key ~= "party" then
            assert(config[key] ~= nil, "Unknown Tribo option: " .. key)
            config[key] = value
        end
    end

    local supported_maps = {}
    for _, map_id in ipairs(config.stage_maps) do
        terrain.solid({map_id = map_id, x = 0, y = 0})
        supported_maps[tostring(map_id)] = true
    end

    local function name_rank(name, list)
        name = string.lower(tostring(name or ""))
        for index, pattern in ipairs(list) do
            if string.find(name, string.lower(pattern), 1, true) then return index end
        end
        return nil
    end

    local function new_run()
        return {
            phase = "home",
            reason = "Waiting for server state",
            pending = {},
            loaded = {},
            turn_key = "",
            fired_turn = "",
            card_revision = -1,
            cards_selected = 0,
            card_waiting = false,
            card_finished = false,
            continued = false,
            configured = false,
            setup_rechecks = 0,
            room_recoveries = 0,
            aim_cache = {},
            aim_jobs = {},
            collection = rewards.new(),
            preflight = rewards.new(),
            stage_count = 0,
            stages_seen = {},
            flown = {},
            walked = {},
            my_turns = {},
            shot_log = {},
        }
    end

    -- Cronômetro: segundos do início da vez até o primeiro tiro e entre os tiros extras (últimos 40).
    local reacoes = {}
    local derrotas = {}  -- últimas 10 derrotas: mapa, vida e turnos no momento

    local measures = {}  -- ver observe_boss

    local function cronometrar(texto)
        table.insert(reacoes, 1, texto)
        reacoes[41] = nil
    end

    local party
    if options.party then party = require("instances.party").new(options.party, config) end
    if config.attack_policy ~= "all" and config.attack_policy ~= "leader" then
        error({code = "formigueiro_config", message = "Attack policy must be all or leader"}, 0)
    end
    if config.attack_policy == "leader" and not party then
        error({code = "formigueiro_config", message = "Leader attack policy requires a party"}, 0)
    end

    local state = new_run()

    local function stage_plan(map_id)
        local plan = config.stage_extra_props[tostring(map_id)]
        if plan and (state.my_turns[tostring(map_id)] or 0) >= (plan.from_turn or 1) then return plan end
        return nil
    end

    local pick_brother, plant_turn

    local function enemy_named(pattern)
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
        local plan = stage_plan(map_id)
        -- Com recuo configurado, tridente só depois de andar: parada no pouso, o míssil curto a acerta (~2000 por turno).
        -- 08/11 (regra do usuário): do turno "full_maps" em diante, tridente sempre, tenha andado ou não.
        local full_from = config.full_maps[tostring(map_id)]
        local full = full_from and (state.my_turns[tostring(map_id)] or 0) >= full_from
        if not full and config.walk_back[tostring(map_id)] and state.walked[tostring(map_id)] ~= true then return false end
        return plan ~= nil and plan.trident ~= false
    end

    state.collection_map = fight.state().map_id
    local farm = {completed_runs = 0, victories = 0, defeats = 0, deliveries = {}}

    local function now()
        return session.now()
    end

    local blocked_phases = {
        paused = true, incomplete = true, configuration_unconfirmed = true,
        start_unconfirmed = true, start_cancelled = true,
    }

    local function report_status()
        if not session.report then return end

        local status = "running"
        if state.phase == "stopped" then
            status = "completed"
        elseif blocked_phases[state.phase] then
            status = "paused"
        elseif state.phase == "verification" or #state.pending > 0 or string.sub(state.reason or "", 1, 7) == "Waiting" then
            status = "waiting"
        end

        local reason = state.reason or ""
        if #reason > 1024 then reason = "Status detail exceeds the observation limit; inspect tribo_status()" end
        session.report({status = status, phase = state.phase, reason = reason})
    end

    local function pause(reason)
        state.phase = "paused"
        state.reason = reason
    end

    local function send(command, arguments)
        local id
        if arguments then
            id = command(arguments)
        else
            id = command()
        end

        state.pending[#state.pending + 1] = id
        state.last_action = id
    end

    local function skip_buff(reason)
        local waiting = state.buff_waiting
        state.buff_issue = reason
        state.props_done = true
        if not waiting then return end
        if waiting.kind == "POW" then
            state.pow = "unconfirmed"
        else
            state.damage_reason = reason
        end
        state.buff_waiting = nil
    end

    local function writes_complete()
        local receipts = {}
        local pending = false
        for _, id in ipairs(state.pending) do
            local receipt = actions.get(id)
            if not receipt then
                pause("Command receipt is unavailable: " .. tostring(id))
                return false
            end
            if receipt.status == "uncertain" then
                pause(receipt.name .. ": uncertain: " .. (receipt.reason or "No reason supplied"))
                return false
            end
            if receipt.status == "queued" or receipt.status == "dispatched" then pending = true end
            receipts[#receipts + 1] = receipt
        end
        if pending then return false end

        if #receipts == 3 and receipts[1].name == "scene_state"
            and receipts[2].name == "scene_login" and receipts[3].name == "room_create" then
            local unwritten = true
            for _, receipt in ipairs(receipts) do
                local stale = receipt.reason == "stale_state" or receipt.reason == "stale_binding"
                if receipt.status ~= "rejected" or not stale then unwritten = false end
            end
            if unwritten then
                state.pending = {}
                state.phase = "home"
                state.retry_at = now() + config.retry_delay
                state.reason = "Central and room creation were not written; recheck after the retry delay"
                return false
            end
        end

        if state.shot_action and #receipts > 0 then
            local shot = actions.get(state.shot_action)
            local stale = false
            for _, receipt in ipairs(receipts) do
                if receipt.status == "rejected" and receipt.reason == "stale_state" then stale = true end
            end
            if stale and (shot.status == "rejected" or shot.status == "cancelled") then
                state.pending = {}
                state.shot_action = nil
                if state.shot_followup then
                    state.followup_sent = false
                    state.followups = math.max(0, (state.followups or 1) - 1)
                    state.followup_started = now()
                else
                    state.fired_turn = ""
                end
                state.retry_at = now() + config.retry_delay
                state.reason = "Shot was not written; recheck current state after the retry delay"
                return false
            end
        end

        for _, id in ipairs(state.pending) do
            local result = actions.get(id)
            if not result then
                pause("Command receipt is unavailable: " .. tostring(id))
                return false
            end

            -- Voo recusado (normalmente stale_state): até 3 tentativas no turno; depois ataca sem voar e tenta no próximo.
            if #state.pending == 1 and state.fly_action and id == state.fly_action
                and (result.status == "rejected" or result.status == "cancelled") then
                state.fly_retries = (state.fly_retries or 0) + 1
                state.fly_note = (state.fly_note or "") .. " [fly " .. result.status .. ":" .. tostring(result.reason) .. "]"
                if state.fly_retries <= 3 then state.fly_prop_sent = nil else state.fly_prop_sent = "failed" end
                state.fly_action = nil
                state.pending = {}
                state.retry_at = now() + config.retry_delay
                state.reason = "Fly prop was not written; retrying"
                return false
            end

            if #state.pending == 1 and state.deputy_action and id == state.deputy_action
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

            -- Andar recusado (normalmente stale_state: chegou um evento no mesmo instante): tenta de novo até 3 vezes,
            -- sem cancelar os adereços do turno.
            if #state.pending == 1 and state.walk_action and id == state.walk_action
                and (result.status == "rejected" or result.status == "cancelled") then
                state.walk_retries = (state.walk_retries or 0) + 1
                state.walk_note = (state.walk_note or "") .. " [" .. result.status .. ":" .. tostring(result.reason) .. "]"
                if state.walk_retries <= 3 then state.walk_sent = nil end
                state.walk_action = nil
                state.pending = {}
                state.retry_at = now() + config.retry_delay
                state.reason = "Walk was not written; retrying"
                return false
            end

            if #state.pending == 1 and result.status == "rejected" and result.reason == "stale_state" then
                local recoverable = false
                if result.name == "card_take" or result.name == "card_take_boss" or result.name == "card_take_extra" then
                    state.card_waiting = false
                    state.card_waiting_index = nil
                    recoverable = true
                elseif result.name == "card_finish" or result.name == "card_finish_boss" then
                    state.card_finished = false
                    recoverable = true
                elseif result.name == "mission_start" then
                    state.continued = false
                    recoverable = true
                elseif result.name == "skip_turn" then
                    state.passed_turn = nil
                    recoverable = true
                end

                if recoverable then
                    state.pending = {}
                    state.retry_at = now() + config.retry_delay
                    state.reason = "Command " .. result.name .. " was not written; recheck current state after the retry delay"
                    return false
                end
            end

            if #state.pending == 1 and result.status == "rejected" and result.reason == "stale_state"
                and result.name == "load_progress" then
                local current = fight.state()
                if current.generation == state.loading_generation and current.map_id == state.loading_map then
                    if current.phase == "active" then
                        state.pending = {}
                        return true
                    end
                    if current.phase == "loading" then
                        state.loaded[state.loading_generation .. ":" .. state.loading_map] = nil
                        state.pending = {}
                        state.retry_at = now() + config.retry_delay
                        state.reason = "Loading progress was not written; recheck the stage after the retry delay"
                        return false
                    end
                end
            end

            if #state.pending == 1 and result.status == "rejected" and result.reason == "stale_state"
                and (result.name == "room_setup" or result.name == "room_start") and state.setup_rechecks < config.room_retry_limit then
                state.setup_rechecks = state.setup_rechecks + 1
                local delay = math.min(config.room_retry_max_delay, config.retry_delay * 2 ^ (state.setup_rechecks - 1))
                state.retry_at = now() + delay
                state.pending = {}
                if result.name == "room_setup" then
                    state.phase = "creating"
                    state.configured = false
                else
                    state.phase = "configuring"
                end
                state.reason = "Room command was not written; waiting to recheck server state"
                return false
            end

            if #state.pending == 1 and id == state.buff_action and state.buff_waiting
                and result.status == "rejected" and result.reason == "stale_state" and (state.buff_rechecks or 0) < 2 then
                state.buff_rechecks = (state.buff_rechecks or 0) + 1
                if state.buff_waiting.kind == "POW" then state.pow = nil
                else state.prop_index = state.prop_index - 1 end
                state.buff_waiting = nil
                state.buff_action = nil
                state.pending = {}
                state.retry_at = now() + config.retry_delay
                state.reason = "Buff was not written; recheck current state after the retry delay"
                return false
            end

            if #state.pending == 1 and id == state.buff_action
                and (result.status == "rejected" or result.status == "cancelled") then
                skip_buff("Optional buff was not sent: " .. result.status .. " (" .. tostring(result.reason) .. ")")
                state.pending = {}
                state.buff_action = nil
                return true
            end

            if result.status == "rejected" or result.status == "uncertain" or result.status == "cancelled" then
                pause(result.name .. ": " .. result.status .. ": " .. (result.reason or "No reason supplied"))
                return false
            end

            if result.status ~= "sent" then
                return false
            end
            if result.name == "room_setup" or result.name == "room_start" then
                state.setup_rechecks = 0
            end
        end

        state.pending = {}
        state.shot_action = nil
        state.buff_action = nil
        state.walk_action = nil
        state.fly_action = nil
        return true
    end

    local function solo(room_state, own_id)
        if party then return party:check_members(room_state) end
        for _, member in ipairs(room_state.players) do
            if member.id ~= own_id then
                pause("Another player is in the room; this script requires a solo room")
                return false
            end
        end

        return true
    end

    local function prepare_room(room_state)
        if party then
            if not party:settle() then return end
            if not state.preflight_done then
                local collected, reason = state.preflight:step({})
                state.reason = reason
                if not collected then return end
                state.preflight_done = true
                state.collection = rewards.new()
            end
            if not party:is_leader() then
                state.reason = party:prepare_follower(room_state)
                return
            end
        end
        if state.phase == "home" and not room_state.id then
            send(scene.set_state, {state = 1})
            send(scene.login, {scene_id = 2})
            send(room.create, {
                room_type = 4, time_type = 3, name = config.room_name, password = config.password,
            })
            state.phase = "creating"
            state.reason = "Waiting for room creation"
            return
        end

        if not room_state.id or #room_state.players == 0 then
            return
        end

        if state.phase == "home" or state.phase == "creating" then
            if room_state.started and not state.restart_generation then
                pause("The room has already started; wait for its fight state before loading the script")
                return
            end

            state.setup_requested_at = now()
            -- Uma decisão por sala: o reenvio de uma configuração não escrita repete a mesma.
            if state.pact_run == nil then state.pact_run = config.pact and config.pact.take() == true or false end
            send(room.setup, {
                map_id = config.map_id, room_type = 4, password = config.password, name = config.room_name,
                time_type = 1, difficulty = config.difficulty, level_limits = 0, flag_1 = false, flag_2 = state.pact_run == true,
            })
            state.room_id = room_state.id
            state.phase = "configuring"
            state.reason = "Waiting for Tribo Piatan / Difícil confirmation"
            return
        end

        if state.phase == "configuring" and not state.configured and state.setup_requested_at
            and now() - state.setup_requested_at >= config.start_timeout then
            state.phase = "configuration_unconfirmed"
            state.reason = "No server room configuration within 15 seconds; the sent request was not retried"
            return
        end

        if state.phase == "configuring" and state.configured then
            if room_state.map_id ~= config.map_id or room_state.difficulty ~= config.difficulty then
                pause("Server room configuration does not match Tribo Piatan / Difícil")
                return
            end

            if party then
                local ready, reason = party:prepare_leader(room_state)
                state.reason = reason
                if not ready then return end
            end

            state.start_cancelled = nil
            state.start_cancelled_revision = room_state.start_cancelled_revision
            state.start_requested_at = now()
            send(room.start)
            state.phase = "starting"
            state.reason = "Waiting for the fight"
        end
    end

    local function trunc(value)
        if value < 0 then return math.ceil(value) end
        return math.floor(value)
    end

    local function height_at_target(model, shot, target, direction)
        local radians = math.rad(shot.angle)
        local point = {
            x = shot.x, y = shot.y,
            vx = trunc(shot.force * math.cos(radians)), vy = trunc(shot.force * math.sin(radians)),
        }

        for _ = 1, config.max_steps do
            local next_point = trajectory.step(point, model)
            if (next_point.x - target.x) * direction >= 0 and (point.x - target.x) * direction <= 0 then
                local dx = next_point.x - point.x
                if dx == 0 then return point.y - target.y end
                local fraction = (target.x - point.x) / dx
                return point.y + fraction * (next_point.y - point.y) - target.y
            end

            if next_point.y > model.height or next_point.vx * direction <= 0 then
                return math.huge
            end

            point = next_point
        end

        return math.huge
    end

    local function segment_distance_squared(x, y, from, to)
        local dx, dy = to.x - from.x, to.y - from.y
        local length = dx * dx + dy * dy
        local fraction = 0
        if length > 0 then
            fraction = math.max(0, math.min(1, ((x - from.x) * dx + (y - from.y) * dy) / length))
        end
        return (from.x + fraction * dx - x) ^ 2 + (from.y + fraction * dy - y) ^ 2
    end

    local function clears_player(model, shot, self, nearby, minimum_clearance)
        local radians = math.rad(shot.angle)
        local point = {x = shot.x, y = shot.y, vx = trunc(shot.force * math.cos(radians)), vy = trunc(shot.force * math.sin(radians))}
        local clearance = minimum_clearance ^ 2
        for _ = 1, config.max_steps do
            local next_point = trajectory.step(point, model)
            local contact = terrain.trace({map_id = model.map_id, x = point.x, y = point.y, to_x = next_point.x, to_y = next_point.y})
            for _, actor in ipairs(nearby) do
                if segment_distance_squared(actor.x, actor.y, point, contact) <= config.nearby_actor_radius ^ 2 then
                    return false
                end
            end
            if contact.hit then
                return (contact.x - self.position.x) ^ 2 + (contact.y - self.position.y) ^ 2 >= clearance
            end
            if next_point.x < 0 or next_point.x > model.width or next_point.y > model.height then return true end
            point = next_point
        end
        return false
    end

    -- A trajetória passa perto de outra conta antes de chegar ao alvo?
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

    local function better_shot(candidate, current)
        if not current then return true end
        if candidate.direct ~= current.direct then return candidate.direct end
        return candidate.distance < current.distance
    end

    local function aim_compute(cache, key, calculate)
        if cache[key] ~= nil then return cache[key] end
        if now() >= state.search_deadline then
            error({code = "formigueiro_aim_pending", message = "Continuing the bounded aim search"}, 0)
        end
        local result = calculate()
        cache[key] = result
        return result
    end

    local function shot_key(shot)
        return table.concat({shot.x, shot.y, shot.angle, shot.force}, ":")
    end

    -- 0 normalmente; 1, 2, 3... a cada turno dela depois de "stuck_turns" no estágio (ver config.stuck_turns).
    local function stuck_shift(fight_state)
        local map = tostring(fight_state.map_id)
        local limit = config.stuck_turns[map]
        local turns = state.my_turns[map] or 0
        if limit and turns >= limit then return turns - limit + 1 end
        return 0
    end

    local function rotated(list, shift)
        if shift == 0 or #list < 2 then return list end
        local out = {}
        for i = 1, #list do out[i] = list[((i - 1 + shift) % #list) + 1] end
        return out
    end

    local function aim(self, target, fight_state, projectile_override, use_trident, allow_risk)
        local weapon = catalog.weapon({id = self.weapon_id})
        local projectile = projectile_override or self.ball_id or weapon.common
        local direction = 1
        if target.position.x < self.position.x then direction = -1 end

        local destination = {
            x = target.position.x,
            y = math.max(0, target.position.y - config.aim_height),
            radius = config.aim_radius,
        }
        local minimum_clearance = config.single_shot_clearance
        if use_trident or self.special or projectile_override then minimum_clearance = config.self_clearance end
        if not allow_risk and (destination.x - self.position.x) ^ 2 + (destination.y - self.position.y) ^ 2 < minimum_clearance ^ 2 then
            error({code = "formigueiro_no_shot", message = "Target is too close for this projectile"}, 0)
        end

        local observed_wind = fight.wind()
        local wind = config.fallback_wind
        state.wind_fallback = true
        if observed_wind.current and type(observed_wind.value) == "number" then
            wind = observed_wind.value
            state.wind_fallback = false
        end
        state.wind_used = wind
        local nearby, allies = {}, {}
        local inputs = {
            fight_state.generation, fight_state.turn_revision, fight_state.map_id, self.weapon_id, projectile,
            self.position.x, self.position.y, target.id, destination.x, destination.y, wind,
            minimum_clearance, tostring(use_trident == true), tostring(allow_risk == true), stuck_shift(fight_state),
        }
        for _, actor in ipairs(fight_state.actors) do
            local hp = actor.pending_hp
            if hp == nil then hp = actor.hp end
            local position = actor.destination or actor.position
            local ally = actor.player_id ~= nil and actor.team == self.team
            local plant_rules = config.plant_maps[tostring(fight_state.map_id)]
            if plant_rules and actor.id ~= target.id and name_rank(actor.name, {plant_rules.plant}) then ally = true end
            local overlap = ally and position and math.abs(position.x - self.position.x) <= config.ally_overlap
            if actor.id ~= self.id and ally and not overlap and actor.alive ~= false and hp and hp > 0 and position then
                allies[#allies + 1] = {x = position.x, y = position.y - config.aim_height}
                inputs[#inputs + 1] = "a" .. actor.id .. ":" .. position.x .. ":" .. position.y
            end
            if actor.id ~= self.id and not ally and actor.alive ~= false and hp and hp > 0 and position
                and (position.x - self.position.x) ^ 2 + (position.y - self.position.y) ^ 2
                    < minimum_clearance ^ 2 then
                nearby[#nearby + 1] = {x = position.x, y = position.y - config.aim_height}
                inputs[#inputs + 1] = actor.id
                inputs[#inputs + 1] = position.x
                inputs[#inputs + 1] = position.y
            end
        end

        local cache_key = table.concat(inputs, ":")
        if state.aim_cache[cache_key] then return state.aim_cache[cache_key] end
        local job = state.aim_jobs[cache_key]
        if not job then
            job = {heights = {}, predictions = {}, clearance = {}}
            state.aim_jobs[cache_key] = job
        end
        if job.failed then
            error({code = "formigueiro_no_shot", message = "No clear shot found for target " .. target.id}, 0)
        end
        local model = trajectory.model({map_id = fight_state.map_id, projectile_id = projectile, wind = wind})
        local slope = trajectory.slope({map_id = fight_state.map_id, x = self.position.x, y = self.position.y})
        local tried = {}
        local closest
        local function predict_uncached(shot)
            local result = trajectory.simulate({
                map_id = fight_state.map_id, projectile_id = projectile, wind = wind,
                shot = shot, target = destination, max_steps = config.max_steps,
            })
            local overlaps_muzzle = (shot.x - destination.x) ^ 2 + (shot.y - destination.y) ^ 2 <= destination.radius ^ 2
            if overlaps_muzzle then
                result = trajectory.simulate({
                    map_id = fight_state.map_id, projectile_id = projectile, wind = wind,
                    shot = shot, target = {x = destination.x, y = destination.y, radius = 0.01},
                    max_steps = config.max_steps,
                })
            end
            if result.status ~= "target" then
                result.distance = math.sqrt((result.x - destination.x) ^ 2 + (result.y - destination.y) ^ 2)
            end
            if result.status == "bounds" or result.status == "limit" or result.time == 0 then
                result.distance = math.huge
            end
            return result
        end

        local function height(shot)
            return aim_compute(job.heights, shot_key(shot), function()
                return height_at_target(model, shot, destination, direction)
            end)
        end

        local function predict(shot)
            local result = aim_compute(job.predictions, shot_key(shot), function()
                return predict_uncached(shot)
            end)
            if allow_risk then
                local candidate = {
                    shot = shot, direction = direction, trident = use_trident == true,
                    risky = true, distance = result.distance,
                    direct = result.status == "target" and result.time > 0,
                }
                if better_shot(candidate, closest) then closest = candidate end
            end
            return result
        end

        local function clear(physics, shot, variant)
            return aim_compute(job.clearance, variant .. ":" .. shot_key(shot), function()
                return clears_player(physics, shot, self, nearby, minimum_clearance)
            end)
        end

        for _, preferred in ipairs(rotated(config.angles, stuck_shift(fight_state))) do
            local angle = math.max(math.ceil(weapon.min_angle), math.min(math.floor(weapon.max_angle), preferred))
            if not tried[angle] then
                tried[angle] = true
                local function launch(force)
                    return trajectory.launch({
                        x = self.position.x, y = self.position.y, direction = direction,
                        slope = slope, gun_angle = angle, force = force,
                    })
                end

                local low, high = 1, 2000
                if height(launch(high)) <= 0 then
                    while high - low > 1 do
                        local force = math.floor((low + high) / 2)
                        if height(launch(force)) > 0 then
                            low = force
                        else
                            high = force
                        end
                    end

                    for force = math.max(1, low - 2), math.min(2000, high + 2) do
                        local shot = launch(force)
                        local result = predict(shot)
                        local safe = result.status == "target" and result.time > 0
                        if safe and not allow_risk then safe = clear(model, shot, "normal") end
                        if safe and use_trident and not allow_risk then
                            local multi = trajectory.model({map_id = fight_state.map_id, projectile_id = weapon.multi, wind = wind})
                            safe = clear(multi, {x = shot.x, y = shot.y, force = trunc(shot.force * 0.9), angle = shot.angle - 5}, "left")
                                and clear(multi, {x = shot.x, y = shot.y, force = trunc(shot.force * 1.1), angle = shot.angle + 5}, "right")
                        end
                        if safe and not allow_risk then
                            safe = aim_compute(job.clearance, "ally:" .. shot_key(shot), function()
                                if hits_ally(model, shot, allies, destination) then return false end
                                if not use_trident then return true end
                                local multi = trajectory.model({map_id = fight_state.map_id, projectile_id = weapon.multi, wind = wind})
                                return not hits_ally(multi, {x = shot.x, y = shot.y, force = trunc(shot.force * 0.9), angle = shot.angle - 5}, allies, destination)
                                    and not hits_ally(multi, {x = shot.x, y = shot.y, force = trunc(shot.force * 1.1), angle = shot.angle + 5}, allies, destination)
                            end)
                        end
                        if safe then
                            local solution = {shot = shot, direction = direction, trident = use_trident == true, risky = allow_risk == true, distance = result.distance, direct = true}
                            state.aim_cache[cache_key] = solution
                            return solution
                        end
                    end
                end
                if allow_risk and (not closest or not closest.direct) then
                    for force = 1, 2000, 50 do
                        local result = predict(launch(force))
                        if result.status == "target" and result.time > 0 then break end
                    end
                end
            end
        end

        if closest then
            state.aim_cache[cache_key] = closest
            return closest
        end
        job.failed = true
        error({code = "formigueiro_no_shot", message = "No clear shot found for target " .. target.id}, 0)
    end

    -- Quem já jogou desde o último turno de inimigo e quanto cada conta tirou dos irmãos no último turno dela.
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
        local candidates = {}
        for _, actor in ipairs(fight_state.actors) do
            local hp = actor.pending_hp
            if hp == nil then hp = actor.hp end
            local position = actor.position
            local source = "position"
            if not actor.player_id and actor.destination then
                position = actor.destination
                source = "server_destination"
            end
            local plant_rules = config.plant_maps[tostring(fight_state.map_id)]
            local is_plant = plant_rules and name_rank(actor.name, {plant_rules.plant})
            if actor.team and actor.team ~= self.team and position and not is_plant
                and actor.alive ~= false and hp and hp > 0 then
                candidates[#candidates + 1] = {
                    id = actor.id, hp = hp, max_hp = actor.max_hp, position = {x = position.x, y = position.y},
                    position_source = source, name = actor.name,
                    first = name_rank(actor.name, config.target_first) or 1000,
                    last = name_rank(actor.name, config.target_last) and 1 or 0,
                }
            end
        end

        local only = not ignore_only and config.target_only[tostring(fight_state.map_id)]
        if only then
            local chosen = {}
            for _, candidate in ipairs(candidates) do
                if name_rank(candidate.name, {only}) then chosen[#chosen + 1] = candidate end
            end
            if #chosen > 0 then candidates = chosen end
        end

        -- Estágio 1: os pintinhos se dividem em grupos à esquerda e à direita; mira no maior grupo (mais vizinhos
        -- a até "radius" px), para o tridente acertar vários de uma vez (pedido do usuário, 05/11).
        local cluster = config.cluster_maps[tostring(fight_state.map_id)]
        for _, a in ipairs(candidates) do
            a.neighbors = 0
            if cluster then
                for _, b in ipairs(candidates) do
                    if a ~= b and math.abs(a.position.x - b.position.x) <= cluster.radius
                        and math.abs(a.position.y - b.position.y) <= cluster.radius then
                        a.neighbors = a.neighbors + 1
                    end
                end
            end
        end

        local unhurt = config.unhurt_skip[tostring(fight_state.map_id)]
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
        if brothers and #candidates == 2 then
            local chosen = pick_brother(self, fight_state, candidates[1], candidates[2], brothers)
            if chosen == candidates[2] then candidates[1], candidates[2] = candidates[2], candidates[1] end
            return candidates
        end

        table.sort(candidates, function(a, b)
            if a.last ~= b.last then return a.last < b.last end
            if a.first ~= b.first then return a.first < b.first end
            if a.neighbors ~= b.neighbors then return a.neighbors > b.neighbors end

            local a_distance = math.abs(a.position.x - self.position.x)
            local b_distance = math.abs(b.position.x - self.position.x)
            if a_distance == b_distance then return a.id < b.id end
            return a_distance < b_distance
        end)

        return candidates
    end

    local function plan_props(self, fight_state)
        local plan = {}
        local energy = self.energy
        if not energy then
            state.damage_reason = "Stamina is unknown"
            return plan
        end
        state.prop_origin = {x = self.position.x, y = self.position.y}
        local primary = extra_attack
        if uses_trident(fight_state.map_id) then primary = trident end
        if stage_plan(fight_state.map_id) and not uses_trident(fight_state.map_id) then primary = nil end
        local cost = primary and tonumber(primary.properties[4]) or math.huge
        if primary and energy >= cost and (primary.id ~= trident.id or (state.trident_allowed and not self.special)) then
            plan[#plan + 1] = primary
            energy = energy - cost
        end
        local extras = stage_plan(fight_state.map_id)
        if extras then
            local known = {extra_attack = extra_attack, extra_attack_2 = extra_attack_2, max_damage = max_damage}
            local turn = state.my_turns[tostring(fight_state.map_id)] or 0
            for _, entry in ipairs(extras) do
                local name, from = entry, nil
                if type(entry) == "table" then name, from = entry.name, entry.from_turn end
                local prop = known[name]
                cost = tonumber(prop.properties[4]) or 0
                if (not from or turn >= from) and energy >= cost then
                    plan[#plan + 1] = prop
                    energy = energy - cost
                end
            end
            if extras.only_until_turn and turn <= extras.only_until_turn then return plan end
        end
        for _, prop in ipairs(damage_props) do
            cost = tonumber(prop.properties[4])
            while energy >= cost do
                plan[#plan + 1] = prop
                energy = energy - cost
                if uses_trident(fight_state.map_id) and not extras then return plan end
            end
        end
        return plan
    end

    local function prepare_buffs(self, target, fight_state)
        local controls = self.controls or {}
        if state.buff_waiting then
            state.reason = "Waiting for server confirmation of " .. state.buff_waiting.kind
            return false
        end

        if not state.prop_plan then
            state.prop_plan = plan_props(self, fight_state)
            state.prop_index = 1
        end

        if not state.pow then
            state.pow = "not_charged"
            if self.special then
                state.pow = "confirmed"
            elseif state.prop_plan[1] and state.prop_plan[1].id == trident.id
                and controls.known and controls.right_prop_enabled and not controls.lock_right_prop
                and not controls.lock_state and not controls.frozen then
                state.pow = "trident_selected"
            elseif uses_trident(fight_state.map_id) and not state.trident_allowed then
                state.pow = "single_shot_selected"
            elseif not controls.known then
                state.pow = "controls_unknown"
            elseif controls.lock_spell_kill or controls.frozen then
                state.pow = "locked"
            elseif self.dander and self.dander >= 200 then
                local weapon = catalog.weapon({id = self.weapon_id})
                local supported, problem = pcall(aim, self, target, fight_state, weapon.special)
                if supported then
                    send(fight.pow)
                    state.buff_action = state.last_action
                    state.pow = "requested"
                    state.buff_waiting = {kind = "POW", actor_id = self.id, started = now()}
                    state.buff_message = nil
                    state.reason = "Waiting for the POW projectile"
                    return false
                end
                if type(problem) ~= "table" or (problem.code ~= "trajectory_unsupported"
                    and problem.code ~= "catalog_unavailable" and problem.code ~= "formigueiro_no_shot") then
                    error(problem, 0)
                end
                state.pow = problem.code
            end
        end

        if state.props_done then return true end
        if not controls.known or not controls.right_prop_enabled or controls.lock_right_prop
            or controls.lock_state or controls.frozen then
            state.props_done = true
            state.damage_reason = "Prop controls are unknown or locked"
            return true
        end
        if state.prop_origin and (self.position.x ~= state.prop_origin.x or self.position.y ~= state.prop_origin.y) then
            state.props_done = true
            state.damage_reason = "Player moved; remaining stamina is unconfirmed"
            return true
        end

        local prop = state.prop_plan[state.prop_index]
        if prop then
            state.prop_index = state.prop_index + 1
            local arguments = {bag_type = 1, place = -1, template_id = prop.id}
            send(fight.use_prop, arguments)
            if prop.id == trident.id then state.trident_requested = true end
            state.buff_action = state.last_action
            state.buff_waiting = {
                kind = "damage buff", actor_id = self.id, arguments = arguments, started = now(),
            }
            state.buff_message = nil
            state.damage_reason = "Waiting for server confirmation"
            state.reason = state.damage_reason
            return false
        end
        state.props_done = true

        return true
    end

    local function check_buff_wait(packet)
        local waiting = state.buff_waiting
        if not waiting then return end
        if packet and packet.direction == "ServerToClient" and packet.status == "decoded" and packet.code == 3 then
            state.buff_message = packet.fields.message
        end

        local current = fight.state()
        local key = current.generation .. ":" .. current.turn_revision
        if key ~= state.turn_key or not current.turn or current.turn.actor_id ~= waiting.actor_id then
            skip_buff("Turn ended before confirming " .. waiting.kind)
            return
        end

        if (now() - waiting.started) >= config.buff_timeout then
            skip_buff("Unconfirmed " .. waiting.kind .. "; continuing without waiting or retrying")
        end
    end

    local function observe_buffs(packet)
        if packet.status ~= "decoded" then return end
        local fields = packet.fields
        local waiting = state.buff_waiting
        if not waiting or packet.code ~= 91 then return end
        local current = fight.state()
        local key = current.generation .. ":" .. current.turn_revision
        if key ~= state.turn_key or not current.turn or current.turn.actor_id ~= waiting.actor_id then return end
        if fields.living_id ~= waiting.actor_id then return end

        if waiting.kind == "POW" and fields.subcommand == 20 then
            if fields.special ~= true then
                skip_buff("The server did not activate POW")
                return
            end
            state.pow = "confirmed"
            state.buff_waiting = nil
        elseif waiting.kind == "damage buff" and fields.subcommand == 32 then
            local expected = waiting.arguments
            local same_slot = fields.bag_type == expected.bag_type and fields.place == expected.place
            local free_prop = expected.bag_type == 1 and expected.place == -1
                and fields.bag_type == -2 and fields.place == -2
            if (same_slot or free_prop) and fields.template_id == expected.template_id then
                state.damage_buff = fields.template_id
                state.confirmed_props[#state.confirmed_props + 1] = fields.template_id
                state.damage_reason = "confirmed"
                state.buff_waiting = nil
            end
        end
    end

    local function can_plan_trident(self, fight_state)
        if not uses_trident(fight_state.map_id) or self.special then return false end
        if state.props_done or state.prop_plan then return false end

        local controls = self.controls or {}
        if not controls.known or not controls.right_prop_enabled then return false end
        if controls.lock_right_prop or controls.lock_state or controls.frozen then return false end

        return (self.energy or 0) >= tonumber(trident.properties[4])
    end

    local function pass_turn(key, reason)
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
        do
            local s = real_fight.state()
            state.fire_pos = {map = s.map_id, generation = s.generation, x = solution.shot.x}
        end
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
        state.search_deadline = now() + 0.09  -- 90 ms de cada tick de 100 ms
        local self = fight.self()
        if not self then
            state.reason = "Waiting for the local fight actor"
            return
        end
        if not fight_state.turn or fight_state.turn.actor_id ~= self.id then
            state.reason = "Waiting for the player turn"
            return
        end
        if self.alive == false or (self.hp and self.hp <= 0) then
            state.reason = "Waiting for the mission result after player death"
            return
        end

        local key = fight_state.generation .. ":" .. fight_state.turn_revision
        if config.attack_policy == "leader" and not party:is_leader() then
            -- 11/11 (aprovado pelo usuário): derrotas por tempo no estágio 1 com um inimigo grudado na principal,
            -- que fica sem tiro limpo, enquanto convidadas vivas só passavam a vez. Num estágio com "stuck_turns",
            -- a partir desse número de turnos da convidada no estágio ela atira também, com a mira normal.
            local map = tostring(fight_state.map_id)
            if state.follower_turn_key ~= key then
                state.follower_turn_key = key
                state.follower_turns = state.follower_turns or {}
                state.follower_turns[map] = (state.follower_turns[map] or 0) + 1
            end
            local limit = config.stuck_turns[map]
            if not (limit and state.follower_turns[map] >= limit) then
                if state.passed_turn ~= key then
                    send(fight.pass, {argument = 0})
                    state.passed_turn = key
                end
                state.attack_mode = "party_pass"
                state.reason = "Waiting for the server to end the follower turn"
                return
            end
            state.follower_note = string.format("stage %s: follower attacking from turn %d", map, state.follower_turns[map])
        end

        if state.turn_key ~= key then
            if state.turn_key ~= "" and state.fired_turn == state.turn_key then
                cronometrar(string.format("fim do turno: %d tiro(s) aceitos de %d", state.server_shots or 0,
                    1 + (state.followups or 0)))
            end
            state.turn_key = key
            if state.fly_prop_sent and state.fly_prop_sent ~= key then state.fly_prop_sent = nil; state.fly_retries = 0 end
            state.my_turns[tostring(fight_state.map_id)] = (state.my_turns[tostring(fight_state.map_id)] or 0) + 1
            state.turn_started = now()
            state.walk_retries = 0
            state.deputy_retries = 0
            state.aim_cache = {}
            state.aim_jobs = {}
            state.pow = nil
            state.prop_plan = nil
            state.prop_origin = nil
            state.prop_index = 1
            state.buff_rechecks = 0
            state.props_done = false
            state.confirmed_props = {}
            state.buff_issue = nil
            state.damage_buff = nil
            state.damage_reason = nil
            state.buff_waiting = nil
            state.followup_started = nil
            state.followup_sent = false
            state.server_shots = 0
            state.followups = 0
            state.max_shots = 1
            state.shot_followup = false
            state.trident_requested = false
            state.trident_allowed = false
        end
        state.max_shots = math.max(state.max_shots or 1, self.shoot_count or 1)
        if state.fired_turn == key then
            local extra = state.max_shots - 1
            if state.followup_started and not state.followup_sent and extra >= 1
                and (state.followups or 0) < extra and (state.server_shots or 0) > (state.followups or 0)
                and (now() - state.followup_started) >= config.followup_delay then
                send(fight.shoot, state.shot)
                cronometrar(string.format("%s extra %.2fs (espera %.2fs)", tostring(fight_state.map_id),
                    now() - (state.shot_sent_at or now()), now() - state.followup_started))
                state.shot_sent_at = now()
                state.shot_action = state.last_action
                state.shot_followup = true
                state.followups = (state.followups or 0) + 1
                state.followup_started = nil
                state.followup_sent = state.followups >= extra
                state.reason = "Waiting for the additional shot result"
            end
            return
        end

        state.player_position_source = "server_position"
        -- O servidor aceita o andar, mas não devolve a posição a quem andou (só no turno seguinte): neste turno,
        -- mira a partir do destino pedido e estima a energia gasta (~2 por px; vídeo do usuário: 80 → ~35 px).
        if self.destination and state.walk_sent and state.walk_sent.key == key then
            local real = self
            local dest = {x = state.walk_sent.x, y = state.walk_sent.y}
            local spent = (self.power_ratio or 2) * math.abs(state.walk_sent.x - state.walk_sent.from)
            local energy = state.walk_sent.energy and math.max(0, state.walk_sent.energy - spent) or nil
            self = setmetatable({position = dest, destination = false, energy = energy},
                {__index = function(_, k) return real[k] end})
            state.player_position_source = "walk_destination"
        end
        if not self.position or self.destination then
            state.reason = "Waiting for server-confirmed player position"
            return
        end
        if state.buff_waiting then return end
        if not self.weapon_id then
            state.reason = "Waiting for the equipped weapon"
            return
        end
        if not self.team then
            state.reason = "Waiting for the player team"
            return
        end

        local fly = config.fly_maps[tostring(fight_state.map_id)]
        local fly_key = tostring(fight_state.map_id)
        if fly and not state.flown[fly_key] then
            local controls = self.controls or {}
            local house
            for _, actor in ipairs(fight_state.actors) do
                local hp = actor.pending_hp
                if hp == nil then hp = actor.hp end
                if name_rank(actor.name, {fly.target}) and actor.alive ~= false and hp and hp > 0 then
                    house = actor.destination or actor.position
                end
            end
            local energy = self.energy or self.max_energy or 300  -- no 1º turno a energia ainda não veio
            if not house or energy < 150 or not controls.known or not controls.right_prop_enabled
                or controls.lock_right_prop or controls.lock_state or controls.frozen then
                state.flown[fly_key] = "skipped"
                state.fly_note = string.format("skipped: house=%s energy=%s controls=%s/%s/%s/%s/%s",
                    tostring(house ~= nil), tostring(self.energy), tostring(controls.known), tostring(controls.right_prop_enabled),
                    tostring(controls.lock_right_prop), tostring(controls.lock_state), tostring(controls.frozen))
            else
                local side = 1
                if self.position.x < house.x then side = -1 end
                local land_x = house.x + side * fly.standoff
                local model_map = fight_state.map_id
                local hit = terrain.trace({map_id = model_map, x = land_x, y = 0, to_x = land_x, to_y = 2000})
                if not hit.hit then
                    state.flown[fly_key] = "no_ground"
                    state.fly_note = "no ground at x=" .. land_x
                elseif not state.fly_prop_sent then
                    send(fight.use_prop, {bag_type = 1, place = -1, template_id = config.fly_prop})
                    state.fly_prop_sent = key
                    state.fly_action = state.last_action  -- recusado: tenta de novo (ver o tratamento dos resultados)
                    state.reason = "Flying: fly prop requested"
                    return
                elseif state.fly_prop_sent == key then
                    local spot = {id = -1, position = {x = land_x, y = math.floor(hit.y)}, position_source = "fly_landing"}
                    local found, solution = pcall(aim, self, spot, fight_state, config.fly_projectile, false, true)
                    state.flown[fly_key] = true
                    if found and solution then
                        local elapsed = math.min(127, math.floor((now() - state.turn_started)))
                        send(fight.face, {direction = solution.direction})
                        send(fight.shoot_tag, {started = true, shot_type = elapsed})
                        send(fight.shoot, solution.shot)
                        state.shot_action = state.last_action
                        state.shot_followup = false
                        state.fired_turn = key
                        state.followup_sent = true
                        state.target_id = -1
                        state.shot = solution.shot
                        state.attack_mode = "fly"
                        state.fly_note = string.format("fly shot to x=%d y=%d force=%s angle=%s", land_x, math.floor(hit.y), tostring(solution.shot.force), tostring(solution.shot.angle))
                        state.reason = "Flying next to " .. fly.target
                        return
                    end
                    if type(solution) == "table" and solution.code == "formigueiro_aim_pending" then
                        state.flown[fly_key] = nil
                        error(solution, 0)
                    end
                    state.fly_note = "no fly trajectory: " .. tostring(type(solution) == "table" and solution.message or solution)
                end
            end
        end

        local walk = config.walk_back[tostring(fight_state.map_id)]
        local walk_key = tostring(fight_state.map_id)
        -- 08/11 (pedido do usuário): não chegou ao ponto no turno do recuo (só anda ~40 px por turno)? Anda de
        -- novo nos turnos seguintes, até o turno "max_turn" dela, antes dos itens e do tiro.
        if walk and walk.spot and state.walked[walk_key] == true and state.walk_goal and state.walk_done_key ~= key
            and (state.my_turns[walk_key] or 0) <= (walk.max_turn or walk.turn) and self.position
            and math.abs(state.walk_goal - self.position.x) >= 10 then
            state.walked[walk_key] = nil
            state.walk_sent = nil
            state.walk_skip_turn = nil
        end
        if walk and state.flown[walk_key] == true and not state.walked[walk_key]
            and (state.my_turns[walk_key] or 0) >= walk.turn
            and (state.my_turns[walk_key] or 0) <= (walk.max_turn or math.huge) then
            if state.walk_sent and state.walk_sent.key ~= key then
                -- O turno do recuo acabou sem confirmação: no turno novo o servidor já devolveu a posição real.
                if self.position and math.abs(self.position.x - state.walk_sent.from) >= 10 then
                    state.walked[walk_key] = true
                    state.walk_done_key = key
                    state.walk_note = (state.walk_note or "") .. " -> confirmed next turn at x=" .. self.position.x
                else
                    state.walk_note = (state.walk_note or "") .. " -> retry next turn"
                    state.walk_sent = nil  -- tenta de novo neste turno (até dar certo)
                    state.walk_retries = 0
                end
            end
            if state.walked[walk_key] then
                -- já andou (confirmado acima): segue para o tiro
            elseif not state.walk_sent then
                local house
                for _, actor in ipairs(fight_state.actors) do
                    if name_rank(actor.name, {config.fly_maps[walk_key] and config.fly_maps[walk_key].target or ""}) then
                        house = actor.destination or actor.position
                    end
                end
                local side = 1
                if house and self.position.x < house.x then side = -1 end
                -- Anda o máximo que a energia deixa (2 por px) guardando "keep_energy" para os itens do turno,
                -- até "distance" px; energia desconhecida ou curta: "min_distance" (o recuo de antes).
                local distance = walk.min_distance or walk.distance
                if type(self.energy) == "number" and walk.keep_energy then
                    distance = math.max(distance, math.min(walk.distance, math.floor((self.energy - walk.keep_energy) / 2)))
                end
                -- 08/11: com "spot", anda em direção ao ponto a "spot" px da casa (nunca passa dele).
                local goal
                if house and walk.spot then
                    goal = house.x + side * walk.spot
                    if goal < self.position.x then side = -1 else side = 1 end
                    distance = math.min(distance, math.abs(goal - self.position.x))
                    state.walk_goal = goal
                end
                local nx = self.position.x + side * distance
                local hit = terrain.trace({map_id = fight_state.map_id, x = nx, y = math.max(0, self.position.y - 120),
                    to_x = nx, to_y = self.position.y + 300})
                if goal and distance < 10 then
                    state.walked[walk_key] = true
                    state.walk_note = string.format("already at x=%d (spot x=%d): no walk", self.position.x, goal)
                elseif not house or not hit.hit or not fight_state.turn or not fight_state.turn.number then
                    state.walked[walk_key] = "skipped"
                    state.walk_note = "walk skipped: house/ground/turn unknown"
                else
                    local ny = math.floor(hit.y)
                    send(fight.move_start, {moving = true, move_type = 0, x = nx, y = ny, direction = side,
                        is_living = true, turn_number = fight_state.turn.number})
                    state.walk_action = state.last_action  -- recusado: tenta de novo (ver o tratamento dos resultados)
                    state.walk_sent = {key = key, x = nx, y = ny, from = self.position.x, at = now(), energy = self.energy}
                    state.walk_note = string.format("walking from x=%d to x=%d y=%d", self.position.x, nx, ny)
                    state.reason = "Walking back before shooting"
                    return
                end
            elseif state.walk_skip_turn ~= key then
                local moved = math.abs(self.position.x - state.walk_sent.from) >= 10
                if moved then
                    state.walked[walk_key] = true
                    state.walk_done_key = key
                    state.walk_note = state.walk_note .. " -> now x=" .. self.position.x
                        .. string.format(" (energy %s -> %s)", tostring(state.walk_sent.energy), tostring(self.energy))
                elseif now() - state.walk_sent.at >= 2.5 then
                    -- Não andou neste turno: atira sem tridente (uses_trident) e tenta andar de novo no próximo.
                    state.walk_skip_turn = key
                    state.walk_note = state.walk_note .. " -> server did not move; retry next turn"
                else
                    state.reason = "Waiting for the walk to finish"
                    return
                end
            end
        end

        local plant_rules = config.plant_maps[tostring(fight_state.map_id)]
        if plant_rules and plant_turn(self, fight_state, key, plant_rules) then return end
        if state.align_key == key and state.walk_sent and state.walk_sent.key == key
            and state.player_position_source ~= "walk_destination" and now() - state.walk_sent.at < 2.5 then
            state.reason = "Waiting for the walk to be accepted"
            return
        end
        local away = config.keep_away[tostring(fight_state.map_id)]
        local scatter_on = away and away.after_scatter and state.scatter and state.scatter.map == fight_state.map_id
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
        local shift = stuck_shift(fight_state)
        if shift > 0 then
            candidates = rotated(candidates, shift)
            state.stuck_note = string.format("stage %s turn %d: rotating aim (shift %d, %d targets)",
                tostring(fight_state.map_id), state.my_turns[tostring(fight_state.map_id)] or 0, shift, #candidates)
        end
        if #candidates == 0 then
            state.reason = "Waiting for an alive server target or mission result"
            return
        end

        -- 10/11 (aprovado pelo usuário): derrotas por tempo no estágio 1 com um inimigo grudado nela. O tiro de
        -- perto escolhia sempre o grudado e errava turno após turno, então girar a ordem não mudava nada. Preso
        -- (shift ímpar: turnos 20, 22, 24...), mira só nos inimigos fora do raio do tiro de perto; nos turnos
        -- pares continua o tiro de perto. Sem inimigo longe, segue como antes.
        local close = config.close_kill[tostring(fight_state.map_id)]
        local skip_close = false
        if close and shift % 2 == 1 then
            local far = {}
            for _, candidate in ipairs(candidates) do
                local dx, dy = candidate.position.x - self.position.x, candidate.position.y - self.position.y
                if dx * dx + dy * dy >= close.radius * close.radius then far[#far + 1] = candidate end
            end
            if #far > 0 then
                candidates, skip_close = far, true
                state.stuck_note = (state.stuck_note or "") .. "; aiming at far target"
            end
        end

        local profiles = {false}
        local full_from = config.full_maps[tostring(fight_state.map_id)]
        local full = full_from and (state.my_turns[tostring(fight_state.map_id)] or 0) >= full_from
        local full_trident = false
        if state.trident_requested then
            profiles = {true}
            full_trident = true
        elseif can_plan_trident(self, fight_state) then
            profiles = {true, false}
        end
        if full then state.full_note = string.format("turn %d: full (trident=%s)",
            state.my_turns[tostring(fight_state.map_id)] or 0, tostring(full_trident)) end

        local target, solution
        local close_used = false
        if close and not skip_close and self.hp and self.max_hp and self.hp >= self.max_hp * close.min_hp then
            for _, candidate in ipairs(candidates) do
                local dx, dy = candidate.position.x - self.position.x, candidate.position.y - self.position.y
                if dx * dx + dy * dy < close.radius * close.radius then
                    local found, result = pcall(aim, self, candidate, fight_state, nil, false, true)
                    if found and result.direct then
                        target, solution, close_used = candidate, result, true
                        state.close_note = string.format("close kill %s at %d px (hp %d/%d)", tostring(candidate.id),
                            math.floor(math.sqrt(dx * dx + dy * dy)), self.hp, self.max_hp)
                        break
                    end
                    if not found and (type(result) ~= "table" or result.code ~= "formigueiro_no_shot") then error(result, 0) end
                end
            end
        end
        for _, candidate in ipairs(solution and {} or candidates) do
            for _, use_trident in ipairs(profiles) do
                local found, result = pcall(aim, self, candidate, fight_state, nil, use_trident)
                if found then
                    target, solution = candidate, result
                    break
                end
                if type(result) ~= "table" or result.code ~= "formigueiro_no_shot" then error(result, 0) end
            end
            if solution then break end
        end
        -- Alvo único bloqueado (galinhas grudadas na frente): mata primeiro quem bloqueia, com tiro limpo.
        if not solution and config.target_only[tostring(fight_state.map_id)] and not full then
            candidates = target_candidates(self, fight_state, true)
            for _, candidate in ipairs(candidates) do
                local found, result = pcall(aim, self, candidate, fight_state, nil, false)
                if found then
                    target, solution = candidate, result
                    state.blocked_note = "house blocked; clearing " .. tostring(candidate.name)
                    break
                end
                if type(result) ~= "table" or result.code ~= "formigueiro_no_shot" then error(result, 0) end
            end
        end
        -- Usuário (01/12): contas um pouco na frente uma da outra se acertam; no mesmo ponto, não. Sem tiro limpo, anda até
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
                local found, result = pcall(aim, self, candidate, fight_state, nil, state.trident_requested or full_trident, true)
                if found then
                    if better_shot(result, solution) then
                        target, solution = candidate, result
                    end
                    if result.direct then break end
                elseif type(result) ~= "table" or result.code ~= "formigueiro_no_shot" then
                    error(result, 0)
                end
            end
        end
        if not solution then
            error({code = "formigueiro_no_shot", message = "No trajectory could be calculated from the server position"}, 0)
        end

        state.trident_allowed = solution.trident
        state.attack_mode = "clear_shot"
        if solution.risky and full then
            -- Regra do usuário: do turno 3 em diante bate full sempre, mesmo sem tiro limpo.
            state.attack_mode = solution.direct and "full_shot" or "full_best_effort"
            if not prepare_buffs(self, target, fight_state) then return end
        elseif solution.risky then
            state.attack_mode = "close_shot"
            if not solution.direct then state.attack_mode = "best_effort_shot" end
            state.props_done = true
            state.pow = state.pow or "attack_fallback"
            state.damage_reason = "Attack fallback: no additional buffs"
        elseif not prepare_buffs(self, target, fight_state) then
            return
        end
        local elapsed = math.min(127, math.floor((now() - state.turn_started)))
        send(fight.face, {direction = solution.direction})
        send(fight.shoot_tag, {started = true, shot_type = elapsed})
        send(fight.shoot, solution.shot)
        state.shot_action = state.last_action
        state.shot_followup = false
        state.shot_sent_at = now()
        state.fire_pos = {map = fight_state.map_id, generation = fight_state.generation, x = self.position.x}
        cronometrar(string.format("%s tiro %.2fs itens=%d", tostring(fight_state.map_id),
            now() - state.turn_started, #(state.confirmed_props or {})))
        -- 11/11: só diagnóstico (não muda a jogada). Derrota por tempo no estágio 1 mesmo com a mira alternada:
        -- guarda os últimos tiros de cada estágio preso (alvo, vida/posição dos inimigos, força/ângulo), que vão
        -- para a nota da derrota, para ver se o tiro no alvo longe sai e se acerta.
        if config.stuck_turns[tostring(fight_state.map_id)] then
            local inimigos = {}
            for _, a in ipairs(fight_state.actors or {}) do
                local hp = a.pending_hp
                if hp == nil then hp = a.hp end
                local p = a.destination or a.position or {}
                if a.team and a.team ~= self.team and a.alive ~= false and hp and hp > 0 then
                    inimigos[#inimigos + 1] = string.format("%s:%s@%s,%s", tostring(a.id), tostring(hp), tostring(p.x), tostring(p.y))
                end
            end
            table.insert(state.shot_log, 1, string.format("[t%d s%d %s%s alvo=%s eu@%s,%s f=%s a=%s dir=%s tri=%s direto=%s inim=%s]",
                state.my_turns[tostring(fight_state.map_id)] or 0, shift, state.attack_mode,
                skip_close and "/longe" or (close_used and "/perto" or ""),
                tostring(target.id), tostring(self.position.x), tostring(self.position.y),
                tostring(solution.shot.force), tostring(solution.shot.angle), tostring(solution.direction),
                tostring(solution.trident), tostring(solution.direct), table.concat(inimigos, " ")))
            state.shot_log[13] = nil
        end
        if config.unhurt_skip[tostring(fight_state.map_id)] then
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
        state.target_position_source = target.position_source
        state.shot = solution.shot
        state.reason = "Waiting for the shot result and next turn"
    end

    local function collect_cards(own_id)
        local cards = fight.cards()
        if not cards.known then return end

        if state.card_revision ~= cards.revision then
            state.card_revision = cards.revision
            state.cards_selected = 0
            state.card_waiting = false
            state.card_finished = false
            state.continued = false
            state.reward_completion = nil
        end

        local result
        for _, entry in ipairs(cards.players) do
            if entry.player_id == own_id then result = entry end
        end
        if not result then return end
        if not result.winner then
            if state.phase ~= "lost" then
                local me = fight.self() or {}
                local turnos = {}
                for mapa, n in pairs(state.my_turns or {}) do turnos[#turnos + 1] = mapa .. ":" .. n end
                table.sort(turnos)
                -- 08/11: derrota por tempo no estágio 1 (64 turnos, ela viva): anota quem sobrou e onde, para achar a causa.
                local vivos = {}
                for _, a in ipairs(fight.state().actors or {}) do
                    local hp = a.pending_hp
                    if hp == nil then hp = a.hp end
                    local p = a.destination or a.position or {}
                    if a.team and a.team ~= me.team and a.alive ~= false and hp and hp > 0 then
                        vivos[#vivos + 1] = string.format("%s:%s@%s,%s", string.gsub(tostring(a.name), "%z", ""), tostring(hp), tostring(p.x), tostring(p.y))
                    end
                end
                local pos = me.position or {}
                table.insert(derrotas, 1, string.format("%.0fs mapa=%s vida=%s/%s viva=%s turnos=%s modo=%s voo=%s andou=%s eu@%s,%s inimigos=%s perto=%s bloqueio=%s travado=%s tiros=%s",
                    now(), tostring(fight.state().map_id), tostring(me.hp), tostring(me.max_hp), tostring(me.alive),
                    table.concat(turnos, ","), tostring(state.attack_mode), tostring(state.fly_note), tostring(state.walk_note),
                    tostring(pos.x), tostring(pos.y), table.concat(vivos, " "), tostring(state.close_note), tostring(state.blocked_note), tostring(state.stuck_note), table.concat(state.shot_log or {}, " ")))
                derrotas[11] = nil
            end
            state.phase = "lost"
            state.reason = "The server reported a lost mission"
            return
        end

        local awarded, normal_awarded = 0, 0
        local expected_items = {}
        -- Gold cards carry template -100 ("Moedas de ouro"): the server credits the money directly,
        -- so it never reaches the bag and is recorded apart, per board.
        local gold = 0
        for _, award in ipairs(cards.awards) do
            local owner = award.player_id
            if cards.type == 1 then
                local actor = fight.actor(award.living_id)
                owner = actor and actor.player_id
            end
            if owner == own_id then
                awarded = awarded + 1
                if award.template_id > 0 and award.count > 0 then
                    expected_items[tostring(award.template_id)] = (expected_items[tostring(award.template_id)] or 0) + award.count
                elseif award.template_id == -100 and award.count > 0 then
                    gold = gold + award.count
                end
                if award.vip ~= true then normal_awarded = normal_awarded + 1 end
                if award.index == state.card_waiting_index then state.card_waiting = false end
            end
        end
        local goal = result.card_count
        -- Extra final cards are only awarded to some characters (VIP); for the others the request
        -- is silently ignored and the board stays open until its timer ends. After one unanswered
        -- extra pick the character stops asking for extras for config.extra_retry_runs runs.
        local extras = (farm.no_extra_until or 0) <= farm.completed_runs
        if cards.type == 2 and extras then goal = math.max(goal, config.final_cards) end
        if state.card_waiting and state.card_waiting_extra_at
            and now() - state.card_waiting_extra_at >= config.extra_card_timeout then
            state.card_waiting = false
            state.card_waiting_extra_at = nil
            farm.no_extra_until = farm.completed_runs + config.extra_retry_runs
            goal = math.max(result.card_count, math.min(goal, awarded))
        elseif not extras then
            goal = math.max(result.card_count, math.min(goal, awarded))
        end
        state.cards_goal = goal
        state.awards = awarded
        state.cards_selected = awarded
        if awarded >= goal or cards.closed then state.card_waiting = false end
        if state.card_waiting then return end

        state.phase = "cards"
        if cards.type ~= 0 and not cards.closed and not cards.finished and not cards.system_selection then
            if awarded < goal then
                if #cards.requested > 0 then return end
                if #cards.available_indices == 0 then return end
                local choices = cards.available_indices
                if party then choices = party:card_indices(cards.available_indices) end
                if #choices == 0 then
                    state.reason = "Waiting for an available card in this character's allocation"
                    return
                end
                local index = choices[math.random(#choices)]
                if cards.type == 1 then
                    send(fight.take_boss_card, {index = index})
                elseif cards.type == 2 then
                    if normal_awarded < result.card_count then
                        send(fight.take_card, {index = index})
                    else
                        send(fight.take_extra_card, {index = index})
                        state.card_waiting_extra_at = now()
                    end
                else
                    pause("Unsupported reward board: " .. tostring(cards.type))
                    return
                end
                state.card_waiting = true
                state.card_waiting_index = index
                state.reason = "Waiting for the selected card award"
                return
            end

            if not state.card_finished then
                if cards.type == 1 then send(fight.finish_boss_cards) else send(fight.finish_cards) end
                state.card_finished = true
                state.reason = "Waiting for card completion"
                return
            end
        end

        if awarded >= goal or cards.closed or cards.type == 0 then
            local collected, reason = state.collection:step(expected_items)
            state.reason = reason
            if not collected then return end
            local delivery_key = fight.state().generation .. ":" .. tostring(fight.state().map_id) .. ":" .. cards.revision
            if not farm.deliveries[delivery_key] then
                farm.deliveries[delivery_key] = state.collection:status()
            end
            local delivery = farm.deliveries[delivery_key]
            if gold > ((delivery.received or {})["-100"] or 0) then
                delivery.received = delivery.received or {}
                delivery.received["-100"] = gold
            end
        end

        if cards.has_next_mission then
            if awarded < goal and not cards.closed then return end
            if not cards.can_enter_final and (not party or party:is_leader()) then
                state.reason = "Waiting for server permission for the final stage"
                return
            end
            if party then
                local stages_done = state.stage_count
                for index, map_id in ipairs(config.stage_order) do
                    if map_id == fight.state().map_id then stages_done = index end
                end
                local ready, reason = party:prepare_mission(room.state(), stages_done)
                state.reason = reason
                if not ready then return end
            end
            if not state.continued then
                send(fight.mission_start, {flag = true})
                state.continued = true
            end
            state.phase = "continuing"
            state.reason = "Waiting for the next mission"
        elseif awarded >= goal and fight.state().phase == "ended" then
            state.phase = "done"
            state.reward_completion = "server_victory_and_inventory_delivery"
            state.reason = "The server confirmed victory and permanent-inventory delivery"
        elseif cards.closed or cards.type == 0 then
            state.phase = "done"
            state.reward_completion = "server_board_closed_and_inventory_delivery"
            state.reason = "The run and permanent-inventory delivery are complete"
            if awarded < goal then
                -- In a party the server may close the board before a slower member's pick is awarded;
                -- nothing more can arrive, so the run counts as done and the shortfall is recorded.
                state.cards_shortfall = goal - awarded
                state.reason = "The server closed the board with " .. tostring(goal - awarded) .. " card(s) not awarded"
            end
        else
            state.phase = "finishing"
            state.reason = "Waiting for the final card reveal"
        end
    end

    local function repeat_run(room_state, fight_state)
        if state.phase ~= "done" and state.phase ~= "lost" then return false end
        if fight_state.phase ~= "ended" then
            state.reason = "Waiting for the server to confirm the run ended"
            return true
        end

        local collected, reason = state.collection:step({})
        if not collected then
            state.reason = reason
            return true
        end

        if not state.finished_phase then
            state.finished_phase = state.phase
            farm.completed_runs = farm.completed_runs + 1
            if state.phase == "done" then
                farm.victories = farm.victories + 1
            else
                farm.defeats = farm.defeats + 1
            end
        end

        local cards = fight.cards()
        if room_state.id and state.phase == "done" and cards.known and not cards.closed then
            state.reason = "Rewards received; waiting for the server to close the board before reusing the room"
            return true
        end

        if farm.stop_after and farm.completed_runs >= farm.stop_after then
            state.phase = "stopped"
            state.reason = "Stopped after the run with permanent-inventory delivery confirmed"
            return true
        end

        -- Convidada: terminada a partida (cartas e mochila), sai da sala; a principal recomeça sozinha.
        state = new_run()
        state.room_id = room_state.id
        state.restart_generation = fight_state.generation
        state.reason = "Preparing the next run in the current room"
        return true
    end

    local function recover_room_loss(room_state, fight_state)
        if not state.room_id or room_state.id == state.room_id then return false end
        if room_state.id or state.fight_started or fight_state.phase ~= "unknown" then
            pause("The room changed during this run")
            return true
        end

        local recoveries = state.room_recoveries + 1
        if recoveries > 3 then
            pause("The server removed three rooms before a fight could start")
            return true
        end

        state = new_run()
        state.room_recoveries = recoveries
        state.retry_at = now() + 0.25 * recoveries
        state.reason = "Server confirmed room exit before the fight; recreating the room"
        return true
    end

    local function start_wait_expired(room_state)
        if state.phase ~= "starting" or not state.start_requested_at then return false end
        if room_state.start_cancelled_revision ~= state.start_cancelled_revision then
            state.phase = "start_cancelled"
            state.reason = "The server cancelled the fight start"
            return true
        end
        if now() - state.start_requested_at >= config.start_timeout then
            state.phase = "start_unconfirmed"
            state.reason = "No server fight start within 15 seconds; the sent request was not retried"
            return true
        end
        return false
    end

    local function verification_pending()
        if not captcha then return state.phase == "verification" end

        local verification = captcha.state()
        if verification.required then
            if state.phase ~= "verification" then state.before_verification = state.phase end
            state.phase = "verification"
            if state.captcha_revision ~= verification.revision then
                state.captcha_revision = verification.revision
                state.captcha_action = nil
                state.captcha_rechecks = 0
                state.captcha_submitted_at = nil
                state.captcha_issue = nil
            end
            if not verification.known then
                state.reason = "Server verification is required, but the image could not be decoded"
                return true
            end
            if state.captcha_issue then
                state.reason = state.captcha_issue
                return true
            end
            if state.captcha_action then
                local receipt = actions.get(state.captcha_action)
                -- Both reasons mean the answer was never written, so resending the same answer is safe.
                local unwritten = receipt.reason == "stale_state" or receipt.reason == "packet_boundary_unavailable"
                if receipt.status == "rejected" and unwritten and state.captcha_rechecks < 30 then
                    state.captcha_rechecks = state.captcha_rechecks + 1
                    state.captcha_action = nil
                    state.captcha_retry_at = now() + math.max(config.retry_delay, 0.5)
                    return true
                end
                if receipt.status == "uncertain" then
                    pause("CAPTCHA answer has an uncertain write outcome")
                    return true
                end
                if receipt.status == "rejected" or receipt.status == "cancelled" then
                    state.captcha_issue = "CAPTCHA answer was not written: " .. receipt.reason
                    state.reason = state.captcha_issue
                    return true
                end
                state.reason = "CAPTCHA answer " .. receipt.status .. "; waiting for the server response"
                return true
            end
            if state.captcha_retry_at and now() < state.captcha_retry_at then return true end
            local solution = captcha.solve()
            state.captcha_solver = solution.status
            state.captcha_confidence = solution.confidence
            if solution.status == "pending" then
                state.reason = "Recognizing the current CAPTCHA image"
                return true
            end
            if solution.status ~= "solved" then
                state.reason = solution.reason
                return true
            end
            if solution.revision ~= verification.revision then return true end
            state.captcha_action = captcha.answer({revision = solution.revision, text = solution.text})
            state.captcha_submitted_at = now()
            state.reason = "Submitting the CAPTCHA answer"
            return true
        end
        if state.phase == "verification" then
            if not verification.known then return true end
            state.phase = state.before_verification
            state.before_verification = nil
            state.captcha_submitted_at = nil
            if state.start_cancelled then
                state.phase = "home"
                state.configured = false
                state.start_requested_at = nil
                state.start_cancelled = nil
                state.setup_rechecks = 0
            end
        end
        return false
    end

    local function advance()
        if state.phase == "stopped" then return end

        if not session.info().valid or not session.info().can_send then
            pause("Session is not writable")
            return
        end
        if verification_pending() then return end
        if not player.state().id or not writes_complete() then return end
        if party and not party:settle() then return end

        if state.retry_at and now() < state.retry_at then return end
        state.retry_at = nil

        local room_state = room.state()
        local fight_state = fight.state()
        state.collection:observe()
        if repeat_run(room_state, fight_state) then return end
        if not solo(room_state, player.state().id) then return end
        for _, actor in ipairs(fight_state.actors) do
            if not party and actor.player_id and actor.player_id ~= player.state().id then
                pause("Another player is in the fight; this script requires a solo run")
                return
            end
        end

        if recover_room_loss(room_state, fight_state) then return end
        if state.restart_generation == fight_state.generation and fight_state.phase == "ended" then
            if not start_wait_expired(room_state) then prepare_room(room_state) end
            return
        end

        if fight_state.phase == "loading" or fight_state.phase == "active" then
            if not supported_maps[tostring(fight_state.map_id)] then
                pause("Unsupported fight map: " .. tostring(fight_state.map_id))
                return
            end
            state.phase = "fighting"
            if state.pact_run and not state.pact_seen then
                state.pact_seen = true
                config.pact.started(fight_state.map_id)
            end
            if state.collection_map and state.collection_map ~= fight_state.map_id then
                if not state.collection.complete then
                    pause("The next mission arrived before permanent-inventory delivery was confirmed")
                    return
                end
                state.collection = rewards.new()
            end
            state.collection_map = fight_state.map_id
            state.fight_started = true
            state.restart_generation = nil
            state.start_requested_at = nil
            state.map_id = fight_state.map_id
            if not state.stages_seen[tostring(fight_state.map_id)] then
                state.stages_seen[tostring(fight_state.map_id)] = true
                state.stage_count = state.stage_count + 1
            end
            if fight_state.phase == "loading" then
                local key = fight_state.generation .. ":" .. fight_state.map_id
                if not state.loaded[key] then
                    state.loading_generation = fight_state.generation
                    state.loading_map = fight_state.map_id
                    send(fight.load_progress, {progress = 100})
                    state.loaded[key] = true
                end
                state.reason = "Waiting for stage loading"
                return
            end
            attack(fight_state)
        elseif fight_state.phase == "mission_ended" or fight_state.phase == "ended" then
            collect_cards(player.state().id)
        elseif fight_state.phase == "created" then
            state.fight_started = true
            state.restart_generation = nil
            state.start_requested_at = nil
            state.phase = "starting"
        else
            if not start_wait_expired(room_state) then prepare_room(room_state) end
        end
    end

    function tribo_stop_after_run()
        farm.stop_after = farm.completed_runs + 1
        return farm.stop_after
    end

    local function undelivered_runs(field)
        local count = 0
        for _, delivery in pairs(farm.deliveries) do
            if delivery[field] then count = count + 1 end
        end
        return count
    end

    function tribo_medidas()
        return table.concat(measures, "\n")
    end

    function tribo_status()
        local shot
        if state.shot then
            shot = {x = state.shot.x, y = state.shot.y, force = state.shot.force, angle = state.shot.angle}
        end
        return {
            phase = state.phase, reason = state.reason, room_id = state.room_id, map_id = state.map_id,
            last_action = state.last_action, target_id = state.target_id, shot = shot, awards = state.awards,
            setup_rechecks = state.setup_rechecks, room_recoveries = state.room_recoveries,
            target_position_source = state.target_position_source,
            reactions = reacoes, defeat_notes = derrotas,
            pow = state.pow, damage_buff = state.damage_buff, damage_reason = state.damage_reason,
            confirmed_props = state.confirmed_props,
            buff_message = state.buff_message, buff_issue = state.buff_issue,
            wind_used = state.wind_used, wind_fallback = state.wind_fallback,
            player_position_source = state.player_position_source,
            cards_selected = state.cards_selected, cards_goal = state.cards_goal,
            reward_completion = state.reward_completion,
            loot = state.collection:status(),
            preflight = state.preflight:status(),
            deliveries = farm.deliveries,
            undelivered_runs = undelivered_runs("undelivered"),
            mailed_runs = undelivered_runs("sent_to_mail"),
            party = party and party:status(),
            attack_mode = state.attack_mode,
            pact_run = state.pact_run, fight_phase = fight.state().phase,
            deputy_note = state.deputy_note, brother_note = state.brother_note, away_note = state.away_note, scatter_note = state.scatter_note, unhurt_note = state.unhurt_note, align_note = state.align_note,
            my_turns = state.my_turns, fly_note = state.fly_note, walk_note = state.walk_note, close_note = state.close_note, full_note = state.full_note, flown = state.flown, stage_count = state.stage_count, blocked_note = state.blocked_note,
            attack_policy = config.attack_policy,
            setup_wait_seconds = state.setup_requested_at and now() - state.setup_requested_at,
            start_wait_seconds = state.start_requested_at and now() - state.start_requested_at,
            captcha_revision = state.captcha_revision,
            captcha_solver = state.captcha_solver, captcha_confidence = state.captcha_confidence,
            captcha_wait_seconds = state.captcha_submitted_at and now() - state.captcha_submitted_at,
            farming = state.phase ~= "stopped", next_run_number = farm.completed_runs + 1,
            completed_runs = farm.completed_runs, victories = farm.victories, defeats = farm.defeats,
        }
    end

    local function progress(packet)
        if state.phase == "paused" or state.phase == "incomplete" then return end

        local ok, problem = pcall(function()
            if packet then
                if party then party:observe(packet) end
                observe_buffs(packet)
            end
            check_buff_wait(packet)
            pcall(observe_damage)
            if state.phase ~= "paused" then advance() end
        end)
        if not ok then
            if type(problem) == "table" and problem.code == "formigueiro_aim_pending" then
                state.reason = problem.message
                return
            end
            if type(problem) == "table" then
                pause(tostring(problem.code) .. ": " .. tostring(problem.message))
            else
                pause(tostring(problem))
            end
        end
    end

    -- Distância de cada conta ao chefe quando ele fala (a "fúria de Piatan" é a candidata ao hit kill) e quem estava vivo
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

    local gravados, grav_seq = {}, 0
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
        return table.concat(out, "\n")
    end

    local function observe_scatter(packet)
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
        pcall(observe_shot_hp, packet)
        pcall(gravar_pacote, packet)
        pcall(observe_scatter, packet)
        pcall(observe_boss, packet)
        pcall(observe_deputy, packet)
        if state.phase == "incomplete" or state.phase == "paused" then return end
        if packet.direction ~= "ServerToClient" then return end
        if packet.code == 200 and not captcha then
            state.phase = "verification"
            state.reason = "Server verification received; restart Bot and Relay to enable the CAPTCHA API"
            return
        end
        if packet.code == 94 and packet.status == "decoded" and packet.fields.subcommand == 11
            and state.start_requested_at then
            state.start_cancelled = true
            if state.phase == "starting" then
                state.phase = "start_cancelled"
                state.reason = "The server cancelled the fight start"
            end
        end
        if state.phase == "done" or state.phase == "lost" then
            progress(packet)
            return
        end
        if packet.code == 91 and packet.status == "decoded" then
            local self = fight.self()
            local current = fight.state()
            local key = current.generation .. ":" .. current.turn_revision
            if packet.fields.subcommand == 2 and self and packet.fields.living_id == self.id
                and state.fired_turn == key then
                state.server_shots = (state.server_shots or 0) + 1
                state.max_shots = math.max(state.max_shots or 1, self.shoot_count or 1)
                if state.server_shots >= math.max(2, state.max_shots) then
                    state.followup_sent = true
                elseif not state.followup_sent and (state.followups or 0) < state.server_shots then
                    state.followup_started = now()
                end
            end
            if packet.fields.subcommand == 98 and packet.fields.card_index == 50
                and packet.client_id == player.state().id then
                state.card_waiting = false
                state.phase = "incomplete"
                state.reason = "The server rejected a card selection without an award"
                return
            end
        end
        if packet.status == "decoded" and packet.code == 94 and packet.fields.subcommand == 2
            and (state.phase == "configuring" or state.phase == "configuration_unconfirmed") then
            state.phase = "configuring"
            state.configured = true
            state.setup_requested_at = nil
        end

        progress(packet)
    end

    report_status()

    return {
        api_version = 1,
        on_tick = function()
            progress()
            report_status()
        end,
        on_action = function()
            progress()
            report_status()
        end,
        on_packet = function(packet)
            on_packet(packet)
            report_status()
        end,
        on_close = function(event)
            pause("Session closed: " .. tostring(event.reason))
            report_status()
        end,
    }
end

return M
