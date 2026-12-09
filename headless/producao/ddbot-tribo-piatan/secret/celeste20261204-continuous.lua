-- Modo continuo: somente barreira inicial; grupo e motor originais intactos.
local tribo = require("instances.tribo")
local original_new = require("tribo_s2_engine").new
-- Uma tabela atravessa require reentrante sem separar os upvalues escalares.
local gate = {generation = 0, released = false, stopped = false, reason = "barreira inicial"}
local ids = {["82688"] = true, ["38268"] = true, ["5882"] = true, ["1733"] = true}
local function fail(reason)
    gate.stopped, gate.released, gate.reason = true, false, reason
    error("TRIBO_CONTINUOUS_STOP: " .. reason, 0)
end
tribo.new = function(config)
    if gate.stopped or not ids[tostring(player.state().id)] then fail("identidade ou parada") end
    gate.generation = gate.generation + 1
    local instance = original_new(config)
    local proxy = {api_version = instance.api_version}
    for _, key in ipairs({"on_tick", "on_action", "on_packet"}) do
        local callback = instance[key]
        if type(callback) == "function" then
            proxy[key] = function(...)
                if not gate.released or gate.stopped then return end
                return callback(...)
            end
        end
    end
    proxy.on_close = function(event)
        if not gate.stopped and type(instance.on_close) == "function" then instance.on_close(event) end
    end
    return proxy
end
local group = require("celeste20261204_group")
for _, key in ipairs({"on_tick", "on_action", "on_packet"}) do
    local callback = group[key]
    if type(callback) == "function" then
        group[key] = function(...)
            if gate.stopped then return end
            return callback(...)
        end
    end
end
group.on_close = function()
    gate.stopped, gate.released, gate.reason = true, false, "sessao encerrada"
end
-- O pacto_definir original do grupo controla somente os usos gratuitos confirmados.
function tribo_continuo_estado()
    local s = tribo_status and tribo_status() or {}
    local g = grupo_status and grupo_status() or {}
    local info = session.info()
    return {mode = "continuous", id = player.state().id, generation = gate.generation,
        completed_runs = s.completed_runs or 0, total_completed_runs = g.total and g.total.runs or 0,
        victories = s.victories or 0, defeats = s.defeats or 0,
        phase = s.phase, map_id = s.map_id, released = gate.released, stopped = gate.stopped,
        valid = info.valid, can_send = info.can_send}
end
function tribo_continuo_liberar()
    if gate.stopped or gate.released or gate.generation < 1 then fail("liberacao invalida") end
    gate.released, gate.reason = true, "continuo liberado"
    return "ok"
end
-- Apenas aliases de compatibilidade com a whitelist do controle existente.
tribo_trial_estado = tribo_continuo_estado
tribo_trial_liberar = tribo_continuo_liberar
return group
