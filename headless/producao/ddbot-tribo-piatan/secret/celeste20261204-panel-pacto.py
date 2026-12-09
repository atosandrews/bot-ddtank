"""Adds only panel/PACTO auxiliaries to the unchanged continuous farm runner."""
import hashlib
import importlib.util
import json
import os
from pathlib import Path
import re
import sys

APP="ddbot-tribo-piatan"
RUN_ID = 'continuous20261204-celeste1'
SOURCE="9d1300e56950cd72b851dc71b2ced46246c47b81"
IPV4="209.71.127.115"
PARENT = '/secret/celeste20261204-continuous.py'
AUX = '/secret/celeste20261204-auxiliares.py'
ADAPTER = '/app/celeste20261204_pacto_adapter.py'
LUA = '/secret/celeste20261204-continuous.lua'
SELF = '/secret/celeste20261204-panel-pacto.py'
MANIFEST = '/secret/celeste20261204-continuous-manifest.json'
APPROVAL = '/secret/celeste20261204-continuous-approval.json'
INSTRUCTIONS_SHA = '8f0a11701e659f94198747397b71c2c44b960938fe51361c6f5f2f9a57b9831e'
FIXED = {'/app/lua/tribo_s2_engine.lua': '44810f5ab656ef676e6d7cb6b2f101de85f5c3e786a137cf949efe1b8564e943', '/app/pacto.py': '737061f14d4d2f627f1e98c00e2b77d6d9404a77060969e47debd8dbceb246ce', '/app/painel/coletor_fly.py': '7302f2879a3aa537ba34fa757d8208845afba6b7e8fc02fdfc6d9c3c02d6e6fa', '/app/painel/nomes.json': '4565bc56e66a3a6f4eeb6da4aa55ae942c2730f0022b2c7c8a1e9d96544cb7b2', '/app/celeste20261204_bootstrap.py': '433af5e148c34f6c52f9c08181b95cb06c928133bd2ef70afc0d1c1cabab86d7', '/secret/celeste20261204-continuous.py': '2d6465bb5e99dfb532a23fdc4cf96a7c63439751a3248579b24fe4bf31b5a980', '/secret/celeste20261204-continuous-guard.py': '746f40770e3cfb521f42f1366c58b771a150bc646b06e3c8058379be75fd6fb7', '/secret/celeste20261204-diagnostics.py': 'd1e326b3a810f6fcaa2254a3ee9bad7c9458cf291fdf9124b75475ec67dc23fd', '/secret/celeste20261204-victory-gate.py': '8cf827e9efbb615a0d6be2b5e06b9e5129ff07c8b66d8a5d2b5747e23f2ef77c', '/secret/celeste20261204-continuous-contract.json': '8f0a11701e659f94198747397b71c2c44b960938fe51361c6f5f2f9a57b9831e', '/app/painel/celeste20261204_painel.py': '3ebfa028fc35571b79c92a8817b09fbf081c948d7e16979cd9449b0d9f119c5b'}
AUX_POLICY = {'panel': True, 'pacto': True, 'mail': False, 'free_only': True, 'bag_secret_ids': [82688, 38268, 5882, 1733], 'min_mem_available_kb': 61440}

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
