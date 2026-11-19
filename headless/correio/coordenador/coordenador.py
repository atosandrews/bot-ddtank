"""Coordenador do correio (app ddbot-correio no Fly). Todo dia às 22h (Brasília):

1. pausa o farm das 12 contas (cada uma termina a luta atual e não começa outra);
2. espera nenhuma conta estar lutando;
3. Formigueiro: uma conta por vez roda o correio (vende pérolas, arruma, manda cartas 1/s);
4. pausa de 2 minutos; Pintinho do mesmo jeito; pausa de 2 minutos; Olimpíadas;
5. libera o farm das 12 contas (sempre, mesmo se algo der errado).

Comanda os bots por `fly ssh console` (token FLY_API_TOKEN, secret deste app). O script
remoto.py vai pelo stdin e fala com o relay de cada bot. A senha da mochila nunca sai das
máquinas dos bots.

Uso: python3 -I coordenador.py servico | agora | agora-sem-voltar | simular | estado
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
ESPERA_LUTAS = 15 * 60        # no máximo isto esperando as lutas acabarem
LIMITE_CONTA = 15 * 60        # no máximo isto por conta; depois para a conta e segue
CONSULTA = 15                 # s entre consultas de estado

# Ordem da rodada e das contas (líder primeiro).
BOTS = [
    ("ddbot-formigueiro", [80728, 109945, 13719, 80711]),
    ("ddbot-pintinho", [14065, 116432, 116433, 117364]),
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


def campos(estado):
    """'fase=x luta=0 pausado=1 ...' -> {'fase': 'x', 'luta': '0', ...}"""
    return dict(p.split("=", 1) for p in str(estado).split() if "=" in p)


class Rodada:
    def __init__(self, fly, simular=False, dormir=time.sleep, relogio=time.monotonic, voltar=True):
        self.fly, self.simular, self.dormir, self.relogio = fly, simular, dormir, relogio
        self.voltar = voltar
        self.ultima_pausa = None

    def pausar_todos(self, forcar=False):
        if self.simular:
            return
        if not forcar and self.ultima_pausa is not None and self.relogio() - self.ultima_pausa < RENOVAR_PAUSA:
            return
        for app, _ in BOTS:
            self.fly.remoto(app, "pausar", PAUSA_FARM)
        self.ultima_pausa = self.relogio()

    def liberar_todos(self):
        if self.simular:
            return
        for app, _ in BOTS:
            r = self.fly.remoto(app, "liberar")
            log(f"{app}: farm liberado ({len(r)} contas)")

    def esperar_lutas(self):
        inicio = self.relogio()
        while self.relogio() - inicio < ESPERA_LUTAS:
            self.pausar_todos()
            lutando = []
            for app, _ in BOTS:
                for pid, estado in self.fly.remoto(app, "estado").items():
                    if campos(estado).get("luta") == "1":
                        lutando.append(pid)
            if not lutando:
                log("nenhuma conta lutando")
                return
            log(f"esperando {len(lutando)} conta(s) terminar a luta")
            self.dormir(CONSULTA)
        log("tempo de espera das lutas esgotado; seguindo (o correio não age durante luta)")

    def conta(self, app, pid):
        r = self.fly.remoto(app, "iniciar", pid, 1 if self.simular else 0)
        resposta = str(r.get(str(pid), "sem resposta"))
        log(f"{app} {pid}: {resposta}")
        if not resposta.startswith("iniciado"):
            return
        inicio = self.relogio()
        while self.relogio() - inicio < LIMITE_CONTA:
            self.dormir(CONSULTA)
            self.pausar_todos()
            estado = self.fly.remoto(app, "estado").get(str(pid))
            c = campos(estado)
            if c.get("fase") in FIM:
                log(f"{app} {pid}: {estado}")
                return
        self.fly.remoto(app, "parar", pid)
        log(f"{app} {pid}: passou de {LIMITE_CONTA // 60} min, parado")

    def executar(self):
        log("rodada do correio começou" + (" (simulação)" if self.simular else ""))
        try:
            self.pausar_todos(forcar=True)
            if not self.simular:
                self.esperar_lutas()
            for i, (app, contas) in enumerate(BOTS):
                if i > 0:
                    log(f"pausa de {PAUSA_ENTRE_BOTS} s antes de {app}")
                    fim = self.relogio() + PAUSA_ENTRE_BOTS
                    while self.relogio() < fim:
                        self.pausar_todos()
                        self.dormir(min(CONSULTA, max(fim - self.relogio(), 1)))
                for pid in contas:
                    self.conta(app, pid)
        finally:
            if self.voltar or self.simular:
                self.liberar_todos()
            else:
                for app, _ in BOTS:
                    self.fly.remoto(app, "pausar", 90 * 60)
                log("farm continua PARADO (por até 90 min) para conferência")
            log("rodada do correio terminou")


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
    log(f"coordenador ligado; rodada todo dia às {HORARIO} (UTC{FUSO_HORAS:+d})")
    while True:
        alvo = proxima_rodada(datetime.datetime.now(datetime.timezone.utc))
        log(f"próxima rodada: {alvo:%Y-%m-%d %H:%M}")
        while True:
            falta = (alvo - datetime.datetime.now(datetime.timezone.utc)).total_seconds()
            if falta <= 0:
                break
            time.sleep(min(falta, 300))
        try:
            Rodada(fly).executar()
        except Exception as erro:
            log(f"rodada falhou: {type(erro).__name__}")


def main(argv):
    modo = argv[0] if argv else "servico"
    if modo == "servico":
        servico()
    elif modo in ("agora", "simular", "agora-sem-voltar"):
        Rodada(Fly(), simular=(modo == "simular"), voltar=(modo != "agora-sem-voltar")).executar()
    elif modo == "estado":
        fly = Fly()
        for app, _ in BOTS:
            for pid, estado in sorted(fly.remoto(app, "estado").items()):
                log(f"{app} {pid}: {estado}")
    else:
        raise SystemExit(__doc__)


if __name__ == "__main__":
    main(sys.argv[1:])
