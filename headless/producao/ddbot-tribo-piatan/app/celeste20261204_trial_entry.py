"""Separate manual one-party trial. No continuous promotion is performed here."""
import hashlib
import importlib.util
import json
import os
from pathlib import Path

APP = "ddbot-tribo-piatan"
MID = "683e2d0f301128"
IMAGE_SHA = "sha256:3dc4e6836af963045b1db9d0e2e72c96bea9433049cb038d9771721d059544a2"
BOOTSTRAP = "/app/celeste20261204_bootstrap.py"
MANIFEST = "/secret/celeste20261204-trial-manifest.json"
APPROVAL = "/secret/celeste20261204-trial-approval.json"
LEDGER = "/data/tribo-celeste-20261204/trial-1"

def require(ok):
    if not ok:
        raise ValueError("celeste_trial_binding_or_review_pending")

def load(name, path):
    spec = importlib.util.spec_from_file_location(name, path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module

def private_record(name, value):
    path = Path(LEDGER) / name
    fd = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW, 0o600)
    with os.fdopen(fd, "w", encoding="utf-8") as out:
        json.dump(value, out, sort_keys=True, separators=(",", ":"))
        out.write("\n"); out.flush(); os.fsync(out.fileno())
    dfd = os.open(path.parent, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW)
    try: os.fsync(dfd)
    finally: os.close(dfd)

def main(argv=None):
    import sys
    args = sys.argv[1:] if argv is None else argv
    execute = args == ["--execute"]
    require(args in ([], ["--execute"]))
    manifest = json.loads(Path(MANIFEST).read_text("utf-8"))
    require(manifest["mode"] == "one_party_trial" and manifest["continuous_enabled"] is False)
    require(manifest["identity_is_real"] is True)
    for path, wanted in manifest["files"].items():
        require(hashlib.sha256(Path(path).read_bytes()).hexdigest() == wanted)
    for path, wanted in manifest["preserved_overlays"].items():
        require(hashlib.sha256(Path(path).read_bytes()).hexdigest() == wanted)
    app = load("celeste_separate_trial_bootstrap", BOOTSTRAP)
    if not execute:
        return app.main([])
    require(os.environ.get("FLY_APP_NAME") == APP and os.environ.get("FLY_MACHINE_ID") == MID)
    require(os.environ.get("FLY_IMAGE_REF", "").endswith("@" + IMAGE_SHA))
    approval = json.loads(Path(APPROVAL).read_text("utf-8"))
    require(approval.get("candidate_reviewed") is True and approval.get("identity_verified") is True)
    require(approval.get("engine_sha256") == manifest["engine_sha256"])
    require(approval.get("game_ids") == manifest["game_ids"])
    require(not Path(LEDGER).exists())
    parent = Path(LEDGER).parent
    parent.mkdir(mode=0o700, parents=True, exist_ok=True)
    require(not parent.is_symlink() and parent.is_dir() and parent.stat().st_mode & 0o077 == 0)
    captured = {}
    original_runtime = app.Runtime
    class Runtime(original_runtime):
        def record_progress(self, account, state):
            super().record_progress(account, state)
            captured[account] = {key: state.get(key) for key in
                ("id", "factory_count", "armed", "armed_stop_after", "released", "stopped",
                 "completed_runs", "victories", "defeats", "mailed_runs", "undelivered_runs", "phase", "map_id")}
    app.Runtime = Runtime
    original_run = app.run_trial
    def run(guard, profile=None):
        # The historical continuous module supplies only its existing direct-IP check.
        # Its main, authorization and old victory loader are never invoked.
        ip = load("celeste_existing_egress_check", "/secret/tribo-continuo.py")
        ip.verify_egress()
        original_run(guard, profile)
        ids = manifest["game_ids"]
        success = set(captured) == set(ids) and all(
            row["id"] == gid and row["factory_count"] == 1 and row["completed_runs"] == 1
            and row["victories"] == 1 and row["defeats"] == 0
            and row["armed"] is True and row["armed_stop_after"] == 1
            and row["released"] is False and row["stopped"] is True
            for gid, row in captured.items())
        outcome = {"schema": 1, "app": APP, "machine_id": MID, "mode": "one_party_trial",
            "game_ids": ids, "synthetic": False, "victory_observed": success,
            "engine_sha256": manifest["engine_sha256"],
            "manifest_sha256": hashlib.sha256(Path(MANIFEST).read_bytes()).hexdigest(),
            "states": {str(gid): row for gid, row in captured.items()},
            "continuous_enabled": False, "operator_outcome_review_pending": True}
        private_record("outcome.json", outcome)
        require(success)
        print(json.dumps({"app": APP, "status": "celeste_real_trial_victory_review_pending",
            "game_ids": ids, "continuous_enabled": False}), flush=True)
    app.run_trial = run
    return app.main(["--execute"])

if __name__ == "__main__":
    try: raise SystemExit(main())
    except Exception:
        print(json.dumps({"app": APP, "status": "celeste_trial_blocked_or_stopped",
            "retry": False, "private_details_suppressed": True}), flush=True)
        raise SystemExit(1)
