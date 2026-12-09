"""Traz para o PC o painel da Tribo Piatan que roda DENTRO da máquina do Fly (03/12/2026).

A máquina gera /data/painel/painel.html a cada 60 s; este script só o lê (ssh + cat, sem tocar no bot nem no
socket de controle do ddrelay) e grava <ddbot>/tribo/painel.html, que o navegador abre. Sem janela: rode com
pythonw. Não conta nada e não grava farm.json. Para parar: encerre o pythonw dele no Gerenciador de Tarefas.
04/12: com a máquina parada, marca no topo da última cópia que o bot está parado (em vez de parecer online).

Uso: pythonw -I ver_painel_tribo.py
"""
import json
import re
import subprocess
import time
from datetime import datetime
from pathlib import Path

DDBOT = Path(__file__).parent
FLY = str(Path.home() / ".fly" / "bin" / "flyctl.exe")
APP = "ddbot-tribo-piatan"
DESTINO = DDBOT / "tribo" / "painel.html"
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
    texto = f"{AVISO}BOT PARADO: máquina da Tribo desligada desde {desde}. Os números abaixo são da última atualização.</div>"
    pagina = re.sub(r"(<body[^>]*>)", r"\1" + texto.replace("\\", "\\\\"), pagina, count=1)
    gravar(pagina)


def baixar():
    try:
        saida = rodar("ssh", "console", "-a", APP, "-C", "cat /data/painel/painel.html")
    except subprocess.TimeoutExpired:
        saida = None
    texto = saida.stdout if saida else ""
    inicio = texto.find("<!doctype html>")
    if inicio < 0 or "</html>" not in texto:
        marcar_parado()  # máquina parada ou painel ainda não gerado: mantém a última cópia, marcada se parada
        return
    # 07/12: tira o código do item ("Nome [20112] × 54" -> "Nome × 54"), como nos painéis dos outros bots.
    gravar(re.sub(r" \[\d+\](?= × )", "", texto[inicio:]))


while True:
    try:
        baixar()
    except Exception:  # noqa: BLE001 - rede ou arquivo preso não podem parar o leitor
        pass
    time.sleep(ATUALIZAR)
