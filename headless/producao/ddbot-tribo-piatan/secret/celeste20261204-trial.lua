-- Read-only preamble: compose BEFORE the approved wrapper. No game command or packet mutation.
-- Mutable cells stay in one TABLE across reentrant require. Engine bytes remain unchanged.
do
    if type(tribo_telemetria_estado) == "function" then error("stage2 telemetry already installed", 0) end
    local tap = {schema = 1, order = {}, generations = {}, observer_errors = 0,
        skipped_generations = 0, unattributed_server_fire = 0, installs = 0}
    tap.engine = require("tribo_s2_engine")
    tap.original_new = tap.engine.new
    local allowed_ids = {["82688"] = true, ["38268"] = true, ["5882"] = true, ["1733"] = true}
    local function num(v)
        if type(v) == "number" and v == v and v >= -2147483648 and v <= 2147483647 then return v end
    end
    local function point(v)
        if type(v) == "table" and num(v.x) and num(v.y) then return {x=v.x,y=v.y} end
    end
    local function effective(a)
        if num(a.pending_hp) ~= nil then return a.pending_hp end
        return num(a.hp)
    end
    local function moment()
        return num(session.now()) or 0
    end
    local function pack(...) return {n=select("#", ...), ...} end
    local function push(m, row)
        row.at = moment()
        m.events[#m.events+1] = row
        if #m.events > 32 then table.remove(m.events, 1); m.events_dropped=m.events_dropped+1 end
    end
    local function mission(f, gid)
        if not num(f.generation) then return nil end
        local key = tostring(f.generation)
        local m = tap.generations[key]
        if not m then
            if #tap.order >= 3 then
                if tap.last_skipped_generation~=key then tap.skipped_generations=tap.skipped_generations+1;tap.last_skipped_generation=key end
                return nil
            end
            m = {generation=f.generation,map_id=1123,character_id=gid,events={},events_dropped=0,
                seen={},seen_order={},counts={client_arm84=0,client_fire=0,server_arm84=0,
                    server_ball64=0,server_fire64=0,server_fire3=0,server_other_fire=0,
                    server_fire_unknown=0,plant_cure_actions=0},classification_complete=true,flights={}}
            tap.generations[key]=m;tap.order[#tap.order+1]=key
        end
        return m
    end
    local function sample(m, f, me)
        local plant, candidates = nil, 0
        for index,a in ipairs(f.actors or {}) do
            if index > 32 then break end
            local name=type(a.name)=="string" and #a.name<=128 and string.lower(a.name) or ""
            if not a.player_id and string.find(name,"ervilha",1,true) then plant=a;candidates=candidates+1 end
        end
        local latest = {own_position=point(me.position),own_destination=point(me.destination),own_hp=effective(me)}
        if candidates==1 then
            latest.plant_id=num(plant.id);latest.plant_position=point(plant.position)
            latest.plant_destination=point(plant.destination);latest.plant_hp=effective(plant)
            latest.plant_max_hp=num(plant.max_hp)
            if latest.plant_hp and latest.plant_max_hp and latest.plant_max_hp>0 then
                latest.plant_full=latest.plant_hp>=latest.plant_max_hp
            end
        else latest.plant_identity_ambiguous=true end
        m.latest=latest
        if m.counts.server_fire3>0 and latest.own_position then
            m.position_observed_after_fly=point(latest.own_position)
        end
        return latest
    end
    local function dedup(m, packet, sub, living, fields)
        -- Go already drops repeated applied sequences; selected metadata also drops repeated callbacks.
        -- No sequence is exported to Lua. This key is NOT an invented server sequence.
        local time=packet.time
        if type(time)~="string" or #time>48 or not string.match(time,"^%d%d%d%d%-%d%d%-%d%dT") then
            m.classification_complete=false;return false,"event_time_missing"
        end
        local pieces={time,packet.direction,tostring(sub),tostring(living),tostring(num(fields.ball_id) or 0)}
        for i,p in ipairs(fields.projectiles or {}) do
            if i>8 then break end
            for _,k in ipairs({"id","number","shoot_count","template_id","x","y","vx","vy"}) do pieces[#pieces+1]=tostring(num(p[k]) or "?") end
            for j,a in ipairs(p.actions or {}) do
                if j>16 then break end
                for _,k in ipairs({"type","target_id","x","y","hp","healing"}) do pieces[#pieces+1]=tostring(num(a[k]) or "?") end
            end
        end
        local key=table.concat(pieces,"|")
        if m.seen[key] then m.classification_complete=false;return true end
        m.seen[key]=true;m.seen_order[#m.seen_order+1]=key
        if #m.seen_order>32 then m.seen[table.remove(m.seen_order,1)]=nil end
        return false
    end
    local function observe(packet)
        if type(packet)~="table" or packet.code~=91 or type(packet.fields)~="table" then return end
        local fields=packet.fields;local sub=fields.subcommand
        if sub~=2 and sub~=20 and sub~=84 then return end
        local server=packet.direction=="ServerToClient"
        if not server and packet.direction~="ClientToServer" then return end
        local me=fight.self()
        local gid=player.state().id
        if type(me)~="table" or not num(me.id) or not allowed_ids[tostring(gid)] or me.player_id~=gid then return end
        local living=num(fields.living_id) or num(packet.parameter1)
        if server and living~=me.id then
            if sub==2 and not living then tap.unattributed_server_fire=tap.unattributed_server_fire+1 end
            return
        end
        local f=fight.state()
        if type(f)~="table" or f.map_id~=1123 then return end
        local m=mission(f,gid);if not m then return end
        local duplicate,problem=dedup(m,packet,sub,living or me.id,fields)
        if duplicate then return end
        if problem then
            if server and sub==2 then m.counts.server_fire_unknown=m.counts.server_fire_unknown+1 end
            push(m,{kind="incomplete_event_identity",subcommand=sub,server=server});return
        end
        local latest=sample(m,f,me)
        local row={kind="observed",subcommand=sub,server=server,living_id=me.id,
            own_position=point(me.position),plant_hp=latest.plant_hp,plant_max_hp=latest.plant_max_hp,plant_full=latest.plant_full}
        if not server then
            if sub==84 then m.counts.client_arm84=m.counts.client_arm84+1;row.kind="client_arm_request"
            elseif sub==2 then m.counts.client_fire=m.counts.client_fire+1;row.kind="client_fire_request"
            else return end
            push(m,row);return
        end
        if sub==84 then
            m.counts.server_arm84=m.counts.server_arm84+1;row.kind="server_arm84_not_shot"
        elseif sub==20 then
            if fields.ball_id~=64 or packet.status~="decoded" then return end
            m.counts.server_ball64=m.counts.server_ball64+1;row.kind="server_ball64_not_shot"
        elseif sub==2 then
            if packet.status~="decoded" then
                m.counts.server_fire_unknown=m.counts.server_fire_unknown+1;m.classification_complete=false
                row.kind="server_fire_metadata_incomplete";push(m,row);return
            end
            local angel,fly,known=false,false,true
            row.move_actions={};row.heal_targets={}
            if type(fields.projectiles)~="table" or #fields.projectiles==0 then known=false end
            for i,p in ipairs(fields.projectiles or {}) do
                if i>8 then known=false;break end
                local template=num(p.template_id)
                if not template then known=false end
                if template==64 then angel=true end
                if template==3 then fly=true end
                for j,a in ipairs(p.actions or {}) do
                    if j>16 then m.classification_complete=false;break end
                    if template==3 and (a.type==3 or a.type==6) and #row.move_actions<4 then
                        row.move_actions[#row.move_actions+1]={type=a.type,target_id=num(a.target_id),x=num(a.x),y=num(a.y)}
                    elseif template==64 and a.type==11 then
                        local is_plant=num(a.target_id)~=nil and a.target_id==latest.plant_id
                        if is_plant then m.counts.plant_cure_actions=m.counts.plant_cure_actions+1 end
                        if #row.heal_targets<4 then row.heal_targets[#row.heal_targets+1]={target_id=num(a.target_id),hp=num(a.hp),healing=num(a.healing),plant=is_plant} end
                    end
                end
            end
            if angel then m.counts.server_fire64=m.counts.server_fire64+1 end
            if fly then
                m.counts.server_fire3=m.counts.server_fire3+1
                if #m.flights<4 then m.flights[#m.flights+1]={from=point(me.position),wire_move_actions=row.move_actions} end
            end
            if not known then m.counts.server_fire_unknown=m.counts.server_fire_unknown+1;m.classification_complete=false
            elseif not angel and not fly then m.counts.server_other_fire=m.counts.server_other_fire+1 end
            row.kind="server_fire";row.template64=angel;row.template3=fly;row.classification_complete=known
        end
        push(m,row)
    end
    tap.engine.new=function(...)
        local slot={instance=tap.original_new(...)}
        slot.packet=slot.instance.on_packet;tap.installs=tap.installs+1
        slot.instance.on_packet=function(packet,...)
            local results=slot.packet and pack(slot.packet(packet,...)) or {n=0}
            local ok=pcall(observe,packet)
            if not ok then tap.observer_errors=tap.observer_errors+1 end
            return unpack(results,1,results.n)
        end
        return slot.instance
    end
    function tribo_telemetria_estado()
        local rows={};local complete=tap.observer_errors==0 and tap.unattributed_server_fire==0 and tap.skipped_generations==0
        for _,key in ipairs(tap.order) do
            local m=tap.generations[key]
            rows[key]={generation=m.generation,map_id=1123,character_id=m.character_id,
                counts=m.counts,classification_complete=m.classification_complete,events=m.events,
                events_dropped=m.events_dropped,latest=m.latest,flights=m.flights,
                position_observed_after_fly=m.position_observed_after_fly}
            if not m.classification_complete then complete=false end
        end
        return {schema=1,observer_errors=tap.observer_errors,generations=rows,generation_order=tap.order,
            skipped_generations=tap.skipped_generations,unattributed_server_fire=tap.unattributed_server_fire,
            factory_wraps=tap.installs,maximum_generations=3,maximum_events_each=32,
            dedup_basis="capture_timestamp_and_selected_numeric_fields",arm84_is_not_shot=true,
            counts_complete=complete,counts_are_lower_bounds_if_classification_incomplete=true,no_commands=true}
    end
end

-- TRIAL7: gate em tabela compartilhada; candidato publico ainda nao instalado.
-- O grupo original 9d1300e permanece byte-identico, fornecido como modulo
-- tribo_trial_original. Este arquivo seria o SCRIPT somente da prova de uma luta.
local tribo = require("instances.tribo")
local original_new = require("tribo_s2_engine").new
-- require reentrante fecha upvalues; as closures compartilham a MESMA tabela.
local gate = {factory_count = 0, armed = false, released = false, stopped = false,
    stop_reason = "barreira inicial", expected_stop_after = nil}
local ids = {["82688"] = true, ["38268"] = true, ["5882"] = true, ["1733"] = true}

local function fail(reason)
    if not gate.stopped then gate.stopped, gate.released, gate.stop_reason = true, false, reason end
    error("TRIBO_TRIAL_STOP: " .. gate.stop_reason, 0)
end

local function after_callback()
    local s = tribo_status and tribo_status() or {}
    local n = s.completed_runs
    if type(n) ~= "number" or n < 0 or n > 1 then fail("contador invalido") end
    if s.phase == "paused" or s.phase == "incomplete" or s.phase == "configuration_unconfirmed" then
        fail("conferencia manual necessaria")
    end
    if n == 1 then
        gate.stopped, gate.released, gate.stop_reason = true, false, "uma partida entregue"
    end
end

tribo.new = function(config)
    gate.factory_count = gate.factory_count + 1
    if gate.factory_count ~= 1 then fail("recriacao de instancia proibida") end
    if not ids[tostring(player.state().id)] then fail("personagem inesperado") end
    local instance = original_new(config)
    if type(tribo_status) ~= "function" or type(tribo_stop_after_run) ~= "function" then
        fail("gate nativo indisponivel")
    end
    if tribo_status().completed_runs ~= 0 then fail("sessao nao iniciou do zero") end
    gate.expected_stop_after = tribo_stop_after_run()
    if gate.expected_stop_after ~= 1 then fail("gate nativo nao armou em 1") end
    gate.armed = true
    local proxy = {api_version = instance.api_version}
    for _, key in ipairs({"on_tick", "on_action", "on_packet"}) do
        local callback = instance[key]
        if type(callback) == "function" then
            proxy[key] = function(...)
                if not gate.released or gate.stopped then return end
                callback(...)
                after_callback()
            end
        end
    end
    proxy.on_close = function()
        if gate.stopped then return end
        gate.stopped, gate.released, gate.stop_reason = true, false, "sessao encerrada"
    end
    return proxy
end

local group = require("celeste20261204_group")
-- Tambem congela a verificacao/recriacao do grupo depois do latch de parada.
for _, key in ipairs({"on_tick", "on_action", "on_packet"}) do
    local callback = group[key]
    if type(callback) == "function" then
        group[key] = function(...)
            if gate.stopped then return end
            callback(...)
        end
    end
end
group.on_close = function()
    if gate.stopped then return end
    gate.stopped, gate.released, gate.stop_reason = true, false, "sessao encerrada"
end
-- O servico pacto.py NAO e iniciado neste trial. Impede tambem ativacao por eval.
function pacto_definir() fail("PACTO indisponivel no trial de uma partida") end

function tribo_trial_estado()
    local s = tribo_status and tribo_status() or {}
    return {factory_count = gate.factory_count, armed = gate.armed, armed_stop_after = gate.expected_stop_after,
        released = gate.released, stopped = gate.stopped, reason = gate.stop_reason,
        completed_runs = s.completed_runs or 0, victories = s.victories or 0, defeats = s.defeats or 0,
        mailed_runs = s.mailed_runs or 0, undelivered_runs = s.undelivered_runs or 0,
        stage2 = tribo_telemetria_estado and tribo_telemetria_estado() or nil, phase = s.phase,
        map_id = s.map_id,
        id = player.state().id, proposal_only = true}
end

function tribo_trial_liberar()
    if gate.stopped or gate.released or gate.factory_count ~= 1 or not gate.armed or gate.expected_stop_after ~= 1 then
        fail("liberacao invalida")
    end
    if tribo_status().completed_runs ~= 0 then fail("partida anterior a liberacao") end
    gate.released, gate.stop_reason = true, "liberado para uma partida"
    return "ok"
end

function tribo_trial_parar()
    if gate.stopped then return "ok" end
    gate.stopped, gate.released, gate.stop_reason = true, false, "parada solicitada"
    return "ok"
end

return group
