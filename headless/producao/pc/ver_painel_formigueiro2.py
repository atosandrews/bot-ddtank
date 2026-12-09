"""Traz para o PC o painel do Formigueiro 2 que roda DENTRO da máquina do Fly (cópia do ver_painel_tribo.py, 05/12/2026).

A máquina gera /data/painel/painel.html a cada 60 s; este script só o lê (ssh + cat, sem tocar no bot nem no
socket de controle do ddrelay) e grava <ddbot>/formigueiro2/painel.html, que o navegador abre. Sem janela: rode com
pythonw. Não conta nada e não grava farm.json. Para parar: encerre o pythonw dele no Gerenciador de Tarefas.
05/12: acrescenta "Média por hora" embaixo de cada "Fights desde", contada desde o login atual (hora mais cedo
de "Login no jogo"), com os marcos (hora, partidas) do fim de /data/painel/farm.json (só leitura, tail).
04/12: com a máquina parada, marca no topo da última cópia que o bot está parado (em vez de parecer online).

Uso: pythonw -I ver_painel_formigueiro2.py
"""
import json
import re
import subprocess
import time
from datetime import datetime, timedelta
from pathlib import Path

DDBOT = Path(__file__).parent
FLY = str(Path.home() / ".fly" / "bin" / "flyctl.exe")
APP = "ddbot-formigueiro2"
DESTINO = DDBOT / "formigueiro2" / "painel.html"
ATUALIZAR = 60
AVISO = '<div id="aviso-parado" style="background:#b00;color:#fff;padding:10px;font:bold 18px sans-serif">'


def rodar(*args, timeout=90):
    return subprocess.run([FLY, *args], capture_output=True, text=True, encoding="utf-8", errors="replace",
                          timeout=timeout, stdin=subprocess.DEVNULL,
                          creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))


def gravar(texto):
    temporario = DESTINO.with_suffix(".novo")
    temporario.write_text(texto, encoding="utf-8")
    temporario.replace(DESTINO)


def estado_maquina():
    try:
        maquinas = json.loads(rodar("machine", "list", "-a", APP, "-j").stdout or "[]")
    except (subprocess.TimeoutExpired, ValueError):
        return None, None
    if not maquinas:
        return None, None
    m = maquinas[0]
    return m.get("state"), m.get("updated_at")


def marcar_parado():
    estado, quando = estado_maquina()
    if estado in (None, "started", "starting", "replacing", "updating"):
        return
    try:
        pagina = DESTINO.read_text(encoding="utf-8")
    except OSError:
        return
    pagina = re.sub(re.escape(AVISO) + r".*?</div>", "", pagina, flags=re.S)
    try:
        desde = datetime.fromisoformat(quando.replace("Z", "+00:00")).astimezone().strftime("%d/%m %H:%M")
    except (AttributeError, ValueError):
        desde = "?"
    texto = f"{AVISO}BOT PARADO: máquina do Formigueiro 2 desligada desde {desde}. Os números abaixo são da última atualização.</div>"
    pagina = re.sub(r"(<body[^>]*>)", r"\1" + texto.replace("\\", "\\\\"), pagina, count=1)
    gravar(pagina)


MARCA = "===MARCOS==="


def media_desde_login(pagina, cauda):
    """Texto 'Média por hora: ...' a partir dos marcos, ou None se não dá para calcular."""
    hora = re.search(r"Atualizado: (\d\d/\d\d/\d{4} \d\d:\d\d:\d\d)", pagina)
    logins = re.findall(r"Login no jogo: (\d\d):(\d\d):(\d\d)", pagina)
    if not hora or not logins:
        return None
    agora = datetime.strptime(hora[1], "%d/%m/%Y %H:%M:%S")
    inicio = min(agora.replace(hour=int(h), minute=int(m), second=int(s)) for h, m, s in logins)
    if inicio > agora:
        inicio -= timedelta(days=1)
    # 06/12: com o painel zerado depois do login, conta desde a zeragem ("Fights desde dd/mm hh:mm").
    zerado = re.search(r"Fights desde (\d\d)/(\d\d) (\d\d):(\d\d)", pagina)
    if zerado:
        dia, mes, h, m = map(int, zerado.groups())
        desde = agora.replace(month=mes, day=dia, hour=h, minute=m, second=0)
        if inicio < desde <= agora:
            inicio = desde
    marcos = [(datetime.fromisoformat(t).replace(tzinfo=None), int(n))
              for t, n in re.findall(r'\[\s*"([0-9T:.+-]+)",\s*(\d+)\s*\]', cauda)]
    if not marcos:
        return None
    antes = [n for t, n in marcos if t < inicio]
    if not antes and '"marcos"' not in cauda:
        return None  # a cauda não alcança o login nem o começo da lista: sem base
    base = antes[-1] if antes else 0
    lutas = marcos[-1][1] - base
    horas = (agora - inicio).total_seconds() / 3600
    if lutas < 1 or horas < 0.1:
        return "Média por hora: medindo"
    texto = f"Média por hora: {lutas / horas:.1f} instâncias (1 a cada {60 * horas / lutas:.1f} min)".replace(".", ",")
    return f"{texto} desde {inicio:%H:%M}"


def baixar():
    try:
        saida = rodar("ssh", "console", "-a", APP, "-C",
                      "sh -c 'cat /data/painel/painel.html; echo; echo ===MARCOS===; tail -c 60000 /data/painel/farm.json'")
    except subprocess.TimeoutExpired:
        saida = None
    texto = saida.stdout if saida else ""
    inicio = texto.find("<!doctype html>")
    if inicio < 0 or "</html>" not in texto:
        marcar_parado()  # máquina parada ou painel ainda não gerado: mantém a última cópia, marcada se parada
        return
    pagina, _, cauda = texto[inicio:].partition(MARCA)
    pagina = pagina[: pagina.rfind("</html>") + len("</html>")]
    pagina = re.sub(r"\n[^\n<]* × 0(?=\n|<)", "", pagina)  # 06/12: depois de zerar, itens ainda sem drop aparecem × 0
    media = media_desde_login(pagina, cauda)
    if media:
        pagina = re.sub(r"(Fights desde [^\n<]*)", lambda m: f"{m[1]}\n{media}", pagina)
    gravar(pagina)


while True:
    try:
        baixar()
    except Exception:  # noqa: BLE001 - rede ou arquivo preso não podem parar o leitor
        pass
    time.sleep(ATUALIZAR)
