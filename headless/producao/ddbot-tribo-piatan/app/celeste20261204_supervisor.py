"""Adapter candidato com arvore INJETADA; sem processos/rede/IO de arquivo.

Nao e um launcher. A futura camada Linux precisa fornecer os metodos abaixo e
ser testada separadamente. Nunca retem ou repassa linhas brutas de stdout.
"""
import json

IDS = (82688, 38268, 5882, 1733)
PROCESS_ROLES = {"farm": "farm", "run": "run", "pacto": "pacto"}
PROCESS_ROLES.update({"login-" + str(i): "login" for i in IDS})
FATAL_LOGIN_MESSAGES = frozenset((
    "headless authentication waiting", "headless authentication failed",
    "headless re-authentication failed", "headless HTTP authentication check failed",
))
HTTP_KINDS = {
    "forbidden": "forbidden", "blocked": "blocked", "challenge": "verification",
    "verification": "verification", "captcha": "captcha", "rate_limit": "rate_limit",
    "rate_limited": "rate_limit", "rejected": "auth_refused", "ip_limit": "ip_limit",
}


class EventSupervisor:
    def __init__(self, guard):
        self.guard = guard
        self.owned = {}
        self.actions = []
        self.cancelled = False

    def register(self, name, process):
        """process: adapter com terminate_group(), kill_group(), is_alive()."""
        if not self.guard.started or self.guard.stopped or self.cancelled:
            raise ValueError("trial_not_started_or_already_stopped")
        if type(name) is not str or name not in PROCESS_ROLES or name in self.owned:
            raise ValueError("unexpected_or_duplicate_process_role")
        if not all(callable(getattr(process, key, None))
                   for key in ("terminate_group", "kill_group", "is_alive")):
            raise ValueError("invalid_process_tree_adapter")
        self.owned[name] = process

    def _stop_tree(self, reason, immediate=True):
        if not self.cancelled:
            self.cancelled = True
            if not self.guard.stopped:
                self.guard.observe({"reason": reason})
            for name, process in tuple(self.owned.items()):
                try:
                    if immediate:
                        process.kill_group()
                    else:
                        process.terminate_group()
                    result = "sent"
                except Exception:
                    result = "failed_kill_required"
                self.actions.append({"name": name,
                    "operation": "kill_group" if immediate else "terminate_group", "result": result})
        return {"action": "stop_all", "reason": self.guard.reason or "wrapper_error", "retry": False}

    def consume(self, event):
        result = self.guard.observe(event)
        if result["action"] == "stop_all":
            immediate = isinstance(event, dict) and (
                event.get("stage") in ("auth", "website", "login")
                or event.get("role") == "login" or event.get("http_status") in (403, 429))
            return self._stop_tree(self.guard.reason, immediate=immediate)
        return result

    def child_exited(self, name):
        if type(name) is not str or name not in self.owned:
            return self._stop_tree("wrapper_error")
        return self.consume({"type": "child_exit", "role": PROCESS_ROLES[name], "reason": "child_exit"})

    def ingest_line(self, name, line):
        """Classifica JSON do logger; valores privados/linhas nao ficam no estado."""
        if self.cancelled:
            return self._stop_tree(self.guard.reason)
        if type(name) is not str or name not in self.owned or type(line) is not str or len(line) > 65536:
            return self._stop_tree("wrapper_error")
        try:
            record = json.loads(line)
        except (ValueError, TypeError):
            return {"action": "discard_private_line", "retry": False}
        except RecursionError:
            return self._stop_tree("wrapper_error")
        if not isinstance(record, dict):
            return {"action": "discard_private_line", "retry": False}
        role = PROCESS_ROLES[name]
        msg = record.get("msg")
        if type(msg) is not str:
            return {"action": "discard_private_line", "retry": False}
        if (role == "farm" and msg == "bot listening") or (role == "run" and msg == "relay listening"):
            return {"action": "observe_public_metadata_only", "ready_process": name, "retry": False}
        if role == "login":
            account = int(name.split("-", 1)[1])
            if msg == "headless HTTP request":
                status = record.get("status")
                if type(status) is not int:
                    return self._stop_tree("unknown_http_failure")
                kind = record.get("kind")
                if kind is not None and type(kind) is not str:
                    return self._stop_tree("wrapper_error")
                event = {"type": "http", "id": account, "stage": "auth", "role": "login",
                         "http_status": status}
                if kind in HTTP_KINDS:
                    event["reason"] = HTTP_KINDS[kind]
                elif kind not in (None, "", "ok"):
                    event["reason"] = "unknown_http_failure"
                return self.consume(event)
            if msg in FATAL_LOGIN_MESSAGES:
                return self.consume({"stage": "auth", "role": "login", "reason": "auth_refused"})
            if msg in ("headless connection ended", "headless connection failed"):
                return self.consume({"type": "session_drop", "role": "login"})
            if msg == "headless game login confirmed":
                received = record.get("character_id")
                if type(received) is not int or received != account:
                    return self._stop_tree("wrapper_error")
                return self.consume({"type": "session", "id": account, "stage": "game",
                                     "role": "login", "ready": True})
            if record.get("level") in ("ERROR", "WARN"):
                return self._stop_tree("unknown_http_failure")
        elif role != "pacto" and record.get("level") == "ERROR":
            return self._stop_tree("wrapper_error")
        return {"action": "observe_public_metadata_only", "retry": False}

    def kill_survivors_after_grace(self):
        """O adapter externo agenda a tolerancia; esta classe nao dorme."""
        if not self.cancelled:
            raise ValueError("termination_not_requested")
        for name, process in tuple(self.owned.items()):
            try:
                alive = process.is_alive()
            except Exception:
                alive = True
            if alive:
                try:
                    process.kill_group()
                    result = "sent"
                except Exception:
                    result = "failed_operator_required"
                self.actions.append({"name": name, "operation": "kill_group", "result": result})
        return {"action": "stopped_tree_check", "retry": False}

    def snapshot(self):
        return {"proposal_only": True, "cancelled": self.cancelled,
                "owned_roles": dict((name, PROCESS_ROLES[name]) for name in self.owned),
                "actions": [dict(x) for x in self.actions], "retry": False,
                "linux_process_adapter_verified": False}
