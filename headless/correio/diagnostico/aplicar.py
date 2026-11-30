"""Acrescenta ao correio um registro do que o jogo respondeu a cada comando sem confirmação.

30/11: às vezes o jogo ignora as cartas das convidadas e o bot não guarda a resposta do servidor.
O registro só lê: não muda o que é vendido, mandado ou fundido, nem os intervalos e as tentativas.
Sai em linhas "diag:" no fim do relatório do volume (/data/correio-relatorios), não no log do Fly.

Uso: python -I aplicar.py <correio|grupo> <origem.lua> <destino.lua>
  correio: /app/lua/correio.lua (vale para as duas versões em uso: com e sem fusão)
  grupo:   /secret/pintinho-forte.lua, formigueiro-grupo.lua ou olimpiadas-forte.lua
Partir sempre do arquivo que está no Fly. Só grava o destino se todos os pontos de encaixe forem únicos.
"""
import sys
from pathlib import Path

REGISTRO = r'''-- BEGIN_DIAGNOSTICO (30/11): o que o jogo respondeu a um comando sem confirmação. Só leitura.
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

'''

# (âncora, texto novo no lugar dela)
A_CONFERIR = "function Correio:conferirPendente()\n"
A_CONFIRMADO = '        table.insert(p.tipo == "vender" and self.vendidos or self.enviados, p.nome .. " x" .. p.count)\n'
A_FALHA = '        local chave = p.bag .. ":" .. p.place\n'
A_PENDENTE = "        count = item.count, nome = self:nome(item), em = agora()}\n"
A_INICIAR = "    self.motivo = nil\n"
A_STATUS = r'    return table.concat(linhas, "\n")' + "\n"
A_PACOTE = "        anotar_carteira(packet)\n"

CORREIO = [
    (A_CONFERIR, REGISTRO + A_CONFERIR),
    (A_CONFIRMADO, "        self:diagnosticar(p, true)\n" + A_CONFIRMADO),
    (A_FALHA, "        self:diagnosticar(p, false)\n" + A_FALHA),
    (A_PENDENTE, "        count = item.count, nome = self:nome(item), em = agora(), acao = erro}\n"),
    (A_INICIAR, A_INICIAR + "    self.diag, self.diag_ok = {}, false\n"),
    (A_STATUS, '    for _, l in ipairs(self.diag or {}) do linhas[#linhas + 1] = "diag: " .. l end\n' + A_STATUS),
]
GRUPO = [
    (A_PACOTE, A_PACOTE + "        -- 30/11: registro da resposta do jogo no correio; só lê, e erro nele não derruba o farm.\n"
                          "        if correio and correio.observar then pcall(correio.observar, correio, packet) end\n"),
]


def aplicar(tipo, texto):
    if "BEGIN_DIAGNOSTICO" in texto or "correio.observar" in texto:
        raise ValueError("o registro já está aplicado")
    if "\r" in texto:
        raise ValueError("o arquivo tem CRLF; use o que está no Fly")
    for ancora, novo in {"correio": CORREIO, "grupo": GRUPO}[tipo]:
        if texto.count(ancora) != 1:
            raise ValueError("ponto de encaixe ausente ou repetido: " + ancora.strip())
        texto = texto.replace(ancora, novo)
    return texto


def main(argv):
    if len(argv) != 3 or argv[0] not in ("correio", "grupo"):
        raise SystemExit(__doc__)
    texto = aplicar(argv[0], Path(argv[1]).read_bytes().decode("utf-8"))
    Path(argv[2]).write_bytes(texto.encode("utf-8"))
    print("ok")


if __name__ == "__main__":
    main(sys.argv[1:])
