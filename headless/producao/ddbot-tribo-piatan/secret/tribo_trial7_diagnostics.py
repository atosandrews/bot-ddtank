"""DIAGNOSTICO PUBLICO TRIAL2; sem transporte ou retry. Nao le perfis/arquivos nem executa processos.

Somente enums e metadata whitelist retornam. O error/msg/body bruto nunca e
retido. A politica de retry nao muda: erros continuam para revisao, hardblocks
exigem parada imediata. Persistencia fica no plano de integracao separado.
"""
import re

ACCOUNTS = {82688: 84324, 82614: 84250, 5882: 6531, 1733: 2382}
KINDS = frozenset(("blocked", "challenge", "forbidden", "rejected", "ip_limit",
                   "session", "network", "protocol", "config", "banned"))
STAGES = frozenset(("website", "login", "game", "coordination"))
HOSTS = frozenset(("ddclassico.com", "s1.ddclassico.com"))
REASONS = {
    "blocked": "site_blocked", "challenge": "login_challenge", "forbidden": "http_forbidden",
    "rejected": "server_login_rejected", "ip_limit": "application_ip_limit",
    "session": "session_required", "network": "transport_failure",
    "protocol": "protocol_failure", "config": "configuration_error", "banned": "ban_reported",
}
FAILURE_MESSAGES = frozenset(("headless authentication waiting", "headless authentication failed",
    "headless re-authentication failed", "headless HTTP authentication check failed"))


def safe_path(raw, account):
    if type(raw) is not str or len(raw) > 4096:
        return None
    path = raw.split("?", 1)[0].split("#", 1)[0]
    return path if path in ("/Login.ashx", "/classic/playgame/" + str(ACCOUNTS[account])) else None


def known_reason_metadata(raw, account):
    out = {}
    if type(raw) is not str or len(raw) > 65536 or account not in ACCOUNTS:
        return out
    if re.match(r"^(?:headless launch: )?no character ticket; account session may have expired(?: |$)", raw):
        out["reason_override"] = "character_ticket_missing"
    if re.match(r"^(?:headless login: )?account_ip_limit(?: |$)", raw):
        out["reason_override"] = "application_ip_limit"
    match = re.match(r"^(?:headless login: )?server returned character ([0-9]{1,10}), configured " + str(account) + r"(?: |$)", raw)
    if match and 0 <= int(match.group(1)) <= 2147483647:
        out["reason_override"] = "configured_character_mismatch"
        out["returned_character_id"] = int(match.group(1))
    return out


def native_error_metadata(raw, account):
    """Extrai so classificacoes conhecidas; nao retorna texto ou Cause."""
    out = {}
    if type(raw) is dict:
        for source, target in (("Kind", "kind"), ("Stage", "stage"), ("Host", "host"), ("Path", "path"), ("StatusCode", "status")):
            value = raw.get(source, raw.get(target))
            if target == "kind" and type(value) is str and value in KINDS:
                out[target] = value
            elif target == "stage" and type(value) is str and value in STAGES:
                out[target] = value
            elif target == "host" and type(value) is str and value in HOSTS:
                out[target] = value
            elif target == "path":
                out[target] = safe_path(value, account)
            elif target == "status" and type(value) is int and 100 <= value <= 599:
                out[target] = value
        reason = raw.get("Reason", raw.get("reason"))
        if type(reason) is str:
            out.update(known_reason_metadata(reason, account))
        return out
    if type(raw) is not str or len(raw) > 65536:
        return out
    if raw == "headless authentication cooldown":
        return {"reason_override": "shared_cooldown", "stage": "coordination"}
    if raw == "context deadline exceeded":
        return {"reason_override": "authentication_timeout"}
    out.update(known_reason_metadata(raw, account))
    for key in ("kind", "stage", "host", "path", "status"):
        match = re.search(r"(?:^| )" + key + r"=([^ ]+)(?= |$)", raw)
        if not match:
            continue
        value = match.group(1)
        if key == "kind" and value in KINDS:
            out[key] = value
        elif key == "stage" and value in STAGES:
            out[key] = value
        elif key == "host" and value in HOSTS:
            out[key] = value
        elif key == "path":
            out[key] = safe_path(value, account)
        elif key == "status" and re.fullmatch(r"[1-5][0-9]{2}", value):
            out[key] = int(value)
    return out


class Sanitizer:
    def __init__(self):
        self.last_http = {}  # Maximo4 contas, somente metadata sanitizada.

    def event(self, process_name, record):
        if type(process_name) is not str or not re.fullmatch(r"login-(?:82688|82614|5882|1733)", process_name):
            return None
        account = int(process_name[6:])
        if type(record) is not dict or type(record.get("msg")) is not str:
            return None
        msg = record["msg"]
        base = {"schema": 1, "role": "login", "character_id": account}
        if msg == "headless HTTP request":
            status = record.get("status")
            status = status if type(status) is int and 100 <= status <= 599 else None
            kind = record.get("kind")
            kind = kind if type(kind) is str and kind in KINDS else ("" if kind in (None, "", "ok") else "unknown")
            stage = record.get("stage") if record.get("stage") in ("website", "login") else "unknown"
            event = {**base, "event": "http_observation", "stage": stage,
                     "endpoint_host": record.get("host") if type(record.get("host")) is str and record["host"] in HOSTS else None,
                     "endpoint_path": safe_path(record.get("path"), account), "http_status": status,
                     "http_status_source": "current_http_observation", "reason": self.reason(status, kind),
                     "native_kind": kind or "none", "evidence": "structured_http_observation"}
            event["action"] = self.action(event["reason"])
            self.last_http[account] = dict(event)
            return event
        if msg in FAILURE_MESSAGES:
            native = native_error_metadata(record.get("error"), account)
            previous = self.last_http.get(account) or {}
            status = native.get("status", previous.get("http_status"))
            kind = native.get("kind", "")
            reason = native.get("reason_override") or (self.reason(status, kind) if kind else "authentication_error_unknown")
            # Mesmo sem kind,403/429 anteriores da MESMA conta nunca viram erro comum.
            if status in (403, 429):
                reason = self.reason(status, kind)
            return {**base, "event": "authentication_failed", "stage": native.get("stage", previous.get("stage", "unknown")),
                    "endpoint_host": native.get("host", previous.get("endpoint_host")),
                    "endpoint_path": native.get("path") or previous.get("endpoint_path"), "http_status": status,
                    "http_status_source": "native_error_enum" if "status" in native else
                        ("same_role_last_http_observation" if previous else "absent"),
                    "reason": reason, "native_kind": kind or "none",
                    "evidence": "native_error_enum" if native else "failure_message_only",
                    "action": self.action(reason),
                    **({"returned_character_id": native["returned_character_id"]} if "returned_character_id" in native else {}),
                    **({"next_attempt_at": record["next_attempt_at"]} if type(record.get("next_attempt_at")) is str and
                        re.fullmatch(r"[0-9]{4}-[0-9]{2}-[0-9]{2}T[0-9]{2}:[0-9]{2}:[0-9]{2}(?:\.[0-9]{1,9})?(?:Z|\+00:00)", record["next_attempt_at"]) else {})}
        if msg in ("headless connection ended", "headless connection failed"):
            native = native_error_metadata(record.get("error"), account)
            status, kind = native.get("status"), native.get("kind", "")
            reason = native.get("reason_override") or REASONS.get(kind) or ("game_connection_ended" if msg.endswith("ended") else "game_connection_failed")
            if status in (403, 429):
                reason = self.reason(status, kind)
            return {**base, "event": "game_connection_failure", "stage": "game",
                    "endpoint_host": native.get("host"), "endpoint_path": native.get("path"),
                    "http_status": status, "http_status_source": "native_error_enum" if "status" in native else "absent",
                    "reason": reason, "native_kind": kind or "none", "evidence": "fixed_game_connection_message",
                    "action": self.action(reason)}
        if msg == "headless game login confirmed":
            same = type(record.get("character_id")) is int and record["character_id"] == account
            return {**base, "event": "game_login", "stage": "game", "endpoint_path": None, "http_status": None,
                    "endpoint_host": None,
                    "http_status_source": "absent", "reason": "game_ready" if same else "identity_mismatch",
                    "native_kind": "none", "evidence": "fixed_game_message",
                    "action": "observe" if same else "stop_for_review"}
        if msg == "headless HTTP authentication check confirmed":
            same = type(record.get("character_id")) is int and record["character_id"] == account
            previous = self.last_http.get(account) or {}
            return {**base, "event": "http_authentication_check", "stage": "login",
                    "endpoint_host": "s1.ddclassico.com",
                    "endpoint_path": "/Login.ashx", "http_status": previous.get("http_status"),
                    "http_status_source": "same_role_last_http_observation" if previous else "absent",
                    "reason": "http_authentication_accepted" if same else "identity_mismatch",
                    "native_kind": "none", "evidence": "fixed_http_check_message",
                    "action": "observe" if same else "stop_for_review"}
        return None

    @staticmethod
    def reason(status, kind):
        if status == 403:
            return "login_challenge" if kind == "challenge" else "http_forbidden"
        if status == 429:
            return "rate_limited"
        if status is not None and status >= 500:
            return "http_server_error"
        if kind in REASONS:
            return REASONS[kind]
        if kind == "unknown":
            return "unknown_native_kind"
        if status is not None and 200 <= status < 300:
            return "http_ok"
        return "http_result_unknown"

    @staticmethod
    def action(reason):
        if reason in ("site_blocked", "login_challenge", "http_forbidden", "rate_limited", "ban_reported"):
            return "hard_stop_immediately"
        return "observe" if reason in ("http_ok", "game_ready", "http_authentication_accepted") else "stop_for_review"
