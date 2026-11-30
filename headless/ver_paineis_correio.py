"""Painéis do Fly no navegador, com a aparência de sempre, mostrando só o que veio DEPOIS do último correio.

Baixa o painel.html pronto de cada máquina a cada 10 s (uma conexão ssh por bot, refeita a cada 10 min)
e desconta o que já existia quando o correio de cada conta terminou. Só lê. A máquina recalcula o painel
dela a cada 60 s: é esse o atraso máximo de um drop. Quando um correio novo conclui, a contagem da conta é
fechada em <ddbot>/contagem-correio/correio-<noite>.html (painel x enviado x vendido) e recomeça do zero.

Uso: pythonw -I ver_paineis_correio.py     (estado em <usuário>/ddbot/painel-correio.json)
"""
import base64
import gzip
import html
import json
import os
import re
import subprocess
import sys
import threading
import time
from collections import Counter
from datetime import datetime, timedelta
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))
import contagem_correio as contagem_mod  # noqa: E402
import vidas_painel as vidas_mod  # noqa: E402

DDBOT = Path(os.environ.get("DDBOT") or Path.home() / "ddbot")
FLY = str(Path.home() / ".fly" / "bin" / "flyctl.exe")
ESTADO = DDBOT / "painel-correio.json"
ATUALIZAR = 10
VOLTAS = 60                   # o laço remoto termina sozinho depois disto, mesmo se este programa morrer
SEM_DADOS = 45                # s sem receber nada: derruba a conexão e refaz
BOTS = {
    "formigueiro": (DDBOT / "fly-formigueiro" / "painel.html",
                    {"xNoob_Troublex": "80728", "fakeddt1": "109945", "eliseu": "13719", "Guestf95c4": "80711"}),
    "pintinho": (DDBOT / "pintinho" / "painel.html",
                 {"Srmaniaco": "14065", "atos1": "116432", "atos2": "116433", "MatheusBox": "30025"}),
    "olimpiadas": (DDBOT / "olimpiadas" / "painel.html",
                   {"Zeconfusso": "38878", "cgzinha150": "6203", "cgzinha160": "25910", "Keeneedy": "127760"}),
    "olimpiadas2": (DDBOT / "olimpiadas2" / "painel.html",
                    {"RaaTatuador01": "9572", "PolySANTS": "103558", "Santorini": "103559", "sANTOS1": "103647"}),
}
# Painel comprimido e, por conta, quantos correios concluídos há nos relatórios (últimos 30 dias).
REMOTO = ('cd /data/correio-relatorios; i=0; CTL="/app/ddrelay control -socket /tmp/ddctl/ddrelay.sock"; '
          'while [ $i -lt %d ]; do i=$((i+1)); '
          's=$($CTL -sessions 2>/dev/null | grep -o "\\"session\\":[0-9]*" | head -1 | cut -d: -f2); '
          '[ -n "$s" ] && echo "V $(echo %s | base64 -d | timeout 5 $CTL -session $s -eval-file /dev/stdin 2>/dev/null | tail -1)"; '
          '[ $((i %% 6)) -eq 1 ] && echo "D $(%s)"; '
          'echo "P $(gzip -c /data/painel/painel.html | base64 -w0)" || exit; '
          'echo "C $(grep -c ^fase=concluido */*.txt | tr "\\n" " ")" || exit; sleep %d; done'
          % (VOLTAS, base64.b64encode(vidas_mod.LUA.encode()).decode(), vidas_mod.DERROTAS, ATUALIZAR))
ITEM = re.compile(r"^(.+) × (-?\d+)$")
LUTAS = re.compile(r"^Fights desde (.+?): (\d+)(.*)$")
PERDAS = re.compile(r"derrotas (\d+)\)")
FORA = ("Contagem própria", "Tempo real", "Partidas por hora", "Derrotas registradas", "Recompensas:")
trava = threading.Lock()
vidas_atuais, derrotas_lidas = {}, {}      # por bot, na memória


def ler_estado():
    try:
        return json.loads(ESTADO.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}


def gravar_estado(estado):
    novo = ESTADO.with_suffix(".novo")
    novo.write_text(json.dumps(estado, ensure_ascii=False), encoding="utf-8")
    novo.replace(ESTADO)


def secoes(pagina):
    """[(nome, linhas)] do painel original."""
    return [(html.unescape(n), html.unescape(c).split("\n"))
            for n, c in re.findall(r"<section><h2>(.*?)</h2><pre>(.*?)</pre></section>", pagina, re.S)]


def contagem(linhas):
    itens, lutas = {}, 0
    for l in linhas:
        m, f = ITEM.match(l), LUTAS.match(l)
        if f:
            lutas = int(f[2])
        elif m:
            itens[m[1]] = int(m[2])
    return itens, lutas


def perdas(linhas):
    for l in linhas:
        if LUTAS.match(l):
            m = PERDAS.search(l)
            return int(m[1]) if m else 0
    return 0


def concluidos(texto):
    """'2026-11-29/14065.txt:1 ...' -> {'14065': 1}"""
    total = Counter()
    for parte in texto.split():
        m = re.match(r"[\d-]+/(\d+)\.txt:(\d+)$", parte)
        if m:
            total[m[1]] += int(m[2])
    return dict(total)


def atualizar_base(conta, itens, lutas, feitos, agora):
    """Correio novo concluído (ou conta sem base): tudo o que há agora passa a ser o ponto de partida."""
    if conta and feitos <= conta["feitos"]:
        conta["feitos"] = feitos  # relatórios de mais de 30 dias são apagados: a contagem pode cair
        return conta
    return {"feitos": feitos, "desde": f"{agora:%d/%m %H:%M}", "itens": dict(itens), "lutas": lutas}


def media_por_hora(lutas, desde, agora):
    """Instâncias por hora desde o começo da contagem. 'desde' não tem ano: é sempre o passado mais próximo."""
    try:
        inicio = datetime.strptime(f"{agora.year} {desde}", "%Y %d/%m %H:%M")
    except (TypeError, ValueError):
        return "Média por hora: -"
    if inicio > agora:
        inicio = inicio.replace(year=agora.year - 1)
    horas = (agora - inicio).total_seconds() / 3600
    if lutas < 1 or horas < 0.1:
        return "Média por hora: medindo"
    return f"Média por hora: {lutas / horas:.1f} instâncias (1 a cada {60 * horas / lutas:.1f} min)".replace(".", ",")


def montar(pagina, contas, bot=None, mortes=None):
    """Painel original com os números descontados. contas: {nome: base}."""
    soma, maior, inicio, novas = Counter(), 0, None, []
    hora = re.search(r"Atualizado: (\d\d/\d\d/\d{4} \d\d:\d\d:\d\d)", pagina)
    agora = datetime.strptime(hora[1], "%d/%m/%Y %H:%M:%S") if hora else datetime.now()
    for nome, linhas in secoes(pagina):
        base = contas.get(nome)
        if base is None and nome != "Total":
            continue
        itens, lutas = contagem(linhas)
        if nome == "Total":
            valores, fights = soma, [f"Lutas desde {inicio}: {maior}", media_por_hora(maior, inicio, agora)]
            fim = vidas_mod.linhas_total(BOTS[bot][1], contas, derrotas_lidas.get(bot, []), agora) if bot else []
        else:
            valores = Counter({n: q - base["itens"].get(n, 0) for n, q in itens.items()})
            feitas = max(0, lutas - base["lutas"])
            if inicio is None or feitas > maior:
                inicio, maior = base["desde"], feitas
            fights = [f"Lutas desde {base['desde']}: {feitas}", media_por_hora(feitas, base["desde"], agora)]
            if bot:
                fights += vidas_mod.linhas_conta(nome, BOTS[bot][1].get(nome), feitas, max(0, perdas(linhas) - base.get("perdas", 0)),
                                                 base, derrotas_lidas.get(bot, []), mortes or {}, vidas_atuais.get(bot), agora)
            soma.update({n: q for n, q in valores.items() if q > 0})
        corpo = []
        for l in linhas:
            if LUTAS.match(l):
                corpo += fights + [""] + [f"{n} × {q}" for n, q in sorted(valores.items()) if q > 0]
            elif not (ITEM.match(l) or l.startswith(FORA) or re.match(r"\d\d/\d\d \d\d:\d\d ", l)):
                corpo.append(l)
        if nome == "Total":
            corpo += fim
        novas.append((nome, "\n".join(corpo).strip("\n")))
    novas = [(n, c.replace("item 1067212 ×", "Baú das Nações ×")) for n, c in novas]  # sem nome no painel da máquina
    caixas = "\n".join(f"<section><h2>{html.escape(n)}</h2><pre>{html.escape(c)}</pre></section>" for n, c in novas)
    caixas = re.sub(r"\b(MORTO|MORREU)\b", r'<b style="color:#ff7b72">\1</b>', caixas)
    caixas = caixas.replace("Agora: VIVO", 'Agora: <b style="color:#7ee787">VIVO</b>')
    pagina = re.sub(r"<main>.*</main>", lambda m: "<main>\n" + caixas + "\n</main>", pagina, flags=re.S)
    return re.sub(r'(http-equiv="refresh" content=")\d+', lambda m: m[1] + str(ATUALIZAR), pagina)


def marcar_volta(conta, linhas, lutas, agora):
    """O farm voltou da pausa do correio: é o horário em que as lutas começaram (só antes da 1ª luta)."""
    nota = next((l for l in linhas if l.startswith("Recuperações automáticas:") and "correio: farm voltou" in l), "")
    if nota and nota != conta.get("nota") and lutas <= conta["lutas"]:
        conta["desde"] = f"{agora:%d/%m %H:%M}"
    conta["nota"] = nota


def executar(bot, comando):
    r = subprocess.run([FLY, "ssh", "console", "-a", "ddbot-" + bot, "-C", comando], capture_output=True, text=True,
                       encoding="utf-8", errors="replace", timeout=90, stdin=subprocess.DEVNULL,
                       creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
    return r.stdout


def gravar_conferencia(estado, noite):
    destino = DDBOT / "contagem-correio" / f"correio-{noite}.html"
    novo = not destino.exists()
    destino.parent.mkdir(exist_ok=True)
    temporario = destino.with_suffix(".novo")
    esperadas = {b: list(nomes) for b, (_, nomes) in BOTS.items()}
    temporario.write_text(contagem_mod.pagina(noite, estado["fechadas"][noite], esperadas), encoding="utf-8")
    temporario.replace(destino)
    if novo and not os.environ.get("SEM_ABRIR"):
        os.startfile(destino)  # abre uma vez, no 1º correio concluído da noite


def ler_relatorio_da_conta(bot, nome, pid, noite):
    """Lê o relatório da noite na máquina (algumas tentativas) e põe na conferência."""
    seguinte = (datetime.strptime(noite, "%Y-%m-%d") + timedelta(days=1)).strftime("%Y-%m-%d")
    for _ in range(5):
        try:
            partes = {}
            for data in (noite, seguinte):
                texto = executar(bot, f"cat /data/correio-relatorios/{data}/{pid}.txt")
                if re.search(r"(?m)^\d\d:\d\d:\d\d\s*$", texto):
                    partes[data] = texto.replace("\r", "")
            relatorio = contagem_mod.ler_relatorio(partes, noite)
            if relatorio["enviado"] or relatorio["vendido"]:
                with trava:
                    estado = ler_estado()
                    estado["fechadas"][noite][bot][nome]["relatorio"] = relatorio
                    gravar_estado(estado)
                    gravar_conferencia(estado, noite)
                return
        except Exception as erro:  # noqa: BLE001 - a conferência não pode parar o painel
            print(f"{bot} {nome}: {type(erro).__name__}", flush=True)
        time.sleep(30)


def fechar_conta(estado, bot, nome, conta, itens, lutas, agora):
    """Correio concluído: guarda a contagem desta conta antes de recomeçar do zero."""
    noite = contagem_mod.noite_de(agora)
    contas = estado.setdefault("fechadas", {}).setdefault(noite, {}).setdefault(bot, {})
    nova = contagem_mod.fechar(itens, lutas, conta, agora)
    if nome in contas:  # segundo correio na mesma noite: soma
        soma = Counter(contas[nome]["itens"])
        soma.update(nova["itens"])
        nova.update(itens=dict(soma), lutas=nova["lutas"] + contas[nome]["lutas"], desde=contas[nome]["desde"])
    contas[nome] = nova
    for antiga in sorted(estado["fechadas"])[:-10]:
        del estado["fechadas"][antiga]
    return noite


def processar(bot, pagina, feitos):
    destino, nomes = BOTS[bot]
    agora = datetime.now()
    fechou = []
    with trava:
        estado = ler_estado()
        contas = estado.setdefault(bot, {})
        for nome, linhas in secoes(pagina):
            if nome in nomes:
                itens, lutas = contagem(linhas)
                if itens:
                    if nome in contas and feitos.get(nomes[nome], 0) > contas[nome]["feitos"]:
                        fechou.append((nome, fechar_conta(estado, bot, nome, contas[nome], itens, lutas, agora)))
                    contas[nome] = atualizar_base(contas.get(nome), itens, lutas, feitos.get(nomes[nome], 0), agora)
                    marcar_volta(contas[nome], linhas, lutas, agora)
                    if "perdas" not in contas[nome]:
                        contas[nome]["perdas"] = perdas(linhas)
                        if nome in [n for n, _ in fechou]:
                            estado.get("mortes", {}).get(bot, {}).pop(nomes[nome], None)
        gravar_estado(estado)
        for noite in {n for _, n in fechou}:
            gravar_conferencia(estado, noite)
    for nome, noite in fechou:
        threading.Thread(target=ler_relatorio_da_conta, args=(bot, nome, nomes[nome], noite), daemon=True).start()
    temporario = destino.with_suffix(".novo")
    temporario.write_text(montar(pagina, contas, bot, estado.get("mortes", {}).get(bot, {})), encoding="utf-8")
    temporario.replace(destino)


def seguir(bot):
    while True:
        processo = None
        try:
            comando = "sh -c 'echo %s | base64 -d | sh'" % base64.b64encode(REMOTO.encode()).decode()
            processo = subprocess.Popen([FLY, "ssh", "console", "-a", "ddbot-" + bot, "-C", comando],
                                        stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, stdin=subprocess.DEVNULL,
                                        text=True, encoding="utf-8", errors="replace",
                                        creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
            visto = [time.monotonic()]

            def vigiar(p=processo, v=visto):
                while p.poll() is None:
                    if time.monotonic() - v[0] > SEM_DADOS:
                        p.kill()
                    time.sleep(5)

            threading.Thread(target=vigiar, daemon=True).start()
            pagina = None
            for linha in processo.stdout:
                visto[0] = time.monotonic()
                linha = linha.strip()
                if linha.startswith("V "):
                    vidas_atuais[bot] = vidas_mod.ler_vidas(linha)
                    with trava:
                        estado = ler_estado()
                        vidas_mod.acompanhar(estado.setdefault("mortes", {}).setdefault(bot, {}), vidas_atuais[bot], datetime.now())
                        gravar_estado(estado)
                elif linha == "D" or linha.startswith("D "):
                    derrotas_lidas[bot] = vidas_mod.ler_derrotas(linha[2:])
                elif linha.startswith("P "):
                    pagina = gzip.decompress(base64.b64decode(linha[2:])).decode("utf-8")
                elif linha.split(" ")[0] == "C" and pagina and "</html>" in pagina:
                    processar(bot, pagina, concluidos(linha[2:]))
        except Exception as erro:  # noqa: BLE001 - uma falha (rede, arquivo preso) não pode parar o painel
            print(f"{bot}: {type(erro).__name__}", flush=True)
        finally:
            if processo and processo.poll() is None:
                processo.kill()
        time.sleep(5)


if __name__ == "__main__":
    for b in BOTS:
        threading.Thread(target=seguir, args=(b,), daemon=True).start()
    while True:
        time.sleep(3600)
