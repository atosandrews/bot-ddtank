"""Optional panel/PACTO children only; importing starts nothing and reads no secrets."""
from datetime import datetime, timezone
import hashlib
import importlib.util
import json
import os
from pathlib import Path
import signal
import subprocess
import time

IDS = (82688, 38268, 5882, 1733)
BAG_IDS = (82688, 38268, 5882, 1733)
CFG_DIR, TMP_DIR = Path("/tmp/cfg"), Path("/tmp")
PANEL_DIR = "/data/painel"
MIN_AVAILABLE_KIB = 60 * 1024
# 03/12: o painel parado por memória baixa só voltava reiniciando a máquina. Volta sozinho quando sobra memória com
# folga (limite + 10 MiB) por 12 leituras seguidas (~1 min), no máximo uma vez a cada 10 min. Nunca com memória desconhecida.
PANEL_RESTART_MARGIN_KIB = 10 * 1024
PANEL_RESTART_CHECKS = 12
PANEL_RESTART_GAP_S = 600
TREE_PATH = Path("/app/tribo_linux_processes.py")
TREE_SHA256 = "97000b210b3d3df8b8e70bf63be520040c397c360b72d1e6bbbafb4b19173818"
ALIASES = {
    "headless-bot.yaml": "characters:\n  - name: guguboy\n    website_id: 84324\n    id: 82688\n    upstream: 127.0.0.1:11401\n  - name: Celeste☻\n    website_id: 38911\n    id: 38268\n    upstream: 127.0.0.1:11401\n",
    "convidadas.yaml": "characters:\n  - name: CLTCasado\n    website_id: 6531\n    id: 5882\n    upstream: 127.0.0.1:11401\n",
    "convidadas2.yaml": "characters:\n  - name: destruidorOO\n    website_id: 2382\n    id: 1733\n    upstream: 127.0.0.1:11401\n",
}


def owned_tree_factory():
    if hashlib.sha256(TREE_PATH.read_bytes()).hexdigest() != TREE_SHA256:
        raise ValueError("aux_owned_tree_changed")
    spec = importlib.util.spec_from_file_location("tribo_aux_owned_tree", TREE_PATH)
    module = importlib.util.module_from_spec(spec); spec.loader.exec_module(module)
    return module.LinuxProcessTree


def create_public_file(path, raw):
    """Never replace an unknown file or follow a symlink. No farm.json is touched."""
    if path.is_symlink(): raise ValueError("aux_public_alias_symlink")
    if path.exists():
        if path.read_bytes() != raw: raise ValueError("aux_public_alias_conflict")
        return
    fd = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL | getattr(os, "O_NOFOLLOW", 0), 0o644)
    try:
        with os.fdopen(fd, "wb", closefd=False) as stream:
            stream.write(raw); stream.flush(); os.fsync(fd)
    finally: os.close(fd)


class AuxManager:
    def __init__(self, runtime, log, pacto_adapter_path="/app/celeste20261204_pacto_adapter.py", *,
                 popen=None, tree_factory=None, environ=None, clock=None, killpg=None):
        self.runtime, self.log = runtime, log
        self.popen = popen if popen is not None else runtime.popen
        self.tree_factory = tree_factory
        self.environ = os.environ if environ is None else environ
        self.clock = time.monotonic if clock is None else clock
        self.killpg = getattr(os, "killpg", None) if killpg is None else killpg
        self.adapter = pacto_adapter_path
        if self.adapter != "/app/celeste20261204_pacto_adapter.py": raise ValueError("aux_adapter_scope")
        self.started = self.stopped = False
        self.children, self.trees, self.reported_exits, self.closed_names = {}, {}, set(), set()
        self.untracked = {}
        self.logins = {gid: {} for gid in IDS}
        self.next_memory_at = 0
        self.memory_notice = False
        self.panel_memory_stopped = False
        self.memory_ok_checks = 0
        self.last_panel_restart = None
        self.deferred = set()

    def _emit(self, status, **metadata):
        try: self.log.emit(status, **metadata)
        except Exception: pass  # Optional diagnostics cannot break the farm.

    def record_login_event(self, name, safe_event):
        if type(safe_event) is not dict: return
        gid = safe_event.get("character_id")
        if type(gid) is not int or gid not in self.logins or name != "login-" + str(gid): return
        msg = None
        if safe_event.get("reason") == "game_ready" and safe_event.get("stage") == "game":
            msg = "headless game login confirmed"
        elif safe_event.get("reason") == "http_ok" and safe_event.get("stage") == "login" and safe_event.get("http_status") == 200:
            msg = "headless HTTP login confirmed"
        if msg is not None and msg not in self.logins[gid]:
            self.logins[gid][msg] = {"character_id": gid, "msg": msg,
                "time": datetime.now(timezone.utc).isoformat().replace("+00:00", "Z")}

    def _panel_metadata(self):
        if not all("headless game login confirmed" in self.logins[gid] for gid in IDS):
            self._emit("aux_login_metadata_incomplete", ready_count=sum("headless game login confirmed" in self.logins[gid] for gid in IDS))
            return False
        for name, text in ALIASES.items(): create_public_file(CFG_DIR / name, text.encode())
        for gid in IDS:
            raw = b"".join((json.dumps(v, separators=(",", ":")) + "\n").encode() for v in self.logins[gid].values())
            create_public_file(TMP_DIR / ("login-painel-" + str(gid) + ".log"), raw)
        self._emit("aux_names_ready", alias_count=3, account_count=4)
        return True

    def _base_env(self):
        return {"PATH": "/usr/local/bin:/usr/bin:/bin", "TZ": "<-03>3", "LANG": "C.UTF-8",
                "PYTHONUTF8": "1", "PYTHONUNBUFFERED": "1"}

    def _spawn(self, name, argv, env):
        proc = None
        try:
            factory = self.tree_factory if self.tree_factory is not None else owned_tree_factory()
            fd = os.open(TMP_DIR / ("painel.log" if name == "panel" else "pacto.log"),
                         os.O_WRONLY | os.O_CREAT | os.O_TRUNC | getattr(os, "O_NOFOLLOW", 0), 0o600)
            with os.fdopen(fd, "wb") as output:
                proc = self.popen(argv, cwd=str(CFG_DIR), env=env, stdin=subprocess.DEVNULL,
                                  stdout=output, stderr=subprocess.STDOUT, start_new_session=True)
            if type(getattr(proc, "pid", None)) is not int or proc.pid <= 1: raise ValueError("aux_child_pid")
            tree = factory(proc)
            self.children[name], self.trees[name] = proc, tree
            self._emit("aux_started", auxiliary=name, pid=proc.pid)
            return True
        except Exception:
            if proc is not None:
                self.untracked[name] = proc
                self._cleanup_untracked(name, proc)
            self._emit("aux_start_failed", auxiliary=name, reason="spawn_failed")
            return False

    def _cleanup_untracked(self, name, proc):
        """Only a child just spawned with start_new_session=True reaches this path."""
        pid = getattr(proc, "pid", None)
        try:
            if type(pid) is int and pid > 1 and self.killpg is not None:
                self.killpg(pid, getattr(signal, "SIGKILL", 9))
            else: proc.kill()
        except Exception:
            try: proc.kill()
            except Exception: pass
        try:
            proc.wait(timeout=2)
            self.untracked.pop(name, None)
        except Exception:
            self._emit("aux_cleanup_failed", auxiliary=name)

    def _available(self):
        try:
            value = self.runtime.memory_metrics().get("mem_available_kb")
            return value if type(value) is int and value >= 0 else None
        except Exception: return None

    def start(self):
        if self.started or self.stopped: return
        released = getattr(getattr(self.runtime, "guard", None), "released", [])
        if type(released) is not list or len(released) != 4 or set(released) != set(IDS):
            if "barrier" not in self.deferred:
                self.deferred.add("barrier"); self._emit("aux_start_deferred", reason="four_account_barrier")
            return
        if not all("headless game login confirmed" in self.logins[gid] for gid in IDS):
            if "login" not in self.deferred:
                self.deferred.add("login"); self._emit("aux_start_deferred", reason="login_metadata_pending")
            return
        self.started = True
        env = self._base_env(); env["DDRELAY"] = self.adapter
        env["COM_SENHA"] = "82688,38268,5882,1733"
        presence = {}
        for gid in BAG_IDS:
            key = "SENHA_MOCHILA_" + str(gid); value = self.environ.get(key)
            presence[str(gid)] = type(value) is str and bool(value)
            if presence[str(gid)]: env[key] = value
        self._emit("aux_bag_secret_presence", present=presence)
        self._spawn("pacto", ["python3", "-I", "/app/pacto.py", "servico", "82688,38268,5882,1733"], env)
        try: names_ready = self._panel_metadata()
        except Exception:
            names_ready = False; self._emit("aux_start_failed", auxiliary="panel", reason="metadata_unavailable")
        available = self._available()
        if names_ready and available is None:
            self.memory_notice = True
            self._emit("aux_panel_memory_unknown")
        elif names_ready and available >= MIN_AVAILABLE_KIB:
            panel_env = self._base_env(); panel_env["PAINEL_MAQUINA"] = PANEL_DIR
            self._spawn("panel", ["nice", "-n", "10", "python3", "-I", "/app/painel/celeste20261204_painel.py", "--ao-vivo"], panel_env)
        elif names_ready:
            self.memory_notice = True
            self.panel_memory_stopped = True
            self._emit("aux_memory_panel_stopped", mem_available_kb=available, threshold_kb=MIN_AVAILABLE_KIB)
        self.poll()

    def _stop_one(self, name, immediate):
        tree, proc = self.trees.get(name), self.children.get(name)
        if tree is None or name in self.closed_names: return
        try:
            if immediate: tree.kill_group()
            else:
                tree.terminate_group()
                try: proc.wait(timeout=2)
                except subprocess.TimeoutExpired: pass
                if tree.is_alive(): tree.kill_group()
            try: proc.wait(timeout=2)
            except subprocess.TimeoutExpired: self._emit("aux_cleanup_failed", auxiliary=name)
            if not tree.is_alive(): self.closed_names.add(name)
        except Exception: self._emit("aux_cleanup_failed", auxiliary=name)

    def poll(self):
        if not self.started or self.stopped: return
        for name, proc in tuple(self.untracked.items()): self._cleanup_untracked(name, proc)
        for name, proc in tuple(self.children.items()):
            if name in self.reported_exits: continue
            try: code = proc.poll()
            except Exception: code = None
            if code is not None:
                self.reported_exits.add(name)
                self._stop_one(name, True)  # Also reap an owned orphan descendant.
                self._emit("aux_exited", auxiliary=name, exit_code=code if type(code) is int else -1)
        now = self.clock()
        if now < self.next_memory_at: return
        self.next_memory_at = now + 5
        available = self._available()
        if available is None and not self.memory_notice:
            self.memory_notice = True
            self._stop_one("panel", True)
            self._emit("aux_panel_memory_unknown")
        elif available is not None and available < MIN_AVAILABLE_KIB and not self.memory_notice:
            self.memory_notice = True
            self.panel_memory_stopped = True
            self.memory_ok_checks = 0
            self._stop_one("panel", True)
            self._emit("aux_memory_panel_stopped", mem_available_kb=available, threshold_kb=MIN_AVAILABLE_KIB)
        elif self.panel_memory_stopped and available is not None:
            if available >= MIN_AVAILABLE_KIB + PANEL_RESTART_MARGIN_KIB:
                self.memory_ok_checks += 1
            else:
                self.memory_ok_checks = 0
            recent = self.last_panel_restart is not None and now - self.last_panel_restart < PANEL_RESTART_GAP_S
            if self.memory_ok_checks >= PANEL_RESTART_CHECKS and not recent:
                self._restart_panel(available, now)

    def _restart_panel(self, available, now):
        # Só religa um painel que foi encerrado de fato (nunca dois painéis ao mesmo tempo).
        if "panel" in self.children and "panel" not in self.closed_names: return
        if "panel" in self.untracked: return
        self.memory_ok_checks = 0
        self.last_panel_restart = now
        self.closed_names.discard("panel"); self.reported_exits.discard("panel")
        self.children.pop("panel", None); self.trees.pop("panel", None)
        panel_env = self._base_env(); panel_env["PAINEL_MAQUINA"] = PANEL_DIR
        if self._spawn("panel", ["nice", "-n", "10", "python3", "-I", "/app/painel/celeste20261204_painel.py", "--ao-vivo"], panel_env):
            self.memory_notice = False
            self.panel_memory_stopped = False
            self._emit("aux_panel_restarted", mem_available_kb=available, threshold_kb=MIN_AVAILABLE_KIB + PANEL_RESTART_MARGIN_KIB)

    def stop(self, immediate=False):
        if self.stopped: return
        self.stopped = True
        for name, proc in tuple(self.untracked.items()): self._cleanup_untracked(name, proc)
        for name in ("panel", "pacto"):
            self._stop_one(name, immediate)
        self._emit("aux_stopped", immediate=immediate is True)
