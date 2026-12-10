"""Vigia das máquinas dos bots no Fly (04/12/2026): avisa e RELIGA a máquina que cair sozinha.

A cada 5 min lista as máquinas de todos os apps ddbot-* (machine list -j; não usa ssh nem o socket de controle)
e mostra uma notificação do Windows quando uma máquina CAIU, isto é, parou sem ninguém pedir
(último evento 'exit' com requested_stop=false e código de saída diferente de 0 ou falta de memória) ou ficou
'failed'. Parada pedida (fly machine stop, fim de
partida a pedido) não avisa. Avisa uma vez por queda e avisa de novo quando a máquina voltar.
Lembra as quedas já avisadas em vigia_bots.json, então, ao ligar o PC, avisa das que aconteceram com ele desligado.
Religar (pedido do usuário em 04/12): espera 5 min desde a queda (religar cedo derruba a sessão) e roda
'fly machine start'; se cair de novo, religa de novo. Parada pedida nunca é religada. Entre 21:30 e 01:30
(rodada do correio) só a Tribo é religada; as outras esperam até 01:30.
Tribo travada (04/12, "igual aos outros"): a cada 1 min lê os logs do Fly (eventos continuous_progress, que
mudam a cada fase/estágio/partida; sem ssh nem socket). Máquina ligada há 8 min e 8 min sem nenhum evento =
travada: para a máquina e religa 5 min depois. O vigia de dentro dos outros bots usa 5 min e conta turnos;
de fora só se vê estágio, e um estágio normal chega a ~4 min, por isso 8.
Partida parada (05/12): Formigueiro, Pintinho e Olimpíadas ligados há 20 min e 20 min sem o contador "Lutas desde"
dos painéis locais subir = travado: para e religa 5 min depois. Fora da janela do correio; precisa do
ver_paineis_correio.py rodando (painel velho não conta).
Registro em vigia_bots.log. Sem janela: rode com pythonw. Para parar: encerre o pythonw dele no Gerenciador.

Uso: pythonw -I vigia_bots.py        (teste do aviso: python -I vigia_bots.py --teste)
"""
import json
import re
import subprocess
import sys
import time
from datetime import datetime, timezone
from pathlib import Path

DDBOT = Path(__file__).parent
FLY = str(Path.home() / ".fly" / "bin" / "flyctl.exe")
ESTADO = DDBOT / "vigia_bots.json"
LOG = DDBOT / "vigia_bots.log"
INTERVALO = 300
ESPERA_RELIGAR = 300
SEMPRE_RELIGA = {"ddbot-tribo-piatan"}  # fora da janela do correio
TRIBO = "ddbot-tribo-piatan"
SEM_PROGRESSO_TRIBO = 480
# 05/12: a Tribo travou 30 min recriando o grupo a cada 30 s (cada recriação gera continuous_progress).
# Também para se o total de partidas não sobe em 30 min (uma partida normal leva ~12 min).
SEM_PARTIDA_TRIBO = 1800
PARTIDAS = {}  # máquina -> (updated_at, total de partidas, desde quando)
# 05/12: no Formigueiro a eliseu ficou lenta por dentro (máquina ligada, 4 online) e o grupo parou 1 h esperando.
# Os outros bots não põem as partidas no log do Fly; o contador vem dos painéis que ver_paineis_correio.py baixa
# a cada 10 s (linhas "Lutas desde ...: N"). Painel velho (> 3 min) = sem prova, não faz nada.
SEM_PARTIDA = 1200  # 05/12: usuário pediu 20 min (era 30)
PAINEL_FRESCO = 180
PAINEIS = {"ddbot-formigueiro": DDBOT / "fly-formigueiro" / "painel.html",
           "ddbot-pintinho": DDBOT / "pintinho" / "painel.html",
           "ddbot-olimpiadas": DDBOT / "olimpiadas" / "painel.html",
           # 05/12: o painel do Formigueiro 2 vem do ver_painel_formigueiro2.py e escreve "Fights desde".
           "ddbot-formigueiro2": DDBOT / "formigueiro2" / "painel.html"}
CONTAGEM = {}  # app -> (id da máquina, updated_at, lutas, desde quando)
NOMES = {"ddbot-formigueiro": "Formigueiro", "ddbot-pintinho": "Pintinho", "ddbot-olimpiadas": "Olimpíadas",
         "ddbot-olimpiadas2": "Olimpíadas 2", "ddbot-formigueiro2": "Formigueiro 2", "ddbot-tribo-piatan": "Tribo Piatan", "ddbot-correio": "Correio"}
SEM_JANELA = getattr(subprocess, "CREATE_NO_WINDOW", 0)


def registrar(texto):
    with LOG.open("a", encoding="utf-8") as f:
        f.write(f"{datetime.now():%d/%m %H:%M:%S} {texto}\n")


def fly(*args):
    saida = subprocess.run([FLY, *args], capture_output=True, text=True, encoding="utf-8", errors="replace",
                           timeout=90, stdin=subprocess.DEVNULL, creationflags=SEM_JANELA)
    if saida.returncode != 0:
        raise RuntimeError(f"flyctl {' '.join(args[:2])} saiu com {saida.returncode}")
    return json.loads(saida.stdout or "[]")


def avisar(titulo, texto):
    titulo, texto = (s.replace("'", "''").replace("<", "").replace(">", "").replace("&", "e") for s in (titulo, texto))
    script = (
        "[Windows.UI.Notifications.ToastNotificationManager,Windows.UI.Notifications,ContentType=WindowsRuntime]|Out-Null;"
        "[Windows.Data.Xml.Dom.XmlDocument,Windows.Data.Xml.Dom.XmlDocument,ContentType=WindowsRuntime]|Out-Null;"
        "$x=New-Object Windows.Data.Xml.Dom.XmlDocument;"
        f"$x.LoadXml('<toast scenario=\"reminder\"><visual><binding template=\"ToastGeneric\"><text>{titulo}</text>"
        f"<text>{texto}</text></binding></visual><actions><action content=\"OK\" arguments=\"ok\"/></actions></toast>');"
        "$app='{1AC14E77-02E7-4E5D-B744-2EB1AE5198B7}\\WindowsPowerShell\\v1.0\\powershell.exe';"
        "[Windows.UI.Notifications.ToastNotificationManager]::CreateToastNotifier($app).Show("
        "[Windows.UI.Notifications.ToastNotification]::new($x))")
    subprocess.run(["powershell", "-NoProfile", "-NonInteractive", "-Command", script], capture_output=True,
                   timeout=60, stdin=subprocess.DEVNULL, creationflags=SEM_JANELA)
    registrar(f"AVISO: {titulo} - {texto}")


def hora(iso):
    try:
        return datetime.fromisoformat(iso.replace("Z", "+00:00")).astimezone().strftime("%d/%m %H:%M")
    except (AttributeError, ValueError):
        return "?"


def queda(maquina):
    """Devolve a descrição da queda, ou None se a máquina está rodando ou foi parada a pedido."""
    estado = maquina.get("state")
    if estado == "failed":
        return "falhou ao ligar"
    if estado != "stopped":
        return None
    for evento in maquina.get("events") or []:  # mais recente primeiro
        if evento.get("type") == "exit":
            saida = (evento.get("request") or {}).get("exit_event") or {}
            # O Fly omite exit_code quando é 0: término normal (ex.: máquinas de login de uso único) não avisa.
            if saida.get("requested_stop") or (not saida.get("exit_code") and not saida.get("oom_killed")):
                return None
            partes = [f"código {saida['exit_code']}"] if saida.get("exit_code") else []
            if saida.get("oom_killed"):
                partes.append("sem memória")
            return "caiu sozinha" + (f" ({', '.join(partes)})" if partes else "")
        if evento.get("type") == "stop" and evento.get("source") == "user":
            return None
    return None


def segundos_desde(iso):
    try:
        return (datetime.now(timezone.utc) - datetime.fromisoformat(iso.replace("Z", "+00:00"))).total_seconds()
    except (AttributeError, ValueError):
        return 0


def janela_correio():
    agora = datetime.now()
    minuto = agora.hour * 60 + agora.minute
    return minuto >= 21 * 60 + 30 or minuto < 90


CORREIO_MANUAL = DDBOT / "correio-manual.flag"  # 09/12: correio da Tribo fora de hora; vale por 3 h


def correio_manual():
    try:
        return time.time() - CORREIO_MANUAL.stat().st_mtime < 3 * 3600
    except OSError:
        return False


def correio_tribo_terminou(linhas):
    """10/12 (pedido do usuário): a Tribo ficou 32 min presa depois do correio dela e o vigia, na janela,
    não agia. Nos logs do coordenador (ddbot-correio), depois do último "rodada ... começou", a última
    linha que fala da Tribo é "voltou a farmar": o correio dela acabou. Qualquer outra (mandando, nova
    tentativa marcada, farm continua PARADO) ou log sem a rodada: ainda é correio."""
    linhas = [re.sub(r"\x1b\[[0-9;]*m", "", l) for l in linhas if "vigia-tribo" not in l]
    inicios = [i for i, l in enumerate(linhas) if re.search(r"rodada (RÁPIDA )?do correio começou", l)]
    if not inicios:
        return False
    da_tribo = [l for l in linhas[inicios[-1]:] if "tribo-piatan" in l and "tribo-piatan: terminou em" not in l]
    return bool(da_tribo) and "ddbot-tribo-piatan: voltou a farmar" in da_tribo[-1]


def correio_tribo_terminou_no_fly():
    try:
        saida = subprocess.run([FLY, "logs", "-a", "ddbot-correio", "--no-tail"], capture_output=True, text=True,
                               encoding="utf-8", errors="replace", timeout=90, stdin=subprocess.DEVNULL,
                               creationflags=SEM_JANELA)
    except (OSError, subprocess.SubprocessError):
        return False
    return saida.returncode == 0 and correio_tribo_terminou(saida.stdout.splitlines())


def correio_da_tribo():
    """21:55-00:30: rodada das 22h e as novas tentativas (a cada 30 min, até 4) do coordenador.
    10/12: dentro da janela, se o coordenador já devolveu a Tribo ao farm, a Tribo volta a ser vigiada."""
    if correio_manual():
        return True
    agora = datetime.now()
    minuto = agora.hour * 60 + agora.minute
    if not (minuto >= 21 * 60 + 55 or minuto < 30):
        return False
    return not correio_tribo_terminou_no_fly()


def religar(app, nome, m):
    if segundos_desde(m.get("updated_at")) < ESPERA_RELIGAR:
        return  # tenta na próxima volta
    if app not in SEMPRE_RELIGA and janela_correio():
        return
    saida = subprocess.run([FLY, "machine", "start", m["id"], "-a", app], capture_output=True, text=True,
                           encoding="utf-8", errors="replace", timeout=120, stdin=subprocess.DEVNULL,
                           creationflags=SEM_JANELA)
    if saida.returncode == 0:
        avisar(f"Religando: {nome}", f"A máquina caiu às {hora(m.get('updated_at'))}; mandei ligar de novo.")
    else:
        registrar(f"falha ao religar {app}/{m['id']}: código {saida.returncode}")


def instante(texto):
    try:
        return datetime.fromisoformat(texto.replace("Z", "+00:00"))
    except (AttributeError, ValueError):
        return None


def tribo_travada(avisadas):
    """Para a máquina da Tribo se está ligada mas sem progresso; o religar fica com verificar()."""
    if correio_da_tribo():  # 08/12: a Tribo entrou no correio, que pausa o farm de propósito
        PARTIDAS.clear()
        return
    agora = datetime.now(timezone.utc)
    for m in fly("machine", "list", "-a", TRIBO, "-j"):
        if m.get("state") != "started" or segundos_desde(m.get("updated_at")) < SEM_PROGRESSO_TRIBO:
            continue
        saida = subprocess.run([FLY, "logs", "-a", TRIBO, "-i", m["id"], "--no-tail"], capture_output=True,
                               text=True, encoding="utf-8", errors="replace", timeout=90,
                               stdin=subprocess.DEVNULL, creationflags=SEM_JANELA)
        linhas = [re.sub(r"\x1b\[[0-9;]*m", "", l) for l in saida.stdout.splitlines()]
        linhas = [l for l in linhas if l[:4].isdigit()]
        if saida.returncode != 0 or not linhas:
            return
        tempos = [instante(l.split()[0]) for l in linhas]
        tempos = [x for x in tempos if x]
        if not tempos or (agora - max(tempos)).total_seconds() > 180:
            return  # logs atrasados ou fora do ar: sem prova de travamento
        progresso = [x for x, l in zip(tempos, linhas) if "continuous_progress" in l]
        ultimo = max(progresso) if progresso else min(tempos)
        parado = (agora - ultimo).total_seconds()
        totais = [int(n) for l in linhas if "continuous_progress" in l
                  for n in re.findall(r'"total_completed_runs":(\d+)', l)]
        sem_partida = 0
        if totais:
            antes = PARTIDAS.get(m["id"])
            if not antes or antes[0] != m.get("updated_at") or antes[1] != max(totais):
                PARTIDAS[m["id"]] = (m.get("updated_at"), max(totais), agora)
            sem_partida = (agora - PARTIDAS[m["id"]][2]).total_seconds()
        if parado < SEM_PROGRESSO_TRIBO and sem_partida < SEM_PARTIDA_TRIBO:
            continue
        PARTIDAS.pop(m["id"], None)
        chave = f"travada:{TRIBO}/{m['id']}"
        subprocess.run([FLY, "machine", "stop", m["id"], "-a", TRIBO], capture_output=True, timeout=120,
                       stdin=subprocess.DEVNULL, creationflags=SEM_JANELA)
        avisadas[chave] = agora.isoformat()
        motivo = (f"{int(parado // 60)} min sem avançar fase, estágio ou partida" if parado >= SEM_PROGRESSO_TRIBO
                  else f"{int(sem_partida // 60)} min sem terminar partida")
        avisar("Tribo travada", f"{motivo}. Parei a máquina; religo em 5 min.")


def lutas_do_painel(arquivo):
    """Soma das lutas do painel local, ou None se o painel não existe ou está velho."""
    try:
        if time.time() - arquivo.stat().st_mtime > PAINEL_FRESCO:
            return None
        texto = arquivo.read_text(encoding="utf-8", errors="replace")
    except OSError:
        return None
    numeros = [int(n) for n in re.findall(r"(?:Lutas|Fights) desde \d+/\d+ \d+:\d+:\s*(\d+)", texto)]
    return sum(numeros) if numeros else None


def partida_parada(avisadas):
    """Para a máquina de Formigueiro/Pintinho/Olimpíadas se ficou 30 min sem terminar partida; religa verificar()."""
    if janela_correio():  # correio pausa o farm de propósito
        CONTAGEM.clear()
        return
    agora = datetime.now(timezone.utc)
    for app, arquivo in PAINEIS.items():
        lutas = lutas_do_painel(arquivo)
        if lutas is None:
            CONTAGEM.pop(app, None)
            continue
        ligadas = [m for m in fly("machine", "list", "-a", app, "-j") if m.get("state") == "started"]
        if len(ligadas) != 1:
            CONTAGEM.pop(app, None)
            continue
        m = ligadas[0]
        antes = CONTAGEM.get(app)
        if not antes or antes[:3] != (m["id"], m.get("updated_at"), lutas):
            CONTAGEM[app] = (m["id"], m.get("updated_at"), lutas, agora)
            continue
        sem_partida = (agora - antes[3]).total_seconds()
        if sem_partida < SEM_PARTIDA or segundos_desde(m.get("updated_at")) < SEM_PARTIDA:
            continue
        CONTAGEM.pop(app, None)
        nome = NOMES.get(app, app)
        subprocess.run([FLY, "machine", "stop", m["id"], "-a", app], capture_output=True, timeout=120,
                       stdin=subprocess.DEVNULL, creationflags=SEM_JANELA)
        avisadas[f"travada:{app}/{m['id']}"] = agora.isoformat()
        avisar(f"{nome} travado", f"{int(sem_partida // 60)} min sem terminar partida. Parei a máquina; religo em 5 min.")


def verificar(avisadas):
    apps = [a.get("Name") or a.get("name") for a in fly("apps", "list", "-j")]
    for app in sorted(a for a in apps if a and a.startswith("ddbot-")):
        nome = NOMES.get(app, app)
        for m in fly("machine", "list", "-a", app, "-j"):
            chave = f"{app}/{m['id']}"
            if f"travada:{chave}" in avisadas:
                if m.get("state") == "stopped":
                    religar(app, nome, m)
                    continue
                if m.get("state") == "started":
                    del avisadas[f"travada:{chave}"]
                    continue
            motivo = queda(m)
            if motivo:
                marca = m.get("updated_at")
                if avisadas.get(chave) != marca:
                    avisadas[chave] = marca
                    avisar(f"BOT PARADO: {nome}", f"A máquina {motivo} às {hora(marca)}. Religo em até 10 min.")
                religar(app, nome, m)
            elif chave in avisadas and m.get("state") == "started":
                del avisadas[chave]
                avisar(f"Bot de volta: {nome}", f"A máquina voltou a rodar ({hora(m.get('updated_at'))}).")


def main():
    if "--teste" in sys.argv:
        avisar("Teste do vigia dos bots", "Se você está vendo isto, os avisos funcionam.")
        return
    try:
        avisadas = json.loads(ESTADO.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        avisadas = {}
    registrar("vigia ligado")
    falhas = 0
    volta = 0
    while True:
        try:
            tribo_travada(avisadas)
        except Exception as erro:  # noqa: BLE001
            registrar(f"erro ao conferir Tribo travada: {type(erro).__name__}: {erro}")
        try:
            partida_parada(avisadas)
        except Exception as erro:  # noqa: BLE001
            registrar(f"erro ao conferir partida parada: {type(erro).__name__}: {erro}")
        volta += 1
        if volta % (INTERVALO // 60) != 1 % (INTERVALO // 60):
            ESTADO.write_text(json.dumps(avisadas, indent=1), encoding="utf-8")
            time.sleep(60)
            continue
        try:
            verificar(avisadas)
            ESTADO.write_text(json.dumps(avisadas, indent=1), encoding="utf-8")
            falhas = 0
        except Exception as erro:  # noqa: BLE001 - sem internet ou fly fora do ar não pode matar o vigia
            falhas += 1
            registrar(f"erro na consulta: {type(erro).__name__}: {erro}")
            if falhas == 6:  # 30 min sem conseguir consultar: avisa uma vez
                avisar("Vigia dos bots sem acesso ao Fly", "Faz 30 min que não consigo conferir as máquinas.")
        time.sleep(60)


main()
