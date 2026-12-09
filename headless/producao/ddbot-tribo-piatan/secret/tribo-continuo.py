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
import sys
import threading
import time
from datetime import datetime, timezone

APP = "ddbot-tribo-piatan"
SOURCE = "9d1300e56950cd72b851dc71b2ced46246c47b81"
EXPECTED_IPV4 = "209.71.127.115"
REFLECTOR = "https://api.ipify.org?format=json"
BASE = "/app/tribo_bootstrap.py"
BASE_SHA = "49b1ae185f1ed2fb937325c9aa3420e020f9a271e5eb66c7912889c6fc82ae5c"
BASE_MANIFEST = "/app/tribo-trial-manifest.json"
GUARD = "/secret/tribo_continuous_guard.py"
LUA = "/secret/tribo-continuo.lua"
DIAGNOSTICS = "/secret/tribo_trial7_diagnostics.py"
ENGINE = "/app/lua/tribo_s2_engine.lua"
ENGINE_SHA = "70ee5b438e282624c062b39341205aaea86093a97fa190bd224ae4560f738654"
DIAGNOSTICS_SHA = "c022f600c13a10d42b5e0c398bf962763afc8c1c8be7fe513ee255a6be1ce591"
MANIFEST = "/secret/tribo-continuous-manifest.json"
APPROVAL = "/secret/tribo-continuous-approval.json"
FIRST_BATTLE = "/secret/tribo-first-victory.json"
DATA = "/data/tribo-continuous"
RUN_ID = "continuous20261202-farm1"
VICTORY_OUTCOME_SHA = "368bd4e73feeb94e7254998b9debeaacbd5a7734918001ec8683b5e26bbcf91f"
VICTORY_PROOF_SHA = "8d60cd78523647e66b2685b5c552ff2798f227e09992c0958a1dddc9947cf402"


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
    receipt = read(FIRST_BATTLE)
    run_id = approval.get("run_id")
    expected = {"app":APP,"mode":"continuous","run_id":run_id,"machine_id":os.environ.get("FLY_MACHINE_ID"),
        "image_digest":approval.get("image_digest"),"manifest_sha256":base_manifest["loaded_manifest_sha256"],
        "continuous_manifest_sha256":sha(MANIFEST),"first_victory_receipt_sha256":sha(FIRST_BATTLE),
        "owner_start_authorized":True,"accounts_closed_confirmed":True,"start_notice_sent":True,
        "resource_receipt_verified_by_operator":True,"outcome_reviewed":True,"allow_farming_after_review":True,
        "region":"ord","cpus":2,"cpu_kind":"shared","memory_mb":512,"volume_gb":1,"restart_policy":"no",
        "auth_material_mode":"TRIBO_SECRET_PROFILE","auth_profile_copy_authorized":True}
    if approval != expected or not approval["machine_id"] or approval["image_digest"] != "sha256:3dc4e6836af963045b1db9d0e2e72c96bea9433049cb038d9771721d059544a2" or run_id != RUN_ID:
        raise ValueError("continuous_approval_invalid")
    wanted={str(i) for i in ids}
    if receipt.get("app") != APP or receipt.get("machine_id") != approval["machine_id"] or receipt.get("image_digest") != approval["image_digest"] or receipt.get("synthetic") is not False or receipt.get("game_ids") != list(ids) or receipt.get("engine_sha256") != ENGINE_SHA or receipt.get("source_outcome_sha256") != VICTORY_OUTCOME_SHA or receipt.get("source_victory_proof_sha256") != VICTORY_PROOF_SHA:
        raise ValueError("first_real_victory_receipt_invalid")
    for key, expected_count in (("completed_runs",1),("victories",1),("defeats",0)):
        counts=receipt.get(key)
        if type(counts) is not dict or set(counts)!=wanted or any(type(n) is not int or n!=expected_count for n in counts.values()):
            raise ValueError("first_real_victory_receipt_invalid")
    return approval


def normalize_sessions(value):
    if value is None:
        return []
    if type(value) is not list or any(type(row) is not dict for row in value):
        raise ValueError("session_list_invalid")
    result, seen = [], set()
    for row in value:
        sid = row.get("session")
        if type(sid) is not int or not 1<=sid<2**64 or sid in seen:
            raise ValueError("duplicate_or_invalid_session")
        seen.add(sid)
        result.append({**row,"session":str(sid)})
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


def make_runtime(B,D,log):
    class Supervisor(B.supervisor_module.EventSupervisor):
        def __init__(self,guard):
            super().__init__(guard);self.sanitizer=D.Sanitizer()
        def ingest_line(self,name,line):
            event=None
            if type(line) is str and len(line)<=65536:
                try:event=self.sanitizer.event(name,json.loads(line))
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
        def control(self,*args):
            value=super().control(*args)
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
        def barrier():
            ready[0]=query(runtime,guard,G)
            return ready[0] is not None
        wait(barrier,600)
        accepted=dict(ready[0])
        for gid in G.RELEASE_ORDER:
            if guard.release_session(gid)["action"]!="release_one_session":raise ValueError("release_order")
            if runtime.control("-session",accepted[gid],"-eval","return tribo_trial_liberar()")!="ok":raise ValueError("release_failed")
        log.emit("continuous_four_accounts_released")
        while not guard.stopped:
            check();query(runtime,guard,G,accepted);time.sleep(1)
    except BaseException as error:
        known = frozenset(("operator_stop","startup_timeout","session_drop","session_replaced","session_identity_replaced",
            "continuous_identity_invalid","continuous_state_invalid","continuous_generation_reset","continuous_wrapper_stopped",
            "continuous_guard_stopped","release_order","release_failed","continuous_stopped","control_failed","control_invalid",
            "session_list_invalid","duplicate_or_invalid_session"))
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
