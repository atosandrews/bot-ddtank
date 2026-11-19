"""Regras do bot de correio por instância (usadas por classificar.py e gerar_listas.py)."""
import re, unicodedata

def norm(s):
    s = unicodedata.normalize("NFKD", s).encode("ascii", "ignore").decode().casefold()
    return re.sub(r"\s+", " ", s.replace("–", "-")).strip()

PEDRAS = r"pedra de (dragao verde|suzaku|tartaruga negra|tigre branco|fortalecimento) nivel \d+"
REGRAS = {
    "pintinho": {
        "vender": [r"perola de ataque - (bomba atomica|fatiga|ferida|gelo|golpe consecutivo|leopardo|perfurante|queimacao|selo)( nivel \d+)?",
                   r"perola de atributo - armadura( nivel \d+)?"],
        "mandar": [r"bau de cartao d[oa] (galinha gorda|galo de pescoco fino|ovos podres burrinhos|pintinho com casca)",
                   r"brocos elementares", r"cabelo de jarro", r"galinha cavaleira", r"galo cavaleiro", r"nv2 porcao de pratica",
                   PEDRAS, r"perola de atributo - dano( nivel \d+)?", r"ventos do sudeste da asia", r"pilula do espirito de luta"],
        "mandar_ids": {1067154},
        "nomes_ids": {1067154: "Selo de caixão"},
        "proibido_vender": ["dano"],
    },
    "formigueiro": {
        "vender": [r"perola de ataque - (algemas|assalto|bencao|ferida|gelo|golpe consecutivo|queimacao)( nivel \d+)?",
                   r"super perola de ataque - (algemas|assalto|bomba atomica|bencao|fatiga|ferida|gelo|golpe consecutivo|leopardo|perfurante|provocacao|queimacao|selo|roubo de vida)( nivel \d+)?",
                   r"perola de atributo - (defesa|sorte)( nivel \d+)?"],
        "mandar": [r"bau de cartao d[oa] (rainha do formigueiro|formigueiro magico azul|formigueiro magico vermelho)",
                   PEDRAS, r"pocao de exp nivel 2"],
        "mandar_ids": set(),
        "proibido_vender": ["dano", "armadura"],
    },
    "olimpiadas": {
        # Olimpíadas: só nível 2 (resposta do usuário em 19/11); outros níveis ficam na conta.
        "vender": [r"super perola de defesa - (absorcao|recuperacao) nivel 2",
                   r"super perola de ataque - (bomba atomica|fatiga|ferida|golpe consecutivo|queimacao|selo) nivel 2",
                   r"super perola de atributo - (agilidade|armadura|ataque|defesa|sorte) nivel 2",
                   r"perola de atributo - armadura nivel 2"],
        "mandar": [r"anel de chamas ?\+1", r"soco do capeta ?\+1",
                   r"bau de cartao do (bogu espectador|bugou boxeador|bugou esportista|bugou juiz|treinador bugou)",
                   r"bugou azul-agua", r"bugou mistico", r"bugou das profundezas do mar", r"dom de anjo", r"escudo de bugou",
                   r"jardim dos bugous", r"leitao rosa", r"linda plebeia", r"lolita", r"majestade", r"mascote fofinho",
                   r"memorias da infancia", r"nv2 porcao de pratica", r"pocao de exp nivel 2", r"principe nobre",
                   PEDRAS, r"(super )?perola de atributo - dano( nivel \d+)?"],
        "mandar_ids": set(),
        "proibido_vender": ["dano"],
    },
}

