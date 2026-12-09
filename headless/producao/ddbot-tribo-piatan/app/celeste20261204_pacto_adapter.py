#!/usr/bin/python3
"""CLI restrita para o pacto.py original; importar nao executa IO/produtos.

O helper original permanece byte-identico. Este adaptador acrescenta somente
character_id a -sessions por consultas player.state().id, sem confiar em nomes.
Senhas entram exclusivamente por stdin e nunca vao a argv/log/ENV do relay.
"""
import json
import re
import subprocess
import sys
import time

IDS=(82688,38268,5882,1733)
PROTECTED=frozenset((82688,38268,5882,1733))
SOCKET="/tmp/ddctl/ddrelay.sock"
RELAY="/app/ddrelay"
IDENTITY_QUERY="return player.state().id"
STATE_QUERY="if pacto_estado then return pacto_estado() end"
MAX_SOURCE=8192
MAX_REPLY=65536
UINT64_MAX=2**64-1
PHASES=frozenset(("nil","home","creating","configuring","configuration_unconfirmed","starting","lost","cards","continuing","done","finishing","stopped","start_cancelled","start_unconfirmed","verification","fighting","paused","incomplete"))


class AdapterError(Exception):
    """Somente codigos constantes; nunca anexar fonte, senha ou erro bruto."""


def canonical_session(value):
    if type(value) is int and 1<=value<=UINT64_MAX:
        return str(value)
    if type(value) is str and re.fullmatch(r"[1-9][0-9]{0,19}",value) and int(value)<=UINT64_MAX:
        return value
    raise AdapterError("invalid_session")


def invoke_native(arguments,source=None,timeout=3):
    # Executavel/socket fixos, sem shell, sem herdar senhas/perfil/ambiente privado.
    try:
        result=subprocess.run([RELAY,"control","-socket",SOCKET,*arguments],input=source,
            stdout=subprocess.PIPE,stderr=subprocess.DEVNULL,text=True,encoding="utf-8",errors="strict",
            timeout=timeout,cwd="/tmp/cfg",env={"PATH":"/usr/sbin:/usr/bin:/sbin:/bin","LANG":"C.UTF-8"},check=False)
        if result.returncode!=0 or type(result.stdout)is not str or len(result.stdout.encode("utf-8"))>MAX_REPLY:
            raise AdapterError("control_failed")
        value=json.loads(result.stdout)
        if type(value)is not dict or value.get("ok")is not True:
            raise AdapterError("control_failed")
        return value.get("value")
    except AdapterError:
        raise
    except subprocess.TimeoutExpired:
        # subprocess.run mata e espera o filho antes de levantar TimeoutExpired.
        raise AdapterError("control_timeout") from None
    except (OSError,ValueError,TypeError,subprocess.SubprocessError,RecursionError):
        raise AdapterError("control_failed") from None


class BudgetedNativeInvoke:
    """Orcamento da CLI inteira, menor que ctl(timeout20) do helper original."""
    def __init__(self,clock=time.monotonic,invoke=invoke_native):
        self.clock=clock;self.invoke=invoke;self.deadline=clock()+15
    def __call__(self,arguments,source=None):
        remaining=self.deadline-self.clock()
        if remaining<=0:
            raise AdapterError("control_timeout")
        result=self.invoke(arguments,source,timeout=min(3,remaining))
        if self.clock()>=self.deadline:
            raise AdapterError("control_timeout")
        return result


def sessions(invoke):
    rows=invoke(("-sessions",))
    if type(rows)is not list or len(rows)!=4:
        raise AdapterError("four_sessions_required")
    answer=[];seen_sessions=set();seen_ids=set()
    for row in rows:
        if type(row)is not dict or row.get("game_ready")is not True or row.get("bot_attached")is not True:
            raise AdapterError("four_ready_sessions_required")
        # Info.Session e uint64 no JSON real; nao aceitar bool/float/ID textual.
        raw=row.get("session")
        if type(raw)is not int:
            raise AdapterError("invalid_session")
        sid=canonical_session(raw)
        if sid in seen_sessions:
            raise AdapterError("duplicate_session")
        seen_sessions.add(sid)
        gid=invoke(("-session",sid,"-eval",IDENTITY_QUERY))
        if type(gid)is not int or gid not in IDS or gid in seen_ids:
            raise AdapterError("identity_mismatch")
        seen_ids.add(gid)
        answer.append({"session":sid,"game_ready":True,"character_id":gid})
    if seen_ids!=set(IDS):
        raise AdapterError("identity_mismatch")
    return answer


def classify_source(source,account):
    if type(source)is not str or len(source.encode("utf-8"))>MAX_SOURCE:
        raise AdapterError("command_forbidden")
    if source==STATE_QUERY:
        return "state"
    match=re.fullmatch(r"return pacto_definir\(([0-9]+), (true|false)\)",source)
    if match and str(int(match[1]))==match[1] and int(match[1])in IDS:
        return "set_owner"
    match=re.fullmatch(r'return pacto_destravar\("((?:\\[0-9]{1,3})+)"\)',source)
    if match and account in PROTECTED:
        parts=re.findall(r"\\([0-9]{1,3})",match[1])
        if parts and len(parts)<=1024 and all(str(int(p))==p and 0<=int(p)<=255 for p in parts):
            return "unlock"
    raise AdapterError("command_forbidden")


def safe_state(value,account):
    keys={"id","livre","quebrado","aguardando","dono","pedido","ativo","destravada","fase","pausado"}
    if type(value)is not str or len(value)>2048:
        raise AdapterError("state_invalid")
    fields={}
    for word in value.split():
        if word.count("=")!=1:
            raise AdapterError("state_invalid")
        key,item=word.split("=",1)
        if key in fields:
            raise AdapterError("state_invalid")
        fields[key]=item
    if set(fields)!=keys or fields["id"]!=str(account) or fields["dono"] not in tuple(map(str,IDS)) or fields["pedido"] not in ("nil",*map(str,IDS)):
        raise AdapterError("state_invalid")
    for key in ("livre","aguardando"):
        item=fields[key]
        if item!="nil" and (not re.fullmatch(r"0|[1-9][0-9]{0,9}",item) or int(item)>2**32-1):
            raise AdapterError("state_invalid")
    if any(fields[k]not in ("0","1") for k in ("quebrado","ativo","destravada","pausado")) or fields["fase"]not in PHASES:
        raise AdapterError("state_invalid")
    return " ".join(k+"="+fields[k] for k in ("id","livre","quebrado","aguardando","dono","pedido","ativo","destravada","fase","pausado"))


def run_adapter(argv,source="",invoke=None):
    if invoke is None:
        invoke=BudgetedNativeInvoke()
    prefix=["control","-socket",SOCKET]
    if type(argv)is not list or argv[:3]!=prefix:
        raise AdapterError("command_forbidden")
    if argv[3:]==["-sessions"]:
        if source:
            raise AdapterError("command_forbidden")
        return {"ok":True,"value":sessions(invoke)}
    if len(argv)!=7 or argv[3]!="-session" or argv[5:]!=["-eval-file","/dev/stdin"]:
        raise AdapterError("command_forbidden")
    sid=canonical_session(argv[4])
    mapped={row["session"]:row["character_id"] for row in sessions(invoke)}
    if sid not in mapped:
        raise AdapterError("identity_mismatch")
    kind=classify_source(source,mapped[sid])
    result=invoke(("-session",sid,"-eval-file","/dev/stdin"),source)
    if kind=="state":
        result=safe_state(result,mapped[sid])
    elif kind=="set_owner" and result!="ok" or kind=="unlock" and result not in ("ok","recusado","sem senha"):
        raise AdapterError("action_not_confirmed")
    return {"ok":True,"value":result}


def main(argv=None):
    argv=list(sys.argv[1:] if argv is None else argv)
    try:
        source=sys.stdin.read(MAX_SOURCE+1) if "-eval-file" in argv else ""
        reply=run_adapter(argv,source)
        code=0
    except AdapterError as error:
        allowed={"invalid_session","control_failed","control_timeout","four_sessions_required","four_ready_sessions_required","duplicate_session","identity_mismatch","command_forbidden","state_invalid","action_not_confirmed"}
        reason=error.args[0] if error.args and type(error.args[0])is str and error.args[0]in allowed else "adapter_failed"
        reply={"ok":False,"value":None,"reason":"pacto_adapter_"+reason};code=1
    except BaseException:
        reply={"ok":False,"value":None,"reason":"pacto_adapter_failed"};code=1
    print(json.dumps(reply,ensure_ascii=False,separators=(",",":")),flush=True)
    return code


if __name__=="__main__":
    raise SystemExit(main())
