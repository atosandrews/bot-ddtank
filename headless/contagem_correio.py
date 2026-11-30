"""Conferência do correio: guarda o que o painel contava quando o correio de cada conta concluiu e compara com
o relatório do bot (enviado, vendido, recebido da caixa de correio, fundido). Usado por ver_paineis_correio.py.
"""
import html
import re
from collections import Counter
from datetime import datetime, timedelta

OURO = "Moedas de ouro"
NOMES = {"item 1067212": "Baú das Nações"}   # sem nome no painel das máquinas


def noite_de(agora):
    """Data da noite do correio (a das 22h), também depois da meia-noite."""
    return (agora - timedelta(hours=12)).strftime("%Y-%m-%d")


def fechar(itens, lutas, base, agora):
    """O que o painel mostrava da conta neste momento."""
    valores = {NOMES.get(n, n): q - base["itens"].get(n, 0) for n, q in itens.items() if n != OURO}
    return {"hora": f"{agora:%H:%M}", "desde": base["desde"], "lutas": max(0, lutas - base["lutas"]),
            "itens": {n: q for n, q in valores.items() if q > 0}}


def ler_relatorio(partes, noite):
    """partes: {data: texto do relatório}. Soma as execuções desta noite (21:55 até 12:00 do dia seguinte)."""
    inicio = datetime.strptime(noite + " 21:55", "%Y-%m-%d %H:%M")
    fim = inicio + timedelta(hours=14, minutes=5)
    total = {"enviado": Counter(), "vendido": Counter(), "recebido": Counter(), "fundido": []}
    vistos = set()
    for data, texto in sorted(partes.items()):
        blocos = re.split(r"(?m)^(\d\d:\d\d:\d\d)\s*$", texto)
        for hora, corpo in zip(blocos[1::2], blocos[2::2]):
            quando = datetime.strptime(data + " " + hora, "%Y-%m-%d %H:%M:%S")
            chave = "\n".join(sorted(l.strip() for l in corpo.splitlines()))
            # O mesmo relatório anotado duas vezes não conta em dobro.
            if not inicio <= quando < fim or chave in vistos:
                continue
            vistos.add(chave)
            for linha in corpo.splitlines():
                m = re.match(r"(enviado|vendido|recebido do correio): (.+) x(\d+)$", linha.strip())
                if m:
                    total[m[1].split()[0]][m[2]] += int(m[3])
                elif linha.startswith("fundido: "):
                    total["fundido"].append(linha[9:].strip())
    return {k: (dict(v) if isinstance(v, Counter) else v) for k, v in total.items()}


def _fusao(textos):
    """'4 Soco do Capeta+1 -> 1 Soco do Capeta+2' -> saldo por item."""
    saldo = Counter()
    for t in textos:
        m = re.match(r"(\d+) (.+?) -> (\d+) (.+)$", t)
        if m:
            saldo[m[2]] -= int(m[1])
            saldo[m[4]] += int(m[3])
    return saldo


def _normal(nome):
    return re.sub(r"\s+\+", "+", nome).strip()


def comparar(contas):
    """contas: lista de fechamentos com relatório. Linhas (item, painel, caixa, fusão, enviado, vendido, diferença)."""
    cols = [Counter() for _ in range(5)]
    for c in contas:
        rel = c.get("relatorio") or {}
        for alvo, fonte in zip(cols, (c["itens"], rel.get("recebido", {}), _fusao(rel.get("fundido", [])),
                                      rel.get("enviado", {}), rel.get("vendido", {}))):
            for n, q in fonte.items():
                alvo[_normal(n)] += q
    linhas = []
    for n in sorted(set().union(*cols)):
        painel, caixa, fusao, enviado, vendido = (c[n] for c in cols)
        linhas.append((n, painel, caixa, fusao, enviado, vendido, enviado + vendido - painel - caixa - fusao))
    return linhas


def _tabela(linhas):
    corpo, soma = [], [0] * 6
    for n, *q in linhas:
        soma = [a + b for a, b in zip(soma, q)]
        classe = ' class="dif"' if q[5] else ""
        corpo.append(f"<tr{classe}><td>{html.escape(n)}</td>" + "".join(f"<td>{x or ''}</td>" for x in q) + "</tr>")
    total = "<tr class='t'><td>TOTAL</td>" + "".join(f"<td>{x}</td>" for x in soma) + "</tr>"
    return ("<table><tr><th>Item</th><th>Painel</th><th>Veio da caixa</th><th>Fusão</th><th>ENVIADO à Coppelia</th>"
            "<th>Vendido</th><th>Diferença</th></tr>" + total + "".join(corpo) + "</table>")


def pagina(noite, fechadas, esperadas):
    """fechadas: {bot: {conta: fechamento}}; esperadas: {bot: [contas]}."""
    todas = [c for contas in fechadas.values() for c in contas.values()]
    faltam = [f"{b} {n}" for b, nomes in esperadas.items() for n in nomes if n not in fechadas.get(b, {})]
    sem = [f"{b} {n}" for b, cs in fechadas.items() for n, c in cs.items() if not c.get("relatorio")]
    partes = [f"<h1>Conferência do correio de {noite[8:]}/{noite[5:7]}</h1>",
              f"<p>Contas fechadas: {len(todas)}. Ainda sem correio concluído: {html.escape(', '.join(faltam) or 'nenhuma')}."
              + (f" Relatório ainda não lido: {html.escape(', '.join(sem))}." if sem else "") + "</p>",
              "<p>A coluna ENVIADO à Coppelia é o que você deve achar nela. Diferença = enviado + vendido - painel - caixa - fusão.</p>",
              "<h2>Todos os bots</h2>", _tabela(comparar(todas))]
    for bot, contas in fechadas.items():
        partes += [f"<h2>{html.escape(bot)}: total</h2>", _tabela(comparar(contas.values()))]
        for nome, c in contas.items():
            partes += [f"<details><summary>{html.escape(nome)}: fechada às {c['hora']}, {c['lutas']} lutas desde {c['desde']}</summary>",
                       _tabela(comparar([c])), "</details>"]
    return """<!doctype html><html lang="pt-BR"><head><meta charset="utf-8"><meta http-equiv="refresh" content="30">
<title>Conferência do correio</title><style>
body{margin:0;padding:24px;background:#0d1117;color:#d7dde5;font:14px/1.5 "JetBrains Mono",Consolas,monospace}
h1{font-size:20px}h2{font-size:17px;margin:28px 0 8px}table{border-collapse:collapse}
td,th{border:1px solid #39424e;padding:3px 10px;text-align:right}td:first-child,th:first-child{text-align:left}
td:nth-child(5){color:#7ee787;font-weight:bold}tr.t td{background:#161d27}tr.dif td:last-child{color:#ffa657}
summary{cursor:pointer;margin:10px 0}</style></head><body>""" + "\n".join(partes) + "</body></html>"
