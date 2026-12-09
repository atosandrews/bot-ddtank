"""Guard puro do modo continuo; nao faz IO, login ou execucao."""
from datetime import datetime, timedelta, timezone

IDS = (82688, 82614, 5882, 1733)
RELEASE_ORDER = (82614, 5882, 1733, 82688)
BRT = timezone(timedelta(hours=-3))
MAPS = frozenset((1122, 1123, 1124, 1126))
PHASES = frozenset(("home", "creating", "configuring", "configuration_unconfirmed", "starting", "lost", "cards", "continuing", "done", "finishing", "stopped", "start_cancelled", "start_unconfirmed", "verification", "fighting", "paused", "incomplete"))
STOP_REASONS = frozenset(("forbidden", "blocked", "verification", "captcha", "rate_limit", "auth_refused", "game_refused", "ip_limit", "banned", "child_exit", "session_drop", "unknown_http_failure", "wrapper_error"))
EVENT_KEYS = frozenset(("type", "id", "http_status", "reason", "ready", "phase", "stage", "role", "mode", "generation", "completed_runs", "total_completed_runs", "map_id", "valid", "can_send"))


class ContinuousGuard:
    def __init__(self):
        self.started = self.stopped = False
        self.reason = None
        self.released = []
        self.sessions = {gid:{"ready":False, "prepared":False, "generation":0, "runs":0, "total":0} for gid in IDS}

    def stop(self, reason):
        self.stopped = True
        self.reason = self.reason or reason
        return {"action":"stop_all", "reason":self.reason, "retry":False}

    def start(self, now, authorized=False):
        if self.started or self.stopped:
            return self.stop("duplicate_start")
        if not isinstance(now, datetime) or now.tzinfo is None or authorized is not True:
            return {"action":"blocked", "reason":"authorization_pending", "retry":False}
        local = now.astimezone(BRT)
        if not 90 <= local.hour*60+local.minute < 1290:
            return {"action":"blocked", "reason":"protected_time_window", "retry":False}
        self.started = True
        return {"action":"prepare_only", "retry":False}

    def observe(self, event):
        if self.stopped:
            return self.stop(self.reason)
        if type(event) is not dict or set(event)-EVENT_KEYS:
            return self.stop("invalid_event")
        reason, status = event.get("reason"), event.get("http_status")
        role, stage = event.get("role"), event.get("stage")
        if role is not None and role not in ("farm","run","control","login","pacto"):
            return self.stop("invalid_role")
        if stage is not None and stage not in ("auth","website","login","game","supervisor"):
            return self.stop("invalid_stage")
        if reason is not None and type(reason) is not str:
            return self.stop("invalid_reason")
        if stage == "game" and reason in ("verification","captcha"):
            reason = None  # OCR nativo de jogo permanece permitido.
        if status in (403,429):
            return self.stop(reason if reason in STOP_REASONS else "http_"+str(status))
        if status is not None and (type(status) is not int or status >= 400 or status < 100):
            return self.stop("unknown_http_failure")
        if reason is not None:
            return self.stop(reason if reason in STOP_REASONS else "unknown_error")
        if event.get("type") in ("child_exit","session_drop"):
            return self.stop(event["type"])
        if not self.started:
            return {"action":"blocked", "reason":"not_started", "retry":False}
        gid = event.get("id")
        if type(gid) is not int or gid not in self.sessions:
            return self.stop("unexpected_account")
        state = self.sessions[gid]
        if "ready" in event:
            if type(event["ready"]) is not bool:
                return self.stop("invalid_ready")
            if state["ready"] and not event["ready"]:
                return self.stop("session_drop")
            state["ready"] = event["ready"]
        if "generation" in event:
            generation, runs, total = (event.get(key) for key in ("generation","completed_runs","total_completed_runs"))
            if event.get("mode") != "continuous" or any(type(n) is not int or not 0 <= n <= 2**53-1 for n in (generation,runs,total)) or generation < 1:
                return self.stop("continuous_state_invalid")
            if generation < state["generation"] or total < state["total"] or generation == state["generation"] and runs < state["runs"]:
                return self.stop("counter_or_generation_regressed")
            if gid not in self.released and (runs or total):
                return self.stop("run_before_release")
            mid, phase = event.get("map_id"), event.get("phase")
            if mid is not None and (type(mid) is not int or mid not in (0,*MAPS)):
                return self.stop("unexpected_game_map")
            if type(phase) is not str or phase not in PHASES or phase == "fighting" and mid not in MAPS:
                return self.stop("continuous_state_invalid")
            if event.get("valid") is not True or event.get("can_send") is not True:
                return self.stop("session_not_writable")
            state.update(prepared=True,generation=generation,runs=runs,total=total)
        return {"action":"observe", "retry":False}

    def release_session(self, gid):
        if self.stopped:
            return self.stop(self.reason)
        if not self.started or not all(s["ready"] and s["prepared"] for s in self.sessions.values()):
            return {"action":"blocked", "reason":"four_session_barrier_pending", "retry":False}
        wanted = RELEASE_ORDER[len(self.released)] if len(self.released)<4 else None
        if type(gid) is not int or gid != wanted:
            return self.stop("invalid_release_order")
        self.released.append(gid)
        return {"action":"release_one_session", "id":gid, "retry":False}
