-- Bot de correio: vende as pérolas da lista e manda à conta banco os itens da lista, 1 por carta.
-- Usa só IDs de correio_listas.lua (gerado). Nunca vende nome com "dano" (nem "armadura" quando proibido),
-- nunca manda item Limitado (bound) nem equipado (bolsa 0, posição < 31).
-- Uma ação por vez: só manda o próximo comando depois de ver a mochila mudar naquela posição.
-- Antes de cada comando confere que a mochila não mudou desde a leitura (revisão igual).
--
-- Uso no script da instância:
--   local correio = require("correio").new({instancia = "pintinho"})
--   on_tick: correio:tick()
-- Disparo (ex.: agendador a cada 23 h, por eval): correio_iniciar() simula por padrão.
-- Para executar os comandos, é necessário passar simular = false explicitamente.
-- Estado: correio_status()
--
-- Logística (19/11, pedido do usuário): às 22h o coordenador (headless/correio/coordenador) chama
-- correio_pausar() nas 12 contas; o farm termina a luta atual e não começa outra. Depois ele roda
-- correio_iniciar() uma conta por vez (Formigueiro, 2 min, Pintinho, 2 min, Olimpíadas) e no fim
-- chama correio_liberar(). A pausa expira sozinha (o coordenador renova), para o farm nunca ficar
-- parado se o coordenador cair. O script do farm consulta correio:farmPausado() a cada tick.
-- Estado resumido para o coordenador: correio_estado().
-- Rodada rápida (19/11): correio_iniciar({preparar = true}) vende e arruma e para em "pronto";
-- correio_mandar() libera as cartas. Assim as 12 contas se preparam juntas e só as cartas saem em fila.

local M = {}
local Correio = {}
Correio.__index = Correio

local DESTINO = "Coppelia"
local INTERVALO = 0.7        -- s entre comandos
local INTERVALO_ENVIO = 1    -- s entre tentativas de enviar cartas por personagem
local ESPERA = 8             -- s esperando a mochila confirmar cada comando
local ESTAVEL = 1            -- s com a mochila sem mudar antes de agir
local MAX_FALHAS = 3         -- recusas seguidas ao receber anexos que encerram a coleta
-- Paciência (22/11): com as 12 contas juntas o jogo às vezes ignora as cartas de uma conta por um
-- tempo. Sem confirmação, espera cada vez mais (5, 10, 20, 40, 60 s) e tenta de novo; só desiste
-- depois de MAX_SEM_PROGRESSO sem nenhum comando confirmado.
local MAX_SEM_PROGRESSO = 300 -- s sem nenhum comando confirmado: encerra com erro
local ESPERA_MAXIMA = 60     -- s: maior espera entre tentativas
local TENTATIVAS_ITEM = 3    -- sem confirmação na mesma posição: pula o item nesta passada
local ASSENTAR = 10          -- s fora de luta antes do primeiro comando (fim de luta, recompensas)
local CALDEIRAO = 52         -- bolsa do Caldeirão (ingredientes do evento)
local MAX_RETIRADA = 999     -- pilha máxima por retirada
local MAX_RODADAS_EVENTO = 30
local PAUSA_PADRAO = 15 * 60 -- s de pausa por chamada de correio_pausar (o coordenador renova)
local MAX_PAUSA = 90 * 60    -- s: maior pausa aceita por chamada
local MAX_ARRUMAR = 120      -- s tentando arrumar a mochila antes de seguir sem arrumar
-- Coleta do correio (20/11): recebe os anexos das cartas "Mochila cheia" em lotes, vende e manda.
local CAPACIDADE = 96        -- posições da bolsa 1 (0..95), medido nas contas em 20/11
local RESERVA = 4            -- posições livres que sempre sobram ao receber anexos
local TITULO_COLETA = "mochila cheia"
local MAX_CARTAS = 2000      -- cartas recebidas por rodada, no máximo
local LISTA_INTERVALO = 35   -- s entre leituras da lista de cartas (a do site fica 30 s em cache)
local TENTATIVAS_LISTA = 3   -- 30/11: lista indisponível (request_failed): pede de novo antes de desistir
local ANEXOS_POR_CARTA = 5   -- posições de anexo de uma carta (tipo 1..5 do pacote 113)
-- Fusão no Ferreiro (26/11, pedido do usuário): antes de mandar, junta 4 itens iguais e funde
-- (4 Anel de Chamas+1 = 1 +2; 4 +2 = 1 +3...), como ele faz à mão. Mesmo caminho do cliente
-- (StoreIIFusionBG): põe os 4 nos espaços 1..4 da bolsa 12, pede a prévia (pacote 78, 0), confere que
-- sai o item seguinte e não Limitado, funde (78, 1) e devolve o resultado à mochila.
-- 28/11 (pedido do usuário): funde em cascata o que der, mesmo com chance abaixo de 100%; fusão que
-- falha (o jogo consome os 4 e não entrega nada) vai ao relatório e a fusão continua.
-- Os itens da fusão só vão à Coppelia na última passada, depois de receber tudo do correio.
local FERREIRO = 12          -- bolsa dos espaços da fusão (BagInfo.STOREBAG)
local CHANCE_MINIMA = 1      -- % da prévia para fundir (28/11: qualquer chance; antes só 100%)
local ESPERA_FALHA = 3       -- s com o Ferreiro vazio e sem resultado: fusão abaixo de 100% falhou
local MAX_FUSOES = 300       -- fusões por rodada, no máximo
local MAX_FALHAS_FUSAO = 3   -- passos sem confirmação seguidos: desiste de fundir e manda como está
local FUSAO = {
    olimpiadas = {
        {9106, 9206, 9306, 9406, 9506, 9606}, -- Anel de Chamas +1..+6
        {8104, 8204, 8304, 8404, 8504, 8604}, -- Soco do Capeta +1..+6
    },
}

-- Itens de evento guardados no Caldeirão: retirados para a mochila e mandados à Coppelia
-- enquanto existirem (vistos nas contas em 19/11/2026).
-- 08/12 (pedido do usuário): evento do Caldeirão DESLIGADO até ele avisar que voltou. Para religar,
-- tire os "--" das duas linhas abaixo (Besouro no Formigueiro, Abóbora no Pintinho).
local EVENTO = {
    -- formigueiro = {["1212140001"] = "Besouro"},
    -- pintinho = {["1212140002"] = "Abóbora"},
}

local function agora() return session.now() end

-- Um comando confirmado: zera as falhas.
function Correio:progresso()
    self.falhas = 0
    self.ultimo_progresso = agora()
end

-- Comando sem confirmação ou recusado: espera mais antes do próximo; erro só sem progresso longo.
function Correio:falhou(texto)
    self.falhas = (self.falhas or 0) + 1
    table.insert(self.historico, texto)
    local espera = math.min(ESPERA_MAXIMA, 5 * 2 ^ (self.falhas - 1))
    self.proximo = agora() + espera
    if agora() - (self.ultimo_progresso or agora()) >= MAX_SEM_PROGRESSO then
        self.fase = "erro"
        self.motivo = "sem progresso por " .. math.floor(MAX_SEM_PROGRESSO / 60) .. " min (" .. texto .. ")"
        self:anotarSobra()
    end
end

-- Mochila lida uma vez por revisão: cada player.inventory() monta tabelas com todos os itens, e o
-- correio consulta a mochila várias vezes por segundo em cada conta (memória do bot, 21/11).
local inv_cache, inv_revisao
local function inventario()
    local st = player.state()
    local rev = st and st.inventory_revision
    if inv_cache == nil or rev == nil or rev ~= inv_revisao then
        inv_cache = player.inventory()
        inv_revisao = rev
    end
    return inv_cache
end

local function minusculo(s)
    return string.lower(s or "")
end

function M.new(opcoes)
    local listas = require("correio_listas")[opcoes.instancia]
    if not listas then error("correio: instância desconhecida " .. tostring(opcoes.instancia)) end
    local self = setmetatable({
        instancia = opcoes.instancia,
        listas = listas,
        destino = opcoes.destino or DESTINO,
        senha = opcoes.senha,               -- senha da mochila (opcional, vinda de secret)
        extras_mandar = {},                 -- IDs de evento ligados à parte (besouros, abóboras)
        evento = {},                        -- IDs do Caldeirão a retirar e mandar
        pausa_ate = 0,                      -- farm pausado até este instante (session.now)
        fase = "parado",
        historico = {},
    }, Correio)
    for id, nome in pairs(opcoes.evento or EVENTO[opcoes.instancia] or {}) do
        self.evento[tostring(id)] = nome
        self.extras_mandar[tostring(id)] = nome
    end
    for _, id in ipairs(opcoes.extras_mandar or {}) do self.extras_mandar[tostring(id)] = "Item " .. tostring(id) end
    -- Fusão: [id] = id do nível seguinte (o último nível de cada cadeia não funde mais).
    self.fusao_proximo, self.fusao_ids = {}, {}
    for _, cadeia in ipairs(opcoes.fusao or FUSAO[opcoes.instancia] or {}) do
        for i, id in ipairs(cadeia) do
            self.fusao_ids[tostring(id)] = true
            if cadeia[i + 1] then self.fusao_proximo[tostring(id)] = tostring(cadeia[i + 1]) end
        end
    end
    _G.correio_iniciar = function(o) return self:iniciar(o) end
    _G.correio_status = function() return self:status() end
    _G.correio_parar = function()
        self.fase = "parado"; self.motivo = "parado à mão"; self.pausa_ate = 0
        return "ok"
    end
    _G.correio_pausar = function(segundos) return self:pausar(segundos) end
    _G.correio_liberar = function() self.pausa_ate = 0; return "liberado" end
    _G.correio_estado = function() return self:estado() end
    _G.correio_mandar = function()
        if self.fase ~= "pronto" then return "não pronto: " .. self.fase end
        self.so_preparar = false
        self.fase = self:faseEnvio()
        -- 27/11: a paciência (MAX_SEM_PROGRESSO) começa agora, na vez da conta. Antes contava desde o
        -- fim do preparo, e a conta que esperou a fila em "pronto" desistia na 1ª carta ignorada
        -- (26/11: atos2 e MatheusBox em erro com 1 tentativa cada).
        self.ultimo_progresso = agora()
        self.falhas = 0
        self.proximo = 0
        self.fora_luta_desde = nil
        return "mandando"
    end
    return self
end

function Correio:iniciar(o)
    o = o or {}
    if self.fase ~= "parado" and self.fase ~= "concluido" and self.fase ~= "erro" then return "já rodando: " .. self.fase end
    _G.__correio_agendador_cycle = nil
    self.simular = o.simular ~= false
    if o.senha and o.senha ~= "" then self.senha = o.senha end
    self.so_preparar = o.preparar and true or false
    self.fase = self.senha and "destravar" or "vender1"
    self.inicio = agora()
    self.proximo = 0
    self.falhas = 0
    self.ultimo_progresso = agora()
    self.fora_luta_desde = nil
    self.tentativas = {}
    self.repasses = 0
    self.sobra, self.sobra_total = nil, nil
    self.motivo = nil
    self.diag, self.diag_ok = {}, false
    self.pendente = nil
    self.vendidos, self.enviados, self.retirados, self.plano, self.plano_ids, self.pulados = {}, {}, {}, {}, {}, nil
    self.estavel_desde, self.revisao = nil, nil
    self.rodadas_evento, self.retirou, self.evento_enviado, self.evento_feito = 0, false, false, {}
    self.arrumar_desde = nil
    self.coletadas, self.cartas_ok, self.recebidos, self.cartas_recebidas = {}, {}, {}, 0
    self.livres_antes, self.coleta_ciclos = nil, 0
    self.fila_cartas, self.lista_lida_em = nil, nil
    self.lista_falhas, self.lista_desistiu = 0, false
    self.fz, self.fundidos, self.fusao_final, self.fusao_planejada = nil, {}, false, false
    self.fusoes_falhas = {}
    self.fusao_pular, self.fusao_desistiu = {}, false
    self.captchas_respondidos, self.captchas_resolvidos, self.jogo_pediu_captcha = 0, 0, nil
    return "iniciado (" .. (self.simular and "simulação" or "valendo") .. ")"
end

-- Item da mochila que pode ser vendido / enviado?
function Correio:podeVender(item)
    if item.bag_type ~= 1 then return false end
    local nome = self.listas.vender[tostring(item.template_id)]
    if not nome then return false end
    local n = minusculo(nome)
    for _, proibido in ipairs(self.listas.proibido_vender) do
        if string.find(n, proibido, 1, true) then return false end
    end
    return true
end

-- ignorar_fusao: conta também os itens de fusão guardados para a última passada (relatório de sobra).
function Correio:podeMandar(item, ignorar_fusao)
    if item.bound then return false end
    if item.bag_type == 0 and item.place < 31 then return false end
    if item.bag_type ~= 0 and item.bag_type ~= 1 then return false end
    local id = tostring(item.template_id)
    if self.fusao_ids[id] and not self.fusao_final and not ignorar_fusao then return false end
    -- 08/12 (Tribo): manda tudo, menos as pérolas que são vendidas e o que o bot usa (nao_mandar).
    if self.listas.mandar_tudo then
        return self.listas.vender[id] == nil and not (self.listas.nao_mandar and self.listas.nao_mandar[id])
    end
    return (self.listas.mandar[id] or self.extras_mandar[id]) ~= nil
end

-- Depois de arrumar: funde (se a instância tiver fusão) e só então manda.
function Correio:faseEnvio()
    return next(self.fusao_ids) and "fundir" or "mandar"
end

function Correio:nome(item)
    local id = tostring(item.template_id)
    return self.listas.mandar[id] or self.listas.vender[id] or self.extras_mandar[id] or ("Item " .. id)
end

local function acharNaPosicao(bag, place)
    for _, item in ipairs(inventario()) do
        if item.bag_type == bag and item.place == place then return item end
    end
end

-- A mochila precisa estar confiável e parada há ESTAVEL segundos.
function Correio:mochilaEstavel()
    local st = player.state()
    if st.inventory_uncertain then self.estavel_desde = nil; return false end
    if st.inventory_revision ~= self.revisao then
        self.revisao = st.inventory_revision
        self.estavel_desde = agora()
        return false
    end
    return self.estavel_desde ~= nil and agora() - self.estavel_desde >= ESTAVEL
end

-- Confere o comando pendente: a posição mudou (sumiu ou mudou de item/quantidade) = feito.
-- Total de um ingrediente guardado no Caldeirão.
local function noCaldeirao(id)
    local total = 0
    for _, item in ipairs(inventario()) do
        if item.bag_type == CALDEIRAO and tostring(item.template_id) == id then total = total + item.count end
    end
    return total
end

local function itensMochila()
    local n = 0
    for _, item in ipairs(inventario()) do
        if item.bag_type == 1 then n = n + 1 end
    end
    return n
end

-- BEGIN_DIAGNOSTICO (30/11): o que o jogo respondeu a um comando sem confirmação. Só leitura.
local MAX_DIAG = 40          -- linhas "diag:" por execução
local MAX_MENSAGENS = 4      -- mensagens do servidor guardadas por comando
local NOME_ESTADO = {[0] = "não pronto", [1] = "pronto", [2] = "dono da sala"}

-- Chamado pelo script do farm com cada pacote do jogo, inclusive na pausa do correio.
function Correio:observar(packet)
    if packet.direction ~= "ServerToClient" then return end
    local campos = packet.fields
    if type(campos) ~= "table" then campos = {} end
    if packet.code == 94 then
        if campos.subcommand == 15 and type(campos.player_states) == "table" then
            self.estados_sala = campos.player_states
        elseif campos.subcommand == 0 then
            self.estados_sala = nil
        end
    elseif packet.code == 38 and type(campos.gold) == "number" then
        self.ouro_visto = campos.gold
    end
    local p = self.pendente
    if not p or (p.tipo ~= "mandar" and p.tipo ~= "vender") then return end
    p.pacotes = p.pacotes or {}
    local codigo = tostring(packet.code)
    p.pacotes[codigo] = (p.pacotes[codigo] or 0) + 1
    if packet.code == 3 and type(campos.message) == "string" then
        p.mensagens = p.mensagens or {}
        if #p.mensagens < MAX_MENSAGENS then
            p.mensagens[#p.mensagens + 1] = tostring(campos.kind) .. ":" .. string.sub(campos.message, 1, 160)
        end
        -- 02/12: se o jogo disser que há captcha e o bot não tiver a imagem, o relatório mostra.
        if string.find(string.lower(campos.message), "captcha", 1, true) then self.jogo_pediu_captcha = true end
    end
end

local function situacaoNaSala(estados)
    local sala = room.state()
    if not sala or not sala.id then return "fora de sala" end
    local eu = player.state().id
    for _, membro in ipairs(sala.players or {}) do
        if membro.id == eu and membro.place ~= nil then
            local estado = estados and estados[membro.place + 1]
            return "sala " .. tostring(sala.id) .. " lugar " .. tostring(membro.place) .. " "
                .. (NOME_ESTADO[estado] or ("estado " .. tostring(estado))) .. (sala.started and " (iniciada)" or "")
        end
    end
    return "sala " .. tostring(sala.id) .. " sem lugar"
end

-- Uma linha por falha; do que deu certo só a 1ª carta de cada execução, para comparar.
function Correio:diagnosticar(p, confirmado)
    if self.simular then return end
    if confirmado and (p.tipo ~= "mandar" or self.diag_ok) then return end
    if not confirmado and #(self.diag or {}) >= MAX_DIAG then return end
    local ok, linha = pcall(function()
        local recibo = "?"
        local oka, acao = pcall(function() return actions.get(p.acao) end)
        if oka and type(acao) == "table" then
            recibo = tostring(acao.status) .. ((acao.reason and acao.reason ~= "") and ("/" .. tostring(acao.reason)) or "")
        end
        local pacotes = {}
        for codigo, n in pairs(p.pacotes or {}) do pacotes[#pacotes + 1] = codigo .. "x" .. n end
        table.sort(pacotes)
        local oks, sala = pcall(situacaoNaSala, self.estados_sala)
        return string.format("%s %s %s em %.1fs; recibo=%s; mensagens=%s; pacotes=%s; %s; ouro=%s",
            confirmado and "ok" or "SEM CONFIRMAÇÃO", p.tipo, p.nome, agora() - p.em, recibo,
            p.mensagens and table.concat(p.mensagens, " | ") or "nenhuma",
            #pacotes > 0 and table.concat(pacotes, ",") or "nenhum",
            oks and sala or "sala ?", tostring(self.ouro_visto or "?"))
    end)
    if confirmado then self.diag_ok = true end
    self.diag = self.diag or {}
    self.diag[#self.diag + 1] = ok and linha or ("registro falhou: " .. tostring(linha))
end
-- END_DIAGNOSTICO

function Correio:conferirPendente()
    local p = self.pendente
    if p.tipo == "coletar" then
        local feitos = p.feitos or 0
        if player.state().inventory_revision ~= p.revisao then
            self.coletou = true
            self.proximo = 0            -- próxima carta já no tick seguinte
            self.pendente = nil
            self:progresso()
            -- Tipo 0 recebe tudo; tipo k recebe só o anexo da posição k (conta o próximo da lista).
            local recebidos = p.kind == 0 and p.anexos or {p.anexos[feitos + 1]}
            for _, a in ipairs(recebidos) do
                local nome = self:nome({template_id = a.template_id})
                self.recebidos[nome] = (self.recebidos[nome] or 0) + (a.count or 1)
            end
            if p.kind > 0 and feitos + 1 < #p.anexos and p.kind < ANEXOS_POR_CARTA then
                table.insert(self.fila_cartas, 1, {id = p.id, anexos = p.anexos, kind = p.kind + 1, feitos = feitos + 1})
                return
            end
            self.cartas_recebidas = self.cartas_recebidas + 1
            self.cartas_ok[tostring(p.id)] = true
        elseif agora() - p.em > ESPERA then
            self.pendente = nil
            -- Algumas cartas ignoram o tipo 0 ("todos") mas aceitam o tipo 1 (Olimpíadas, 22/11: Baú de
            -- Cartão do Bugou e pedras ficaram no correio). Tenta posição por posição antes de desistir.
            if p.kind < ANEXOS_POR_CARTA and self.fila_cartas then
                table.insert(self.fila_cartas, 1, {id = p.id, anexos = p.anexos, kind = p.kind + 1, feitos = feitos})
                self.proximo = 0
                return
            end
            if feitos > 0 then
                table.insert(self.historico, "carta " .. p.id .. ": " .. (#p.anexos - feitos) .. " anexo(s) não vieram")
                self.cartas_recebidas = self.cartas_recebidas + 1
                self.cartas_ok[tostring(p.id)] = true
                return
            end
            -- Nenhuma posição confirmou: provavelmente a mochila encheu. Esvazia (vender/mandar) e tenta
            -- de novo depois.
            table.insert(self.historico, "anexo sem confirmação: carta " .. p.id)
            self.fase = "vender1"
        end
        return
    end
    if p.tipo == "fusao" then return self:conferirFusao(p) end
    if p.tipo == "retirar" then
        if noCaldeirao(p.id) < p.antes then
            table.insert(self.retirados, p.nome .. " x" .. p.count)
            self.pendente = nil
            self:progresso()
            self.retirou, self.evento_enviado = true, false
            self.fase = "mandar"
        elseif agora() - p.em > ESPERA then
            -- Sem confirmação (ex.: mochila cheia): não insiste nesse item nesta rodada.
            table.insert(self.historico, "retirada sem confirmação: " .. p.nome .. " (mochila cheia?)")
            self.pendente = nil
            self.evento_feito[p.id] = true
            self.fase = "caldeirao"
        end
        return
    end
    local atual = acharNaPosicao(p.bag, p.place)
    if not atual or atual.template_id ~= p.template_id or atual.count ~= p.count then
        self:diagnosticar(p, true)
        table.insert(p.tipo == "vender" and self.vendidos or self.enviados, p.nome .. " x" .. p.count)
        if self.evento[tostring(p.template_id)] then self.evento_enviado = true end
        self.pendente = nil
        self:progresso()
        return
    end
    if agora() - p.em > ESPERA then
        self.pendente = nil
        self:diagnosticar(p, false)
        local chave = p.bag .. ":" .. p.place
        self.tentativas[chave] = (self.tentativas[chave] or 0) + 1
        if self.tentativas[chave] >= TENTATIVAS_ITEM then
            -- Insistiu nesse item: segue com os outros nesta passada (volta a tentar na próxima).
            self.pulados = self.pulados or {}
            self.pulados[chave] = true
            self.tentativas[chave] = 0
        end
        self:falhou("sem confirmação: " .. p.tipo .. " " .. p.nome)
    end
end

function Correio:proximoItem(filtro)
    local melhor
    for _, item in ipairs(inventario()) do
        if filtro(self, item) and not (self.pulados and self.pulados[item.bag_type .. ":" .. item.place]) then
            if not melhor or item.bag_type < melhor.bag_type or (item.bag_type == melhor.bag_type and item.place < melhor.place) then
                melhor = item
            end
        end
    end
    return melhor
end

function Correio:agir(tipo, item)
    local chave = item.bag_type .. ":" .. item.place
    if self.simular then
        -- Na simulação as pilhas iguais contam como uma carta só (é o que sobra depois de arrumar).
        local id = tostring(item.template_id)
        self.plano_ids = self.plano_ids or {}
        local k = tipo .. id
        if tipo == "mandar" and self.plano_ids[k] then
            self.plano[self.plano_ids[k]].count = self.plano[self.plano_ids[k]].count + item.count
        else
            table.insert(self.plano, {tipo = tipo, nome = self:nome(item), count = item.count})
            self.plano_ids[k] = #self.plano
        end
        self.pulados = self.pulados or {}
        self.pulados[chave] = true
        return
    end
    local ok, erro
    if tipo == "vender" then
        ok, erro = pcall(player.sell_item, {bag_type = item.bag_type, place = item.place, count = item.count})
    else
        local em = agora()
        if em < (self.proximo_envio or 0) then return end
        self.proximo_envio = em + INTERVALO_ENVIO
        ok, erro = pcall(player.send_mail, {nickname = self.destino, title = self:nome(item), content = "",
            bag_type = item.bag_type, place = item.place})
    end
    if not ok then
        self.pulados = self.pulados or {}
        self.pulados[chave] = true
        self:falhou("comando recusado: " .. tipo .. " " .. self:nome(item) .. " " .. tostring(erro and erro.message or erro))
        return
    end
    self.pendente = {tipo = tipo, bag = item.bag_type, place = item.place, template_id = item.template_id,
        count = item.count, nome = self:nome(item), em = agora(), acao = erro}
end

-- Luta em andamento (ou carregando)? Nada do correio acontece no meio de uma luta.
function Correio:emLuta()
    if type(fight) ~= "table" or type(fight.state) ~= "function" then return false end
    local ok, f = pcall(fight.state)
    if not ok or type(f) ~= "table" then return false end
    return f.phase == "active" or f.phase == "loading"
end

function Correio:ativo()
    return self.fase ~= "parado" and self.fase ~= "concluido" and self.fase ~= "erro"
end

-- Pausa o farm por alguns segundos (padrão 15 min, no máximo 90). Chamar de novo renova.
function Correio:pausar(segundos)
    segundos = tonumber(segundos) or PAUSA_PADRAO
    if segundos < 0 then segundos = 0 end
    if segundos > MAX_PAUSA then segundos = MAX_PAUSA end
    self.pausa_ate = agora() + segundos
    return "pausado"
end

-- O farm deve ficar parado agora? Nunca no meio de uma luta (ela termina normalmente).
function Correio:farmPausado()
    if self:emLuta() then return false end
    if self:ativo() and not self.simular then return true end
    return agora() < (self.pausa_ate or 0)
end

-- Resumo numa linha para o coordenador: fase, luta, farm pausado e contagens.
function Correio:estado()
    return string.format("fase=%s luta=%d pausado=%d vendidos=%d enviados=%d sobrou=%d%s",
        self.fase, self:emLuta() and 1 or 0, self:farmPausado() and 1 or 0,
        #(self.vendidos or {}), #(self.enviados or {}), self.sobra_total or 0, self.motivo and (" motivo=" .. self.motivo) or "")
end

-- 02/12: com o farm parado pelo correio ninguém resolvia o captcha do jogo (o farm só resolve quando
-- roda), e toda carta voltava com "Você tem um captcha pendente." (6 contas sem mandar nada). Agora o
-- correio resolve enquanto o farm está parado, com o mesmo leitor e as mesmas regras do farm: uma
-- resposta por imagem; depois de errar, o jogo manda imagem nova (revisão nova) e só então responde de novo.
local CAPTCHA_INTERVALO = 0.5   -- s entre consultas ao leitor enquanto ele não resolve

-- Comando que o jogo ignorou por causa do captcha: solta sem contar falha (volta a tentar depois).
function Correio:soltarPendentePeloCaptcha()
    local p = self.pendente
    if not p then return end
    if p.tipo == "mandar" or p.tipo == "vender" then
        local atual = acharNaPosicao(p.bag, p.place)
        if atual and atual.template_id == p.template_id and atual.count == p.count then
            self.pendente = nil
            table.insert(self.historico, "captcha pendente: " .. p.tipo .. " " .. p.nome .. " de novo depois")
        end
    else
        p.em = agora()
    end
end

-- true enquanto há captcha pendente com o farm parado: o correio não manda nada até resolver.
function Correio:captchaPendente()
    if type(captcha) ~= "table" or type(captcha.state) ~= "function" then return false end
    if not self:farmPausado() then self.cap = nil; return false end
    local ok, v = pcall(captcha.state)
    if not ok or type(v) ~= "table" or not v.required then
        if self.cap then
            self.cap = nil
            self.captchas_resolvidos = (self.captchas_resolvidos or 0) + 1
            if self:ativo() then self:progresso(); self.proximo = 0 end
        end
        return false
    end
    local c = self.cap
    if not c or c.revisao ~= v.revision then
        c = {revisao = v.revision, desde = (c and c.desde) or agora()}
        self.cap = c
    end
    self:soltarPendentePeloCaptcha()
    if self:ativo() and agora() - c.desde >= MAX_SEM_PROGRESSO then
        self.fase = "erro"
        self.motivo = "captcha pendente por " .. math.floor(MAX_SEM_PROGRESSO / 60) .. " min ("
            .. (c.problema or (v.known and "leitor sem resposta aceita" or "imagem do captcha não lida")) .. ")"
        self:anotarSobra()
        return true
    end
    if not v.known or c.problema then return true end
    if c.acao then
        local okr, r = pcall(actions.get, c.acao)
        if okr and type(r) == "table" then
            -- Os dois motivos querem dizer que a resposta não foi escrita: reenviar a mesma é seguro.
            local nao_escrita = r.reason == "stale_state" or r.reason == "packet_boundary_unavailable"
            if r.status == "rejected" and nao_escrita and (c.reenvios or 0) < 30 then
                c.reenvios = (c.reenvios or 0) + 1
                c.acao = nil
                c.tentar_em = agora() + CAPTCHA_INTERVALO
            elseif r.status == "uncertain" or r.status == "rejected" or r.status == "cancelled" then
                c.problema = "resposta do captcha " .. tostring(r.status) .. "/" .. tostring(r.reason)
                table.insert(self.historico, c.problema)
            end
        end
        return true -- respondida: espera o jogo tirar o captcha ou mandar outra imagem
    end
    if c.tentar_em and agora() < c.tentar_em then return true end
    local oks, s = pcall(captcha.solve)
    if not oks or type(s) ~= "table" or s.status ~= "solved" then
        c.tentar_em = agora() + CAPTCHA_INTERVALO
        return true
    end
    if s.revision ~= v.revision then return true end
    local oka, acao = pcall(captcha.answer, {revision = s.revision, text = s.text})
    if oka then
        c.acao = acao
        self.captchas_respondidos = (self.captchas_respondidos or 0) + 1
    else
        c.tentar_em = agora() + 2
    end
    return true
end

function Correio:tick()
    if self:captchaPendente() then return end
    if self.fase == "parado" or self.fase == "concluido" or self.fase == "erro" or self.fase == "pronto" then return end
    if agora() < self.proximo then return end
    self.proximo = agora() + INTERVALO
    if not player.state().id then return end
    if not self.simular then
        -- Esperando a luta acabar ou assentar não conta nos 5 min sem progresso (o Pintinho pode
        -- levar ~9 min para terminar a luta das 22h).
        if self:emLuta() then self.fora_luta_desde = nil; self.ultimo_progresso = agora(); return end
        -- Logo depois da luta (recompensas, volta à sala) o jogo ignora comandos: espera assentar.
        self.fora_luta_desde = self.fora_luta_desde or agora()
        if agora() - self.fora_luta_desde < ASSENTAR then self.ultimo_progresso = agora(); return end
    end

    if self.pendente then self:conferirPendente(); return end
    -- Na coleta não espera a mochila "parar": cada anexo já é confirmado pela revisão (mais rápido).
    if self.fase == "coletar" then
        if player.state().inventory_uncertain then return end
    elseif not self:mochilaEstavel() then
        return
    end

    if self.fase == "destravar" then
        if not self.simular then pcall(player.unlock_bag, {password = self.senha}) end
        self.fase = "vender1"
        self.proximo = agora() + 3
        return
    end

    if self.fase == "vender1" or self.fase == "vender2" then
        local item = self:proximoItem(Correio.podeVender)
        if item then self:agir("vender", item); return end
        self.pulados = nil
        self.fase = (self.fase == "vender1") and "arrumar" or "concluido"
        return
    end

    -- Arrumar a mochila junta as pilhas iguais (menos cartas = menos ouro). Usa o organizador do bot;
    -- se falhar, segue para o envio mesmo assim (só gasta mais cartas).
    if self.fase == "arrumar" then
        if self.simular then self.fase = self.so_preparar and "pronto" or self:faseEnvio(); return end
        self.arrumar_desde = self.arrumar_desde or agora()
        self.organizador = self.organizador or require("inventory").new()
        local ok, pronto, msg = pcall(self.organizador.step, self.organizador)
        if not ok then
            -- Recusado (ex.: luta começando): tenta de novo até MAX_ARRUMAR, depois segue sem arrumar.
            self.organizador = nil
            self.arrumar_erro = tostring(type(pronto) == "table" and pronto.message or pronto)
            pronto = false
        end
        if not pronto and agora() - self.arrumar_desde > MAX_ARRUMAR then
            table.insert(self.historico, "arrumar falhou: " .. tostring(self.arrumar_erro or "tempo esgotado"))
            pronto = true
        end
        if pronto then
            self.organizador = nil
            self.arrumar_desde = nil
            self.fase = self.so_preparar and "pronto" or self:faseEnvio()
        end
        return
    end

    if self.fase == "fundir" then
        if self:fundir() then self.fz = nil; self.fase = "mandar" end
        return
    end

    if self.fase == "mandar" then
        local item = self:proximoItem(Correio.podeMandar)
        if item then self:agir("mandar", item); return end
        -- Itens pulados (o jogo não confirmou): mais duas passadas antes de seguir.
        if not self.simular and self.pulados and next(self.pulados) and self.repasses < 2 then
            self.repasses = self.repasses + 1
            self.pulados = nil
            return
        end
        self.pulados = nil
        -- Retirou do Caldeirão e nada do evento foi enviado: o item veio com outro código ou Limitado. Para.
        if self.retirou and not self.evento_enviado then
            self.fase = "erro"
            self.motivo = "retirou do Caldeirão mas não achou o item na mochila para mandar"
            return
        end
        self.fase = "caldeirao"
        return
    end

    -- Evento: retira do Caldeirão até 999 por vez e volta para "mandar", até o Caldeirão esvaziar.
    if self.fase == "caldeirao" then
        for id, nome in pairs(self.evento) do
            local total = noCaldeirao(id)
            if total > 0 and not self.evento_feito[id] then
                if self.simular then
                    table.insert(self.plano, {tipo = "retirar do Caldeirão e mandar", nome = nome, count = total})
                    self.evento_feito[id] = true
                    return
                end
                self.rodadas_evento = self.rodadas_evento + 1
                if self.rodadas_evento > MAX_RODADAS_EVENTO then
                    table.insert(self.historico, "evento: limite de rodadas")
                    break
                end
                local n = math.min(total, MAX_RETIRADA)
                local ok, erro = pcall(player.cauldron_withdraw, {template_id = tonumber(id), count = n})
                if not ok then
                    table.insert(self.historico, "retirada recusada: " .. nome .. " " .. tostring(erro and erro.message or erro))
                    self.evento_feito[id] = true
                    return
                end
                self.pendente = {tipo = "retirar", id = id, nome = nome, count = n, antes = total, em = agora()}
                return
            end
        end
        self.fase = "coletar"
        return
    end

    -- Correio: recebe os anexos das cartas "Mochila cheia" até a mochila quase encher; aí volta a
    -- vender, arrumar e mandar, e repete até não sobrar carta.
    if self.fase == "coletar" then
        self:coletar()
    end
end

-- Itens da lista que ainda estão na mochila (o relatório mostra como "ficou na mochila").
function Correio:anotarSobra()
    if self.simular then return end
    local sobra, total = {}, 0
    for _, item in ipairs(inventario()) do
        if self:podeMandar(item, true) then
            local nome = self:nome(item)
            sobra[nome] = (sobra[nome] or 0) + item.count
            total = total + 1
        end
    end
    self.sobra, self.sobra_total = sobra, total
end

function Correio:terminar()
    -- Última passada: com o correio vazio, funde o que der e manda também os itens de fusão.
    if next(self.fusao_ids) and not self.fusao_final then
        self.fusao_final = true
        self.fase = "fundir"
        return
    end
    self.fase = "concluido"
    self.fim = agora()
    self:anotarSobra()
end

-- Lê a lista de cartas UMA vez e guarda só as "Mochila cheia" com anexo (id e anexos). Só pede de
-- novo quando essa fila acabar e depois de LISTA_INTERVALO (a lista do site fica em cache 30 s).
-- Pedir a lista a cada tick, com centenas de cartas, enchia a memória da máquina (21/11).
function Correio:lerLista()
    if self.lista_lida_em and agora() - self.lista_lida_em < LISTA_INTERVALO then return "espera" end
    if self.lista_desistiu then return "erro" end
    local ok, cartas, motivo = pcall(mail.list)
    if ok and motivo == "pending" then return "espera" end
    if not ok or (motivo and motivo ~= "") then
        -- Falha passageira (fakeddt1 e Santorini, 30/11): tenta de novo daqui a LISTA_INTERVALO. Na
        -- última, desiste de vez (a passada da fusão não pede de novo).
        self.lista_falhas = (self.lista_falhas or 0) + 1
        if self.lista_falhas < TENTATIVAS_LISTA then
            self.lista_lida_em = agora()
            return "espera"
        end
        self.lista_desistiu = true
        table.insert(self.historico, ok and ("lista de cartas indisponível: " .. tostring(motivo)) or "lista de cartas falhou")
        return "erro"
    end
    self.lista_falhas = 0
    local fila = {}
    for _, c in ipairs(cartas or {}) do
        if string.find(minusculo(c.title), TITULO_COLETA, 1, true) and c.attachments and #c.attachments > 0
            and not self.cartas_ok[tostring(c.id)] and (self.coletadas[tostring(c.id)] or 0) < 2 then
            local anexos = {}
            for _, a in ipairs(c.attachments) do anexos[#anexos + 1] = {template_id = a.template_id, count = a.count} end
            fila[#fila + 1] = {id = c.id, anexos = anexos}
        end
    end
    cartas = nil
    table.sort(fila, function(a, b) return a.id < b.id end)
    self.fila_cartas = fila
    self.lista_lida_em = agora()
    return "ok"
end

function Correio:coletar()
    if type(mail) ~= "table" or type(mail.list) ~= "function" then return self:terminar() end
    if not self.fila_cartas or #self.fila_cartas == 0 then
        -- Fila vazia: se recebeu algo, primeiro vende/arruma/manda (enquanto a lista do site expira).
        if self.coletou and not self.simular then
            self.coletou = false
            self.fila_cartas = nil
            self.fase = "vender1"
            return
        end
        local r = self:lerLista()
        if r == "espera" then return end
        if r == "erro" then return self:terminar() end
        if #self.fila_cartas == 0 then return self:terminar() end
    end
    if self.simular then
        local itens = 0
        for _, c in ipairs(self.fila_cartas) do
            for _, a in ipairs(c.anexos) do itens = itens + (a.count or 1) end
        end
        table.insert(self.plano, {tipo = "receber do correio", nome = #self.fila_cartas .. " cartas \"Mochila cheia\" (itens)", count = itens})
        self.fila_cartas = {}
        return self:terminar()
    end
    if self.cartas_recebidas >= MAX_CARTAS then
        self.fila_cartas = {}
        if self.coletou then self.coletou = false; self.fase = "vender1"; return end
        return self:terminar()
    end
    local livres = CAPACIDADE - itensMochila()
    local carta = self.fila_cartas[1]
    if livres - #carta.anexos < RESERVA then
        -- Mochila quase cheia: vende, arruma e manda antes de receber mais. Se o último ciclo não
        -- liberou espaço (só sobrou o que não vai à Coppelia), para para não ficar em círculo.
        if self.livres_antes and livres <= self.livres_antes then
            table.insert(self.historico, "mochila cheia de itens que ficam na conta; " .. #self.fila_cartas .. " cartas ficaram no correio")
            self.fila_cartas = {}
            return self:terminar()
        end
        self.livres_antes = livres
        self.coleta_ciclos = self.coleta_ciclos + 1
        self.coletou = false
        self.fase = "vender1"
        return
    end
    self.livres_antes = nil
    table.remove(self.fila_cartas, 1)
    if (carta.kind or 0) == 0 then self.coletadas[tostring(carta.id)] = (self.coletadas[tostring(carta.id)] or 0) + 1 end
    local revisao = player.state().inventory_revision
    local kind = carta.kind or 0
    local okc = pcall(player.get_mail_attachment, {mail_id = carta.id, kind = kind})
    if not okc then
        table.insert(self.historico, "receber anexo recusado: carta " .. carta.id)
        self.falhas = self.falhas + 1
        if self.falhas >= MAX_FALHAS then return self:terminar() end
        return
    end
    self.pendente = {tipo = "coletar", id = carta.id, anexos = carta.anexos, kind = kind, feitos = carta.feitos, revisao = revisao, em = agora()}
end

-- ---------------------------------------------------------------- fusão no Ferreiro
local function noFerreiro()
    local itens = {}
    for _, item in ipairs(inventario()) do
        if item.bag_type == FERREIRO then itens[#itens + 1] = item end
    end
    return itens
end

-- Quantos itens com esse código existem em todas as bolsas (o resultado da fusão pode aparecer no
-- Ferreiro ou direto na mochila).
local function totalDe(id)
    local n = 0
    for _, item in ipairs(inventario()) do
        if tostring(item.template_id) == id then n = n + item.count end
    end
    return n
end

-- Itens que podem entrar na fusão: na mochila (não equipados), não Limitados, um por posição.
function Correio:fundiveis(id)
    local lista = {}
    for _, item in ipairs(inventario()) do
        if tostring(item.template_id) == id and not item.bound and item.count == 1
            and (item.bag_type == 1 or (item.bag_type == 0 and item.place >= 31)) then
            lista[#lista + 1] = item
        end
    end
    table.sort(lista, function(a, b) return a.bag_type < b.bag_type or (a.bag_type == b.bag_type and a.place < b.place) end)
    return lista
end

-- Simulação: só calcula quantas fusões dariam, em cascata (+1 -> +2 -> +3...).
function Correio:planejarFusao()
    local qtd, ids = {}, {}
    for id in pairs(self.fusao_ids) do
        qtd[id] = #self:fundiveis(id)
        ids[#ids + 1] = id
    end
    table.sort(ids, function(a, b) return tonumber(a) < tonumber(b) end)
    for _, id in ipairs(ids) do
        local prox = self.fusao_proximo[id]
        local f = prox and math.floor(qtd[id] / 4) or 0
        if f > 0 then
            qtd[id] = qtd[id] - 4 * f
            qtd[prox] = qtd[prox] + f
            table.insert(self.plano, {tipo = "fundir 4 em 1", nome = self:nome({template_id = id}) .. " -> " .. self:nome({template_id = prox}), count = f})
        end
    end
end

function Correio:desistirFusao(texto)
    table.insert(self.historico, "fusão: " .. texto .. "; o resto vai sem fundir")
    self.fusao_desistiu = true
end

-- Um passo da fusão por tick. Devolve true quando não há mais nada a fundir (segue para "mandar").
function Correio:fundir()
    if self.simular then
        if not self.fusao_planejada then self:planejarFusao(); self.fusao_planejada = true end
        return true
    end
    if type(player.item_fusion) ~= "function" or type(player.move_goods) ~= "function"
        or type(player.fusion_preview) ~= "function" then
        return true
    end
    self.fz = self.fz or {etapa = "limpar", falhas = 0}
    local fz = self.fz

    -- Nada pode ficar esquecido no Ferreiro: devolve tudo à mochila (primeira posição livre).
    if fz.etapa == "limpar" or self.fusao_desistiu then
        local resto = noFerreiro()
        if #resto > 0 then
            local item = resto[1]
            return self:passoFusao("devolver " .. self:nome(item), player.move_goods, {from_bag = FERREIRO,
                from_place = item.place, to_bag = 0, to_place = -1, count = item.count, flag = false},
                function() return acharNaPosicao(FERREIRO, item.place) == nil end, "limpar")
        end
        if self.fusao_desistiu then return true end
        fz.etapa = "escolher"
    end

    if fz.etapa == "escolher" then
        if #self.fundidos + #(self.fusoes_falhas or {}) >= MAX_FUSOES then return true end
        -- Nível mais baixo primeiro: as +2 que saírem já entram na conta das +2.
        local melhor
        for id in pairs(self.fusao_proximo) do
            if not self.fusao_pular[id] and #self:fundiveis(id) >= 4 and (not melhor or tonumber(id) < tonumber(melhor)) then melhor = id end
        end
        if not melhor then return true end
        fz.de, fz.para, fz.k = melhor, self.fusao_proximo[melhor], 0
        fz.etapa = "por"
    end

    if fz.etapa == "por" then
        if fz.k < 4 then
            local espaco = fz.k + 1
            local item = self:fundiveis(fz.de)[1]
            if not item then fz.etapa = "limpar"; return false end
            return self:passoFusao("pôr " .. self:nome(item) .. " no Ferreiro", player.move_goods, {from_bag = item.bag_type,
                from_place = item.place, to_bag = FERREIRO, to_place = espaco, count = 1, flag = true},
                function()
                    local x = acharNaPosicao(FERREIRO, espaco)
                    return x ~= nil and tostring(x.template_id) == fz.de
                end, "por", function() fz.k = espaco end)
        end
        fz.etapa = "previa"
    end

    if fz.etapa == "previa" then
        local antes = (player.fusion_preview() or {}).revision or 0
        return self:passoFusao("prévia da fusão", player.item_fusion, {operation = 0},
            function() return ((player.fusion_preview() or {}).revision or 0) ~= antes end, "previa", function()
                local pv = player.fusion_preview() or {}
                local r = pv.results and pv.results[1]
                local chance = r and r.rate or 0
                if r and tostring(r.template_id) == fz.para and chance >= CHANCE_MINIMA and not pv.bound then
                    fz.etapa, fz.chance = "fundir", chance
                else
                    table.insert(self.historico, string.format("fusão de %s não feita: prévia %s %d%%%s",
                        self:nome({template_id = fz.de}), r and self:nome({template_id = r.template_id}) or "vazia", chance,
                        pv.bound and " Limitado" or ""))
                    self.fusao_pular[fz.de] = true
                    fz.etapa = "limpar"
                end
            end)
    end

    if fz.etapa == "fundir" then
        local antes = totalDe(fz.para)
        fz.vazio_em, fz.falhou = nil, false
        return self:passoFusao("fundir " .. self:nome({template_id = fz.de}), player.item_fusion, {operation = 1},
            function()
                for espaco = 1, 4 do
                    if acharNaPosicao(FERREIRO, espaco) then return false end
                end
                if totalDe(fz.para) > antes then return true end
                -- Ferreiro vazio sem o resultado: com chance abaixo de 100% é falha da fusão (não erro).
                if (fz.chance or 100) >= 100 then return false end
                fz.vazio_em = fz.vazio_em or agora()
                if agora() - fz.vazio_em < ESPERA_FALHA then return false end
                fz.falhou = true
                return true
            end, "fundir", function()
                local texto = "4 " .. self:nome({template_id = fz.de}) .. " -> 1 " .. self:nome({template_id = fz.para})
                if fz.falhou then
                    self.fusoes_falhas = self.fusoes_falhas or {}
                    table.insert(self.fusoes_falhas, string.format("%s (chance %d%%)", texto, fz.chance or 0))
                else
                    table.insert(self.fundidos, texto)
                end
                fz.etapa = "limpar"
            end)
    end
    return false
end

-- Manda um comando da fusão e deixa a confirmação para conferirFusao. Recusado ou sem confirmação:
-- volta a limpar; depois de MAX_FALHAS_FUSAO seguidas, desiste de fundir nesta rodada.
function Correio:passoFusao(texto, comando, args, confirmado, etapa, depois)
    local ok, erro = pcall(comando, args)
    if not ok then
        self.fz.falhas = self.fz.falhas + 1
        if self.fz.falhas >= MAX_FALHAS_FUSAO then
            self:desistirFusao("comando recusado (" .. texto .. ": " .. tostring(type(erro) == "table" and erro.message or erro) .. ")")
        end
        self.fz.etapa = "limpar"
        return false
    end
    self.pendente = {tipo = "fusao", texto = texto, confirmado = confirmado, depois = depois, etapa = etapa, em = agora()}
    return false
end

function Correio:conferirFusao(p)
    if p.confirmado() then
        self.pendente = nil
        self.fz.falhas = 0
        self:progresso()
        if p.depois then p.depois() end
        return
    end
    if agora() - p.em <= ESPERA then return end
    self.pendente = nil
    self.fz.falhas = self.fz.falhas + 1
    table.insert(self.historico, "fusão sem confirmação: " .. p.texto)
    if p.etapa == "fundir" then
        -- Fundiu sem aparecer o resultado (ou não fundiu): não arrisca outra fusão nesta rodada.
        self:desistirFusao("resultado não confirmado")
    elseif self.fz.falhas >= MAX_FALHAS_FUSAO then
        self:desistirFusao("sem confirmação do jogo")
    end
    self.fz.etapa = "limpar"
end

function Correio:status()
    local linhas = {
        "fase=" .. self.fase .. (self.simular and " (simulação)" or "") .. (self.motivo and (" motivo=" .. self.motivo) or ""),
        "vendidos=" .. #(self.vendidos or {}) .. " enviados=" .. #(self.enviados or {}),
    }
    for _, l in ipairs(self.plano or {}) do linhas[#linhas + 1] = "plano: " .. l.tipo .. " " .. l.nome .. " x" .. l.count end
    for _, l in ipairs(self.vendidos or {}) do linhas[#linhas + 1] = "vendido: " .. l end
    for _, l in ipairs(self.enviados or {}) do linhas[#linhas + 1] = "enviado: " .. l end
    for _, l in ipairs(self.retirados or {}) do linhas[#linhas + 1] = "retirado do Caldeirão: " .. l end
    for _, l in ipairs(self.fundidos or {}) do linhas[#linhas + 1] = "fundido: " .. l end
    for _, l in ipairs(self.fusoes_falhas or {}) do linhas[#linhas + 1] = "fusão falhou: " .. l end
    if (self.cartas_recebidas or 0) > 0 then linhas[#linhas + 1] = "cartas do correio recebidas: " .. self.cartas_recebidas end
    for nome, n in pairs(self.recebidos or {}) do linhas[#linhas + 1] = "recebido do correio: " .. nome .. " x" .. n end
    for nome, n in pairs(self.sobra or {}) do linhas[#linhas + 1] = "ficou na mochila: " .. nome .. " x" .. n end
    if (self.captchas_respondidos or 0) > 0 or self.jogo_pediu_captcha then
        linhas[#linhas + 1] = string.format("captcha: %d resposta(s), %d resolvido(s)%s", self.captchas_respondidos or 0,
            self.captchas_resolvidos or 0, self.jogo_pediu_captcha and "; o jogo avisou captcha pendente" or "")
    end
    for _, l in ipairs(self.historico or {}) do linhas[#linhas + 1] = "aviso: " .. l end
    for _, l in ipairs(self.diag or {}) do linhas[#linhas + 1] = "diag: " .. l end
    return table.concat(linhas, "\n")
end

return M
