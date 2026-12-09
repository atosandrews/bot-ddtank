"""Canal2 only in generated relay.yaml; import/default never starts products."""
import argparse
import hashlib
import importlib.util
import json
import os
from pathlib import Path
import stat
import uuid
from datetime import datetime, timezone

APP = "ddbot-tribo-piatan"
MACHINE = "683e2d0f301128"
RUN_ID = 'continuous20261204-celeste1'
SELF = '/secret/celeste20261204-channel2.py'
SOURCE_ENTRY = '/secret/celeste20261204-panel-pacto.py'
SOURCE_ENTRY_SHA = 'b68fcb92ea82413343126345f851386efdf72efc362e4566a3be1a61dc53b591'
SOURCE_RELAY = '/secret/celeste20261204-relay.yaml'
SOURCE_RELAY_SHA = 'ebfb584c989e78e072862b59c47bbc712dde92c19edfea5905f77a64711479ba'
RUNTIME_RELAY = "/tmp/cfg/relay.yaml"
RUNTIME_RELAY_SHA = 'ebfb584c989e78e072862b59c47bbc712dde92c19edfea5905f77a64711479ba'
MANIFEST = '/secret/celeste20261204-continuous-manifest.json'
MANIFEST_SHA = '63fdd7f1eaff2acb7e779721e3242d94d95df1c72bf92f080aeaef21640daf27'
APPROVAL = '/secret/celeste20261204-continuous-approval.json'
PINS = '/secret/celeste20261204-channel2-pins.json'
TAP = '/secret/celeste20261204-continuous-telemetry.lua'
TAP_SHA = '903b0add3e1aed97743f718a23101a2fa5e4ca74714a07d8694168c87568be44'
SOURCE_LUA = '/secret/celeste20261204-continuous.lua'
RUNTIME_LUA = '/tmp/cfg/celeste20261204-with-stage2-telemetry.lua'
OLD = b"  upstream: 52.223.30.208:1401"
NEW = b"  upstream: 52.223.30.208:1503"
MANUAL_RESTART_POLICY = "exclusive_lock_with_preserved_history"
PROTECTED_TIME_WINDOW_EXEMPT = True


def sha(raw):
    return hashlib.sha256(raw).hexdigest()


def pin_receipt(entry_sha256):
    """Public schema for the operator; no IO or self-referential receipt hash."""
    return {"app": APP, "machine_id": MACHINE, "run_id": RUN_ID,
            "entry_path": SELF, "entry_sha256": entry_sha256,
            "source_entry_path": SOURCE_ENTRY, "source_entry_sha256": SOURCE_ENTRY_SHA,
            "source_relay_path": SOURCE_RELAY, "source_relay_sha256": SOURCE_RELAY_SHA,
            "runtime_relay_path": RUNTIME_RELAY, "runtime_relay_sha256": RUNTIME_RELAY_SHA,
            "preserved_manifest_path": MANIFEST, "preserved_manifest_sha256": MANIFEST_SHA,
            "manual_restart_policy": MANUAL_RESTART_POLICY,
            "protected_time_window_exempt": PROTECTED_TIME_WINDOW_EXEMPT,
            "telemetry_path": TAP, "telemetry_sha256": TAP_SHA,
            "source_lua_path": SOURCE_LUA, "composite_lua_path": RUNTIME_LUA}


def manual_start_guard(base):
    """Only Tribo's owner-approved time exception; other guard behavior is inherited."""
    class ManualTriboGuard(base):
        def start(self, now, authorized=False):
            if self.started or self.stopped:
                return self.stop("duplicate_start")
            if not isinstance(now, datetime) or now.tzinfo is None or authorized is not True:
                return {"action": "blocked", "reason": "authorization_pending", "retry": False}
            self.started = True
            return {"action": "prepare_only", "retry": False}
    return ManualTriboGuard


def private_directory(path):
    path.mkdir(mode=0o700, exist_ok=True)
    info = path.lstat()
    if not stat.S_ISDIR(info.st_mode) or info.st_uid != os.geteuid() or info.st_mode & 0o077:
        raise ValueError("continuous_ledger_unsafe")


def write_record(path, record):
    fd = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW, 0o600)
    with os.fdopen(fd, "wb") as out:
        out.write(json.dumps(record).encode())
        out.flush()
        os.fsync(out.fileno())


def validate_previous_start(path, run_id):
    fd = os.open(path, os.O_RDONLY | os.O_NOFOLLOW)
    with os.fdopen(fd, "rb") as source:
        info = os.fstat(source.fileno())
        if not stat.S_ISREG(info.st_mode) or info.st_uid != os.geteuid() or info.st_mode & 0o077:
            raise ValueError("continuous_ledger_unsafe")
        raw = source.read(4097)
    if len(raw) > 4096:
        raise ValueError("continuous_previous_start_invalid")
    record = json.loads(raw)
    if (type(record) is not dict or set(record) != {"app", "mode", "run_id", "at_utc"}
            or record.get("app") != APP or record.get("mode") != "continuous"
            or record.get("run_id") != run_id or type(record.get("at_utc")) is not str
            or len(record["at_utc"]) > 64 or datetime.fromisoformat(record["at_utc"]).tzinfo is None):
        raise ValueError("continuous_previous_start_invalid")


def claim_manual_run(parent, run_id):
    """Retain the original start receipt; flock prevents concurrent account processes."""
    import fcntl
    if run_id != parent.RUN_ID or run_id != RUN_ID:
        raise ValueError("continuous_run_id_invalid")
    directory = Path(parent.DATA)
    private_directory(directory)
    lock = os.open(directory / "active.lock", os.O_RDWR | os.O_CREAT | os.O_NOFOLLOW, 0o600)
    try:
        fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        run = directory / run_id
        private_directory(run)
        record = {"app": APP, "mode": "continuous", "run_id": run_id,
                  "at_utc": datetime.now(timezone.utc).isoformat()}
        try:
            write_record(run / "started.json", record)
        except FileExistsError:
            validate_previous_start(run / "started.json", run_id)
        boots = run / "boots"
        private_directory(boots)
        write_record(boots / (uuid.uuid4().hex + ".json"), record)
        for path in (boots, run, directory, directory.parent):
            fd = os.open(path, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW)
            try:
                os.fsync(fd)
            finally:
                os.close(fd)
        return lock, run
    except BaseException:
        os.close(lock)
        raise


def channel2_bytes(raw):
    # The separately reviewed Celeste bootstrap already generates channel 2.
    if sha(raw) != SOURCE_RELAY_SHA or SOURCE_RELAY_SHA != RUNTIME_RELAY_SHA:
        raise ValueError("channel2_relay_source_changed")
    return raw


def validate():
    if os.environ.get("FLY_APP_NAME") != APP or os.environ.get("FLY_MACHINE_ID") != MACHINE:
        raise ValueError("channel2_wrong_runtime")
    if sha(Path(SOURCE_ENTRY).read_bytes()) != SOURCE_ENTRY_SHA or sha(Path(MANIFEST).read_bytes()) != MANIFEST_SHA:
        raise ValueError("channel2_parent_changed")
    if sha(Path(TAP).read_bytes()) != TAP_SHA:
        raise ValueError("stage2_telemetry_changed")
    channel2_bytes(Path(SOURCE_RELAY).read_bytes())
    receipt = json.loads(Path(PINS).read_text(encoding="utf-8"))
    if type(receipt) is not dict or receipt != pin_receipt(sha(Path(SELF).read_bytes())):
        raise ValueError("channel2_pin_receipt_invalid")


def rewrite_generated_relay():
    path = Path(RUNTIME_RELAY)
    if path.is_symlink():
        raise ValueError("channel2_runtime_relay_symlink")
    result = channel2_bytes(path.read_bytes())
    path.write_bytes(result)
    if sha(path.read_bytes()) != RUNTIME_RELAY_SHA:
        raise ValueError("channel2_runtime_relay_write_failed")


def compose_runtime_lua(source_lua):
    """Prefix the read-only tap; leave both pinned source files byte-exact."""
    if source_lua != SOURCE_LUA:
        raise ValueError("stage2_telemetry_source_lua_changed")
    tap = Path(TAP).read_bytes()
    if sha(tap) != TAP_SHA:
        raise ValueError("stage2_telemetry_changed")
    original = Path(source_lua).read_bytes()
    fd = os.open(RUNTIME_LUA, os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW, 0o600)
    with os.fdopen(fd, "wb") as output:
        output.write(tap + b"\n" + original)


def install(adapter):
    original_configure = adapter.configure_parent

    def configure(parent, auxiliaries):
        configured = original_configure(parent, auxiliaries)
        if configured is not parent or parent.MANIFEST != MANIFEST:
            raise ValueError("channel2_parent_configuration_changed")
        original_loop = parent.run_loop

        def run_loop(B, *args, **kwargs):
            original_prepare = B.prepare_runtime
            original_lua = parent.LUA
            if original_lua != SOURCE_LUA:
                raise ValueError("stage2_telemetry_source_lua_changed")

            def prepare_runtime():
                environment = original_prepare()
                rewrite_generated_relay()
                compose_runtime_lua(original_lua)
                return environment

            B.prepare_runtime = prepare_runtime
            parent.LUA = RUNTIME_LUA
            try:
                return original_loop(B, *args, **kwargs)
            finally:
                parent.LUA = original_lua
                B.prepare_runtime = original_prepare

        parent.run_loop = run_loop
        parent.RUN_ID, parent.APPROVAL = RUN_ID, APPROVAL
        original_load = parent.load

        def load(name, path):
            module = original_load(name, path)
            if path == parent.GUARD:
                module.ContinuousGuard = manual_start_guard(module.ContinuousGuard)
            return module

        parent.load = load
        parent.claim_run = lambda run_id: claim_manual_run(parent, run_id)
        return parent

    adapter.configure_parent = configure


def main(argv=None):
    parser = argparse.ArgumentParser(description="Canal2 adapter; default preflight only.")
    parser.add_argument("--execute", action="store_true")
    args = parser.parse_args(argv)
    try:
        validate()
        spec = importlib.util.spec_from_file_location("tribo_unchanged_panel_pacto_entry", SOURCE_ENTRY)
        adapter = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(adapter)
        install(adapter)
        return adapter.main(["--execute"] if args.execute else [])
    except BaseException:
        print(json.dumps({"app": APP, "run_id": RUN_ID, "status": "channel2_preflight_failed_no_start"}), flush=True)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
