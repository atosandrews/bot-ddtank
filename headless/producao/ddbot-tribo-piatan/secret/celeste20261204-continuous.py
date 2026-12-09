"""Modo continuo CANDIDATO LOCAL. Nao executar ate receipt real e aprovacao separada.

Importar este modulo nao carrega produtos, le segredos ou faz IO/rede.
--execute exige arquivos publicos aprovados, IP fixo e ledger exclusivo.
"""
import argparse
import hashlib
import importlib.util
import json
import ipaddress
import urllib.request
import os
from pathlib import Path
import re
import signal
import stat
import subprocess
import sys
import threading
import time
from datetime import datetime, timezone

APP = "ddbot-tribo-piatan"
SOURCE = "9d1300e56950cd72b851dc71b2ced46246c47b81"
EXPECTED_IPV4 = "209.71.127.115"
REFLECTOR = "https://api.ipify.org?format=json"
BASE = '/app/celeste20261204_bootstrap.py'
BASE_SHA = '433af5e148c34f6c52f9c08181b95cb06c928133bd2ef70afc0d1c1cabab86d7'
BASE_MANIFEST = '/secret/celeste20261204-trial-manifest.json'
GUARD = '/secret/celeste20261204-continuous-guard.py'
LUA = '/secret/celeste20261204-continuous.lua'
DIAGNOSTICS = '/secret/celeste20261204-diagnostics.py'
ENGINE = "/app/lua/tribo_s2_engine.lua"
ENGINE_SHA = '44810f5ab656ef676e6d7cb6b2f101de85f5c3e786a137cf949efe1b8564e943'
DIAGNOSTICS_SHA = 'd1e326b3a810f6fcaa2254a3ee9bad7c9458cf291fdf9124b75475ec67dc23fd'
MANIFEST = '/secret/celeste20261204-continuous-manifest.json'
APPROVAL = '/secret/celeste20261204-continuous-approval.json'
FIRST_BATTLE = '/secret/celeste20261204-first-real-victory.json'
DATA = '/data/tribo-celeste-20261204/continuous'
RUN_ID = 'continuous20261204-celeste1'
VICTORY_GATE = '/secret/celeste20261204-victory-gate.py'
VICTORY_GATE_SHA = '8cf827e9efbb615a0d6be2b5e06b9e5129ff07c8b66d8a5d2b5747e23f2ef77c'
IMAGE_DIGEST = 'sha256:3dc4e6836af963045b1db9d0e2e72c96bea9433049cb038d9771721d059544a2'
TRIAL_MANIFEST_SHA = '71fe6ed4b3b6b09ec12f58f0a32b42da78d829befe65cd049d3fcdd0601baa23'


def load(name, path):
    spec = importlib.util.spec_from_file_location(name, path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def sha(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def read(path):
    value = json.loads(Path(path).read_text("utf-8"))
    if type(value) is not dict:
        raise ValueError("public_receipt_invalid")
    return value


def validate_static():
    if sha(BASE) != BASE_SHA or sha(DIAGNOSTICS) != DIAGNOSTICS_SHA or sha(ENGINE) != ENGINE_SHA:
        raise ValueError("base_artifact_changed")
    manifest = read(MANIFEST)
    wanted = {"/secret/tribo-continuo.py", GUARD, LUA, DIAGNOSTICS, ENGINE}
    files = manifest.get("files")
    if manifest.get("app") != APP or manifest.get("mode") != "continuous" or manifest.get("source_revision") != SOURCE or manifest.get("fixed_ipv4") != EXPECTED_IPV4 or type(files) is not dict or set(files) != wanted:
        raise ValueError("continuous_manifest_invalid")
    if any(type(v) is not str or not re.fullmatch("[a-f0-9]{64}",v) or sha(p)!=v for p,v in files.items()):
        raise ValueError("continuous_artifact_changed")
    return manifest


def validate_authorization(approval, base_manifest, ids):
    expected = {"app": APP, "mode": "continuous", "run_id": RUN_ID,
        "machine_id": os.environ.get("FLY_MACHINE_ID"), "image_digest": IMAGE_DIGEST,
        "manifest_sha256": base_manifest["loaded_manifest_sha256"],
        "continuous_manifest_sha256": sha(MANIFEST), "first_victory_receipt_sha256": sha(FIRST_BATTLE),
        "owner_start_authorized": True, "accounts_closed_confirmed": True, "start_notice_sent": True,
        "resource_receipt_verified_by_operator": True, "outcome_reviewed": True, "allow_farming_after_review": True,
        "region": "ord", "cpus": 2, "cpu_kind": "shared", "memory_mb": 512, "volume_gb": 1, "restart_policy": "no",
        "auth_material_mode": "TRIBO_SECRET_PROFILE", "auth_profile_copy_authorized": True,
        "engine_sha256": ENGINE_SHA, "source_trial_manifest_sha256": TRIAL_MANIFEST_SHA,
        "minimum_secrets_version": 152767598}
    if approval != expected or tuple(ids) != (82688, 38268, 5882, 1733) or not approval["machine_id"]:
        raise ValueError("celeste_continuous_authorization_invalid")
    if sha(VICTORY_GATE) != VICTORY_GATE_SHA:
        raise ValueError("celeste_victory_validator_changed")
    validator = load("celeste_verified_real_victory", VICTORY_GATE)
    validator.validate_receipt(read(FIRST_BATTLE))
    if any(type(os.environ.get("SENHA_MOCHILA_" + str(gid))) is not str
            or not os.environ.get("SENHA_MOCHILA_" + str(gid)) for gid in ids):
        raise ValueError("celeste_four_bag_secrets_pending")
    return approval


def normalize_sessions(value):
    if value is None: return []
    if type(value) is not list or any(type(row) is not dict for row in value):
        raise ValueError("session_list_invalid")
    result, seen = [], set()
    for row in value:
        sid = row.get("session")
        if type(sid) is str:
            if not re.fullmatch(r"[1-9][0-9]{0,19}", sid):
                raise ValueError("duplicate_or_invalid_session")
            number = int(sid)
            if str(number) != sid: raise ValueError("duplicate_or_invalid_session")
        elif type(sid) is int: number = sid
        else: raise ValueError("duplicate_or_invalid_session")
        if not 1 <= number < 2**64 or number in seen:
            raise ValueError("duplicate_or_invalid_session")
        seen.add(number); result.append({**row, "session": str(number)})
    return result


class PublicLog:
    def __init__(self, directory):
        self.directory = Path(directory)
        self.lock = threading.RLock()
        self.file_enabled = True

    def emit(self, status, **metadata):
        value = {"app":APP,"mode":"continuous","status":status,"checked_at_utc":datetime.now(timezone.utc).isoformat(),**metadata}
        encoded = (json.dumps(value,ensure_ascii=False,separators=(",",":"))+"\n").encode()
        if len(encoded)>16384:
            encoded = (json.dumps({"app":APP,"status":"continuous_public_event_too_large"})+"\n").encode()
        with self.lock:
            print(encoded.decode().rstrip("\n"),flush=True)
            if not self.file_enabled:
                return
            path = self.directory/"events.jsonl"
            try:
                if path.exists() and path.stat().st_size+len(encoded)>1<<20:
                    os.replace(path,self.directory/"events.previous.jsonl")
                fd = os.open(path,os.O_WRONLY|os.O_CREAT|os.O_APPEND|os.O_NOFOLLOW,0o600)
                with os.fdopen(fd,"wb") as target:
                    target.write(encoded);target.flush()
            except OSError:
                self.file_enabled = False
                print(json.dumps({"app":APP,"status":"continuous_diagnostics_file_unavailable"}),flush=True)


def claim_run(run_id):
    import fcntl
    if run_id != RUN_ID:
        raise ValueError("continuous_run_id_invalid")
    directory = Path(DATA)
    directory.mkdir(mode=0o700,exist_ok=True)
    info=directory.lstat()
    if not stat.S_ISDIR(info.st_mode) or info.st_uid!=os.geteuid() or info.st_mode&0o077:
        raise ValueError("continuous_ledger_unsafe")
    lock = os.open(directory/"active.lock",os.O_RDWR|os.O_CREAT|os.O_NOFOLLOW,0o600)
    try:
        fcntl.flock(lock,fcntl.LOCK_EX|fcntl.LOCK_NB)
        run = directory/run_id
        run.mkdir(mode=0o700,exist_ok=True)
        info=run.lstat()
        if not stat.S_ISDIR(info.st_mode) or info.st_uid!=os.geteuid() or info.st_mode&0o077:
            raise ValueError("continuous_ledger_unsafe")
        fd = os.open(run/"started.json",os.O_WRONLY|os.O_CREAT|os.O_EXCL|os.O_NOFOLLOW,0o600)
        with os.fdopen(fd,"wb") as out:
            out.write(json.dumps({"app":APP,"mode":"continuous","run_id":run_id,"at_utc":datetime.now(timezone.utc).isoformat()}).encode());out.flush();os.fsync(out.fileno())
        for parent in (run,directory,directory.parent):
            dfd=os.open(parent,os.O_RDONLY|os.O_DIRECTORY|os.O_NOFOLLOW)
            try:os.fsync(dfd)
            finally:os.close(dfd)
        return lock,run
    except BaseException:
        os.close(lock)
        raise


CONTROL_QUERY_TIMEOUT = 20.0
CONTROL_QUERY_BUDGET = 60.0
CONTROL_QUERY_ATTEMPTS = 3
CONTROL_QUERY_RETRY_DELAY = 1.0
CONTROL_QUERY_MAX_OUTPUT = 1048576
STARTUP_BARRIER_TIMEOUT = 180.0
READONLY_DEADLINE_MESSAGE = "outcome_unknown: request deadline after submission; do not retry blindly"
IPC_CONTROL_MAX_ERROR = 8192
IPC_LOG_KEYS = frozenset(("time", "level", "msg", "session", "error"))


def ipc_client_disconnect(name, record):
    """Only native session-0 local control read/reset or response/disconnect errors."""
    if (name != "run" or type(record) is not dict or set(record) - IPC_LOG_KEYS
            or record.get("level") != "ERROR"
            or record.get("msg") != "relay session failed"
            or type(record.get("session")) is not int or record["session"] != 0):
        return None
    error = record.get("error")
    if (type(error) is not str or len(error) > IPC_CONTROL_MAX_ERROR
            or not all(32 <= ord(char) <= 126 for char in error)):
        return None
    # Native control.Server reads this private Unix socket, not a game socket.
    # Only the source-derived reset format is accepted; absent/raw variants fail closed.
    if (set(record) == IPC_LOG_KEYS and type(record.get("time")) is str
            and 1 <= len(record["time"]) <= 64
            and all(32 <= ord(char) <= 126 for char in record["time"])
            and error == "control read request: read unix /tmp/ddctl/ddrelay.sock->@: read: connection reset by peer"):
        return "connection_reset"
    match = re.fullmatch(r"control response: write unix [^\r\n]{1,4096}: (?:write: )?(broken pipe|connection reset by peer)", error)
    if match is None:
        return None
    return "broken_pipe" if match[1] == "broken pipe" else "connection_reset"


class ReadOnlyControlTimeout(Exception):
    """Only an outer deadline or the exact native pure-query deadline is retryable."""
    def __init__(self, kind):
        self.kind = kind if kind in ("outer_timeout", "native_readonly_deadline", "budget_exhausted") else "budget_exhausted"
        super().__init__("control_query_timeout")


def readonly_control_arguments(args):
    if args == ("-sessions",):
        return True
    return (len(args) == 4 and args[0] == "-session" and type(args[1]) is str
            and re.fullmatch(r"[1-9][0-9]{0,19}", args[1]) is not None
            and int(args[1]) < 2**64 and args[2:] == ("-eval", "return tribo_trial_estado()"))


def query_with_budget(runtime, guard, G, accepted=None, log=None, deadline=None):
    """Repeat pure snapshots only; every mutating command remains outside this path."""
    until = time.monotonic() + CONTROL_QUERY_BUDGET
    if deadline is not None:
        until = min(until, deadline)
    previous = getattr(runtime, "readonly_query_deadline", None)
    runtime.readonly_query_deadline = until
    try:
        for attempt in range(1, CONTROL_QUERY_ATTEMPTS + 1):
            if guard.stopped or runtime.supervisor.cancelled:
                raise ValueError("continuous_stopped")
            if time.monotonic() >= until:
                raise ValueError("control_query_timeout")
            try:
                value = query(runtime, guard, G, accepted)
                if time.monotonic() > until:
                    raise ReadOnlyControlTimeout("budget_exhausted")
                return value
            except ReadOnlyControlTimeout as error:
                if guard.stopped or runtime.supervisor.cancelled:
                    raise ValueError("continuous_stopped") from None
                if attempt == CONTROL_QUERY_ATTEMPTS or time.monotonic() >= until:
                    raise ValueError("control_query_timeout") from None
                if log is not None:
                    try:
                        log.emit("continuous_control_query_retry", attempt=attempt,
                                 maximum_attempts=CONTROL_QUERY_ATTEMPTS, reason=error.kind,
                                 budget_seconds=int(CONTROL_QUERY_BUDGET))
                    except Exception:
                        pass  # Optional retry diagnostics cannot change the stop policy.
                pause = min(CONTROL_QUERY_RETRY_DELAY, max(0, until - time.monotonic()))
                if pause:
                    time.sleep(pause)
        raise ValueError("control_query_timeout")
    finally:
        runtime.readonly_query_deadline = previous


def make_runtime(B,D,log):
    class Supervisor(B.supervisor_module.EventSupervisor):
        def __init__(self,guard):
            super().__init__(guard);self.sanitizer=D.Sanitizer()
        def ingest_line(self,name,line):
            event=None
            if type(line) is str and len(line)<=65536:
                try:
                    record = json.loads(line)
                    ipc_reason = ipc_client_disconnect(name, record)
                    if (ipc_reason is not None and name in self.owned
                            and not self.cancelled and not self.guard.stopped):
                        try:
                            operation = ("control_read_request" if record["error"].startswith("control read request: ")
                                         else "control_response")
                            log.emit("continuous_ipc_client_disconnected", source="run",
                                     operation=operation, reason=ipc_reason, retry=False)
                        except Exception:
                            pass
                        return {"action":"observe_public_metadata_only", "retry":False}
                    event=self.sanitizer.event(name,record)
                except (ValueError,TypeError,RecursionError):pass
            result=super().ingest_line(name,line)  # AUTHFATAL MATA ANTES DE IO.
            if event is not None:log.emit("continuous_auth_observation",event=event)
            return result
    class Runtime(B.Runtime):
        def __init__(self,*args,**kwargs):
            super().__init__(*args,**kwargs);self.supervisor=Supervisor(self.guard)
            self.metrics_at=-1;self.metrics_cache={}
        def spawn(self,name,argv):
            if name=="pacto":raise B.CandidateError("auxiliary_disabled")
            return super().spawn(name,argv)
        def readonly_control(self, args):
            if not readonly_control_arguments(args):
                raise B.CandidateError("control_command_scope")
            deadline = getattr(self, "readonly_query_deadline", None)
            remaining = CONTROL_QUERY_TIMEOUT if deadline is None else deadline - time.monotonic()
            if remaining <= 0:
                raise ReadOnlyControlTimeout("budget_exhausted")
            timeout = min(CONTROL_QUERY_TIMEOUT, remaining)
            with self.lock:
                if self.guard.stopped or self.supervisor.cancelled:
                    raise B.CandidateError("continuous_stopped")
                process = self.popen(["/app/ddrelay", "control", "-socket", "/tmp/ddctl/ddrelay.sock", *args],
                    env=self.environment, stdin=subprocess.DEVNULL, stdout=subprocess.PIPE,
                    stderr=subprocess.DEVNULL, start_new_session=True)
                tree = B.LinuxProcessTree(process)
                self.controls[process.pid] = tree
            untrack = False
            def cleanup_control():
                failed = False
                try: tree.kill_group()
                except BaseException: failed = True
                try: process.wait(timeout=2)
                except BaseException: failed = True
                try: alive = tree.is_alive()
                except BaseException: alive = True
                if failed or alive:
                    # Retain this owned tree for the outer fatal stop to try again.
                    raise B.CandidateError("control_query_cleanup_failed")
            try:
                try:
                    output, _ = process.communicate(timeout=timeout)
                except subprocess.TimeoutExpired:
                    cleanup_control()
                    untrack = True
                    raise ReadOnlyControlTimeout("outer_timeout") from None
                except BaseException:
                    cleanup_control()
                    untrack = True
                    raise B.CandidateError("control_query_failed") from None
                if tree.is_alive():
                    cleanup_control()
                untrack = True
            finally:
                if untrack:
                    with self.lock:
                        self.controls.pop(process.pid, None)
            if type(output) is not bytes or len(output) > CONTROL_QUERY_MAX_OUTPUT:
                raise B.CandidateError("control_query_invalid")
            try:
                value = json.loads(output)
            except (ValueError, TypeError, RecursionError):
                raise B.CandidateError("control_query_invalid") from None
            if type(value) is not dict:
                raise B.CandidateError("control_query_invalid")
            error = value.get("error")
            if (process.returncode != 0 and value.get("ok") is False and type(error) is dict
                    and error.get("code") == "outcome_unknown"
                    and error.get("message") == READONLY_DEADLINE_MESSAGE
                    and value.get("action_ids") in (None, [])):
                raise ReadOnlyControlTimeout("native_readonly_deadline")
            if process.returncode != 0 or value.get("ok") is not True:
                raise B.CandidateError("control_query_failed")
            return value.get("value")
        def control(self,*args):
            if readonly_control_arguments(args):
                value = self.readonly_control(args)
            else:
                value = super().control(*args)
            return normalize_sessions(value) if args==("-sessions",) else value
        def record_progress(self,account,state):
            keys=("phase","map_id","generation","completed_runs","total_completed_runs","victories","defeats")
            current=tuple(state.get(k) for k in keys)
            now=time.monotonic()
            if self.metrics_at<0 or now-self.metrics_at>=10:
                self.metrics_cache=self.memory_metrics();self.metrics_at=now
            if self.progress.get(account)!=current:
                self.progress[account]=current
                log.emit("continuous_progress",character_id=account,**dict(zip(keys,current)),**self.metrics_cache)
    return Runtime


def query(runtime,guard,G,accepted=None):
    rows=runtime.control("-sessions")
    if len(rows)!=4 or any(row.get("game_ready") is not True or row.get("bot_attached") is not True for row in rows):
        if accepted is not None:raise ValueError("session_drop")
        return None
    sessions=[row["session"] for row in rows]
    if accepted is not None and set(sessions)!=set(accepted.values()):raise ValueError("session_replaced")
    result={}
    for sid in sessions:
        state=runtime.control("-session",sid,"-eval","return tribo_trial_estado()")
        if type(state) is not dict or state.get("mode")!="continuous" or type(state.get("id")) is not int or state["id"] not in G.IDS or state["id"] in result:
            raise ValueError("continuous_identity_invalid")
        gid=state["id"]
        if accepted is not None and accepted.get(gid)!=sid:raise ValueError("session_identity_replaced")
        generation=state.get("generation")
        if type(generation) is not int or generation<0:raise ValueError("continuous_state_invalid")
        if generation==0:
            if accepted is not None:raise ValueError("continuous_generation_reset")
            continue
        if state.get("stopped") is not False:raise ValueError("continuous_wrapper_stopped")
        if any(type(state.get(k)) is not int or not 0<=state[k]<=2**53-1 for k in ("victories","defeats")):
            raise ValueError("continuous_state_invalid")
        event={key:state.get(key) for key in ("mode","generation","completed_runs","total_completed_runs","map_id","phase","valid","can_send")}
        event.update(id=gid,ready=True,stage="game")
        if guard.observe(event)["action"]=="stop_all":raise ValueError("continuous_guard_stopped")
        result[gid]=sid
        runtime.record_progress(gid,state)
    return result if set(result)==set(G.IDS) else None


def run_loop(B,G,D,guard,profile,log):
    environment=B.prepare_runtime()
    Path("/tmp/cfg/tribo-trial.lua").write_bytes(Path(LUA).read_bytes())
    direct=dict(profile);direct["proxy_url"],direct["proxy_credentials"]=None,None
    login_env=B.profile_module.materialize_profile(direct,"/tmp/cfg")
    if any(k in login_env for k in ("DD_AUTH_PROXY_URL","DD_AUTH_PROXY_CREDENTIALS_FILE")):
        raise ValueError("unexpected_proxy_environment")
    runtime=make_runtime(B,D,log)(guard,environment,login_environment=login_env)
    def check():
        if guard.stopped or runtime.supervisor.cancelled:raise ValueError("continuous_stopped")
    def wait(test,seconds):
        deadline=time.monotonic()+seconds
        while time.monotonic()<deadline:
            check()
            if test():return
            time.sleep(0.05)
        raise ValueError("startup_timeout")
    def stop_signal(signum,frame):
        guard.stop("operator_stop");runtime.stop(immediate=False);raise ValueError("operator_stop")
    previous={s:signal.getsignal(s) for s in (signal.SIGTERM,signal.SIGINT)}
    for s in previous:signal.signal(s,stop_signal)
    try:
        runtime.spawn("farm",["/app/ddbot","serve","-config","/tmp/cfg/bot.yaml"])
        wait(lambda:"farm" in runtime.ready_processes,20)
        runtime.spawn("run",["/app/ddrelay","run","-config","/tmp/cfg/relay.yaml"])
        wait(lambda:"run" in runtime.ready_processes and Path("/tmp/ddctl/ddrelay.sock").exists(),20)
        for gid,_,_,_,filename in B.ROWS:
            runtime.spawn("login-"+str(gid),["/app/ddrelay-login","login","-config","/tmp/cfg/"+filename,"-transport","launcher_chromium87","-status-file","/tmp/ddctl/login-"+str(gid)+".json","-coordination-dir","/tmp/tribo-auth-gate"])
            wait(lambda:guard.sessions[gid]["ready"],120)
        ready=[None]
        barrier_deadline = time.monotonic() + STARTUP_BARRIER_TIMEOUT
        def barrier():
            ready[0]=query_with_budget(runtime,guard,G,log=log,deadline=barrier_deadline)
            return ready[0] is not None
        wait(barrier,STARTUP_BARRIER_TIMEOUT)
        accepted=dict(ready[0])
        for gid in G.RELEASE_ORDER:
            if guard.release_session(gid)["action"]!="release_one_session":raise ValueError("release_order")
            if runtime.control("-session",accepted[gid],"-eval","return tribo_trial_liberar()")!="ok":raise ValueError("release_failed")
        log.emit("continuous_four_accounts_released")
        while not guard.stopped:
            check();query_with_budget(runtime,guard,G,accepted,log=log);time.sleep(1)
    except BaseException as error:
        known = frozenset(("operator_stop","startup_timeout","session_drop","session_replaced","session_identity_replaced",
            "continuous_identity_invalid","continuous_state_invalid","continuous_generation_reset","continuous_wrapper_stopped",
            "continuous_guard_stopped","release_order","release_failed","continuous_stopped","control_failed","control_invalid",
            "session_list_invalid","duplicate_or_invalid_session","control_query_timeout",
            "control_query_failed","control_query_invalid","control_query_cleanup_failed"))
        code = error.args[0] if error.args and type(error.args[0]) is str and error.args[0] in known else "continuous_runtime_error"
        if not guard.stopped:guard.stop(code)
        raise
    finally:
        try:runtime.stop(immediate=guard.reason!="operator_stop")
        finally:
            for s,handler in previous.items():signal.signal(s,handler)


class NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        return None

def observed_ipv4(timeout):
    def expired(signum, frame):
        raise ValueError("continuous_reflector_timeout")
    previous = signal.getsignal(signal.SIGALRM)
    signal.signal(signal.SIGALRM, expired)
    signal.setitimer(signal.ITIMER_REAL, timeout)
    try:
        opener = urllib.request.build_opener(urllib.request.ProxyHandler({}), NoRedirect())
        request = urllib.request.Request(REFLECTOR, headers={"Accept": "application/json", "Cache-Control": "no-cache"})
        with opener.open(request, timeout=timeout) as response:
            if response.status != 200 or response.geturl() != REFLECTOR:
                raise ValueError("continuous_reflector_invalid")
            body = response.read(257)
            if len(body) > 256:
                raise ValueError("continuous_reflector_invalid")
            value = json.loads(body)
            if type(value) is not dict or set(value) != {"ip"} or type(value["ip"]) is not str:
                raise ValueError("continuous_reflector_invalid")
            ip = ipaddress.IPv4Address(value["ip"])
            if str(ip) != value["ip"] or not ip.is_global:
                raise ValueError("continuous_reflector_invalid")
            return str(ip)
    finally:
        signal.setitimer(signal.ITIMER_REAL, 0)
        signal.signal(signal.SIGALRM, previous)

def verify_egress(fetch=observed_ipv4, clock=time.monotonic, sleep=time.sleep):
    deadline = clock() + 600
    for attempt in range(20):
        started = clock()
        if started >= deadline:
            break
        observed = None
        try:
            observed = fetch(min(5, deadline - started))
        except Exception:
            pass  # Nunca reter/exibir body, header, URL de erro ou excecao bruta.
        if observed == EXPECTED_IPV4 and clock() <= deadline:
            print(json.dumps({"app": APP, "trial_id": "continuous", "status": "continuous_egress_ready", "observed_ipv4": EXPECTED_IPV4}, separators=(",", ":")), flush=True)
            return
        print(json.dumps({"app": APP, "trial_id": "continuous", "status": "continuous_egress_waiting", "check": attempt + 1}, separators=(",", ":")), flush=True)
        pause = min(max(0, started + 30 - clock()), max(0, deadline - clock()))
        if pause:
            sleep(pause)
    raise ValueError("continuous_egress_timeout")


def main(argv=None):
    parser=argparse.ArgumentParser(description="Candidato continuo; default verifica somente arquivos.")
    parser.add_argument("--execute",action="store_true");args=parser.parse_args(argv)
    lock=None;guard=None;log=None
    try:
        validate_static();B=load("tribo_base_continuous",BASE)
        base_manifest=B.precreation(BASE_MANIFEST)
        G=load("tribo_continuous_guard",GUARD)
        if not args.execute:
            print(json.dumps({"app":APP,"status":"continuous_static_ready_no_start"}),flush=True);return 0
        approval,_,profile=B.check_start_authorization(APPROVAL,base_manifest)
        validate_authorization(approval,base_manifest,G.IDS)
        if type(profile) is not dict:raise ValueError("private_profile_missing")
        verify_egress()
        lock,directory=claim_run(approval["run_id"]);log=PublicLog(directory)
        B.public_status=lambda code,reason=None,character_id=None,**metrics:log.emit("continuous_core_status",runtime_status=code,reason=reason,character_id=character_id,**metrics)
        guard=G.ContinuousGuard()
        if guard.start(datetime.now(timezone.utc),True)["action"]!="prepare_only":raise ValueError("start_window_or_gate")
        D=load("tribo_continuous_diagnostics",DIAGNOSTICS)
        run_loop(B,G,D,guard,profile,log)
        return 0 if guard.reason=="operator_stop" else 1
    except BaseException:
        reason=guard.reason if guard is not None and guard.reason else "continuous_preflight_or_runtime_error"
        if log:log.emit("continuous_stopped_no_retry",reason=reason)
        else:print(json.dumps({"app":APP,"status":"continuous_blocked_no_start","reason":reason}),flush=True)
        return 0 if reason=="operator_stop" else 1
    finally:
        if lock is not None:os.close(lock)


if __name__=="__main__":
    raise SystemExit(main())
