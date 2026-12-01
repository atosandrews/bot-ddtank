-- Tribo Piatan (Difícil). GERADO por fazer_tribo.py a partir do script da Tribo: não editar à mão.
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

-- Recuperação: a Tribo pausa de vez em estados que pedem conferência manual (convite sem
-- confirmação, comando incerto...). Rodando sozinho, depois de RECUPERAR segundos nesse estado o
-- Tribo é recriado do zero, lendo de novo o estado do servidor; os contadores são somados.
local RECUPERAR = 20
local PARADOS = {paused = true, incomplete = true, configuration_unconfirmed = true}

-- Mochila: toda partida move a bolsa temporária para a mochila. Com a mochila cheia o jogo manda o
-- que não cabe para o Correio; o bot segue na hora, arruma a mochila na coleta seguinte e o painel
-- avisa. Receber os anexos do Correio continua manual (Selecionar tudo > Receber anexos).
local instance
-- Bot de correio (19/11): vende as pérolas e manda os itens da lista à Coppelia quando disparado
-- (correio_iniciar() pelo agendador a cada 23 h). Erro no correio nunca derruba o farm.
local correio_ok, correio = pcall(function() return require("correio").new({instancia = "tribo"}) end)
if not correio_ok then correio = nil end

-- Na rodada do correio (22h, pelo coordenador) o farm pausa entre partidas e volta sozinho.
local pausa_do_correio = false
local function farm_pausado()
    if not correio then return false end
    local ok, pausado = pcall(correio.farmPausado, correio)
    return ok and pausado == true
end
local geracao = 0
local mochila = {itens = 0, equipamentos = 0}
local acumulado = {runs = 0, wins = 0, losses = 0, mailed = 0, undelivered = 0, deliveries = {}}
local recuperacoes = {}
local parado_desde

-- Só reconta quando a mochila muda (inventory_revision): ler a mochila inteira custa CPU (09/11).
local mochila_revisao
local function contar_mochila()
    local revisao = player.state().inventory_revision
    if revisao and revisao == mochila_revisao then return end
    mochila_revisao = revisao
    local itens, equipamentos = 0, 0
    for _, item in ipairs(player.inventory()) do
        if item.bag_type == 1 then
            itens = itens + 1
        elseif item.bag_type == 0 and item.place >= 31 then
            equipamentos = equipamentos + 1
        end
    end
    mochila.itens, mochila.equipamentos = itens, equipamentos
end

local function atual()
    return instance and tribo_status and tribo_status() or {}
end

-- Um Tribo recém-criado pode contar a última luta, que já tinha acabado, como partida nova.
-- Só conta o que ele fizer a partir da primeira luta que viu começar: o que já constava nesse
-- momento fica em "ignorar".
local ignorar

local function marcar_inicio_da_luta(s)
    if ignorar or s.phase ~= "fighting" then return end
    ignorar = {runs = s.completed_runs or 0, wins = s.victories or 0, losses = s.defeats or 0,
        mailed = s.mailed_runs or 0, undelivered = s.undelivered_runs or 0, deliveries = {}}
    for chave in pairs(s.deliveries or {}) do ignorar.deliveries[chave] = true end
end

-- Totais desde o login: a Tribo atual somado aos que foram recriados antes.
local function totais()
    local s = ignorar and atual() or {}
    local base = ignorar or {runs = 0, wins = 0, losses = 0, mailed = 0, undelivered = 0, deliveries = {}}
    local entregas = {}
    for chave, entrega in pairs(acumulado.deliveries) do entregas[chave] = entrega end
    for chave, entrega in pairs(s.deliveries or {}) do
        if not base.deliveries[chave] then entregas[geracao .. ":" .. chave] = entrega end
    end
    return {
        runs = acumulado.runs + (s.completed_runs or 0) - (s.completed_runs and base.runs or 0),
        wins = acumulado.wins + (s.victories or 0) - (s.victories and base.wins or 0),
        losses = acumulado.losses + (s.defeats or 0) - (s.defeats and base.losses or 0),
        mailed = acumulado.mailed + (s.mailed_runs or 0) - (s.mailed_runs and base.mailed or 0),
        undelivered = acumulado.undelivered + (s.undelivered_runs or 0) - (s.undelivered_runs and base.undelivered or 0),
        deliveries = entregas,
    }
end

local function recriar(motivo)
    local t = totais()
    acumulado = {runs = t.runs, wins = t.wins, losses = t.losses, mailed = t.mailed,
        undelivered = t.undelivered, deliveries = t.deliveries}
    table.insert(recuperacoes, 1, string.format("%.0fs %s", session.now(), string.sub(motivo, 1, 120)))
    recuperacoes[11] = nil
    instance = nil
    ignorar = nil
    parado_desde = nil
end

-- Resultado de cada captcha respondido, para medir o OCR com imagens do jogo: quando a revisão
-- muda, a imagem anterior foi aceita (nada pendente) ou recusada (chegou outra imagem).
local captchas = {aceitos = 0, recusados = 0, historico = {}}
local captcha_atual

local function acompanhar_captcha()
    if not captcha then return end
    local estado = captcha.state()
    if captcha_atual and estado.revision ~= captcha_atual.revision then
        local resultado = estado.required and "recusado" or "aceito"
        if resultado == "aceito" then captchas.aceitos = captchas.aceitos + 1 else captchas.recusados = captchas.recusados + 1 end
        table.insert(captchas.historico, 1, {sha256 = captcha_atual.sha256, resultado = resultado, tempo = session.now()})
        captchas.historico[51] = nil
        captcha_atual = nil
    end
    if estado.required and estado.known then
        captcha_atual = {revision = estado.revision, sha256 = estado.image_sha256}
    end
end

local pacto_conferir

local function verificar()
    acompanhar_captcha()
    contar_mochila()
    local s = atual()
    marcar_inicio_da_luta(s)
    pacto_conferir(s)
    if PARADOS[s.phase] then
        parado_desde = parado_desde or session.now()
        if session.now() - parado_desde >= RECUPERAR then recriar(tostring(s.reason)) end
    else
        parado_desde = nil
    end

    local t = totais()
    local avisos = {}
    if t.mailed > 0 then
        avisos[#avisos + 1] = string.format("mochila cheia: itens de %d partida(s) foram para o Correio", t.mailed)
    end
    if t.undelivered > 0 then
        avisos[#avisos + 1] = string.format("%d partida(s) com itens presos na bolsa temporária", t.undelivered)
    end
    mochila.cheia = #avisos > 0 and (table.concat(avisos, "; ") ..
        string.format(" (%d itens, %d equipamentos)", mochila.itens, mochila.equipamentos)) or nil
end

-- ===== PACTO =====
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
function pacto_conferir(s)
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
    if not instance then
        local state = player.state()
        if not state or not state.id or state.id == 0 then return nil end
        instance = require("instances.tribo").new({party = party, attack_policy = "all", map_id = MAPA,
            pact = {take = pacto_usar, started = pacto_comecou}})
        geracao = geracao + 1
    end
    local espera = AQUECIMENTO
    if player.state().id == party.leader_id then espera = AQUECIMENTO_LIDER end
    if session.now() < espera then return nil end
    return instance
end

-- Carteira: o servidor manda o saldo no pacote 38 (UPDATE_PRIVATE_INFO) sempre que ele muda.
-- O primeiro saldo visto nesta sessão é o ponto de partida; a diferença é o que entrou de fato,
-- venha de carta de ouro, baú ou qualquer outra fonte.
local carteira = {}

local function anotar_carteira(packet)
    if packet.code ~= 38 or packet.status ~= "decoded" or type(packet.fields) ~= "table" then return end
    for _, moeda in ipairs({"gold", "money"}) do
        local valor = packet.fields[moeda]
        if type(valor) == "number" then
            carteira[moeda .. "_inicio"] = carteira[moeda .. "_inicio"] or valor
            carteira[moeda] = valor
        end
    end
end

-- Lido pelo painel e pelo vigia do contêiner.
function grupo_status()
    return {mochila = mochila, total = totais(), recuperacoes = recuperacoes, captchas = captchas, carteira = carteira}
end

local proxima_verificacao = 0

return {
    api_version = 1,
    on_tick = function()
        if correio then pcall(correio.tick, correio) end
        if farm_pausado() then
            parado_desde = nil
            pausa_do_correio = true
            return
        end
        -- Voltou da pausa do correio: o farm recomeça do zero (o estado antigo ficou para trás).
        if pausa_do_correio then
            pausa_do_correio = false
            if instance then recriar("correio: farm voltou") end
        end
        if trocar_dono() then return end
        local current = ready()
        if current then current.on_tick() end
        if instance and session.now() >= proxima_verificacao then
            verificar()
            proxima_verificacao = session.now() + 1
        end
    end,
    on_action = function()
        if farm_pausado() then return end
        local current = ready()
        if current then current.on_action() end
    end,
    on_packet = function(packet)
        anotar_carteira(packet)
        pcall(pacto_observar, packet)
        -- 30/11: registro da resposta do jogo no correio; só lê, e erro nele não derruba o farm.
        if correio and correio.observar then pcall(correio.observar, correio, packet) end
        if dono_pedido and pacto.saindo then return end
        -- Na pausa do correio o farm não ouve o servidor: é pelos pacotes que o líder começa outra luta.
        if farm_pausado() then
            pausa_do_correio = true
            return
        end
        local current = ready()
        if current then current.on_packet(packet) end
    end,
    on_close = function(event)
        if instance then instance.on_close(event) end
    end,
}
