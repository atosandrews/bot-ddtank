"""Regras do bot de correio por instância (usadas por classificar.py e gerar_listas.py)."""
import re, unicodedata

def norm(s):
    s = unicodedata.normalize("NFKD", s).encode("ascii", "ignore").decode().casefold()
    return re.sub(r"\s+", " ", s.replace("–", "-")).strip()

# Toda pérola de combate (comum e Super) de ataque, atributo e defesa, qualquer nível, inclusive "aleatória".
PEROLAS = r"(super )?perola de (ataque|atributo|defesa) ?- ?.+"
# Pacotes de pérola (não inclui os pacotes de "atualização").
PACOTES_PEROLA = r"pacotes? de perolas? (de ataque|de atributos|de defesa|exorbitante|da sabedoria inspiradora)"
PEDRAS = r"pedra de (dragao verde|suzaku|tartaruga negra|tigre branco|fortalecimento) nivel \d+"
# 30/11: item de evento, dropado nos 3 bots (no painel aparecia como "item 1067212").
BAU_NACOES = {1067212: "Baú das Nações"}
# 04/12: itens de evento pedidos pelo usuário (IDs pelo painel: 1067226 cai nos dois bots, 1067230 só no Formigueiro).
ORBE = {1067226: "Orbe Calavera Con Sombrero"}
MACA = {1067230: "Maçã verde"}
# 07/12: itens do evento da Loja do Diamante (nomes ainda fora da base; um deles deve ser o Diamante Bruto)
# e Pepita de ouro (os dois IDs), pedidos pelo usuário no Formigueiro e no Pintinho.
EVENTO_DIAMANTE = {1067240: "Item do evento 1067240", 1067241: "Item do evento 1067241",
                   1067242: "Item do evento 1067242", 1067243: "Item do evento 1067243"}
PEPITA = {332104: "Pepita de ouro", 336104: "Pepita de ouro"}
REGRAS = {
    "pintinho": {
        # 19/11: vende toda pérola menos Dano (as de Dano vão à Coppelia).
        "vender": [PEROLAS],
        "mandar": [r"bau de cartao d[oa] (galinha gorda|galo de pescoco fino|ovos podres burrinhos|pintinho com casca)",
                   r"brocos elementares", r"cabelo de jarro", r"galinha cavaleira", r"galo cavaleiro", r"nv2 porcao de pratica",
                   r"pequena bola amarela", PEDRAS, r"perola de atributo - dano( nivel \d+)?", r"ventos do sudeste da asia", r"pilula do espirito de luta"],
        "mandar_ids": {1067154, *BAU_NACOES, *ORBE, *EVENTO_DIAMANTE, *PEPITA},
        "nomes_ids": {1067154: "Selo de caixão", **BAU_NACOES, **ORBE, **EVENTO_DIAMANTE, **PEPITA},
        "proibido_vender": ["atributo - dano"],
    },
    "formigueiro": {
        # 19/11: vende toda pérola e pacote de pérola, menos Dano e Armadura (Redução de dano é vendida).
        "vender": [PEROLAS, PACOTES_PEROLA],
        "mandar": [r"bau de cartao d[oa] (rainha do formigueiro|formigueiro magico azul|formigueiro magico vermelho)",
                   PEDRAS, r"pocao de exp nivel 2",
                   # 19/11: Super Pérola de atributo Dano e Armadura nível 1 vão à Coppelia; os outros níveis ficam.
                   r"super perola de atributo - (dano|armadura) nivel 1"],
        "mandar_ids": {*BAU_NACOES, *ORBE, *MACA, *EVENTO_DIAMANTE, *PEPITA},
        "nomes_ids": {**BAU_NACOES, **ORBE, **MACA, **EVENTO_DIAMANTE, **PEPITA},
        "proibido_vender": ["atributo - dano", "atributo - armadura"],
    },
    "olimpiadas": {
        # 19/11: vende toda pérola, qualquer nível, menos Dano (as de Dano vão à Coppelia).
        "vender": [PEROLAS],
        "mandar": [r"anel de chamas ?\+[1-6]", r"soco do capeta ?\+[1-6]",
                   r"bau de cartao do (bogu espectador|bugou boxeador|bugou esportista|bugou juiz|treinador bugou)",
                   r"bugou azul-agua", r"bugou mistico", r"bugou das profundezas do mar", r"dom de anjo", r"escudo de bugou",
                   r"jardim dos bugous", r"leitao rosa", r"linda plebeia", r"lolita", r"majestade", r"mascote fofinho",
                   r"memorias da infancia", r"nv2 porcao de pratica", r"pocao de exp nivel 2", r"principe nobre", r"verdadeiro rei",
                   PEDRAS, r"(super )?perola de atributo - dano( nivel \d+)?"],
        # 07/12: Pepita de ouro também vai à Coppelia se cair (pedido do usuário).
        "mandar_ids": {*BAU_NACOES, *PEPITA},
        "nomes_ids": {**BAU_NACOES, **PEPITA},
        "proibido_vender": ["atributo - dano"],
    },
    # 08/12 (pedido do usuário): na Tribo Piatan vai TUDO à Coppelia (bolsa de itens e equipamentos não
    # equipados, Ilimitados), menos as pérolas, que são vendidas. Exceções: pérolas de atributo - Dano (qualquer
    # nível, comum e Super) e a Super Pérola de atributo - Armadura nível 4 vão à Coppelia. Olhar Furioso
    # existe masculino e feminino (62792, 62793): os dois vão. Ouro, equipados e Limitados ficam.
    "tribo": {
        "vender": [PEROLAS],
        "mandar": [r"(super )?perola de atributo - dano( nivel \d+)?", r"super perola de atributo - armadura nivel 4",
                   # 08/12 (pedido do usuário): itens raros que podem cair na Tribo e ainda não apareceram no painel.
                   # Já iriam pela regra "tudo"; ficam com nome para o relatório e para não haver dúvida.
                   r"super - fogo de zeus", r"verdadeiro - dom de anjo", r"super ?- ?dom de anjo",
                   r"pacote do verdadeiro-dom de anjo", r"frag\. ?(elem|avanc)\.? .*dom de anjo",
                   r"frag\.verda\. (elem|avanc)\. .*", r".*tribo (de )?piatan.*", r"pedra de potencial .*",
                   r"pedra de fortalecimento nivel \d+", r"pocao de exp nivel \d+", r"nv\d porcao de pratica"],
        "mandar_tudo": True,
        "nao_vender_ids": {313412},          # Super Pérola de atributo - Armadura nível 4
        "nao_mandar_ids": {10016},           # Voar (o bot usa na luta, se um dia estiver na mochila)
        # Nomes para o relatório dos itens que já apareceram nas mochilas da Tribo (o resto sai como "Item <id>").
        # 08/12: Germine verde 3 estrelas (35130301 e 35130304), pedido do usuário.
        "mandar_ids": {20108, 20109, 20110, 20111, 20112, 11035, 11036, 11037, 11041, 11042, 11024, 11629, 11630,
                       11631, 201567, 40003, 11904, 100100, 11917, 11163, 334105, 201084, 9224, 8214, 62792, 62793,
                       35130301, 35130304, 13496, 13497, 13498, 13499, 13500, 13529, 13530, *BAU_NACOES, *ORBE, *MACA,
                       *EVENTO_DIAMANTE, *PEPITA},
        "nomes_ids": {**BAU_NACOES, **ORBE, **MACA, **EVENTO_DIAMANTE, **PEPITA},
        "proibido_vender": ["atributo - dano"],
    },
}
