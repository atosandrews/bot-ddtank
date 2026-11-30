"""Vida atual e mortes por conta, para os painéis do PC (ver_paineis_correio.py). Só lê.

A vida das contas é lida a cada 10 s durante a luta; conta no máximo 1 morte por conta em cada luta, também nas
lutas vencidas. Uma morte nos últimos segundos da luta pode escapar.
"""
import re

# Lua de leitura: "<id>:<vida>/<máxima>:<viva> ... | <luta> <mapa> <fase>"
LUA = ('local o={} local f=fight.state() for _,a in ipairs(fight.actors()) do if a.player_id then '
       'o[#o+1]=tostring(a.player_id)..":"..tostring(a.hp).."/"..tostring(a.max_hp)..":"..tostring(a.alive) end end '
       'return table.concat(o," ").." | "..tostring(f.generation).." "..tostring(f.map_id).." "..tostring(f.phase)')
ESTAGIO = {"1161": 1, "1162": 2, "1163": 3, "1164": 4, "1165": 1, "1167": 2, "1168": 3, "1120": 1, "1121": 2}


def ler_vidas(linha):
    """Resposta do control -> {'luta','mapa','fase','contas': {id: (vida, máxima, viva)}} ou None."""
    m = re.search(r'"value":"([^"|]*)\| (\S+) (\S+) (\S+?)"', linha)
    if not m:
        return None
    contas = {}
    for pid, vida, maxima, viva in re.findall(r"(\d+):(-?[\w.]+)/(-?[\w.]+):(\w+)", m[1]):
        try:
            contas[pid] = (int(float(vida)), int(float(maxima)), viva != "false" and float(vida) > 0)
        except ValueError:
            continue
    return {"luta": m[2], "mapa": m[3], "fase": m[4], "contas": contas}


def acompanhar(mortes, vidas, agora):
    """Atualiza {id: {'desde','lutas','mortes','luta','morto'}} com uma leitura. Só conta luta ativa."""
    if not vidas or vidas["fase"] != "active":
        return
    for pid, (_, _, viva) in vidas["contas"].items():
        c = mortes.setdefault(pid, {"desde": f"{agora:%d/%m %H:%M}", "lutas": 0, "mortes": 0, "luta": None, "morto": False})
        if c["luta"] != vidas["luta"]:
            c.update(luta=vidas["luta"], lutas=c["lutas"] + 1, morto=False)
        if not viva and not c["morto"]:
            c.update(morto=True, mortes=c["mortes"] + 1)


def linhas_conta(pid, mortes, vidas):
    """Linhas do painel de uma conta: vida de agora e mortes em luta."""
    linhas = []
    atual = (vidas or {}).get("contas", {}).get(pid)
    if atual and vidas["fase"] == "active":
        vida, maxima, viva = atual
        linhas.append(f"Agora: {'VIVO' if viva else 'MORTO'}  vida {max(0, vida)}/{maxima}  (estágio {ESTAGIO.get(vidas['mapa'], '?')})")
    else:
        linhas.append("Agora: fora de luta")
    c = mortes.get(pid)
    if c:
        linhas.append(f"Morreu em {c['mortes']} de {c['lutas']} lutas (desde {c['desde']})")
    return linhas
