"""Adds only panel/PACTO auxiliaries to the unchanged continuous farm runner."""
import hashlib
import importlib.util
import json
import os
from pathlib import Path
import re
import sys

APP="ddbot-tribo-piatan"
RUN_ID="continuous20261202-pacto1"
SOURCE="9d1300e56950cd72b851dc71b2ced46246c47b81"
IPV4="209.71.127.115"
PARENT="/secret/tribo-continuo.py"
AUX="/secret/tribo_auxiliares.py"
ADAPTER="/app/tribo_pacto_relay_adapter.py"
LUA="/secret/tribo-painel-pacto.lua"
SELF="/secret/tribo-painel-pacto.py"
MANIFEST="/secret/tribo-painel-pacto-manifest.json"
APPROVAL="/secret/tribo-painel-pacto-approval.json"
INSTRUCTIONS_SHA="28ed245a223d33f4cd5b8b0edd2a0efd73231c5b32f5481c744bd552fe3ab9d1"
FIXED={
 PARENT:"170076f8a91d86bae281826e29857ba8ee6c261a8c207c7b2d0e2ebc9005f97e",
 "/app/tribo_bootstrap.py":"49b1ae185f1ed2fb937325c9aa3420e020f9a271e5eb66c7912889c6fc82ae5c",
 "/secret/tribo_continuous_guard.py":"0c21a754469ac83eb2413a42d44c4bcb69a3ba7c21d9c5b3a54b2c5bf7840a1a",
 "/secret/tribo_trial7_diagnostics.py":"c022f600c13a10d42b5e0c398bf962763afc8c1c8be7fe513ee255a6be1ce591",
 "/app/lua/tribo_s2_engine.lua":"44810f5ab656ef676e6d7cb6b2f101de85f5c3e786a137cf949efe1b8564e943",
 "/app/painel/painel.py":"f77f53b633b034e1105cc917b3bf9692d0b4fb88fd81b47b9ab4168ba6632c09",
 "/app/painel/coletor_fly.py":"7302f2879a3aa537ba34fa757d8208845afba6b7e8fc02fdfc6d9c3c02d6e6fa",
 "/app/painel/nomes.json":"4565bc56e66a3a6f4eeb6da4aa55ae942c2730f0022b2c7c8a1e9d96544cb7b2",
 "/app/pacto.py":"737061f14d4d2f627f1e98c00e2b77d6d9404a77060969e47debd8dbceb246ce"}
AUX_POLICY={"panel":True,"pacto":True,"mail":False,"free_only":True,
            "bag_secret_ids":[82688,5882,1733],"min_mem_available_kb":61440}

def load(name,path):
    spec=importlib.util.spec_from_file_location(name,path)
    value=importlib.util.module_from_spec(spec);spec.loader.exec_module(value)
    return value

def sha(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()

def validate_static():
    value=json.loads(Path(MANIFEST).read_text(encoding="utf-8"))
    expected={"app","mode","source_revision","fixed_ipv4","instructions_sha256","files","auxiliaries"}
    if type(value)is not dict or set(value)!=expected or value.get("app")!=APP or value.get("mode")!="continuous" or value.get("source_revision")!=SOURCE or value.get("fixed_ipv4")!=IPV4 or value.get("instructions_sha256")!=INSTRUCTIONS_SHA or value.get("auxiliaries")!=AUX_POLICY:
        raise ValueError("auxiliary_manifest_invalid")
    files=value.get("files");wanted=set(FIXED)|{SELF,LUA,AUX,ADAPTER}
    if type(files)is not dict or set(files)!=wanted:
        raise ValueError("auxiliary_manifest_invalid")
    for path,expected_sha in files.items():
        if type(expected_sha)is not str or not re.fullmatch("[a-f0-9]{64}",expected_sha) or sha(path)!=expected_sha or path in FIXED and expected_sha!=FIXED[path]:
            raise ValueError("auxiliary_artifact_changed")
    return value

def make_runtime(parent,B,D,log,AuxManager,base_factory):
    BaseRuntime=base_factory(B,D,log)
    class Runtime(BaseRuntime):
        def __init__(self,*args,**kwargs):
            super().__init__(*args,**kwargs)
            self.aux=AuxManager(self,log,pacto_adapter_path=ADAPTER)
            self.aux_attempted=False;self.aux_monitor_failed=False
            original=self.supervisor.ingest_line
            sanitizer=D.Sanitizer()
            def ingest(name,line):
                event=None
                if type(line)is str and len(line)<=65536:
                    try:event=sanitizer.event(name,json.loads(line))
                    except (ValueError,TypeError,RecursionError):pass
                if event is not None and event.get("action") in ("stop_for_review","hard_stop_immediately"):
                    try:self.aux.stop(immediate=True)
                    except Exception:pass
                result=original(name,line)
                if self.supervisor.cancelled:
                    try:self.aux.stop(immediate=True)
                    except Exception:pass
                elif event is not None:
                    try:self.aux.record_login_event(name,event)
                    except Exception:log.emit("auxiliary_login_metadata_failed")
                return result
            self.supervisor.ingest_line=ingest
        def record_progress(self,account,state):
            super().record_progress(account,state)
            if not self.aux_attempted and len(self.guard.released)==4:
                try:
                    self.aux.start()
                    self.aux_attempted=bool(self.aux.started or self.aux.stopped)
                except Exception:
                    self.aux_attempted=True
                    log.emit("auxiliary_start_failed",reason="setup_failed")
            if self.aux_attempted and not self.aux_monitor_failed:
                try:self.aux.poll()
                except Exception:
                    self.aux_monitor_failed=True
                    try:self.aux.stop(immediate=True)
                    except Exception:pass
                    log.emit("auxiliary_monitor_failed",reason="auxiliaries_stopped")
        def stop(self,immediate=False):
            try:self.aux.stop(immediate=immediate)
            except Exception:log.emit("auxiliary_cleanup_failed")
            return super().stop(immediate=immediate)
    return Runtime

def configure_parent(parent,AuxManager):
    if getattr(parent,"auxiliary_mode_configured",False):
        raise ValueError("auxiliary_mode_already_configured")
    base_factory=parent.make_runtime
    parent.RUN_ID=RUN_ID;parent.MANIFEST=MANIFEST;parent.APPROVAL=APPROVAL;parent.LUA=LUA
    parent.validate_static=validate_static
    parent.make_runtime=lambda B,D,log:make_runtime(parent,B,D,log,AuxManager,base_factory)
    parent.auxiliary_mode_configured=True
    return parent

def main(argv=None):
    try:
        validate_static()
        parent=load("tribo_unchanged_continuous_parent",PARENT)
        aux=load("tribo_auxiliary_manager",AUX)
        # Only this new public executable needs permission; original four files stay intact.
        if "--execute" in (sys.argv[1:] if argv is None else argv):
            os.chmod(ADAPTER,0o755)
        return configure_parent(parent,aux.AuxManager).main(argv)
    except BaseException:
        print(json.dumps({"app":APP,"mode":"continuous","status":"auxiliary_bootstrap_blocked_no_start","reason":"auxiliary_preflight_failed"}),flush=True)
        return 1

if __name__=="__main__":raise SystemExit(main())
