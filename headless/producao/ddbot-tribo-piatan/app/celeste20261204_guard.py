"""PROPOSTA OFFLINE, SEM AUTORIZACAO DE EXECUCAO.

Maquina de estados pura. Nao inicia processos, nao consulta rede e nao le segredos.
Uma integracao futura deve executar stop_all ao receber esse resultado. Ela ainda
precisa provar que cancela o login antes de qualquer retry interno do ELF.
"""
from datetime import datetime, timedelta, timezone

IDS = (82688, 38268, 5882, 1733)
RELEASE_ORDER = (38268, 5882, 1733, 82688)
BRT = timezone(timedelta(hours=-3))
REQUIRED_GATES = (
    "owner_trial_authorized", "runtime_resources_verified", "login_profile_validated",
    "own_login_material_ready", "published_login_elf_verified",
    "published_login_abi_verified", "published_login_failfast_verified",
    "native_9d_binaries_verified", "single_run_wrapper_verified",
    "process_tree_stop_verified", "machine_restart_no_verified",
    "no_parallel_account_use_confirmed", "pacto_inert_for_trial",
    "durable_trial_latch_claimed",
)
STOP_REASONS = frozenset((
    "forbidden", "blocked", "verification", "captcha", "rate_limit",
    "auth_refused", "game_refused", "ip_limit", "banned", "child_exit",
    "session_drop", "unknown_http_failure", "factory_recreated", "wrapper_error",
))
EVENT_KEYS = frozenset((
    "type", "id", "http_status", "reason", "completed_runs",
    "armed_stop_after", "ready", "phase", "stage", "role",
))
STAGES = frozenset(("auth", "website", "login", "game", "supervisor"))
ROLES = frozenset(("farm", "run", "control", "login", "pacto"))


def durable_latch_decision(record_present):
    """Modelo puro: presencia de QUALQUER registro veda nova tentativa.

    Nao cria, apaga ou valida durabilidade de arquivos. A futura camada IO deve
    fazer claim atomico O_EXCL + fsync antes da primeira operacao de rede.
    """
    if type(record_present) is not bool:
        return {"action": "blocked", "reason": "latch_state_unknown", "retry": False}
    if record_present:
        return {"action": "blocked", "reason": "previous_trial_latch", "retry": False}
    return {"action": "claim_durable_latch_before_network", "retry": False}


def command_plan(after_midnight=False):
    """Somente dados publicos; nao executar/serializar ambientes com segredos.

    O override do PACTO e local a esse papel. O child opcional fica inerte; nao
    recebe acesso ao controle real. Esta funcao nao inicia nenhum processo.
    """
    return {
        "proposal_only": True,
        "farm": {"argv": ["/app/ddbot", "serve", "-config", "/tmp/cfg/bot.yaml"],
                 "env_overrides": {}},
        "run": {"argv": ["/app/ddrelay", "run", "-config", "/tmp/cfg/relay.yaml"],
                "env_overrides": {}},
        "control": {"argv_prefix": ["/app/ddrelay", "control", "-socket",
                                    "/tmp/ddctl/ddrelay.sock"], "env_overrides": {}},
        "login": [{"argv": ["/app/ddrelay-login", "login", "-config", "/tmp/cfg/" + name],
                   "env_overrides": {}}
                  for name in ("celeste20261204-guguboy.yaml", "celeste20261204-celeste.yaml",
                               "celeste20261204-cltcasado.yaml", "celeste20261204-destruidoroo.yaml")],
        "pacto": {"started": False, "optional_permitted": bool(after_midnight),
                  "reason": "inert_only_after_midnight",
                  "argv": ["python3", "-I", "/app/pacto.py", "servico", "82688,38268,5882,1733"],
                  "env_overrides": {"DDRELAY": "/bin/false"} if after_midnight else {},
                  "leader_change_permitted": False,
                  "restart_on_exit": False,
                  "midnight_rule_confirmation_pending": False},
    }


class TrialGuard:
    def __init__(self, gates=None):
        self.gates = dict(gates or {})
        self.started = False
        self.stopped = False
        self.reason = None
        self.sessions = {i: {"ready": False, "armed": False, "runs": 0} for i in IDS}
        self.released = []

    def pending(self):
        return [name for name in REQUIRED_GATES if self.gates.get(name) is not True]

    def _stop(self, reason):
        self.stopped = True
        self.reason = self.reason or reason
        return {"action": "stop_all", "reason": self.reason, "retry": False}

    def start(self, now, notice_confirmed=False):
        if self.stopped:
            return self._stop(self.reason)
        if self.started:
            return self._stop("second_start_forbidden")
        if not isinstance(now, datetime) or now.tzinfo is None:
            return {"action": "blocked", "reason": "aware_timestamp_required"}
        # Preserve the existing Tribo-only explicit manual-start exception.
        if self.pending() or notice_confirmed is not True:
            return {"action": "blocked", "reason": "preflight_pending", "pending": self.pending(),
                    "start_notice_pending": notice_confirmed is not True}
        self.started = True
        return {"action": "prepare_only", "release_order": list(RELEASE_ORDER), "retry": False}

    def observe(self, event):
        if self.stopped:
            return self._stop(self.reason)
        if not isinstance(event, dict) or set(event) - EVENT_KEYS:
            return self._stop("invalid_or_private_event_fields")
        reason, status = event.get("reason"), event.get("http_status")
        stage, role = event.get("stage"), event.get("role")
        if stage is not None and (type(stage) is not str or stage not in STAGES):
            return self._stop("invalid_stage")
        if role is not None and (type(role) is not str or role not in ROLES):
            return self._stop("invalid_role")
        if reason is not None and type(reason) is not str:
            return self._stop("invalid_reason_type")
        if stage == "game" and reason in ("verification", "captcha"):
            reason = None  # OCR9d normal; nao e um desafio/bloqueio do login.
        if status in (403, 429):
            return self._stop(reason if reason in STOP_REASONS else "http_" + str(status))
        if status is not None and (type(status) is not int or status >= 400):
            return self._stop("unknown_http_failure")
        if event.get("type") == "child_exit" and role == "pacto" and reason in (None, "child_exit"):
            return {"action": "observe", "note": "pacto_child_finished_no_restart", "retry": False}
        if reason in STOP_REASONS:
            return self._stop(reason)
        if reason is not None:
            return self._stop("unknown_error")
        if event.get("type") in ("child_exit", "session_drop"):
            return self._stop(event["type"])
        if not self.started:
            return {"action": "blocked", "reason": "not_started"}
        account = event.get("id")
        if type(account) is not int or account not in self.sessions:
            return self._stop("unexpected_account")
        state = self.sessions[account]
        if "ready" in event:
            if type(event["ready"]) is not bool:
                return self._stop("invalid_ready")
            if not event["ready"] and (state["ready"] or account in self.released):
                return self._stop("session_drop")
            state["ready"] = event["ready"]
        if "armed_stop_after" in event:
            if type(event["armed_stop_after"]) is not int or event["armed_stop_after"] != 1:
                return self._stop("single_run_not_armed")
            state["armed"] = True
        if "completed_runs" in event:
            count = event["completed_runs"]
            if type(count) is not int or count < state["runs"] or count > 1:
                return self._stop("single_run_counter_violation")
            if count and account not in self.released:
                return self._stop("run_before_release")
            state["runs"] = count
        if event.get("phase") in ("paused", "incomplete", "configuration_unconfirmed"):
            return self._stop("manual_check_required")
        if event.get("phase") == "verification" and stage != "game":
            return self._stop("manual_check_required")
        if all(s["runs"] == 1 for s in self.sessions.values()):
            return self._stop("one_party_run_completed")
        return {"action": "observe", "retry": False}

    def release_session(self, account):
        if self.stopped:
            return self._stop(self.reason)
        if not self.started or not all(s["ready"] and s["armed"] and s["runs"] == 0
                                       for s in self.sessions.values()):
            return {"action": "blocked", "reason": "four_session_barrier_not_ready"}
        expected = RELEASE_ORDER[len(self.released)] if len(self.released) < 4 else None
        if type(account) is not int or account != expected:
            return self._stop("invalid_release_order")
        self.released.append(account)
        return {"action": "release_one_session", "id": account, "retry": False}

    def snapshot(self):
        return {"proposal_only": True, "started": self.started, "stopped": self.stopped,
                "reason": self.reason, "pending": self.pending(), "released": list(self.released),
                "sessions": {i: dict(s) for i, s in self.sessions.items()}, "retry": False}
