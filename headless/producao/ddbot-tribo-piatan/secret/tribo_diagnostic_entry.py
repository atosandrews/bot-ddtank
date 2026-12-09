"""Pinned diagnostic outer entry; import/default never authenticates or starts farming."""
import argparse
import hashlib
import importlib.util
import json
import os
from pathlib import Path

APP="ddbot-tribo-piatan"
MID="683e2d0f301128"
IMAGE_DIGEST="sha256:3dc4e6836af963045b1db9d0e2e72c96bea9433049cb038d9771721d059544a2"
CHANNEL="/secret/tribo_canal2_entry.py"
PANEL="/secret/tribo-painel-pacto.py"
DETAIL="/secret/tribo_diagnostic_detail.py"
DESCRIPTOR="/secret/tribo-diagnostic-descriptor.json"
DETAIL_SHA256="60b470977f14d33d37e80a3590f260d6d1d93da26eda83e0d3eb29768719de50"
DESCRIPTOR_VALUE={"schema":1,"app":APP,"machine_id":MID,"fatal_policy":"unchanged_stop_all",
    "source_entry_sha256":"984c33a87f07b129418c8322d517e45fe39d62e50493e8bac2d7f635982e5f12",
    "bootstrap_sha256":"49b1ae185f1ed2fb937325c9aa3420e020f9a271e5eb66c7912889c6fc82ae5c",
    "event_supervisor_sha256":"fa8931d9a48f63f040b57a053893bb894b8d248a35dc8c15a3cefbbffb6ad0fb",
    "continuous_sha256":"170076f8a91d86bae281826e29857ba8ee6c261a8c207c7b2d0e2ebc9005f97e"}
PRESERVED={
    CHANNEL:"471b7ab56374279bd1946514792a7d451e168b49f57a8da8f10c9fd844ea4ae7",
    PANEL:DESCRIPTOR_VALUE["source_entry_sha256"],
    "/app/tribo_bootstrap.py":DESCRIPTOR_VALUE["bootstrap_sha256"],
    "/app/tribo_event_supervisor.py":DESCRIPTOR_VALUE["event_supervisor_sha256"],
    "/secret/tribo-continuo.py":DESCRIPTOR_VALUE["continuous_sha256"],
    "/app/lua/tribo_s2_engine.lua":"44810f5ab656ef676e6d7cb6b2f101de85f5c3e786a137cf949efe1b8564e943",
    "/secret/tribo-stage2-telemetry.lua":"1953a2bf2bad5a53541c0ee20da33671d5cd83f48c5a7cf3c12a6e339f0ddf32",
    "/secret/tribo-painel-pacto.lua":"7739b57956ed51daad0974231871513675075dc762da1c89a49e71e5075705e5",
}

def require(ok):
    if not ok:raise ValueError("diagnostic_entry_public_validation_failed")

def file_sha(path):
    target=Path(path);require(target.is_file()and not target.is_symlink())
    return hashlib.sha256(target.read_bytes()).hexdigest()

def descriptor_bytes():
    return (json.dumps(DESCRIPTOR_VALUE,sort_keys=True,separators=(",",":"))+"\n").encode()

def validate(environment=None,hasher=None,reader=None):
    environment=os.environ if environment is None else environment
    hasher=file_sha if hasher is None else hasher
    if reader is None:reader=lambda p:Path(p).read_bytes()
    require(environment.get("FLY_APP_NAME")==APP and environment.get("FLY_MACHINE_ID")==MID)
    ref=environment.get("FLY_IMAGE_REF","")
    require(type(ref)is str and ref.endswith("@"+IMAGE_DIGEST))
    require(len(DETAIL_SHA256)==64 and all(c in"0123456789abcdef"for c in DETAIL_SHA256))
    require(hasher(DETAIL)==DETAIL_SHA256 and reader(DESCRIPTOR)==descriptor_bytes())
    require(all(hasher(path)==wanted for path,wanted in PRESERVED.items()))
    return dict(DESCRIPTOR_VALUE)

def load(name,path):
    spec=importlib.util.spec_from_file_location(name,path)
    module=importlib.util.module_from_spec(spec);spec.loader.exec_module(module);return module

def main(argv=None):
    parser=argparse.ArgumentParser();parser.add_argument("--execute",action="store_true")
    args=parser.parse_args(argv)
    try:
        descriptor=validate()
        channel=load("tribo_preserved_current_channel",CHANNEL);channel.validate()
        require(channel.SOURCE_ENTRY==PANEL)
        panel=load("tribo_preserved_current_panel",PANEL)
        channel.install(panel)
        detail=load("tribo_pinned_stop_diagnostics",DETAIL);detail.install(panel,descriptor)
        return panel.main(["--execute"]if args.execute else[])
    except BaseException:
        print(json.dumps({"app":APP,"status":"diagnostic_entry_blocked_or_stopped","retry":False,"private_details_suppressed":True}),flush=True)
        return 1

if __name__=="__main__":raise SystemExit(main())
