"""Vitórias, derrotas e mortes por conta, para os painéis do PC (ver_paineis_correio.py). Só lê.

Derrotas: derrotas.jsonl da máquina (o bot anota a vida de cada conta em cada derrota).
Mortes, inclusive nas vitórias: vida das contas lida a cada 10 s durante a luta; no máximo 1 por conta em cada luta.
Uma morte nos últimos segundos da luta pode escapar.
"""
import re
from datetime import datetime

# Lua de leitura: "<id>:<vida>/<máxima>:<viva> ... | <luta> <mapa> <fase>"
LUA = ('local o={} local f=fight.state() for _,a in ipairs(fight.actors()) do if a.player_id then '
       'o[#o+1]=tostring(a.player_id)..":"..tostring(a.hp).."/"..tostring(a.max_hp)..":"..tostring(a.alive) end end '
       'return table.concat(o," ").." | "..tostring(f.generation).." "..tostring(f.map_id).." "..tostring(f.phase)')
# Últimas derrotas, só os campos usados: hora,personagem,mapa,vida,viva;...
DERROTAS = (r'tail -n 600 /data/painel/derrotas.jsonl 2>/dev/null | sed -n '
            r'"s/.*\"hora\": \"\([^\"]*\)\", \"personagem\": \"\([^\"]*\)\", \"nota\": \"[^ ]* mapa=\([^ ]*\) vida=\([^ ]*\) '
            r'viva=\([^ ]*\).*/\1,\2,\3,\4,\5/p" | tr "\n" ";"')
ESTAGIO = {"1161": 1, "1162": 2, "1163": 3, "1164": 4, "1165": 1, "1167": 2, "1168": 3, "1120": 1, "1121": 2}


def data(desde, agora):
    """'29/11 22:14' -> datetime (o passado mais próximo)."""
    try:
        d = datetime.strptime(f"{agora.year} {desde}", "%Y %d/%m %H:%M")
    except (TypeError, ValueError):
        return None
    return d.replace(year=agora.year - 1) if d > agora else d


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


def ler_derrotas(texto):
    lista = []
    for parte in texto.split(";"):
        campos = parte.strip().split(",")
        if len(campos) == 5:
            try:
                hora = datetime.fromisoformat(campos[0]).replace(tzinfo=None)
            except ValueError:
                continue
            lista.append({"hora": hora, "nome": campos[1], "mapa": campos[2], "vida": campos[3], "viva": campos[4] == "true"})
    return lista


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


def linhas_conta(nome, pid, lutas, perdidas, base, derrotas, mortes, vidas, agora):
    """Linhas do painel de uma conta. perdidas: derrotas do contador do painel desde a base (bots sem notas)."""
    inicio = data(base["desde"], agora)
    minhas = [d for d in derrotas if d["nome"] == nome and (inicio is None or d["hora"] >= inicio)]
    n = len(minhas) if derrotas else perdidas
    linhas = [f"Vitórias: {max(0, lutas - n)}   Derrotas: {n}" + (f" ({100 * n / lutas:.1f}%)".replace(".", ",") if lutas else "")]
    if minhas:
        morreu = sum(not d["viva"] for d in minhas)
        linhas.append(f"Nas derrotas: morreu {morreu}, ficou vivo {len(minhas) - morreu}")
    c = mortes.get(pid)
    if c:
        linhas.append(f"Mortes em luta (desde {c['desde']}): {c['mortes']} em {c['lutas']} lutas")
    agora_vida = (vidas or {}).get("contas", {}).get(pid)
    if agora_vida and vidas["fase"] == "active":
        vida, maxima, viva = agora_vida
        linhas.append(f"Agora: {'VIVO' if viva else 'MORTO'}  vida {max(0, vida)}/{maxima}  (estágio {ESTAGIO.get(vidas['mapa'], '?')})")
    else:
        linhas.append("Agora: fora de luta")
    return linhas


def linhas_total(nomes, contas, derrotas, agora):
    """Últimas 5 derrotas do grupo, com quem morreu."""
    inicios = [d for d in (data(c["desde"], agora) for c in contas.values()) if d]
    grupos = []
    for d in sorted((d for d in derrotas if d["nome"] in nomes and inicios and d["hora"] >= min(inicios)), key=lambda x: x["hora"]):
        if grupos and (d["hora"] - grupos[-1][0]["hora"]).total_seconds() <= 90 and d["nome"] not in [x["nome"] for x in grupos[-1]]:
            grupos[-1].append(d)
        else:
            grupos.append([d])
    if not grupos:
        return ["", "Derrotas anotadas: nenhuma"]
    linhas = ["", f"Derrotas anotadas: {len(grupos)}. Últimas:"]
    for g in grupos[-5:][::-1]:
        estagio = ESTAGIO.get(g[0]["mapa"], "?")
        linhas.append(f"{g[0]['hora']:%d/%m %H:%M} estágio {estagio}: "
                      + ", ".join(f"{d['nome']} {'vivo' if d['viva'] else 'MORREU'}" for d in g))
    return linhas
