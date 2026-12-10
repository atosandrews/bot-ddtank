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
CHANNEL = '/secret/celeste20261204-channel2.py'
PANEL = '/secret/celeste20261204-panel-pacto.py'
DETAIL = '/secret/celeste20261204-continuous-detail.py'
DESCRIPTOR = '/secret/celeste20261204-continuous-descriptor.json'
DETAIL_SHA256 = '46efe910601940e30d4c2255670f02e90ff40db232cd4523ffed721b3cfa0a29'
DESCRIPTOR_VALUE = {'schema': 1, 'app': 'ddbot-tribo-piatan', 'machine_id': '683e2d0f301128', 'fatal_policy': 'unchanged_stop_all', 'source_entry_sha256': 'b68fcb92ea82413343126345f851386efdf72efc362e4566a3be1a61dc53b591', 'bootstrap_sha256': '433af5e148c34f6c52f9c08181b95cb06c928133bd2ef70afc0d1c1cabab86d7', 'event_supervisor_sha256': '67beb5e6bed0fa4d3ff10d16a005d6d5ff5ff689501e79713dfc4c3de136f75e', 'continuous_sha256': '2d6465bb5e99dfb532a23fdc4cf96a7c63439751a3248579b24fe4bf31b5a980'}
PRESERVED = {'/secret/tribo-trial-runtime-approval.json': '16cce6b1f95f46fb7b7300c9cbfea0adde027e1197b3a8a0d0824c0bc385bc91', '/secret/tribo-continuo.py': '170076f8a91d86bae281826e29857ba8ee6c261a8c207c7b2d0e2ebc9005f97e', '/secret/tribo_continuous_guard.py': '0c21a754469ac83eb2413a42d44c4bcb69a3ba7c21d9c5b3a54b2c5bf7840a1a', '/secret/tribo-continuo.lua': 'ee5131025796dfabf18aeebda828177ea6b732a1adcc9d8876f7e4e99f4acb3a', '/secret/tribo_trial7_diagnostics.py': 'c022f600c13a10d42b5e0c398bf962763afc8c1c8be7fe513ee255a6be1ce591', '/app/lua/tribo_s2_engine.lua': '44810f5ab656ef676e6d7cb6b2f101de85f5c3e786a137cf949efe1b8564e943', '/secret/tribo-continuous-manifest.json': 'c2dd973293da46d7087e0465f89002d37c55db6e246c5ba6bd02b50b1ebe52a3', '/secret/tribo-first-victory.json': '094a803eb907fedcf346ed186155b8f420bbdd3c38302dcab4689f6aab7af113', '/secret/tribo-continuous-approval.json': '0be86a8969a808650743523e5c1395b22af20c2a9cd2fac4d760f5f75d6e39ef', '/secret/tribo-painel-pacto.py': '984c33a87f07b129418c8322d517e45fe39d62e50493e8bac2d7f635982e5f12', '/secret/tribo-painel-pacto.lua': '7739b57956ed51daad0974231871513675075dc762da1c89a49e71e5075705e5', '/secret/tribo_auxiliares.py': '704a19be33ea50aa0743dc180a73188d44e8d167c8080a46ed2c3d3bd553dbb7', '/app/tribo_pacto_relay_adapter.py': '05bdc5c22cfd63e1d1bf4daa9194228beff7f28d775f065335eb900e887a5d4a', '/secret/tribo-painel-pacto-manifest.json': 'ec1904ff12c76a03cca8119452e1b2ac6cd1090547015958b6845a85d8cc2149', '/secret/tribo-painel-pacto-approval.json': '5f800120e8a564e8bf579094603767235d4aefa95e8711d7fbf259a624031188', '/secret/tribo_canal2_entry.py': '471b7ab56374279bd1946514792a7d451e168b49f57a8da8f10c9fd844ea4ae7', '/secret/tribo-canal2-approval.json': '4ed626fc24607ed140257b10401372cff621c694311f0847c8d32f75c28e5a4d', '/secret/tribo-canal2-pins.json': 'fb5dea16732e8cc07f0b0442230dcbe9a3628fca3c8290a45a03e68eca25461c', '/secret/tribo-stage2-telemetry.lua': '1953a2bf2bad5a53541c0ee20da33671d5cd83f48c5a7cf3c12a6e339f0ddf32', '/secret/tribo_diagnostic_entry.py': '34c9b5d06bb155833ecffdf00fb5826d92a88452c9f6f2460e7091bcd48388a4', '/secret/tribo_diagnostic_detail.py': '60b470977f14d33d37e80a3590f260d6d1d93da26eda83e0d3eb29768719de50', '/secret/tribo-diagnostic-descriptor.json': '300b9dfa92196e110fa854c5e60deb7a8d9a7a1c30dacf33775a731e7e3cbe70', '/app/celeste20261204_bootstrap.py': '433af5e148c34f6c52f9c08181b95cb06c928133bd2ef70afc0d1c1cabab86d7', '/app/celeste20261204_guard.py': 'bb82f1a3c98f6d71e448b56bd20ec5683b1e7683e614fdbef1a88d8eecc56f34', '/app/celeste20261204_supervisor.py': '67beb5e6bed0fa4d3ff10d16a005d6d5ff5ff689501e79713dfc4c3de136f75e', '/app/celeste20261204_trial_entry.py': '773536b00409a79ca37ed94b3dc1a54aa668b2a2ee63caed9ed7cd683560a162', '/app/lua/celeste20261204_group.lua': 'e6d47febe995d4a8f1655118d0eaa8a575b69518297ef2dddb5ddfac4aa8b1e4', '/secret/celeste20261204-bot.yaml': '9c30d970d2d09ea7f2930f8949ba50e968fdd7b776a1656142da504666df0020', '/secret/celeste20261204-celeste.yaml': '1478709012d96d0a0c4abab8dfffe11985b3de8c6efe79e9fa43bba48e186d30', '/secret/celeste20261204-cltcasado.yaml': 'ac6640a231e3ec413014c96684d2aaaf70ae6ed42d8857464677848544851d48', '/secret/celeste20261204-destruidoroo.yaml': '5d52361b38e36388d88bab39c13f2c60a083c7a1570030efc543df4712c6b4e9', '/secret/celeste20261204-guguboy.yaml': 'e98c9ab7064ac4de4934ea97f554811417a690ea0b3b34e3a22239636c6e980f', '/secret/celeste20261204-relay.yaml': 'ebfb584c989e78e072862b59c47bbc712dde92c19edfea5905f77a64711479ba', '/secret/celeste20261204-trial-manifest.json': '71fe6ed4b3b6b09ec12f58f0a32b42da78d829befe65cd049d3fcdd0601baa23', '/secret/celeste20261204-trial.lua': '0dfba0452a458e7f2e143465e17c74b7c7db75e015b5476f6563a764409351a9', '/secret/celeste20261204-channel2.py': '92ca0ad20ba7f0e94750c902f52713a54e102eb936f6a7d8544ba05c686fb6cb', '/secret/celeste20261204-panel-pacto.py': 'b68fcb92ea82413343126345f851386efdf72efc362e4566a3be1a61dc53b591', '/secret/celeste20261204-continuous.py': '2d6465bb5e99dfb532a23fdc4cf96a7c63439751a3248579b24fe4bf31b5a980', '/secret/celeste20261204-continuous-telemetry.lua': '903b0add3e1aed97743f718a23101a2fa5e4ca74714a07d8694168c87568be44', '/secret/celeste20261204-continuous.lua': '00c40eae0993ba0792a0de90ca0d6bd1faa8940c748924a0e4411c43aec77409', '/secret/celeste20261204-victory-gate.py': '8cf827e9efbb615a0d6be2b5e06b9e5129ff07c8b66d8a5d2b5747e23f2ef77c'}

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
