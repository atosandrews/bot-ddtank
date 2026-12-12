"""Teste offline do iniciador simples da Tribo, com programas falsos (sem jogo, sem site, sem rede).

Roda DENTRO da imagem da Tribo (python3 e tribo_auth_profile de /app), com a pasta /secret da produção:
  docker run --rm --network none -v <iniciador>:/t:ro -v <producao/ddbot-tribo-piatan/secret>:/segredo:ro \
      <imagem da Tribo> python3 -I /t/teste_tribo_simples.py
"""
import importlib.util
import json
import os
import signal
import sys
import tempfile
import threading
import time
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

AQUI = Path(__file__).resolve().parent
spec = importlib.util.spec_from_file_location("tribo_simples", AQUI / "tribo_simples.py")
ts = importlib.util.module_from_spec(spec)
spec.loader.exec_module(ts)
SEGREDO = Path(os.environ.get("SEGREDO", "/segredo"))
CONFERIR_IP = ts.conferir_ip

FALSO_BOT = r'''#!/usr/bin/python3
import json, os, sys, time, signal
signal.signal(signal.SIGTERM, lambda *a: sys.exit(0))
d = os.environ["FAKE_DIR"]
c = open(d + "/cenario").read()
print(json.dumps({"msg": "bot listening"}), flush=True)
print(json.dumps({"level": "ERROR", "msg": "algum erro do bot"}), flush=True)
t = 0
while True:
    time.sleep(0.2); t += 0.2
    if c == "bot_cai" and t > 1.5:
        sys.exit(3)
'''

FALSO_RELAY = r'''#!/usr/bin/python3
import json, os, sys, time, signal
d = os.environ["FAKE_DIR"]
a = sys.argv[1:]
def contas():
    return sorted(int(x) for x in os.listdir(d + "/sessoes"))
if a[0] == "run":
    signal.signal(signal.SIGTERM, lambda *x: sys.exit(0))
    open(os.environ["FAKE_SOCK"], "w").close()
    print(json.dumps({"msg": "relay listening"}), flush=True)
    while True: time.sleep(0.2)
assert a[0] == "control" and a[1] == "-socket"
if a[3] == "-sessions":
    v = [{"session": 1000 + g, "game_ready": True, "bot_attached": True} for g in contas()]
    print(json.dumps({"ok": True, "value": v})); sys.exit(0)
assert a[3] == "-session" and a[5] == "-eval"
g = int(a[4]) - 1000
if a[6] == "return tribo_trial_liberar()":
    with open(d + "/liberadas", "a") as f: f.write(str(g) + "\n")
    print(json.dumps({"ok": True, "value": "ok"})); sys.exit(0)
liberadas = open(d + "/liberadas").read().split() if os.path.exists(d + "/liberadas") else []
gen = 1 if str(g) in liberadas else 0
runs = int(open(d + "/partidas").read()) if os.path.exists(d + "/partidas") else 0
print(json.dumps({"ok": True, "value": {"id": g, "mode": "continuous", "generation": gen, "stopped": False,
    "completed_runs": runs, "total_completed_runs": runs, "phase": "fighting", "map_id": 1122,
    "victories": runs, "defeats": 0}}))
'''

FALSO_LOGIN = r'''#!/usr/bin/python3
import json, os, re, sys, time, signal
signal.signal(signal.SIGTERM, lambda *x: sys.exit(0))
d = os.environ["FAKE_DIR"]
cfg = sys.argv[sys.argv.index("-config") + 1]
g = int(re.search(r"\bid: (\d+)", open(cfg, encoding="utf-8").read()).group(1))
with open(d + "/logins", "a") as f:
    f.write(json.dumps({"id": g, "ua": os.environ.get("CHROME_USER_AGENT"),
                        "headers": os.environ.get("CHROME_LAUNCHER_HEADERS_FILE"),
                        "proxy": os.environ.get("DD_AUTH_PROXY_URL")}) + "\n")
c = open(d + "/cenario").read()
if c == "bloqueio_%d" % g:
    print(json.dumps({"msg": "headless HTTP request", "status": 403, "kind": "forbidden"}), flush=True)
else:
    open(d + "/sessoes/%d" % g, "w").close()
    print(json.dumps({"msg": "headless game login confirmed", "character_id": g}), flush=True)
while True: time.sleep(0.2)
'''

FALSO_AUX = r'''import os, sys, time
open(os.environ.get("MARCA", "/tmp/aux-sem-marca"), "w").write(" ".join(sys.argv[1:]))
while True: time.sleep(0.2)
'''


class TesteIntervaloLogins(unittest.TestCase):
    def setUp(self):
        self.agora = 0.0
        self.inicios = []
        self.duracoes = iter((0, 0, 0, 0))
        self.tribo = ts.Tribo({}, {}, dormir=self.avancar, relogio=lambda: self.agora)
        self.tribo.ligar = self.ligar_falso

    def avancar(self, segundos):
        self.agora += segundos

    def ligar_falso(self, nome, *args):
        self.inicios.append((nome, self.agora))
        pronto_em = self.agora + next(self.duracoes)
        pronto = SimpleNamespace(is_set=lambda: self.agora >= pronto_em)
        self.tribo.filhos[nome] = SimpleNamespace(pronto=pronto, vivo=lambda: True, bloqueio=None)

    def test_quatro_inicios_sem_esperar_depois_do_ultimo(self):
        self.tribo.iniciar_logins()
        self.assertEqual(self.inicios, [(f"login-{c[0]}", 20*i) for i, c in enumerate(ts.CONTAS)])
        self.assertEqual(self.agora, 60)

    def test_login_lento_nao_sobrepoe_nem_acumula_atraso(self):
        self.duracoes = iter((3, 26, 1, 0))
        self.tribo.iniciar_logins()
        a, b, c, d = (t for _, t in self.inicios)
        self.assertEqual((a, b), (0, 20))
        self.assertGreaterEqual(c, b + 26)
        self.assertLess(c, b + 26.21)
        self.assertAlmostEqual(d, c + 20)

    def test_queda_durante_intervalo_impede_proximo_login(self):
        def queda(segundos):
            self.avancar(segundos)
            if self.agora >= 2:
                self.tribo.filhos[self.inicios[0][0]].bloqueio = "session_drop"
        self.tribo.dormir = queda
        with self.assertRaisesRegex(ts.Parar, "sessao_caiu"):
            self.tribo.iniciar_logins()
        self.assertEqual(len(self.inicios), 1)
        self.assertLess(self.agora, 3)

    def test_parada_durante_intervalo_cancela_a_fila(self):
        def cancelar(segundos):
            self.avancar(segundos)
            self.tribo.parando = True
        self.tribo.dormir = cancelar
        with self.assertRaisesRegex(ts.Parar, "parada_pedida"):
            self.tribo.iniciar_logins()
        self.assertEqual(len(self.inicios), 1)


class Base(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp(prefix="tribo-"))
        self.bin = self.tmp / "bin"
        (self.bin / "painel").mkdir(parents=True)
        for nome, fonte in (("ddbot", FALSO_BOT), ("ddrelay", FALSO_RELAY), ("ddrelay-login", FALSO_LOGIN)):
            (self.bin / nome).write_text(fonte)
            os.chmod(self.bin / nome, 0o755)
        (self.bin / "pacto.py").write_text(FALSO_AUX.replace('os.environ.get("MARCA", "/tmp/aux-sem-marca")',
                                                              repr(str(self.tmp / "pacto-ligado"))))
        (self.bin / "painel" / "celeste20261204_painel.py").write_text(
            FALSO_AUX.replace('os.environ.get("MARCA", "/tmp/aux-sem-marca")', repr(str(self.tmp / "painel-ligado"))))
        (self.bin / "celeste20261204_pacto_adapter.py").write_text("#!/usr/bin/python3\n")
        os.chmod(self.bin / "celeste20261204_pacto_adapter.py", 0o644)
        self.fake = self.tmp / "fake"
        (self.fake / "sessoes").mkdir(parents=True)
        self.cenario("normal")
        ts.BIN, ts.SECRET = self.bin, SEGREDO
        ts.CFG, ts.CTL, ts.DATA = self.tmp / "cfg", self.tmp / "ddctl", self.tmp / "data"
        ts.TMP = self.tmp
        ts.LOGINS.clear()
        ts.ESPERA_LOGIN, ts.ESPERA_SESSOES, ts.CONSULTA = 10, 10, 0.5
        # O intervalo real é coberto acima com relógio falso.
        intervalo = patch.object(ts, "INTERVALO_LOGINS", 0.4)
        intervalo.start()
        self.addCleanup(intervalo.stop)
        self.ip = []
        ts.conferir_ip = lambda: self.ip.append("conferido")
        preparar = self.preparar_original = ts.preparar.__wrapped__ if hasattr(ts.preparar, "__wrapped__") else ts.preparar

        def preparar_com_falso():
            amb = preparar()
            amb["FAKE_DIR"], amb["FAKE_SOCK"] = str(self.fake), str(ts.CTL / "ddrelay.sock")
            return amb
        preparar_com_falso.__wrapped__ = preparar
        ts.preparar = preparar_com_falso
        for var in ("COOKIE_TRIBO_PRINCIPAL", "COOKIE_TRIBO_CELESTE", "COOKIE_TRIBO_CLTCASADO",
                    "COOKIE_TRIBO_DESTRUIDOROO"):
            os.environ[var] = "cookie-falso-de-teste-" + var.lower()
        os.environ.pop("TRIBO_AUTH_PROFILE", None)
        self.saida = []
        self.log_original = ts.log
        ts.log = lambda status, **d: self.saida.append({"status": status, **d})

    def tearDown(self):
        ts.log = self.log_original
        ts.conferir_ip = CONFERIR_IP
        ts.preparar = self.preparar_original

    def cenario(self, c):
        (self.fake / "cenario").write_text(c)

    def status(self, nome):
        return [s for s in self.saida if s["status"] == nome]

    def rodar_main(self, parar_quando=None, limite=25):
        """Roda main(); quando parar_quando() for verdade, manda SIGTERM a si mesmo (como o Fly)."""
        fim = time.monotonic() + limite
        if parar_quando:
            def vigiar():
                while time.monotonic() < fim:
                    if parar_quando():
                        time.sleep(0.5)
                        os.kill(os.getpid(), signal.SIGTERM)
                        return
                    time.sleep(0.1)
                os.kill(os.getpid(), signal.SIGTERM)
            threading.Thread(target=vigiar, daemon=True).start()
        return ts.main()

    def sem_processos(self):
        """Nenhum programa falso deste teste ficou vivo."""
        vivos = []
        for p in Path("/proc").iterdir():
            if p.name.isdigit():
                try:
                    cmd = (p / "cmdline").read_bytes().replace(b"\0", b" ").decode()
                except OSError:
                    continue
                if str(self.tmp) in cmd:
                    vivos.append(cmd)
        return vivos


class TesteNormal(Base):
    def test_liga_tudo_libera_em_ordem_e_para_limpo(self):
        (self.fake / "partidas").write_text("3")
        codigo = self.rodar_main(lambda: self.status("continuous_progress") and (self.tmp / "painel-ligado").exists())
        self.assertEqual(codigo, 0, self.saida[-3:])
        self.assertEqual(self.ip, ["conferido"])
        self.assertEqual((self.fake / "liberadas").read_text().split(), ["38268", "5882", "1733", "82688"])
        logins = [json.loads(l)["id"] for l in (self.fake / "logins").read_text().splitlines()]
        self.assertEqual(logins, [82688, 38268, 5882, 1733])
        self.assertEqual((self.tmp / "pacto-ligado").read_text(), "servico 82688,38268,5882,1733")
        self.assertTrue((self.tmp / "painel-ligado").exists())
        self.assertEqual(os.stat(self.bin / "celeste20261204_pacto_adapter.py").st_mode & 0o777, 0o755)
        # arquivos que o painel da máquina lê (nomes e horas de login)
        nomes = "".join((ts.CFG / n).read_text(encoding="utf-8") for n in ("headless-bot.yaml", "convidadas.yaml", "convidadas2.yaml"))
        for nome in ("guguboy", "Celeste☻", "CLTCasado", "destruidorOO"):
            self.assertIn("name: " + nome, nomes)
        for conta in ts.IDS:
            linha = json.loads((self.tmp / f"login-painel-{conta}.log").read_text(encoding="utf-8").splitlines()[0])
            self.assertEqual((linha["character_id"], linha["msg"]), (conta, "headless game login confirmed"))
        prog = {s["character_id"]: s for s in self.status("continuous_progress")}
        self.assertEqual(set(prog), {82688, 38268, 5882, 1733})
        self.assertEqual(prog[82688]["total_completed_runs"], 3)
        self.assertEqual(self.status("continuous_stopped")[-1]["reason"], "parada_pedida")
        time.sleep(0.5)
        self.assertEqual(self.sem_processos(), [])

    def test_arquivos_de_config_iguais_aos_do_secret(self):
        self.rodar_main(lambda: bool(self.status("continuous_four_accounts_released")))
        cfg = ts.CFG
        self.assertEqual((cfg / "bot.yaml").read_bytes(), (SEGREDO / "celeste20261204-bot.yaml").read_bytes())
        self.assertEqual((cfg / "relay.yaml").read_bytes(), (SEGREDO / "celeste20261204-relay.yaml").read_bytes())
        self.assertIn(b"40.160.19.110:1503", (cfg / "relay.yaml").read_bytes())
        lua = (cfg / "tribo-trial.lua").read_bytes()
        self.assertEqual(lua, (SEGREDO / "celeste20261204-continuous-telemetry.lua").read_bytes() + b"\n"
                         + (SEGREDO / "celeste20261204-continuous.lua").read_bytes())
        for _, arquivo, sessao, var in ts.CONTAS:
            self.assertEqual((cfg / arquivo).read_bytes(), (SEGREDO / arquivo).read_bytes())
            self.assertEqual(json.loads((cfg / (sessao + ".json")).read_text())["cookie"], os.environ[var])
            self.assertEqual(os.stat(cfg / (sessao + ".json")).st_mode & 0o777, 0o600)

    def test_linha_error_do_bot_nao_derruba(self):
        # o ddbot falso escreve uma linha ERROR logo ao ligar; antes isso virava "wrapper_error"
        codigo = self.rodar_main(lambda: len(self.status("continuous_progress")) >= 4)
        self.assertEqual(codigo, 0)


class TesteParadas(Base):
    def test_bloqueio_no_login_para_tudo_e_nao_segue(self):
        self.cenario("bloqueio_5882")
        codigo = self.rodar_main()
        self.assertEqual(codigo, 1)
        self.assertTrue(self.status("continuous_stopped")[-1]["reason"].startswith("login_bloqueado:login-5882:http_403"))
        logins = [json.loads(l)["id"] for l in (self.fake / "logins").read_text().splitlines()]
        self.assertNotIn(1733, logins, "não pode tentar o login seguinte depois de um bloqueio")
        self.assertFalse((self.fake / "liberadas").exists())
        time.sleep(0.5)
        self.assertEqual(self.sem_processos(), [])

    def test_programa_principal_que_cai_encerra(self):
        self.cenario("bot_cai")
        codigo = self.rodar_main()
        self.assertEqual(codigo, 1)
        self.assertEqual(self.status("continuous_stopped")[-1]["reason"], "programa_saiu:farm")
        time.sleep(0.5)
        self.assertEqual(self.sem_processos(), [])

    def test_trava_impede_segunda_execucao(self):
        import fcntl
        ts.DATA.mkdir(parents=True)
        fd = os.open(ts.DATA / "active.lock", os.O_RDWR | os.O_CREAT)
        fcntl.flock(fd, fcntl.LOCK_EX)
        try:
            self.assertEqual(ts.main(), 1)
        finally:
            os.close(fd)
        self.assertEqual(self.status("continuous_stopped")[-1]["reason"], "ja_existe_outra_execucao")
        self.assertFalse(ts.CFG.exists(), "não pode montar nada com outra execução ativa")

    def test_cookie_faltando_nao_liga(self):
        os.environ.pop("COOKIE_TRIBO_CELESTE")
        self.assertEqual(ts.main(), 1)
        self.assertEqual(self.status("continuous_stopped")[-1]["reason"], "cookie_ausente_ou_invalido:COOKIE_TRIBO_CELESTE")
        self.assertFalse((self.fake / "logins").exists())


class TesteIpEPerfil(Base):
    def test_ip(self):
        ok = []
        conferir = CONFERIR_IP
        conferir(buscar=lambda t: ts.IP_FIXO, dormir=lambda s: ok.append(s))
        self.assertEqual(ok, [])
        with self.assertRaises(ts.Parar):
            conferir(buscar=lambda t: "1.2.3.4", dormir=lambda s: None)
        with self.assertRaises(ts.Parar):
            conferir(buscar=lambda t: (_ for _ in ()).throw(OSError()), dormir=lambda s: None)

    def test_perfil_sem_proxy_vai_para_os_logins(self):
        perfil = {"version": 1, "transport": "launcher_chromium87",
                  "proxy_url": "http://127.0.0.1:3128", "proxy_credentials": {"username": "ddbot", "password": "x" * 20},
                  "launcher_headers": {"x-dd-auth": "a", "x-hwid": "b", "x-dd-region": "c", "x-requested-with": "d"},
                  "user_agent": "Agente de teste"}
        os.environ["TRIBO_AUTH_PROFILE"] = json.dumps(perfil)
        try:
            self.rodar_main(lambda: bool(self.status("continuous_four_accounts_released")))
        finally:
            os.environ.pop("TRIBO_AUTH_PROFILE")
        logins = [json.loads(l) for l in (self.fake / "logins").read_text().splitlines()]
        self.assertTrue(all(l["ua"] == "Agente de teste" and l["headers"] and l["proxy"] is None for l in logins))
        self.assertEqual(json.loads(Path(logins[0]["headers"]).read_text())["x-hwid"], "b")


if __name__ == "__main__":
    unittest.main(verbosity=2)
