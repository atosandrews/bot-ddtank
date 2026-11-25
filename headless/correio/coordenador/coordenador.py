"""Coordenador do correio (app ddbot-correio no Fly). Todo dia às 22h (Brasília):

1. pausa o farm das 12 contas (cada uma termina a luta atual e não começa outra);
2. as 12 contas vendem as pérolas e arrumam a mochila ao mesmo tempo (sem cartas);
3. Pintinho (24/11: primeiro): uma conta por vez manda as cartas (1 por segundo) e volta a farmar;
4. 2 minutos; Formigueiro do mesmo jeito e volta a farmar; 2 minutos; Olimpíadas e volta a farmar;
5. no fim escreve no log um RELATÓRIO por conta (vendido, enviado, retirado do Caldeirão, avisos).

Comanda os bots por `fly ssh console` (token FLY_API_TOKEN, secret deste app). O script
remoto.py vai pelo stdin e fala com o relay de cada bot. A senha da mochila nunca sai das
máquinas dos bots.

Uso: python3 -I coordenador.py servico | agora | agora-rapido | agora-sem-voltar | simular | estado
  agora-rapido: as 12 contas ao mesmo tempo, sem fila nem pausa entre bots (limpeza grande).
  agora-sem-voltar: roda valendo e deixa o farm parado no fim (por até 90 min), para conferir.
"""
import base64
import datetime
import json
import os
import subprocess
import sys
import time
from pathlib import Path

FLYCTL = os.environ.get("FLYCTL", "flyctl")
HORARIO = os.environ.get("HORARIO", "22:00")          # hora local da rodada
FUSO_HORAS = int(os.environ.get("FUSO_HORAS", "-3"))  # Brasília (sem horário de verão)
PAUSA_ENTRE_BOTS = int(os.environ.get("PAUSA_ENTRE_BOTS_S", "120"))
PAUSA_FARM = 15 * 60          # cada pedido de pausa vale 15 min; o coordenador renova
RENOVAR_PAUSA = 5 * 60
ESPERA_PRONTO = 15 * 60       # no máximo isto esperando as contas de um bot ficarem prontas
# No máximo isto por conta (a 1ª limpeza do correio pode ter centenas de cartas); depois para e segue.
LIMITE_CONTA = int(os.environ.get("LIMITE_CONTA_MIN", "60")) * 60
CONSULTA = 15                 # s entre consultas de estado
# Novas tentativas (24/11): às vezes o jogo ignora as cartas das contas de uma máquina por um tempo
# (de minutos a ~1 h) e depois volta sozinho. Conta que terminou a noite com erro ou com item da
# lista na mochila é tentada de novo, sozinha, a cada 30 min, até 4 vezes; o farm segue no meio.
TENTATIVAS_EXTRA = int(os.environ.get("TENTATIVAS_EXTRA", "4"))
INTERVALO_TENTATIVA = int(os.environ.get("INTERVALO_TENTATIVA_MIN", "30")) * 60
LIMITE_TENTATIVA = 15 * 60    # s no máximo por conta numa nova tentativa
CONSULTA_CARTAS = 5           # s entre consultas enquanto uma conta manda cartas

# Ordem da rodada e das contas (líder primeiro).
# 24/11: Pintinho primeiro (teste): ver se as cartas dele passam quando nenhum outro bot mandou antes.
BOTS = [
    ("ddbot-pintinho", [14065, 116432, 116433, 117364]),
    ("ddbot-formigueiro", [80728, 109945, 13719, 80711]),
    ("ddbot-olimpiadas", [38878, 121552, 121558, 121562]),
]
FIM = {"concluido", "erro", "parado"}

REMOTO = base64.b64encode((Path(__file__).with_name("remoto.py")).read_bytes()).decode()


def log(texto):
    agora = datetime.datetime.now(datetime.timezone(datetime.timedelta(hours=FUSO_HORAS)))
    print(agora.strftime("%Y-%m-%d %H:%M:%S"), texto, flush=True)


class Fly:
    """Executa remoto.py numa máquina de bot e devolve o dicionário RESULTADO."""

    def __init__(self, executar=subprocess.run):
        self.executar = executar

    def remoto(self, app, *argumentos):
        comando = "sh -c 'echo %s | base64 -d | python3 -I - %s'" % (REMOTO, " ".join(str(a) for a in argumentos))
        try:
            r = self.executar([FLYCTL, "ssh", "console", "-a", app, "-C", comando],
                              capture_output=True, text=True, timeout=120)
        except Exception as erro:
            log(f"{app}: falha no ssh ({type(erro).__name__})")
            return {}
        for linha in reversed((r.stdout or "").splitlines()):
            if linha.startswith("RESULTADO "):
                try:
                    return json.loads(linha[len("RESULTADO "):])
                except ValueError:
                    break
        log(f"{app}: sem resposta (código {getattr(r, 'returncode', '?')})")
        return {}


def precisa_repescar(estado):
    """Terminou com erro ou deixou item da lista na mochila (campo sobrou do correio_estado)."""
    try:
        sobrou = int(estado.get("sobrou", "0"))
    except ValueError:
        sobrou = 0
    return estado.get("fase") == "erro" or sobrou > 0


def campos(estado):
    """'fase=x luta=0 pausado=1 ...' -> {'fase': 'x', 'luta': '0', ...}"""
    return dict(p.split("=", 1) for p in str(estado).split() if "=" in p)


class Rodada:
    """Rodada rápida: as 12 contas vendem e arrumam juntas (cada uma depois da sua luta);
    as cartas saem em fila (Formigueiro, 2 min, Pintinho, 2 min, Olimpíadas), uma conta por vez;
    cada bot volta a farmar assim que termina a vez dele."""

    def __init__(self, fly, simular=False, dormir=time.sleep, relogio=time.monotonic, voltar=True):
        self.fly, self.simular, self.dormir, self.relogio = fly, simular, dormir, relogio
        self.voltar = voltar
        self.ultima_pausa = None
        self.pausados = []          # apps cujo farm ainda está pausado
        self.relatorio = []         # linhas do relatório final
        self.pendentes = []         # (app, conta) que terminaram a noite com erro ou item na mochila

    def pausar(self, forcar=False):
        if self.simular or not self.pausados:
            return
        if not forcar and self.ultima_pausa is not None and self.relogio() - self.ultima_pausa < RENOVAR_PAUSA:
            return
        for app in self.pausados:
            self.fly.remoto(app, "pausar", PAUSA_FARM)
        self.ultima_pausa = self.relogio()

    def liberar(self, app):
        if app not in self.pausados:
            return
        self.pausados.remove(app)
        if self.simular:
            return
        if self.voltar:
            r = self.fly.remoto(app, "liberar")
            log(f"{app}: voltou a farmar ({len(r)} contas)")
        else:
            self.fly.remoto(app, "pausar", 90 * 60)
            log(f"{app}: farm continua PARADO (até 90 min) para conferência")

    def esperar(self, segundos):
        fim = self.relogio() + segundos
        while self.relogio() < fim:
            self.pausar()
            self.dormir(min(CONSULTA, max(fim - self.relogio(), 1)))

    def estados(self, app):
        return {pid: campos(e) for pid, e in self.fly.remoto(app, "estado").items()}

    def preparar_todos(self):
        """Dispara vender + arrumar nas 12 contas (cada uma espera a sua luta acabar)."""
        iniciadas = {}
        for app, contas in BOTS:
            iniciadas[app] = []
            for pid in contas:
                r = self.fly.remoto(app, "iniciar", pid, 1 if self.simular else 0, 1)
                resposta = str(r.get(str(pid), "sem resposta"))
                if resposta.startswith("iniciado"):
                    iniciadas[app].append(pid)
                else:
                    log(f"{app} {pid}: não preparou ({resposta})")
                    self.relatorio.append(f"{app} {pid}: não rodou ({resposta})")
        return iniciadas

    def esperar_prontas(self, app, contas):
        inicio = self.relogio()
        while self.relogio() - inicio < ESPERA_PRONTO:
            e = self.estados(app)
            faltam = [p for p in contas if e.get(str(p), {}).get("fase") not in {"pronto"} | FIM]
            if not faltam:
                return
            self.dormir(CONSULTA)
            self.pausar()
        log(f"{app}: {len(faltam)} conta(s) não ficaram prontas a tempo")

    def mandar(self, app, pid):
        r = str(self.fly.remoto(app, "mandar", pid).get(str(pid), "sem resposta"))
        if r != "mandando":
            log(f"{app} {pid}: não mandou ({r})")
            return
        inicio = self.relogio()
        while self.relogio() - inicio < LIMITE_CONTA:
            self.dormir(CONSULTA_CARTAS)
            self.pausar()
            if self.estados(app).get(str(pid), {}).get("fase") in FIM:
                return
        self.fly.remoto(app, "parar", pid)
        log(f"{app} {pid}: passou de {LIMITE_CONTA // 60} min mandando, parado")

    def anotar(self, app, pid):
        texto = str(self.fly.remoto(app, "status", pid).get(str(pid), ""))
        linhas = texto.splitlines()
        self.relatorio.append(f"{app} {pid}: " + (linhas[0] if linhas else "sem status"))
        for l in linhas[1:]:
            if l.startswith(("vendido:", "enviado:", "retirado", "plano:", "aviso:", "recebido do correio:", "cartas do correio",
                             "ficou na mochila:")):
                self.relatorio.append("    " + l)
        log(f"{app} {pid}: " + (linhas[0] if linhas else "sem status"))

    def executar(self):
        log("rodada do correio começou" + (" (simulação)" if self.simular else ""))
        inicio = self.relogio()
        self.pausados = [app for app, _ in BOTS]
        try:
            self.pausar(forcar=True)
            iniciadas = self.preparar_todos()
            for i, (app, contas) in enumerate(BOTS):
                if i > 0:
                    log(f"pausa de {PAUSA_ENTRE_BOTS} s antes de {app}")
                    self.esperar(PAUSA_ENTRE_BOTS)
                prontas = iniciadas.get(app, [])
                self.esperar_prontas(app, prontas)
                for pid in prontas:
                    self.mandar(app, pid)
                    self.anotar(app, pid)
                    # Erro, item da lista na mochila ou não terminou: entra nas novas tentativas.
                    estado = self.estados(app).get(str(pid), {})
                    if estado.get("fase") != "concluido" or precisa_repescar(estado):
                        self.pendentes.append((app, pid))
                self.liberar(app)
                log(f"{app}: terminou em {int(self.relogio() - inicio) // 60} min")
        finally:
            for app in list(self.pausados):
                self.liberar(app)
            log("RELATÓRIO")
            for linha in self.relatorio:
                log(linha)
            log(f"rodada do correio terminou em {int(self.relogio() - inicio) // 60} min")

    def executar_rapido(self):
        """Limpeza rápida (pedido de 20/11): as 12 contas rodam o correio inteiro ao mesmo tempo, sem
        fila e sem pausa entre bots; cada bot volta a farmar quando as 4 contas dele terminam."""
        log("rodada RÁPIDA do correio começou")
        inicio = self.relogio()
        self.pausados = [app for app, _ in BOTS]
        try:
            self.pausar(forcar=True)
            rodando = {}
            for app, contas in BOTS:
                rodando[app] = []
                for pid in contas:
                    r = str(self.fly.remoto(app, "iniciar", pid, 0, 0).get(str(pid), "sem resposta"))
                    if r.startswith("iniciado"):
                        rodando[app].append(pid)
                    else:
                        log(f"{app} {pid}: não rodou ({r})")
                        self.relatorio.append(f"{app} {pid}: não rodou ({r})")
            # Repescagem (22/11): conta que terminou com erro ou com item da lista na mochila roda de
            # novo SOZINHA no bot (as 12 juntas às vezes têm as cartas ignoradas pelo jogo).
            repescar = {app: [] for app, _ in BOTS}
            repescadas = set()
            while any(rodando.values()) and self.relogio() - inicio < LIMITE_CONTA:
                self.dormir(CONSULTA)
                self.pausar()
                for app, contas in BOTS:
                    if not rodando[app]:
                        continue
                    e = self.estados(app)
                    for pid in list(rodando[app]):
                        estado = e.get(str(pid), {})
                        if estado.get("fase") in FIM:
                            rodando[app].remove(pid)
                            self.anotar(app, pid)
                            if precisa_repescar(estado):
                                if (app, pid) not in repescadas:
                                    repescar[app].append(pid)
                                else:
                                    self.pendentes.append((app, pid))
                    while not rodando[app] and repescar[app]:
                        pid = repescar[app].pop(0)
                        repescadas.add((app, pid))
                        r = str(self.fly.remoto(app, "iniciar", pid, 0, 0).get(str(pid), "sem resposta"))
                        log(f"{app} {pid}: repescagem sozinha ({r})")
                        self.relatorio.append(f"{app} {pid}: repescagem sozinha ({r})")
                        if r.startswith("iniciado"):
                            rodando[app].append(pid)
                    if not rodando[app]:
                        self.liberar(app)
                        log(f"{app}: terminou em {int(self.relogio() - inicio) // 60} min")
            for app, contas in BOTS:
                for pid in rodando[app]:
                    self.fly.remoto(app, "parar", pid)
                    self.anotar(app, pid)
                    log(f"{app} {pid}: passou de {LIMITE_CONTA // 60} min, parado")
                    self.pendentes.append((app, pid))
        finally:
            for app in list(self.pausados):
                self.liberar(app)
            log("RELATÓRIO")
            for linha in self.relatorio:
                log(linha)
            log(f"rodada rápida terminou em {int(self.relogio() - inicio) // 60} min")


TRAVA = Path(os.environ.get("TRAVA", "/tmp/correio-rodada.trava"))


def retentar(rodada, dormir=time.sleep, relogio=time.monotonic):
    """Depois da rodada: tenta de novo as contas pendentes, uma por vez em cada bot (os bots em
    paralelo), a cada INTERVALO_TENTATIVA, até TENTATIVAS_EXTRA vezes. Só o bot da conta pausa."""
    pendentes = list(dict.fromkeys(rodada.pendentes))
    for n in range(1, TENTATIVAS_EXTRA + 1):
        if not pendentes:
            return []
        log(f"nova tentativa {n}/{TENTATIVAS_EXTRA} em {INTERVALO_TENTATIVA // 60} min: "
            + ", ".join(f"{a.replace('ddbot-', '')} {p}" for a, p in pendentes))
        dormir(INTERVALO_TENTATIVA)
        fila = {app: [p for a, p in pendentes if a == app] for app, _ in BOTS}
        rodada.pausados = [app for app, contas in fila.items() if contas]
        rodada.relatorio = []
        ainda = []
        try:
            rodada.pausar(forcar=True)
            rodando = {}            # app -> (conta, início)
            while any(fila.values()) or rodando:
                for app in list(fila):
                    if app not in rodando and fila[app]:
                        pid = fila[app].pop(0)
                        r = str(rodada.fly.remoto(app, "iniciar", pid, 0, 0).get(str(pid), "sem resposta"))
                        log(f"{app} {pid}: nova tentativa {n} ({r})")
                        if r.startswith("iniciado"):
                            rodando[app] = (pid, relogio())
                        else:
                            ainda.append((app, pid))
                    if app not in rodando and not fila[app]:
                        rodada.liberar(app)
                if not rodando:
                    continue        # nenhuma rodando (ex.: conta offline): segue com o resto da fila
                dormir(CONSULTA)
                rodada.pausar()
                for app, (pid, inicio) in list(rodando.items()):
                    estado = rodada.estados(app).get(str(pid), {})
                    acabou = estado.get("fase") in FIM
                    if not acabou and relogio() - inicio >= LIMITE_TENTATIVA:
                        rodada.fly.remoto(app, "parar", pid)
                        estado = {"fase": "erro"}
                        acabou = True
                    if acabou:
                        del rodando[app]
                        rodada.anotar(app, pid)
                        if precisa_repescar(estado):
                            ainda.append((app, pid))
        finally:
            for app in list(rodada.pausados):
                rodada.liberar(app)
            for linha in rodada.relatorio:
                log(linha)
        pendentes = ainda
    if pendentes:
        log("ficaram pendentes depois das novas tentativas: "
            + ", ".join(f"{a.replace('ddbot-', '')} {p}" for a, p in pendentes))
    return pendentes


def rodada_em_andamento():
    """Outra rodada (ex.: uma manual) ainda rodando nesta máquina?"""
    try:
        pid = int(TRAVA.read_text())
        os.kill(pid, 0)
        return pid != os.getpid()
    except (OSError, ValueError):
        return False


def com_trava(funcao):
    if rodada_em_andamento():
        log("já existe uma rodada em andamento; esta não roda")
        return
    TRAVA.write_text(str(os.getpid()))
    try:
        funcao()
    finally:
        try:
            TRAVA.unlink()
        except OSError:
            pass


def proxima_rodada(agora_utc):
    """Próximo HORARIO local depois de agora (datetime UTC)."""
    hora, minuto = (int(x) for x in HORARIO.split(":"))
    fuso = datetime.timezone(datetime.timedelta(hours=FUSO_HORAS))
    local = agora_utc.astimezone(fuso)
    alvo = local.replace(hour=hora, minute=minuto, second=0, microsecond=0)
    if alvo <= local:
        alvo += datetime.timedelta(days=1)
    return alvo


def servico():
    fly = Fly()
    log(f"coordenador ligado; rodada {os.environ.get('RODADA', 'fila')} todo dia às {HORARIO} (UTC{FUSO_HORAS:+d})")
    while True:
        alvo = proxima_rodada(datetime.datetime.now(datetime.timezone.utc))
        log(f"próxima rodada: {alvo:%Y-%m-%d %H:%M}")
        while True:
            falta = (alvo - datetime.datetime.now(datetime.timezone.utc)).total_seconds()
            if falta <= 0:
                break
            time.sleep(min(falta, 300))
        try:
            # 24/11: rodada em fila (Pintinho primeiro, uma conta por vez) para testar se o bloqueio
            # das cartas é volume/ordem; RODADA=rapida volta às 12 contas juntas (padrão de 21/11).
            rodada = Rodada(fly)
            com_trava(rodada.executar_rapido if os.environ.get("RODADA", "fila") == "rapida" else rodada.executar)
            if rodada.pendentes:
                com_trava(lambda: retentar(rodada))
        except Exception as erro:
            log(f"rodada falhou: {type(erro).__name__}")


def main(argv):
    modo = argv[0] if argv else "servico"
    if modo == "servico":
        servico()
    elif modo == "agora-rapido":
        com_trava(Rodada(Fly()).executar_rapido)
    elif modo in ("agora", "simular", "agora-sem-voltar"):
        com_trava(Rodada(Fly(), simular=(modo == "simular"), voltar=(modo != "agora-sem-voltar")).executar)
    elif modo == "estado":
        fly = Fly()
        for app, _ in BOTS:
            for pid, estado in sorted(fly.remoto(app, "estado").items()):
                log(f"{app} {pid}: {estado}")
    else:
        raise SystemExit(__doc__)


if __name__ == "__main__":
    main(sys.argv[1:])
