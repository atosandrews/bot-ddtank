#!/usr/bin/env python3
"""Iniciador simples da Tribo Piatan (10/12/2026, pedido do usuário: tirar a trava do Codex).

Faz o mesmo que a cadeia celeste20261204 (entry -> canal 2 -> painel/PACTO -> contínuo -> base), sem conferir
hashes, manifestos, aprovações nem recibo de vitória:
  1. trava de execução única em /data (o mesmo active.lock da cadeia antiga: as duas nunca rodam juntas);
  2. confere que a saída para a internet é o IP fixo do gateway (até 10 min, como antes);
  3. monta /tmp/cfg com as mesmas configurações (/secret/celeste20261204-*) e o Lua com a telemetria do estágio 2;
  4. liga ddbot, ddrelay e os 4 logins, na mesma ordem e com os mesmos argumentos;
  5. espera as 4 sessões e libera as contas na ordem 38268, 5882, 1733, 82688 (tribo_trial_liberar);
  6. liga o PACTO e o painel; escreve "continuous_progress" no log (o vigia do PC lê essas linhas).
Proteções mantidas: bloqueio de login (403/429, captcha, limite de IP, banimento, recusa) para TUDO e não
insiste; qualquer programa principal que sair encerra a máquina (o vigia-tribo do ddbot-correio religa).
Mudança de propósito: linha ERROR do ddbot/ddrelay não derruba mais a Tribo (era o "wrapper_error").
Nunca imprime cookies, senhas nem as linhas brutas dos programas.
"""
import fcntl
import ipaddress
import json
import os
import secrets
import signal
import subprocess
import sys
import threading
import time
import urllib.request
from datetime import datetime, timezone
from pathlib import Path

APP = "ddbot-tribo-piatan"
BIN = Path("/app")
SECRET = Path("/secret")
CFG = Path("/tmp/cfg")
CTL = Path("/tmp/ddctl")
TMP = Path("/tmp")
DATA = Path("/data/tribo-celeste-20261204/continuous")
IP_FIXO = "209.71.127.115"
REFLETOR = "https://api.ipify.org?format=json"
LUA_TELEMETRIA = "celeste20261204-continuous-telemetry.lua"
LUA_GRUPO = "celeste20261204-continuous.lua"
# (id no jogo, arquivo da conta, sessão, variável do cookie)
CONTAS = (
    (82688, "celeste20261204-guguboy.yaml", "sessao_lider", "COOKIE_TRIBO_PRINCIPAL"),
    (38268, "celeste20261204-celeste.yaml", "sessao_celeste", "COOKIE_TRIBO_CELESTE"),
    (5882, "celeste20261204-cltcasado.yaml", "sessao_conv1", "COOKIE_TRIBO_CLTCASADO"),
    (1733, "celeste20261204-destruidoroo.yaml", "sessao_conv2", "COOKIE_TRIBO_DESTRUIDOROO"),
)
IDS = tuple(c[0] for c in CONTAS)
ORDEM_LIBERAR = (38268, 5882, 1733, 82688)
# Login: o que conta como bloqueio do site (igual ao supervisor antigo).
LOGIN_FATAL = frozenset(("headless authentication waiting", "headless authentication failed",
                         "headless re-authentication failed", "headless HTTP authentication check failed"))
HTTP_BLOQUEIO = {"forbidden", "blocked", "challenge", "verification", "captcha", "rate_limit", "rate_limited",
                 "rejected", "ip_limit"}
CONSULTA = 10          # s entre leituras do estado (o antigo lia a cada 1 s)
ESPERA_SESSOES = 180   # s para as 4 sessões ficarem prontas
INTERVALO_LOGINS = 20  # segundos entre os inícios de dois logins
ESPERA_LOGIN = 120     # s por login
REINICIO_AUX = 60      # s mínimos entre religar PACTO/painel
# O painel da máquina lê os nomes destes 3 arquivos e as horas de login de /tmp/login-painel-<id>.log
# (a cadeia antiga criava os dois; sem eles o painel falha com "list index out of range").
NOMES_PAINEL = {
    "headless-bot.yaml": "characters:\n  - name: guguboy\n    website_id: 84324\n    id: 82688\n    upstream: 127.0.0.1:11401\n"
                         "  - name: Celeste☻\n    website_id: 38911\n    id: 38268\n    upstream: 127.0.0.1:11401\n",
    "convidadas.yaml": "characters:\n  - name: CLTCasado\n    website_id: 6531\n    id: 5882\n    upstream: 127.0.0.1:11401\n",
    "convidadas2.yaml": "characters:\n  - name: destruidorOO\n    website_id: 2382\n    id: 1733\n    upstream: 127.0.0.1:11401\n",
}
LOGINS = {}  # id -> {msg: linha pública do login, só msg/id/hora}


def log(status, **dados):
    print(json.dumps({"app": APP, "mode": "continuous", "iniciador": "simples", "status": status,
                      "checked_at_utc": datetime.now(timezone.utc).isoformat(), **dados},
                     ensure_ascii=False, separators=(",", ":")), flush=True)


class Parar(Exception):
    pass


def trava():
    DATA.mkdir(parents=True, mode=0o700, exist_ok=True)
    fd = os.open(DATA / "active.lock", os.O_RDWR | os.O_CREAT | os.O_NOFOLLOW, 0o600)
    try:
        fcntl.flock(fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
    except OSError:
        os.close(fd)
        raise Parar("ja_existe_outra_execucao")
    return fd


def ip_de_saida(tempo):
    abre = urllib.request.build_opener(urllib.request.ProxyHandler({}))
    pedido = urllib.request.Request(REFLETOR, headers={"Accept": "application/json", "Cache-Control": "no-cache"})
    with abre.open(pedido, timeout=tempo) as resposta:
        valor = json.loads(resposta.read(257))
    ip = ipaddress.IPv4Address(valor["ip"])
    return str(ip)


def conferir_ip(buscar=ip_de_saida, dormir=time.sleep, tentativas=20):
    for n in range(1, tentativas + 1):
        try:
            if buscar(5) == IP_FIXO:
                log("continuous_egress_ready", observed_ipv4=IP_FIXO)
                return
        except Exception:  # noqa: BLE001 - nunca mostra corpo/erro bruto
            pass
        log("continuous_egress_waiting", check=n)
        dormir(30)
    raise Parar("ip_de_saida_errado")


def perfil_de_login():
    """Variáveis do login (cabeçalhos/user-agent do launcher), sem proxy, como na base antiga."""
    texto = os.environ.get("TRIBO_AUTH_PROFILE")
    if not texto:
        return {}
    sys.path.insert(0, "/app")
    import tribo_auth_profile as perfil  # noqa: E402 - módulo da própria imagem (/app)
    direto = dict(perfil.validate_profile(texto))
    direto["proxy_url"], direto["proxy_credentials"] = None, None
    return perfil.materialize_profile(direto, str(CFG))


def preparar():
    CFG.mkdir(mode=0o700, exist_ok=False)
    CTL.mkdir(mode=0o700, exist_ok=False)
    for origem, destino in (("celeste20261204-bot.yaml", "bot.yaml"), ("celeste20261204-relay.yaml", "relay.yaml")):
        (CFG / destino).write_bytes((SECRET / origem).read_bytes())
    for _, arquivo, _, _ in CONTAS:
        (CFG / arquivo).write_bytes((SECRET / arquivo).read_bytes())
    for _, _, sessao, variavel in CONTAS:
        valor = os.environ.get(variavel, "")
        if not 16 <= len(valor) <= 8192 or any(c in valor for c in "\r\n\x00"):
            raise Parar("cookie_ausente_ou_invalido:" + variavel)
        fd = os.open(CFG / (sessao + ".json"), os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW, 0o600)
        with os.fdopen(fd, "w", encoding="utf-8") as saida:
            json.dump({"cookie": valor}, saida)
    # Lua do grupo com a telemetria do estágio 2 na frente (o que a camada do canal 2 fazia).
    (CFG / "tribo-trial.lua").write_bytes((SECRET / LUA_TELEMETRIA).read_bytes() + b"\n"
                                          + (SECRET / LUA_GRUPO).read_bytes())
    ambiente = {"PATH": os.environ.get("PATH", "/usr/local/bin:/usr/bin:/bin"), "LANG": "C.UTF-8",
                "TZ": "<-03>3", "DDBOT_API_KEY": secrets.token_hex(24)}
    for chave in ("GOGC", "DDBOT_ONNXRUNTIME_LIBRARY", "CAPTCHA_BANCO"):
        if chave in os.environ:
            ambiente[chave] = os.environ[chave]
    return ambiente


class Filho:
    def __init__(self, nome, argv, env, saida=None):
        self.nome, self.argv = nome, argv
        self.pronto = threading.Event()
        self.bloqueio = None
        self.proc = subprocess.Popen(argv, cwd=str(CFG), env=env, stdin=subprocess.DEVNULL,
                                     stdout=saida if saida is not None else subprocess.PIPE,
                                     stderr=subprocess.STDOUT, start_new_session=True)
        if saida is None:
            threading.Thread(target=self._ler, daemon=True).start()

    def _ler(self):
        for bruta in iter(self.proc.stdout.readline, b""):
            try:
                linha = json.loads(bruta.decode("utf-8", "replace"))
            except ValueError:
                continue
            if isinstance(linha, dict):
                self.observar(linha)
        self.proc.stdout.close()

    def observar(self, r):
        msg = r.get("msg")
        if (self.nome == "farm" and msg == "bot listening") or (self.nome == "run" and msg == "relay listening"):
            self.pronto.set()
        if not self.nome.startswith("login-"):
            return
        conta = int(self.nome.split("-", 1)[1])
        if msg in ("headless HTTP login confirmed", "headless game login confirmed") and r.get("character_id") == conta:
            LOGINS.setdefault(conta, {})[msg] = {"character_id": conta, "msg": msg, "time": r.get("time")}
        if msg == "headless game login confirmed" and r.get("character_id") == conta:
            log("login_confirmado", character_id=conta)
            self.pronto.set()
        elif msg == "headless HTTP request":
            status, tipo = r.get("status"), r.get("kind")
            if (type(status) is int and (status >= 400 or status < 100)) or (tipo not in (None, "", "ok")):
                self.bloqueio = f"http_{status}_{tipo if tipo in HTTP_BLOQUEIO else 'outro'}"
        elif msg in LOGIN_FATAL:
            self.bloqueio = "auth_refused"
        elif msg in ("headless connection ended", "headless connection failed"):
            self.bloqueio = self.bloqueio or "session_drop"

    def vivo(self):
        return self.proc.poll() is None

    def parar(self, matar=False):
        if not self.vivo():
            return
        try:
            os.killpg(self.proc.pid, signal.SIGKILL if matar else signal.SIGTERM)
        except OSError:
            pass


class Tribo:
    def __init__(self, ambiente, login_env, dormir=time.sleep, relogio=time.monotonic):
        self.ambiente, self.login_env = ambiente, login_env
        self.dormir, self.relogio = dormir, relogio
        self.filhos = {}
        self.aux = {}
        self.aux_em = {}
        self.progresso = {}
        self.parando = False

    def ligar(self, nome, argv, extra=None, saida=None, base=None):
        env = dict(self.ambiente if base is None else base)
        env.update(extra or {})
        f = Filho(nome, argv, env, saida)
        if nome in ("pacto", "painel"):
            self.aux[nome] = f
            self.aux_em[nome] = self.relogio()
        else:
            self.filhos[nome] = f
        log("programa_ligado", programa=nome)
        return f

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

    def controle(self, *args):
        p = subprocess.run([str(BIN / "ddrelay"), "control", "-socket", str(CTL / "ddrelay.sock"), *args],
                           env=self.ambiente, stdin=subprocess.DEVNULL, capture_output=True, timeout=20)
        if p.returncode != 0:
            raise RuntimeError("controle_falhou")
        valor = json.loads(p.stdout)
        if not isinstance(valor, dict) or not valor.get("ok"):
            raise RuntimeError("controle_invalido")
        return valor.get("value")

    def sessoes(self):
        """{id da conta: sessão} das 4 sessões prontas, ou None."""
        linhas = self.controle("-sessions") or []
        if len(linhas) != 4 or any(not l.get("game_ready") or not l.get("bot_attached") for l in linhas):
            return None
        resultado = {}
        for l in linhas:
            sessao = str(l["session"])
            estado = self.controle("-session", sessao, "-eval", "return tribo_trial_estado()")
            if not isinstance(estado, dict) or estado.get("id") not in IDS or estado["id"] in resultado:
                return None
            resultado[estado["id"]] = (sessao, estado)
        return resultado if set(resultado) == set(IDS) else None

    def anotar(self, estados):
        chaves = ("phase", "map_id", "generation", "completed_runs", "total_completed_runs", "victories", "defeats")
        for conta, (_, estado) in estados.items():
            atual = tuple(estado.get(k) for k in chaves)
            if self.progresso.get(conta) != atual:
                self.progresso[conta] = atual
                log("continuous_progress", character_id=conta, **dict(zip(chaves, atual)))

    def arquivos_do_painel(self):
        for nome, texto in NOMES_PAINEL.items():
            (CFG / nome).write_text(texto, encoding="utf-8")
        for conta in IDS:
            linhas = "".join(json.dumps(v, ensure_ascii=False, separators=(",", ":")) + "\n"
                             for v in LOGINS.get(conta, {}).values())
            (TMP / f"login-painel-{conta}.log").write_text(linhas, encoding="utf-8")

    def auxiliares(self):
        base = {"PATH": "/usr/local/bin:/usr/bin:/bin", "TZ": "<-03>3", "LANG": "C.UTF-8",
                "PYTHONUTF8": "1", "PYTHONUNBUFFERED": "1"}
        for nome in ("pacto", "painel"):
            f = self.aux.get(nome)
            if f is not None and f.vivo():
                continue
            if f is not None and self.relogio() - self.aux_em[nome] < REINICIO_AUX:
                continue
            if f is not None:
                log("auxiliar_saiu", programa=nome, codigo=f.proc.returncode)
            env = dict(base)
            if nome == "pacto":
                adaptador = BIN / "celeste20261204_pacto_adapter.py"
                try:
                    os.chmod(adaptador, 0o755)  # a cadeia antiga fazia o mesmo antes de ligar o PACTO
                except OSError:
                    pass
                env["DDRELAY"] = str(adaptador)
                env["COM_SENHA"] = ",".join(str(i) for i in IDS)
                for i in IDS:
                    if os.environ.get(f"SENHA_MOCHILA_{i}"):
                        env[f"SENHA_MOCHILA_{i}"] = os.environ[f"SENHA_MOCHILA_{i}"]
                argv = ["python3", "-I", str(BIN / "pacto.py"), "servico", env["COM_SENHA"]]
            else:
                env["PAINEL_MAQUINA"] = "/data/painel"
                argv = ["nice", "-n", "10", "python3", "-I", str(BIN / "painel" / "celeste20261204_painel.py"),
                        "--ao-vivo"]
            fd = os.open(f"/tmp/{'pacto' if nome == 'pacto' else 'painel'}.log",
                         os.O_WRONLY | os.O_CREAT | os.O_TRUNC | os.O_NOFOLLOW, 0o600)
            with os.fdopen(fd, "wb") as saida:
                # Os auxiliares não herdam o ambiente do ddbot (chave da API etc.), como antes.
                self.ligar(nome, argv, saida=saida, base=env)

    def rodar(self):
        bot = str(BIN / "ddbot")
        self.ligar("farm", [bot, "serve", "-config", str(CFG / "bot.yaml")],
                   {"GOMEMLIMIT": "128MiB", "DD_BOT_MEMORY_DIAGNOSTICS": "10s"})
        self.esperar(self.filhos["farm"].pronto.is_set, 20, "ddbot_nao_ficou_pronto")
        self.ligar("run", [str(BIN / "ddrelay"), "run", "-config", str(CFG / "relay.yaml")])
        self.esperar(lambda: self.filhos["run"].pronto.is_set() and (CTL / "ddrelay.sock").exists(), 20,
                     "ddrelay_nao_ficou_pronto")
        self.iniciar_logins()
        prontas = {}

        def todas():
            try:
                prontas["v"] = self.sessoes()
            except (RuntimeError, ValueError, subprocess.SubprocessError):
                prontas["v"] = None
            return prontas["v"] is not None

        self.esperar(todas, ESPERA_SESSOES, "sessoes_nao_ficaram_prontas")
        aceitas = {conta: sessao for conta, (sessao, _) in prontas["v"].items()}
        for conta in ORDEM_LIBERAR:
            if self.controle("-session", aceitas[conta], "-eval", "return tribo_trial_liberar()") != "ok":
                raise Parar("liberar_falhou:" + str(conta))
        log("continuous_four_accounts_released")
        self.arquivos_do_painel()
        self.auxiliares()
        proxima = 0.0
        while not self.parando:
            self.conferir()
            self.auxiliares()
            if self.relogio() >= proxima:
                proxima = self.relogio() + CONSULTA
                try:
                    estados = self.sessoes()
                except (RuntimeError, ValueError, subprocess.SubprocessError):
                    estados = None  # leitura falhou: não derruba (antes derrubava tudo)
                if estados:
                    self.anotar(estados)
            self.dormir(1)

    def parar(self):
        self.parando = True
        todos = list(self.aux.values()) + list(self.filhos.values())
        for f in todos:
            f.parar()
        fim = time.monotonic() + 5
        while time.monotonic() < fim and any(f.vivo() for f in todos):
            time.sleep(0.1)
        for f in todos:
            f.parar(matar=True)


def main():
    tribo = None
    fd = None

    def sinal(signum, frame):
        raise Parar("parada_pedida")

    signal.signal(signal.SIGTERM, sinal)
    signal.signal(signal.SIGINT, sinal)
    try:
        fd = trava()
        conferir_ip()
        ambiente = preparar()
        tribo = Tribo(ambiente, perfil_de_login())
        log("iniciando")
        tribo.rodar()
        return 0
    except Parar as e:
        motivo = str(e)
        log("continuous_stopped", reason=motivo)
        return 0 if motivo == "parada_pedida" else 1
    except Exception as e:  # noqa: BLE001 - registra só o tipo, nunca o conteúdo
        log("continuous_stopped", reason="erro_interno:" + type(e).__name__)
        return 1
    finally:
        if tribo is not None:
            tribo.parar()
        if fd is not None:
            os.close(fd)


if __name__ == "__main__":
    raise SystemExit(main())
