"""Lista de cartas indisponível (fakeddt1 e Santorini, 30/11): tenta até 3 vezes, com 35 s entre elas.

Uso: python -I aplicar_lista.py <correio de origem.lua> <destino.lua>
Partir sempre do /app/lua/correio.lua que está no Fly (vale para as duas versões: com e sem fusão).
Só grava o destino se todos os pontos de encaixe forem únicos.
"""
import sys
from pathlib import Path

TROCAS = [
    ("local ANEXOS_POR_CARTA = 5 ",
     "local TENTATIVAS_LISTA = 3   -- 30/11: lista indisponível (request_failed): pede de novo antes de desistir\n"
     "local ANEXOS_POR_CARTA = 5 "),
    ("    self.fila_cartas, self.lista_lida_em = nil, nil\n",
     "    self.fila_cartas, self.lista_lida_em = nil, nil\n"
     "    self.lista_falhas, self.lista_desistiu = 0, false\n"),
    ('''    local ok, cartas, motivo = pcall(mail.list)
    if not ok then
        table.insert(self.historico, "lista de cartas falhou")
        return "erro"
    end
    if motivo == "pending" then return "espera" end
    if motivo and motivo ~= "" then
        table.insert(self.historico, "lista de cartas indisponível: " .. tostring(motivo))
        return "erro"
    end
''', '''    if self.lista_desistiu then return "erro" end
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
'''),
]

texto = Path(sys.argv[1]).read_bytes().decode("utf-8").replace("\r\n", "\n")
for antes, depois in TROCAS:
    if texto.count(antes) != 1:
        raise SystemExit("ponto de encaixe não é único (%d): %s" % (texto.count(antes), antes[:60]))
    texto = texto.replace(antes, depois)
Path(sys.argv[2]).write_bytes(texto.encode("utf-8"))
