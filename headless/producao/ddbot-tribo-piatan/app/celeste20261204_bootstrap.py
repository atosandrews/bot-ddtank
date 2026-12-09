"""CANDIDATO LOCAL. Importar/verificar nao inicia produtos.

--precreation valida estrutura/artefatos; nao exige maquina nem cookies.
--execute exige aprovacao/runtime local, recursos e latch antes de qualquer filho.
Nenhuma dessas rotas foi executada contra produtos nesta preparacao.
"""
import argparse
import hashlib
import importlib.util
import json
import os
from pathlib import Path
import secrets
import signal
import stat
import subprocess
import sys
import threading
import time
from datetime import datetime, timezone

HERE = Path(__file__).resolve().parent


def local_module(name):
    spec = importlib.util.spec_from_file_location(name, HERE / (name + ".py"))
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


guard_module = local_module("celeste20261204_guard")
supervisor_module = local_module("celeste20261204_supervisor")
profile_module = local_module("tribo_auth_profile")
APP = "ddbot-tribo-piatan"
SOURCE = "9d1300e56950cd72b851dc71b2ced46246c47b81"
PUBLISHED = "5de47d5e1416a869170b243b9e77cc8064198ecfa747a210bcba32718e53b677"
RAW_GROUP = 'e6d47febe995d4a8f1655118d0eaa8a575b69518297ef2dddb5ddfac4aa8b1e4'
AUTH_UNSET = ("DD_AUTH_PROXY_URL", "DD_AUTH_PROXY_CREDENTIALS_FILE",
              "CHROME_LAUNCHER_HEADERS_FILE", "CHROME_USER_AGENT", "HTTP_PROXY",
              "HTTPS_PROXY", "ALL_PROXY", "http_proxy", "https_proxy", "all_proxy")
ROWS = ((82688, 'guguboy', 84324, 'sessao_lider', 'celeste20261204-guguboy.yaml'), (38268, 'Celeste☻', 38911, 'sessao_celeste', 'celeste20261204-celeste.yaml'), (5882, 'CLTCasado', 6531, 'sessao_conv1', 'celeste20261204-cltcasado.yaml'), (1733, 'destruidorOO', 2382, 'sessao_conv2', 'celeste20261204-destruidoroo.yaml'))
SESSIONS = {'sessao_lider': 'COOKIE_TRIBO_PRINCIPAL', 'sessao_celeste': 'COOKIE_TRIBO_CELESTE', 'sessao_conv1': 'COOKIE_TRIBO_CLTCASADO', 'sessao_conv2': 'COOKIE_TRIBO_DESTRUIDOROO'}
REQUIRED_FILES = frozenset(('/app/celeste20261204_bootstrap.py', '/app/celeste20261204_guard.py', '/app/celeste20261204_supervisor.py', '/app/celeste20261204_trial_entry.py', '/app/ddbot', '/app/ddrelay', '/app/ddrelay-login', '/app/lua/celeste20261204_group.lua', '/app/lua/instances/tribo.lua', '/app/lua/tribo_s2_engine.lua', '/app/pacto.py', '/app/tribo_auth_profile.py', '/app/tribo_linux_processes.py', '/secret/celeste20261204-bot.yaml', '/secret/celeste20261204-celeste.yaml', '/secret/celeste20261204-cltcasado.yaml', '/secret/celeste20261204-destruidoroo.yaml', '/secret/celeste20261204-guguboy.yaml', '/secret/celeste20261204-relay.yaml', '/secret/celeste20261204-trial.lua'))


class CandidateError(Exception):
    """Somente codigos constantes; nunca incluir excecao/ENV/log bruto."""


def public_status(code, reason=None, character_id=None, **metrics):
    value = {"app": APP, "status": code}
    if type(reason) is str and 0 < len(reason) <= 80 and all(c.isalnum() or c == "_" for c in reason):
        value["reason"] = reason
    if character_id in guard_module.IDS:
        value["character_id"] = character_id
    for key in ("map_id", "completed_runs", "mem_available_kb", "mem_total_kb", "owned_rss_kb",
                "min_mem_available_kb", "peak_owned_rss_kb"):
        if type(metrics.get(key)) is int and metrics[key] >= 0:
            value[key] = metrics[key]
    phase = metrics.get("phase")
    if type(phase) is str and 0 < len(phase) <= 40 and all(c.islower() or c == "_" for c in phase):
        value["phase"] = phase
    print(json.dumps(value, ensure_ascii=False), flush=True)


def sha(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def read_public_json(path):
    value = json.loads(Path(path).read_text("utf-8"))
    if not isinstance(value, dict):
        raise CandidateError("invalid_public_receipt")
    return value


def precreation(manifest_path):
    """Sem maquina, cookies, site, login, sockets ou processos."""
    m = read_public_json(manifest_path)
    if m.get("app") != APP or m.get("source_revision") != SOURCE:
        raise CandidateError("manifest_identity")
    files = m.get("files")
    if not isinstance(files, dict) or set(files) != REQUIRED_FILES:
        raise CandidateError("manifest_file_scope")
    for path, expected in files.items():
        if type(expected) is not str or len(expected) != 64 or sha(path) != expected:
            raise CandidateError("artifact_hash_mismatch")
    if files["/app/ddrelay-login"] != PUBLISHED or files["/app/lua/celeste20261204_group.lua"] != RAW_GROUP:
        raise CandidateError("published_or_group_pin")
    if (m.get("auth_profile") != "launcher_chromium87"
            or m.get("supported_auth_material_modes") != list(profile_module.MODES)
            or m.get("private_profile_schema_version") != 1):
        raise CandidateError("auth_profile")
    proof = m.get("build_proofs") or {}
    for name in ("ABI_help_network_none", "fake_linux_process_tree_network_none", "wrapper_and_guard_tests"):
        if proof.get(name) is not True:
            raise CandidateError("build_proof_pending")
    bot = Path("/secret/celeste20261204-bot.yaml").read_text("utf-8")
    relay = Path("/secret/celeste20261204-relay.yaml").read_text("utf-8")
    if "lua_dir: /app/lua\n" not in bot or "script: /tmp/cfg/tribo-trial.lua\n" not in relay:
        raise CandidateError("runtime_script_paths")
    if "formigueiro-grupo" in relay or "script: /tmp/cfg/script.lua" in relay:
        raise CandidateError("stale_generic_script_path")
    for gid, name, wid, stem, filename in ROWS:
        expected = (f"session_file: /tmp/cfg/{stem}.json\ncharacters:\n  - name: {name}\n"
                    f"    website_id: {wid}\n    id: {gid}\n    upstream: 127.0.0.1:11401\n")
        if Path("/secret/" + filename).read_text("utf-8") != expected:
            raise CandidateError("single_character_config")
    m["loaded_manifest_sha256"] = sha(manifest_path)
    return m


def check_start_authorization(approval_path, manifest):
    a = read_public_json(approval_path)
    if sys.platform != "linux" or os.geteuid() != 0:
        raise CandidateError("linux_root_required")
    if a.get("app") != APP or os.environ.get("FLY_APP_NAME") != APP:
        raise CandidateError("own_app_required")
    if a.get("machine_id") != os.environ.get("FLY_MACHINE_ID") or not a.get("machine_id"):
        raise CandidateError("machine_receipt_binding")
    if a.get("region") != "ord" or os.environ.get("FLY_REGION") != "ord":
        raise CandidateError("region_receipt_binding")
    if (a.get("cpus"), a.get("cpu_kind"), a.get("memory_mb"), a.get("volume_gb"), a.get("restart_policy")) != (2, "shared", 512, 1, "no"):
        raise CandidateError("runtime_resource_receipt")
    if a.get("manifest_sha256") != manifest.get("loaded_manifest_sha256") or not a.get("image_digest"):
        raise CandidateError("image_receipt_binding")
    for name in ("owner_start_authorized", "accounts_closed_confirmed", "start_notice_sent",
                 "resource_receipt_verified_by_operator"):
        if a.get(name) is not True:
            raise CandidateError("owner_or_runtime_confirmation_pending")
    if os.cpu_count() != 2 or not os.path.ismount("/data"):
        raise CandidateError("runtime_cpu_or_volume")
    if any(os.environ.get(name) for name in AUTH_UNSET):
        raise CandidateError("optional_auth_settings_must_be_unset")
    if any(not os.environ.get(name) for name in SESSIONS.values()):
        raise CandidateError("own_cookie_secret_missing")
    try:
        _, profile = profile_module.choose_profile(a, os.environ)
    except profile_module.ProfileError:
        raise CandidateError("auth_material_mode_or_profile_invalid") from None
    gates = {name: True for name in guard_module.REQUIRED_GATES}
    gates["durable_trial_latch_claimed"] = False
    return a, gates, profile


def claim_latch(directory="/data/tribo-celeste-20261204/trial-1"):
    """Unico claim duravel; nunca limpar, nem no rollback ou erro."""
    path = Path(directory)
    path.mkdir(mode=0o700, exist_ok=True)
    info = path.lstat()
    if not stat.S_ISDIR(info.st_mode) or info.st_uid != os.geteuid() or info.st_mode & 0o077:
        raise CandidateError("unsafe_latch_directory")
    parent_fd = os.open(path.parent, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW)
    try:
        os.fsync(parent_fd)  # Persistir tambem a criacao do diretorio novo em/data.
    finally:
        os.close(parent_fd)
    dfd = os.open(path, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW)
    try:
        try:
            fd = os.open("started.json", os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW, 0o600, dir_fd=dfd)
        except FileExistsError:
            raise CandidateError("trial_already_claimed") from None
        try:
            data = json.dumps({"app": APP, "source_revision": SOURCE, "game_ids": list(guard_module.IDS),
                               "requested_start_utc": datetime.now(timezone.utc).isoformat(),
                               "state": "claimed"}, sort_keys=True).encode()
            with os.fdopen(fd, "wb", closefd=False) as target:
                target.write(data)
                target.flush()
            os.fsync(fd)
        finally:
            os.close(fd)
        os.fsync(dfd)
    finally:
        os.close(dfd)


LinuxProcessTree = local_module("tribo_linux_processes").LinuxProcessTree


class Runtime:
    def __init__(self, guard, environment, popen=subprocess.Popen, login_environment=None):
        self.guard, self.environment, self.popen = guard, environment, popen
        self.lock = threading.RLock()
        self.supervisor = supervisor_module.EventSupervisor(guard)
        self.children = {}
        self.controls = {}
        self.ready_processes = set()
        self.reported_failure = False
        self.login_environment = dict(login_environment or {})
        self.progress = {}
        self.min_mem_available_kb = None
        self.peak_owned_rss_kb = 0
        if set(self.login_environment) - set(profile_module.NATIVE_ENV_NAMES):
            raise CandidateError("login_environment_scope")
        if set(environment) & set(profile_module.NATIVE_ENV_NAMES):
            raise CandidateError("base_environment_contains_auth_profile")

    def memory_metrics(self):
        values = {}
        try:
            for line in Path("/proc/meminfo").read_text().splitlines():
                name, _, rest = line.partition(":")
                if name in ("MemAvailable", "MemTotal"):
                    values["mem_available_kb" if name == "MemAvailable" else "mem_total_kb"] = int(rest.split()[0])
            pgids = {tree.pgid for tree in self.supervisor.owned.values()}
            rss = 0
            for entry in Path("/proc").iterdir():
                if not entry.name.isdigit():
                    continue
                try:
                    fields = (entry / "stat").read_text().rsplit(")", 1)[1].split()
                    if int(fields[2]) in pgids and fields[0] != "Z":
                        for line in (entry / "status").read_text().splitlines():
                            if line.startswith("VmRSS:"):
                                rss += int(line.split()[1])
                except (FileNotFoundError, ProcessLookupError):
                    continue
            values["owned_rss_kb"] = rss
            available = values.get("mem_available_kb")
            if available is not None:
                self.min_mem_available_kb = available if self.min_mem_available_kb is None else min(self.min_mem_available_kb, available)
            self.peak_owned_rss_kb = max(self.peak_owned_rss_kb, rss)
        except (OSError, ValueError, IndexError, AttributeError):
            pass  # Metricas opcionais nunca derrubam o trial.
        return values

    def record_progress(self, account, state):
        current = (state.get("phase"), state.get("map_id"), state.get("completed_runs"))
        metrics = self.memory_metrics()
        if self.progress.get(account) != current:
            self.progress[account] = current
            public_status("trial_progress", character_id=account, phase=current[0], map_id=current[1],
                          completed_runs=current[2], **metrics)

    def spawn(self, name, argv):
        allowed = {"farm": ["/app/ddbot", "serve", "-config", "/tmp/cfg/bot.yaml"],
                   "run": ["/app/ddrelay", "run", "-config", "/tmp/cfg/relay.yaml"]}
        for gid, _, _, _, filename in ROWS:
            allowed["login-" + str(gid)] = ["/app/ddrelay-login", "login", "-config", "/tmp/cfg/" + filename,
                "-transport", "launcher_chromium87", "-status-file", "/tmp/ddctl/login-" + str(gid) + ".json",
                "-coordination-dir", "/tmp/tribo-auth-gate"]
        with self.lock:
            if self.supervisor.cancelled or name in self.children or allowed.get(name) != list(argv):
                raise CandidateError("spawn_forbidden")
            env = dict(self.environment)
            env.pop("GOMEMLIMIT", None)
            env.pop("DD_BOT_MEMORY_DIAGNOSTICS", None)
            if name == "farm":
                env["GOMEMLIMIT"] = "128MiB"
                env["DD_BOT_MEMORY_DIAGNOSTICS"] = "10s"
            if name.startswith("login-"):
                env.update(self.login_environment)
            if name == "pacto":
                env["DDRELAY"] = "/bin/false"
            process = self.popen(argv, cwd="/tmp/cfg", env=env, stdin=subprocess.DEVNULL,
                stdout=subprocess.PIPE, stderr=subprocess.STDOUT, start_new_session=True, bufsize=0)
            self.children[name] = process
            self.supervisor.register(name, LinuxProcessTree(process))
            threading.Thread(target=self._read, args=(name, process), daemon=True).start()

    def _read(self, name, process):
        try:
            while True:
                line = process.stdout.readline(65537)
                if not line:
                    break
                with self.lock:
                    result = self.supervisor.ingest_line(name, line.decode("utf-8", "replace"))
                    if result.get("ready_process"):
                        self.ready_processes.add(result["ready_process"])
                    if self.supervisor.cancelled:
                        for tree in self.controls.values():
                            tree.kill_group()
                        if not self.reported_failure and self.guard.reason != "one_party_run_completed":
                            self.reported_failure = True
                            account = int(name.split("-", 1)[1]) if name.startswith("login-") else None
                            public_status("fatal_event_stop_requested_no_retry", self.guard.reason, account)
            process.wait()
            with self.lock:
                self.supervisor.child_exited(name)
                if self.supervisor.cancelled:
                    for tree in self.controls.values():
                        tree.kill_group()
                    if not self.reported_failure and self.guard.reason != "one_party_run_completed":
                        self.reported_failure = True
                        account = int(name.split("-", 1)[1]) if name.startswith("login-") else None
                        public_status("child_exit_stop_requested_no_retry", self.guard.reason, account)
        except BaseException:
            with self.lock:
                self.supervisor._stop_tree("wrapper_error", immediate=True)

    def stop(self, immediate=False):
        with self.lock:
            if not self.supervisor.cancelled:
                self.supervisor._stop_tree("wrapper_error", immediate=immediate)
            for tree in self.controls.values():
                tree.kill_group()
        if not immediate:
            time.sleep(0.2)
        with self.lock:
            self.supervisor.kill_survivors_after_grace()
        until = time.monotonic() + 2
        while time.monotonic() < until:
            with self.lock:
                trees = list(self.supervisor.owned.values()) + list(self.controls.values())
                alive = any(tree.is_alive() for tree in trees)
            if not alive:
                public_status("owned_process_groups_stopped", self.guard.reason,
                    min_mem_available_kb=self.min_mem_available_kb, peak_owned_rss_kb=self.peak_owned_rss_kb)
                return
            time.sleep(0.02)
        raise CandidateError("owned_process_group_survived_kill")

    def control(self, *args):
        valid = args == ("-sessions",) or (len(args) == 4 and args[0] == "-session"
            and type(args[1]) is str and 0 < len(args[1]) <= 128
            and all(c.isalnum() or c in "-_" for c in args[1]) and args[2] == "-eval"
            and args[3] in ("return tribo_trial_estado()", "return tribo_trial_liberar()"))
        if not valid:
            raise CandidateError("control_command_scope")
        with self.lock:
            if self.supervisor.cancelled:
                raise CandidateError("trial_stopped")
            process = self.popen(["/app/ddrelay", "control", "-socket", "/tmp/ddctl/ddrelay.sock", *args],
                env=self.environment, stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL,
                start_new_session=True)
            tree = LinuxProcessTree(process)
            self.controls[process.pid] = tree
        try:
            output, _ = process.communicate(timeout=5)
        except BaseException:
            tree.kill_group()
            raise CandidateError("control_failed") from None
        finally:
            with self.lock:
                self.controls.pop(process.pid, None)
        if process.returncode != 0:
            raise CandidateError("control_failed")
        value = json.loads(output)
        if not isinstance(value, dict) or not value.get("ok"):
            raise CandidateError("control_invalid")
        result = value.get("value")
        if args == ("-sessions",) and result is not None:
            if type(result) is not list:
                raise CandidateError("session_list_invalid")
            normalized, seen = [], set()
            for row in result:
                sid = row.get("session") if type(row) is dict else None
                if type(sid) is not int or not 1 <= sid < 2**64 or sid in seen:
                    raise CandidateError("duplicate_or_invalid_session")
                seen.add(sid); normalized.append({**row, "session": str(sid)})
            return normalized
        return result



def query_wrapper_sessions(runtime, guard, accepted_sessions=None):
    if guard.stopped:
        if guard.reason == "one_party_run_completed":
            return {}
        raise CandidateError("trial_stopped")
    sessions = runtime.control("-sessions") or []
    if not isinstance(sessions, list) or any(not isinstance(x, dict) for x in sessions):
        raise CandidateError("session_list_invalid")
    ready_sessions = [x.get("session") for x in sessions
                      if x.get("game_ready") and x.get("bot_attached", True)]
    if len(ready_sessions) != 4:
        return None
    if any(type(s) is not str for s in ready_sessions) or len(set(ready_sessions)) != 4:
        raise CandidateError("duplicate_or_invalid_session")
    if accepted_sessions is not None and set(ready_sessions) != set(accepted_sessions.values()):
        raise CandidateError("session_replaced")
    ready = {}
    pending = False
    for session_id in ready_sessions:
        s = runtime.control("-session", str(session_id), "-eval", "return tribo_trial_estado()")
        if not isinstance(s, dict):
            raise CandidateError("wrapper_identity_or_factory")
        count, gid = s.get("factory_count"), s.get("id")
        if type(count) is not int or count < 0 or count > 1:
            raise CandidateError("wrapper_factory_count")
        if count == 0:
            if s.get("stopped") or gid not in (None, 0, *guard_module.IDS):
                raise CandidateError("wrapper_stopped_or_unexpected_identity")
            pending = True
            continue
        if type(gid) is not int or gid not in guard_module.IDS or gid in ready:
            raise CandidateError("wrapper_duplicate_or_unexpected_identity")
        if accepted_sessions is not None and accepted_sessions.get(gid) != session_id:
            raise CandidateError("session_identity_replaced")
        if s.get("stopped") and s.get("completed_runs") != 1:
            raise CandidateError("wrapper_stopped_before_one_run")
        if s.get("armed") is not True or s.get("armed_stop_after") != 1:
            raise CandidateError("wrapper_not_armed")
        mid = s.get("map_id")
        if mid is not None and (type(mid) is not int or mid not in (0, 1122, 1123, 1124, 1126)):
            raise CandidateError("unexpected_game_map")
        if s.get("phase") == "fighting" and mid in (None, 0):
            raise CandidateError("fighting_map_unknown")
        ready[gid] = session_id
        if callable(getattr(runtime, "record_progress", None)):
            runtime.record_progress(gid, s)
        with runtime.lock:
            result = runtime.supervisor.consume({"id": gid, "stage": "game", "ready": True,
                "armed_stop_after": s.get("armed_stop_after"), "completed_runs": s.get("completed_runs"),
                "phase": s.get("phase")})
            if result["action"] == "stop_all":
                return ready  # Nao consultar de novo depois do termino da unica partida.
    return ready if not pending and set(ready) == set(guard_module.IDS) else None

def prepare_runtime():
    cfg = Path("/tmp/cfg")
    cfg.mkdir(mode=0o700, exist_ok=False)
    Path("/tmp/ddctl").mkdir(mode=0o700, exist_ok=False)
    for source, target in (("celeste20261204-bot.yaml", "bot.yaml"), ("celeste20261204-relay.yaml", "relay.yaml"),
                           ("celeste20261204-trial.lua", "tribo-trial.lua")):
        (cfg / target).write_bytes(Path("/secret/" + source).read_bytes())
    for _, _, _, _, filename in ROWS:
        (cfg / filename).write_bytes(Path("/secret/" + filename).read_bytes())
    for stem, variable in SESSIONS.items():
        value = os.environ[variable]
        if len(value) < 16 or len(value) > 8192 or any(c in value for c in "\r\n\x00"):
            raise CandidateError("private_cookie_invalid")
        fd = os.open(cfg / (stem + ".json"), os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW, 0o600)
        with os.fdopen(fd, "w", encoding="utf-8") as out:
            json.dump({"cookie": value}, out)
    return {"PATH": os.environ.get("PATH", "/usr/local/bin:/usr/bin:/bin"), "LANG": "C.UTF-8",
            "TZ": "<-03>3", "DDBOT_API_KEY": secrets.token_hex(24),
            **{key: os.environ[key] for key in ("GOGC", "DDBOT_ONNXRUNTIME_LIBRARY", "CAPTCHA_BANCO")
               if key in os.environ}}


def run_trial(guard, profile=None):
    runtime = Runtime(guard, prepare_runtime())
    direct = dict(profile)
    direct["proxy_url"], direct["proxy_credentials"] = None, None
    runtime.login_environment = profile_module.materialize_profile(direct, "/tmp/cfg")
    if any(key in runtime.login_environment for key in ("DD_AUTH_PROXY_URL", "DD_AUTH_PROXY_CREDENTIALS_FILE")):
        raise CandidateError("direct_profile_environment_invalid")
    deadline = time.monotonic() + 1800
    def check_deadline():
        if time.monotonic() >= deadline or runtime.supervisor.cancelled:
            raise CandidateError("trial_stopped_or_timeout")
    def wait_until(test, seconds):
        until = time.monotonic() + seconds
        while time.monotonic() < until:
            check_deadline()
            if test():
                return
            time.sleep(0.05)
        raise CandidateError("startup_timeout")
    def interrupted(signum, frame):
        runtime.stop(immediate=True)
        raise CandidateError("stop_signal")
    old_handlers = {s: signal.getsignal(s) for s in (signal.SIGTERM, signal.SIGINT)}
    for signum in old_handlers:
        signal.signal(signum, interrupted)
    try:
        runtime.spawn("farm", ["/app/ddbot", "serve", "-config", "/tmp/cfg/bot.yaml"])
        wait_until(lambda: "farm" in runtime.ready_processes, 20)
        runtime.spawn("run", ["/app/ddrelay", "run", "-config", "/tmp/cfg/relay.yaml"])
        wait_until(lambda: "run" in runtime.ready_processes and Path("/tmp/ddctl/ddrelay.sock").exists(), 20)
        for gid, _, _, _, filename in ROWS:
            runtime.spawn("login-" + str(gid), ["/app/ddrelay-login", "login", "-config", "/tmp/cfg/" + filename,
                "-transport", "launcher_chromium87", "-status-file", "/tmp/ddctl/login-" + str(gid) + ".json",
                "-coordination-dir", "/tmp/tribo-auth-gate"])
            wait_until(lambda: guard.sessions[gid]["ready"], 120)
        accepted_sessions = None
        def query_all():
            return query_wrapper_sessions(runtime, guard, accepted_sessions)
        ready = None
        def barrier():
            nonlocal ready
            ready = query_all()
            return ready is not None and all(s["armed"] for s in guard.sessions.values())
        wait_until(barrier, 600)
        accepted_sessions = dict(ready)
        for gid in guard_module.RELEASE_ORDER:
            with runtime.lock:
                if guard.release_session(gid)["action"] != "release_one_session":
                    raise CandidateError("release_order")
            if runtime.control("-session", str(ready[gid]), "-eval", "return tribo_trial_liberar()") != "ok":
                raise CandidateError("release_failed")
        # PACTO has no child and no launch permission in this bounded trial.
        public_status("one_party_trial_released")
        while not guard.stopped:
            check_deadline()
            if query_all() is None:
                raise CandidateError("session_missing")
            time.sleep(1.0)
        if guard.reason != "one_party_run_completed":
            raise CandidateError("trial_failed")
        public_status("one_party_run_completed_stopping")
    finally:
        try:
            runtime.stop(immediate=guard.reason != "one_party_run_completed")
        finally:
            for signum, handler in old_handlers.items():
                signal.signal(signum, handler)


def main(argv=None):
    parser = argparse.ArgumentParser(description="Candidato Tribo; default somente preflight estrutural.")
    parser.add_argument("--manifest", default="/secret/celeste20261204-trial-manifest.json")
    parser.add_argument("--approval", default="/secret/celeste20261204-trial-approval.json")
    parser.add_argument("--execute", action="store_true")
    args = parser.parse_args(argv)
    guard = None
    try:
        manifest = precreation(args.manifest)
        if not args.execute:
            public_status("precreation_structure_pass_no_start")
            return 0
        _, gates, profile = check_start_authorization(args.approval, manifest)
        # Existing owner-approved Tribo manual-start exception; all approval gates remain.
        claim_latch()
        gates["durable_trial_latch_claimed"] = True
        guard = guard_module.TrialGuard(gates)
        if guard.start(datetime.now(timezone.utc), True)["action"] != "prepare_only":
            raise CandidateError("start_window_changed_after_latch")
        run_trial(guard, profile)
        return 0
    except BaseException as error:
        reason = guard.reason if guard is not None and guard.reason else (
            error.args[0] if isinstance(error, CandidateError) and error.args else "local_preflight_or_runtime_error")
        public_status("blocked_or_stopped_no_retry_latch_preserved", reason)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
