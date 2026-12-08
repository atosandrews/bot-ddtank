"""Análise pós-correio POR BOT (08/12/2026, pedido do usuário): tudo o que cada bot vendeu, enviou à
Coppelia, recebeu do correio e deixou na mochila, somando as contas do bot. Gera uma página HTML com tabelas.

Fonte: os relatórios que remoto.py grava em cada bot, /data/correio-relatorios/<data>/<conta>.txt
(um bloco por passada; as novas tentativas depois da meia-noite caem na pasta do dia seguinte).
Só lê arquivos por `fly ssh console`; não fala com o relay nem com o jogo.

Uso: python -I analise_correio.py [AAAA-MM-DD] [--saida arquivo.html]
     (sem data: o correio da noite anterior se for antes do meio-dia, senão o de hoje)
"""
import argparse
import collections
import datetime
import html
import json
import os
import re
import subprocess
import sys
from pathlib import Path

AQUI = Path(__file__).resolve().parent
FLY = os.environ.get("FLYCTL", str(Path.home() / ".fly" / "bin" / "flyctl.exe"))
NOMES_BOT = {"ddbot-tribo-piatan": "Tribo Piatan", "ddbot-formigueiro": "Formigueiro",
             "ddbot-formigueiro2": "Formigueiro 2", "ddbot-olimpiadas": "Olimpíadas", "ddbot-pintinho": "Pintinho"}


def bots():
    """Ordem e contas da rodada, lidas do coordenador (sem executar nada dele)."""
    texto = (AQUI / "coordenador" / "coordenador.py").read_text(encoding="utf-8")
    bloco = texto[texto.index("BOTS = ["):texto.index("\n]\n", texto.index("BOTS = ["))]
    return [(app, [int(x) for x in re.findall(r"\d+", contas)])
            for app, contas in re.findall(r'\("([\w-]+)", \[([\d, ]+)\]\)', bloco)]


def nomes_itens():
    try:
        return json.loads((AQUI.parent / "nomes-itens.json").read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}


def baixar(app, datas):
    """Texto de todos os relatórios das datas, com uma linha '@@@ data conta' antes de cada arquivo."""
    laco = " ".join(datas)
    comando = ("sh -c 'for d in %s; do for f in /data/correio-relatorios/$d/*.txt; do [ -f \"$f\" ] || continue; "
               "echo \"@@@ $d $(basename $f .txt)\"; cat \"$f\"; done; done'" % laco)
    r = subprocess.run([FLY, "ssh", "console", "-a", app, "-C", comando], capture_output=True, text=True,
                       encoding="utf-8", errors="replace", timeout=180, stdin=subprocess.DEVNULL,
                       env={**os.environ, "MSYS_NO_PATHCONV": "1"})
    if r.returncode != 0 and "@@@" not in r.stdout:
        return None
    return r.stdout


ITEM = re.compile(r"^(?P<nome>.*?) x(?P<n>\d+)$")


def blocos(texto, data, proxima):
    """[(data, conta, hora, [linhas])] das passadas da rodada (dia D, e dia D+1 antes do meio-dia)."""
    saida, atual = [], None
    for linha in texto.splitlines():
        linha = linha.rstrip("\r")
        if linha.startswith("@@@ "):
            _, d, conta = linha.split()
            atual = (d, conta)
            continue
        if atual is None:
            continue
        if re.fullmatch(r"\d\d:\d\d:\d\d", linha):
            saida.append((atual[0], atual[1], linha, []))
        elif saida and saida[-1][1] == atual[1] and linha.strip():
            saida[-1][3].append(linha)
    return [b for b in saida if b[0] == data or (b[0] == proxima and b[2] < "12:00:00")]


CATEGORIAS = [
    ("Baús de Cartão", r"ba[uú] de cart[aã]o|ba[uú] de cart"),
    ("Pérolas", r"p[eé]rola"),
    ("Pedras", r"^pedra "),
    ("Armas e equipamentos", r"\+\d|dom de anjo|fogo de zeus|olhar furioso|pulseira|germine|anel|soco|escudo"),
    ("Eventos", r"evento|orbe|ma[cç][aã] verde|pepita|na[cç][oõ]es|besouro|ab[oó]bora|selo de caix"),
    ("Consumíveis e materiais", r"po[cç][aã]o|por[cç][aã]o|p[ií]lula|ess[eê]ncia|erva|ra[cç][aã]o|brocos|frag|t[ií]tulo"),
]


def categoria(nome):
    n = nome.lower()
    for titulo, padrao in CATEGORIAS:
        if re.search(padrao, n):
            return titulo
    return "Outros"


class Bot:
    def __init__(self, app, contas):
        self.app, self.contas = app, contas
        self.vendido, self.enviado, self.cartas = collections.Counter(), collections.Counter(), collections.Counter()
        self.recebido, self.retirado, self.sobrou = collections.Counter(), collections.Counter(), collections.Counter()
        self.fundido, self.avisos = collections.Counter(), collections.Counter()
        self.cartas_recebidas, self.passadas = 0, 0
        self.fases, self.horas, self.erro_leitura = {}, [], False

    def somar(self, conta, hora, linhas, nomes):
        self.passadas += 1
        self.horas.append(hora)
        sobra = collections.Counter()
        for l in linhas:
            if l.startswith("fase="):
                self.fases[conta] = l.split()[0][5:]
                continue
            rotulo, _, resto = l.partition(": ")
            m = ITEM.match(resto.strip())
            nome, n = (m.group("nome"), int(m.group("n"))) if m else (resto.strip(), 1)
            achado = re.fullmatch(r"Item (\d+)", nome)
            if achado and nomes.get(achado.group(1)):
                nome = f"{nomes[achado.group(1)]} ({achado.group(1)})"
            if rotulo == "vendido":
                self.vendido[nome] += n
            elif rotulo == "enviado":
                self.enviado[nome] += n
                self.cartas[nome] += 1
            elif rotulo == "recebido do correio":
                self.recebido[nome] += n
            elif rotulo == "retirado do Caldeirão":
                self.retirado[nome] += n
            elif rotulo == "fundido":
                self.fundido[resto.strip()] += 1
            elif rotulo == "ficou na mochila":
                sobra[nome] += n
            elif rotulo == "cartas do correio recebidas":
                self.cartas_recebidas += int(resto) if resto.strip().isdigit() else 0
            elif rotulo == "aviso":
                self.avisos[re.sub(r"\d+", "N", resto.strip())[:120]] += 1
        # O que ficou na mochila vale o da ÚLTIMA passada da conta (as novas tentativas mandam o resto).
        self.sobra_por_conta = getattr(self, "sobra_por_conta", {})
        self.sobra_por_conta[conta] = sobra

    def fechar(self):
        for sobra in getattr(self, "sobra_por_conta", {}).values():
            self.sobrou.update(sobra)


def esc(x):
    return html.escape(str(x))


def fmt(n):
    return f"{n:,}".replace(",", ".")


def tabela_itens(titulo, contagem, cartas=None, vazio="Nada."):
    if not contagem:
        return f"<h4>{esc(titulo)}</h4><p class=vazio>{esc(vazio)}</p>"
    grupos = collections.defaultdict(list)
    for nome, n in contagem.items():
        grupos[categoria(nome)].append((nome, n))
    partes = [f"<h4>{esc(titulo)} — {fmt(sum(contagem.values()))} unidade(s)"
              + (f", {fmt(sum(cartas.values()))} carta(s)" if cartas else "") + "</h4>"]
    cab = "<tr><th>Item</th><th class=n>Quantidade</th>" + ("<th class=n>Cartas</th>" if cartas else "") + "</tr>"
    partes.append("<table>" + cab)
    ordem = [c for c, _ in CATEGORIAS] + ["Outros"]
    for cat in sorted(grupos, key=ordem.index):
        itens = sorted(grupos[cat], key=lambda x: (-x[1], x[0]))
        soma = sum(n for _, n in itens)
        partes.append(f"<tr class=cat><td>{esc(cat)}</td><td class=n>{fmt(soma)}</td>"
                      + (f"<td class=n>{fmt(sum(cartas[i] for i, _ in itens))}</td>" if cartas else "") + "</tr>")
        for nome, n in itens:
            partes.append(f"<tr><td>{esc(nome)}</td><td class=n>{fmt(n)}</td>"
                          + (f"<td class=n>{fmt(cartas[nome])}</td>" if cartas else "") + "</tr>")
    partes.append("</table>")
    return "\n".join(partes)


CSS = """
:root{color-scheme:light dark;--fundo:#fff;--texto:#1d1d1f;--suave:#6b6b70;--linha:#e3e3e8;--cat:#f3f3f6;--ok:#1b7f3b;--ruim:#b3261e;--aviso:#9a6700}
@media (prefers-color-scheme:dark){:root{--fundo:#161618;--texto:#ececf0;--suave:#a0a0a8;--linha:#2f2f35;--cat:#212126;--ok:#6fd08c;--ruim:#ff8a80;--aviso:#e3b341}}
body{background:var(--fundo);color:var(--texto);font:15px/1.45 system-ui,-apple-system,Segoe UI,sans-serif;max-width:1100px;margin:24px auto;padding:0 16px}
h1{font-size:24px;margin:0 0 4px}h2{font-size:20px;margin:36px 0 8px;border-bottom:2px solid var(--linha);padding-bottom:4px}
h3{font-size:17px;margin:20px 0 6px}h4{font-size:15px;margin:18px 0 6px}
.sub,.vazio{color:var(--suave)}table{border-collapse:collapse;width:100%;margin:6px 0 10px}
th,td{border-bottom:1px solid var(--linha);padding:5px 8px;text-align:left;vertical-align:top}
th{font-size:13px;color:var(--suave);font-weight:600}.n{text-align:right;font-variant-numeric:tabular-nums;white-space:nowrap}
tr.cat td{background:var(--cat);font-weight:600}tr.total td{font-weight:700;border-top:2px solid var(--linha)}
.ok{color:var(--ok);font-weight:600}.ruim{color:var(--ruim);font-weight:600}.aviso{color:var(--aviso);font-weight:600}
.cards{display:grid;grid-template-columns:repeat(auto-fit,minmax(170px,1fr));gap:10px;margin:12px 0}
.card{border:1px solid var(--linha);border-radius:10px;padding:10px 12px}.card b{display:block;font-size:22px}
nav a{margin-right:12px}.tabela-larga{overflow-x:auto}
"""


def pagina(data, lista):
    total_env = collections.Counter()
    for b in lista:
        total_env.update(b.enviado)
    linhas = [f"<!DOCTYPE html><html lang=pt-BR><head><meta charset=utf-8><title>Correio de {esc(data)} — análise por bot</title>"
              f"<meta name=viewport content='width=device-width,initial-scale=1'><style>{CSS}</style></head><body>",
              f"<h1>Correio de {datetime.date.fromisoformat(data):%d/%m/%Y} — análise por bot</h1>",
              f"<p class=sub>Gerado em {datetime.datetime.now():%d/%m/%Y %H:%M}. Fonte: relatórios gravados por cada bot "
              f"(/data/correio-relatorios), somando as contas de cada bot e todas as passadas da noite (rodada das 22h e novas tentativas).</p>"]
    linhas.append("<div class=cards>"
                  f"<div class=card>Itens enviados à Coppelia<b>{fmt(sum(total_env.values()))}</b></div>"
                  f"<div class=card>Cartas enviadas<b>{fmt(sum(sum(b.cartas.values()) for b in lista))}</b></div>"
                  f"<div class=card>Pérolas vendidas<b>{fmt(sum(sum(b.vendido.values()) for b in lista))}</b></div>"
                  f"<div class=card>Cartas do correio recebidas<b>{fmt(sum(b.cartas_recebidas for b in lista))}</b></div>"
                  f"<div class=card>Ficou na mochila<b>{fmt(sum(sum(b.sobrou.values()) for b in lista))}</b></div></div>")
    linhas.append("<nav>" + "".join(f"<a href='#{b.app}'>{esc(NOMES_BOT.get(b.app, b.app))}</a>" for b in lista)
                  + "<a href='#comparativo'>Comparativo</a></nav>")

    linhas.append("<h2>Resumo por bot</h2><table><tr><th>Bot</th><th>Contas concluídas</th><th class=n>Itens enviados</th>"
                  "<th class=n>Cartas</th><th class=n>Pérolas vendidas</th><th class=n>Recebido do correio</th>"
                  "<th class=n>Ficou na mochila</th><th class=n>Avisos</th><th>Horário</th></tr>")
    for b in lista:
        nome = NOMES_BOT.get(b.app, b.app)
        if b.erro_leitura:
            linhas.append(f"<tr><td>{esc(nome)}</td><td class=ruim colspan=8>não consegui ler os relatórios da máquina</td></tr>")
            continue
        concl = sum(1 for c in b.contas if b.fases.get(str(c)) == "concluido")
        classe = "ok" if concl == len(b.contas) else ("ruim" if concl == 0 else "aviso")
        horas = f"{min(b.horas)[:5]} – {max(b.horas)[:5]}" if b.horas else "—"
        linhas.append(f"<tr><td><a href='#{b.app}'>{esc(nome)}</a></td><td class={classe}>{concl} de {len(b.contas)}</td>"
                      f"<td class=n>{fmt(sum(b.enviado.values()))}</td><td class=n>{fmt(sum(b.cartas.values()))}</td>"
                      f"<td class=n>{fmt(sum(b.vendido.values()))}</td><td class=n>{fmt(sum(b.recebido.values()))}</td>"
                      f"<td class=n>{fmt(sum(b.sobrou.values()))}</td><td class=n>{fmt(sum(b.avisos.values()))}</td><td>{horas}</td></tr>")
    linhas.append("</table>")

    for b in lista:
        nome = NOMES_BOT.get(b.app, b.app)
        linhas.append(f"<h2 id='{b.app}'>{esc(nome)}</h2>")
        if b.erro_leitura:
            linhas.append("<p class=ruim>Não consegui ler os relatórios desta máquina (desligada ou sem ssh).</p>")
            continue
        if not b.passadas:
            linhas.append("<p class=aviso>Nenhum relatório desta noite: o bot não entrou na rodada ou nenhuma conta chegou a gravar.</p>")
            continue
        faltando = [str(c) for c in b.contas if b.fases.get(str(c)) != "concluido"]
        linhas.append(f"<p class=sub>{b.passadas} passada(s) de conta gravada(s). "
                      + (f"<span class=ok>Todas as {len(b.contas)} contas concluíram.</span>" if not faltando else
                         f"<span class=aviso>{len(faltando)} conta(s) sem concluir (fase final: "
                         + ", ".join(esc(b.fases.get(c, 'sem relatório')) for c in faltando) + ").</span>") + "</p>")
        linhas.append(tabela_itens("Enviado à Coppelia", b.enviado, b.cartas))
        linhas.append(tabela_itens("Vendido (pérolas)", b.vendido))
        if b.cartas_recebidas or b.recebido:
            linhas.append(tabela_itens(f"Recebido do correio ({fmt(b.cartas_recebidas)} carta(s) \"Mochila cheia\")", b.recebido))
        if b.retirado:
            linhas.append(tabela_itens("Retirado do Caldeirão", b.retirado))
        if b.fundido:
            linhas.append(tabela_itens("Fusões", b.fundido))
        linhas.append(tabela_itens("Ficou na mochila (da lista, não saiu)", b.sobrou, vazio="Nada ficou."))
        if b.avisos:
            linhas.append("<h4>Avisos</h4><table><tr><th>Aviso</th><th class=n>Vezes</th></tr>"
                          + "".join(f"<tr><td>{esc(a)}</td><td class=n>{fmt(n)}</td></tr>" for a, n in b.avisos.most_common())
                          + "</table>")

    linhas.append("<h2 id=comparativo>Comparativo: item enviado × bot</h2><div class=tabela-larga><table><tr><th>Item</th>"
                  + "".join(f"<th class=n>{esc(NOMES_BOT.get(b.app, b.app))}</th>" for b in lista) + "<th class=n>Total</th></tr>")
    for nome, total in sorted(total_env.items(), key=lambda x: (categoria(x[0]), -x[1], x[0])):
        linhas.append(f"<tr><td>{esc(nome)}</td>" + "".join(
            f"<td class=n>{fmt(b.enviado[nome]) if b.enviado[nome] else ''}</td>" for b in lista) + f"<td class=n>{fmt(total)}</td></tr>")
    linhas.append("<tr class=total><td>Total</td>" + "".join(f"<td class=n>{fmt(sum(b.enviado.values()))}</td>" for b in lista)
                  + f"<td class=n>{fmt(sum(total_env.values()))}</td></tr></table></div></body></html>")
    return "\n".join(linhas)


def main(argv):
    ap = argparse.ArgumentParser()
    ap.add_argument("data", nargs="?")
    ap.add_argument("--saida")
    a = ap.parse_args(argv)
    agora = datetime.datetime.now()
    data = a.data or (agora - datetime.timedelta(days=1 if agora.hour < 12 else 0)).strftime("%Y-%m-%d")
    proxima = (datetime.date.fromisoformat(data) + datetime.timedelta(days=1)).isoformat()
    nomes = nomes_itens()
    lista = []
    for app, contas in bots():
        b = Bot(app, contas)
        texto = baixar(app, [data, proxima])
        if texto is None:
            b.erro_leitura = True
        else:
            for _, conta, hora, linhas in blocos(texto, data, proxima):
                b.somar(conta, hora, linhas, nomes)
        b.fechar()
        lista.append(b)
        print(f"{app}: {b.passadas} passada(s), enviados {sum(b.enviado.values())}, vendidos {sum(b.vendido.values())}"
              + (" (ERRO DE LEITURA)" if b.erro_leitura else ""))
    saida = Path(a.saida) if a.saida else AQUI.parent.parent / "relatorios-correio" / f"analise-correio-{data}.html"
    saida.parent.mkdir(parents=True, exist_ok=True)
    saida.write_text(pagina(data, lista), encoding="utf-8")
    print(saida)


if __name__ == "__main__":
    main(sys.argv[1:])
