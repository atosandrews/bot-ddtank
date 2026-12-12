from pathlib import Path
from types import SimpleNamespace
import json, os, signal, sys, time
signal.alarm(90)
def guard(event, args):
    if event.startswith(("socket.", "subprocess.", "os.exec", "os.spawn", "os.fork", "os.system")):
        raise PermissionError("Test only")
sys.addaudithook(guard)
class Parar(Exception):
    pass
BIN=CFG=CTL=Path("/nonexistent")
CONTAS=tuple((i, "dummy", None, None) for i in range(1,5))
INTERVALO_LOGINS = 20
ESPERA_LOGIN = 120
class Tribo:
    def __init__(self, ambiente, login_env, dormir=time.sleep, relogio=time.monotonic):
        self.ambiente, self.login_env = ambiente, login_env
        self.dormir, self.relogio = dormir, relogio
        self.filhos = {}
        self.aux = {}
        self.aux_em = {}
        self.progresso = {}
        self.parando = False

    def conferir(self):
        for nome, f in self.filhos.items():
            if f.bloqueio and f.bloqueio != "session_drop":
                raise Parar("login_bloqueado:" + nome + ":" + f.bloqueio)
            if not f.vivo():
                raise Parar("programa_saiu:" + nome)
            if f.bloqueio == "session_drop":
                raise Parar("sessao_caiu:" + nome)

    def esperar(self, teste, segundos, motivo):
        fim = self.relogio() + segundos
        while self.relogio() < fim:
            self.conferir()
            if teste():
                return
            self.dormir(0.2)
        raise Parar(motivo)

    def iniciar_logins(self):
        """Cada início exige a confirmação anterior e o intervalo mínimo entre contas."""
        proximo_inicio = self.relogio()
        for conta, arquivo, _, _ in CONTAS:
            while True:
                if self.parando:
                    raise Parar("parada_pedida")
                self.conferir()
                restante = proximo_inicio - self.relogio()
                if restante <= 0:
                    break
                self.dormir(min(0.2, restante))
            nome = f"login-{conta}"
            self.ligar(nome, [str(BIN / "ddrelay-login"), "login", "-config", str(CFG / arquivo),
                              "-transport", "launcher_chromium87", "-status-file", str(CTL / f"{nome}.json"),
                              "-coordination-dir", "/tmp/tribo-auth-gate"], self.login_env)
            proximo_inicio = self.relogio() + INTERVALO_LOGINS
            self.esperar(self.filhos[nome].pronto.is_set, ESPERA_LOGIN, "login_demorou:" + str(conta))
class TestOnly(Tribo):
    def ligar(self, name, *_ignored):
        self.starts.append(self.relogio())
        stub=SimpleNamespace(vivo=lambda: True, pronto=SimpleNamespace(is_set=lambda: True),bloqueio=None)
        self.filhos[name]=stub
        return stub
def report(stage,**data):
    print("IAD-CHECK "+json.dumps(dict(stage=stage,**data),separators=(",",":")),flush=True)
if __name__=="__main__":
    assert os.environ.get("FLY_REGION")=="iad"
    assert INTERVALO_LOGINS==20
    memory_kib=int(next(line for line in Path("/proc/meminfo").read_text().splitlines() if line.startswith("MemTotal:")).split()[1])
    report("started",region=os.environ["FLY_REGION"],cpus=os.cpu_count(),guest_kib=memory_kib)
    if os.environ.get("LOCAL_DRYRUN")=="1":
        now=[0.0]
        def advance(s): now[0]+=s
        group=TestOnly({}, {},advance,lambda:now[0])
    else:
        group=TestOnly({}, {})
    group.starts=[]
    group.iniciar_logins()
    a=group.starts
    assert len(a)==4 and all(y-x>=20.0 for x,y in zip(a,a[1:]))
    report("complete",simulated=True,starts=[round(t-a[0],4) for t in a],gaps=[round(y-x,4) for x,y in zip(a,a[1:])])
