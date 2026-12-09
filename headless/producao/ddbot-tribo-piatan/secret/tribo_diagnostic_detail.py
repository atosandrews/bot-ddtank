"""Read-only error diagnostics around the unchanged, fatal Tribo supervisor.

Import/install do not perform IO, start children or change a stop decision.
Only fixed enums, approved source basenames and bounded integers leave parsing.
"""
import json
import re
import sys
import threading

APP = "ddbot-tribo-piatan"
MACHINE = "683e2d0f301128"
IDS = (82688, 82614, 5882, 1733)
SOURCES = {
    "source_entry_sha256": "984c33a87f07b129418c8322d517e45fe39d62e50493e8bac2d7f635982e5f12",
    "bootstrap_sha256": "49b1ae185f1ed2fb937325c9aa3420e020f9a271e5eb66c7912889c6fc82ae5c",
    "event_supervisor_sha256": "fa8931d9a48f63f040b57a053893bb894b8d248a35dc8c15a3cefbbffb6ad0fb",
    "continuous_sha256": "170076f8a91d86bae281826e29857ba8ee6c261a8c207c7b2d0e2ebc9005f97e",
}
MAX_LINE = 65536
MAX_ERROR = 8192
LUA_OPERATIONS = frozenset(("on_tick", "on_packet", "on_action", "on_close", "on_event", "load", "evaluate", "compile", "result", "output", "configure"))
SCRIPT_CODES = frozenset(("invalid_argument", "command_unavailable"))
DOMAIN_CODES = frozenset(("resync_required", "invalid_receipt", "stale_binding", "session_detached", "session_closed", "service_closed", "session_not_found", "invalid_operation", "script_failed", "queue_full", "automation_stopped", "invalid_batch", "invalid_message", "invalid_ack", "invalid_open", "request_limit", "log_limit", "observation_state", "observation_limit", "result_limit", "outcome_unknown", "close_unconfirmed"))
GRPC_CODES = frozenset(("OK", "Canceled", "Unknown", "InvalidArgument", "DeadlineExceeded", "NotFound", "AlreadyExists", "PermissionDenied", "ResourceExhausted", "FailedPrecondition", "Aborted", "OutOfRange", "Unimplemented", "Internal", "Unavailable", "DataLoss", "Unauthenticated"))
TRANSPORT = {"dial": "connect", "read": "read", "write": "write", "write deadline": "write_deadline", "record": "record", "record command": "record_command", "half-close": "half_close", "direction": "direction"}
LUA_FILES = frozenset(("tribo_s2_engine.lua", "tribo_trial_original.lua", "tribo-painel-pacto.lua", "tribo-with-stage2-telemetry.lua", "tribo-stage2-telemetry.lua", "tribo.lua", "party.lua", "rewards.lua"))
PY_FILES = frozenset(("tribo_bootstrap.py", "tribo_event_supervisor.py", "tribo-continuo.py", "tribo-painel-pacto.py", "tribo_canal2_entry.py", "tribo_continuous_guard.py", "tribo_trial7_diagnostics.py", "tribo_diagnostic_detail.py", "diagnostic_detail.py"))
PY_OPERATIONS = frozenset(("_read", "_stop_tree", "stop", "control", "ingest_line", "run_loop", "record_progress", "query", "emit", "observe", "consume", "child_exited"))
MESSAGES = {
    ("farm", "session tick failed"): "bot_tick",
    ("farm", "session processing failed"): "bot_processing",
    ("run", "relay session failed"): "relay_session",
    ("login", "headless connection ended"): "headless_game",
    ("login", "headless connection failed"): "headless_game",
    ("login", "headless HTTP request"): "http",
    ("login", "headless authentication waiting"): "headless_authentication",
    ("login", "headless authentication failed"): "headless_authentication",
    ("login", "headless re-authentication failed"): "headless_authentication",
    ("login", "headless HTTP authentication check failed"): "headless_authentication",
}


def process_identity(name):
    if name in ("farm", "run"):
        return name, None
    if type(name) is str and re.fullmatch(r"login-(82688|82614|5882|1733)", name):
        return "login", int(name[6:])
    return None, None


def uint(value, maximum):
    return value if type(value) is int and 0 <= value <= maximum else None


def lua_detail(text):
    match = re.match(r"^lua ([a-z_]+): ", text)
    if match is None or match[1] not in LUA_OPERATIONS:
        return None
    operation = match[1]
    out = {"error_class": "lua", "operation": operation,
           "reason": "lua_load_failed" if operation == "load" else "lua_callback_failed"}
    body = text[match.end():]
    code = body.split(":", 1)[0]
    if code in SCRIPT_CODES:
        out["script_code"] = code
    # No arbitrary paths, chunk contents or traceback strings are returned.
    for found in re.finditer(r"(?<![A-Za-z0-9_.-])([A-Za-z0-9_-]+\.lua):([0-9]{1,7})(?=:)", body[:2048]):
        if found[1] in LUA_FILES and 1 <= int(found[2]) <= 1000000:
            out.update(lua_source=found[1], lua_line=int(found[2]))
            break
    return out


def error_detail(error):
    out = {"error_class": "unknown", "reason": "unclassified_error"}
    if type(error) is dict:
        # Inspect only top-level enums. In particular, never inspect Cause.
        code = error.get("Code", error.get("code"))
        operation = error.get("Operation", error.get("operation"))
        if type(code) is str and code in DOMAIN_CODES:
            return {"error_class": "session_domain", "domain_code": code, "reason": "known_domain_error"}
        if type(operation) is str and operation in TRANSPORT:
            return {"error_class": "transport_io", "operation": TRANSPORT[operation],
                    "reason": "relay_io_failed", "socket_side": "unknown"}
        if type(operation) is str and operation in LUA_OPERATIONS:
            return {"error_class": "lua", "operation": operation, "reason": "lua_callback_failed"}
        return out
    if type(error) is not str or not error or len(error) > MAX_ERROR:
        return out
    text = error
    grpc = re.match(r"^rpc error: code = ([A-Za-z]+) desc = ", text)
    if grpc and grpc[1] in GRPC_CODES:
        out = {"error_class": "grpc", "grpc_code": grpc[1], "reason": "bot_link_error"}
        nested = lua_detail(text[grpc.end():])
        if nested:
            out.update(nested); out["grpc_code"] = grpc[1]
        return out
    code = text.split(":", 1)[0]
    if code in DOMAIN_CODES:
        out = {"error_class": "session_domain", "domain_code": code, "reason": "known_domain_error"}
        nested = lua_detail(text[len(code) + 2:])
        if nested:
            out.update(nested); out["domain_code"] = code
        return out
    nested = lua_detail(text)
    if nested:
        return nested
    for operation, enum in TRANSPORT.items():
        if text.startswith("DDTank transport " + operation + ": "):
            return {"error_class": "transport_io", "operation": enum,
                    "reason": "relay_io_failed", "socket_side": "unknown"}
    if text.startswith("DDTank relay: ") or text.startswith("contract "):
        return {"error_class": "framing_or_protocol", "reason": "protocol_error"}
    return out


def classify_record(process_name, record):
    role, gid = process_identity(process_name)
    if role is None or type(record) is not dict:
        return None
    message = record.get("msg")
    kind = MESSAGES.get((role, message)) if type(message) is str else None
    is_error = record.get("level") in ("ERROR", "WARN")
    if kind is None and not is_error:
        return None
    if role != "login" and record.get("level") != "ERROR":
        return None
    if role == "login" and not is_error:
        status = record.get("status")
        if not (kind == "http" and type(status) is int and status >= 400):
            return None
    out = {"schema": 1, "source": role, "message_class": kind or "unclassified_error",
           "error_present": record.get("error") is not None, **error_detail(record.get("error"))}
    if gid is not None:
        out["character_id"] = gid
        if kind in ("http", "headless_authentication"):
            out.update(error_class="authentication", reason="authentication_error")
        elif kind == "headless_game":
            out.update(error_class="headless_game", reason="game_connection_ended")
    session = record.get("session")
    if type(session) is int and 0 < session < 2**64:
        out["session"] = str(session)
    for key in ("packet_code", "opcode", "code"):
        number = uint(record.get(key), 65535)
        if number is not None:
            out[key] = number
    status = uint(record.get("status"), 599)
    if status is not None and status >= 100:
        out["http_status"] = status
    return out


def classify_line(process_name, line):
    if type(line) is not str or len(line) > MAX_LINE:
        return None
    try:
        record = json.loads(line)
    except (ValueError, TypeError, RecursionError):
        return None
    return classify_record(process_name, record)


def exception_detail(error, traceback=None):
    classes = ((MemoryError, "memory_error"), (RecursionError, "recursion_error"),
               (json.JSONDecodeError, "json_decode_error"), (TypeError, "type_error"),
               (ValueError, "value_error"), (TimeoutError, "timeout_error"),
               (OSError, "os_error"), (AssertionError, "assertion_error"),
               (KeyboardInterrupt, "interrupted"),
               (SystemExit, "system_exit"))
    enum = next((name for cls, name in classes if isinstance(error, cls)), "unknown_exception")
    out = {"schema": 1, "source": "supervisor", "message_class": "python_boundary",
           "error_class": "python", "reason": enum, "exception_present": error is not None}
    if error is None:
        out["reason"] = "cleanup_without_exception"
    if isinstance(error, OSError):
        errno = uint(error.errno, 4095)
        if errno is not None:
            out["errno"] = errno
    frames = []
    current = traceback
    for _ in range(64):
        if current is None:
            break
        code = current.tb_frame.f_code
        name = code.co_filename.replace("\\", "/").rsplit("/", 1)[-1]
        if name in PY_FILES and 1 <= current.tb_lineno <= 1000000:
            frame = {"source": name, "line": current.tb_lineno}
            if code.co_name in PY_OPERATIONS:
                frame["operation"] = code.co_name
            frames.append(frame)
        current = current.tb_next
    if frames:
        out["frames"] = frames[-4:]
    return out


def validate_descriptor(value):
    expected = {"schema": 1, "app": APP, "machine_id": MACHINE,
                "fatal_policy": "unchanged_stop_all", **SOURCES}
    if type(value) is not dict or value != expected or type(value.get("schema")) is not int:
        raise ValueError("diagnostic_descriptor_invalid")
    return dict(expected)


def install(adapter, public_descriptor):
    """Install after C2.install(E). Original methods/returns/errors stay authoritative."""
    validate_descriptor(public_descriptor)
    if adapter.APP != APP or adapter.SELF != "/secret/tribo-painel-pacto.py" or getattr(adapter, "failure_diagnostic_installed", False):
        raise ValueError("diagnostic_adapter_scope")
    original_configure = adapter.configure_parent

    def configure(parent, AuxManager):
        configured = original_configure(parent, AuxManager)
        if configured is not parent:
            raise ValueError("diagnostic_parent_changed")
        original_factory = parent.make_runtime

        def factory(B, D, log):
            Base = original_factory(B, D, log)

            class DiagnosticRuntime(Base):
                def __init__(self, *args, **kwargs):
                    super().__init__(*args, **kwargs)
                    supervisor = self.supervisor
                    original_ingest, original_stop = supervisor.ingest_line, supervisor._stop_tree
                    context = threading.local()
                    self.failure_diagnostic_sent = False

                    def emit(detail):
                        if detail is None or self.failure_diagnostic_sent:
                            return
                        self.failure_diagnostic_sent = True
                        try:
                            log.emit("continuous_failure_detail", event=detail)
                        except BaseException:
                            pass  # A diagnostic sink must never interrupt fatal cleanup.

                    def stop(reason, immediate=True):
                        detail = None
                        try:
                            detail = getattr(context, "detail", None)
                            if detail is None and reason == "wrapper_error":
                                _, error, traceback = sys.exc_info()
                                detail = exception_detail(error, traceback)
                        except BaseException:
                            pass  # Even a failed sanitizer cannot prevent the original kill.
                        try:
                            return original_stop(reason, immediate=immediate)
                        finally:
                            # Always request the original kill before fallible persistence.
                            emit(detail)

                    def ingest(name, line):
                        previous = getattr(context, "detail", None)
                        detail = None
                        try:
                            detail = classify_line(name, line)
                        except BaseException:
                            pass
                        context.detail = detail
                        try:
                            return original_ingest(name, line)
                        finally:
                            context.detail = previous
                            if supervisor.cancelled:
                                emit(detail)

                    supervisor._stop_tree = stop
                    supervisor.ingest_line = ingest

            return DiagnosticRuntime

        parent.make_runtime = factory
        return parent

    adapter.configure_parent = configure
    adapter.failure_diagnostic_installed = True
    return adapter
