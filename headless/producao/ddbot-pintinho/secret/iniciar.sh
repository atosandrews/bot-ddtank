#!/bin/sh
# Pintinho no Fly: quatro personagens, tres contas e volume existente /data.
set -u
umask 077
trap 'exit 0' INT TERM
# BEGIN_GAME_BRIDGE_CLEANUP
GAME_BRIDGE_PID=
game_bridge_cleanup() {
  [ -z "$GAME_BRIDGE_PID" ] || kill "$GAME_BRIDGE_PID" 2>/dev/null || true
}
trap game_bridge_cleanup 0
# END_GAME_BRIDGE_CLEANUP

# Persistent, bounded evidence; failure never changes a watchdog decision.
vigia_registrar() {
  VIGIA_AUTH_ESTADO="${auth_estado:-}" VIGIA_ONLINE="${online:-}" VIGIA_PERSONAGENS="${PERSONAGENS:-}" \
  VIGIA_FALTANDO="${faltando:-}" VIGIA_SALA="${sala:-}" VIGIA_DESDE="${desde:-}" VIGIA_PARTIDA="${partida:-}" \
  VIGIA_SEM_PROGRESSO="${SEM_PROGRESSO:-}" VIGIA_SEM_PARTIDA="${SEM_PARTIDA:-}" \
    timeout 2 python3 -I /app/vigia_diagnostico.py "$1" "$2" >/dev/null 2>&1 || :
}
vigia_registrar boot startup
# Pintinho no Fly.io (app ddbot-pintinho). Igual ao pintinho/bot-pintinho.sh do PC, com:
# - binários e Lua (base + Pintinho por cima) prontos na imagem (/app);
# - 3 cookies como segredos (COOKIE_PRINCIPAL = Srmaniaco, COOKIE_NOVAS = atos1+atos2,
#   COOKIE_MATHEUSBOX); os renovados ficam no volume /data e valem até chegar um segredo novo.
SCRIPT=${SCRIPT:-pintinho-forte.lua}
rm -rf /tmp/ddctl /tmp/cfg && mkdir -p -m 700 /tmp/ddctl /tmp/cfg && mkdir -p /data/captchas || exit 1
# BEGIN_AUTH_PROXY_CONFIGURATION
# URL publica e credencial privada devem ser configuradas em conjunto.
if [ "${DD_AUTH_PROXY_CREDENTIALS+x}" = x ] || [ -n "${DD_AUTH_PROXY_URL:-}" ]; then
  if [ -z "${DD_AUTH_PROXY_URL:-}" ] || [ -z "${DD_AUTH_PROXY_CREDENTIALS:-}" ]; then
    echo "invalid_auth_proxy_configuration" >&2; exit 1
  fi
  DD_AUTH_PROXY_CREDENTIALS_FILE=/tmp/cfg/auth-proxy-credentials.json
  export DD_AUTH_PROXY_CREDENTIALS_FILE
  python3 -I - <<'PY_AUTH_PROXY' || exit 1
import json
import os
import sys
from urllib.parse import urlsplit

temporary = None
created = False
try:
    address = os.environ["DD_AUTH_PROXY_URL"]
    proxy = urlsplit(address)
    allowed = {("ddbot-login-br.flycast", 3128), ("ddbot-login-olimpiadas.flycast", 3129), ("ddbot-login-olimpiadas.flycast", 3128)}
    if (proxy.scheme != "http" or (proxy.hostname, proxy.port) not in allowed
            or proxy.username is not None or proxy.password is not None or proxy.path != ""
            or "?" in address or "#" in address or "\\" in address
            or any(ord(character) < 33 or ord(character) > 126 for character in address)):
        raise ValueError()
    raw = os.environ["DD_AUTH_PROXY_CREDENTIALS"]
    if len(raw.encode("utf-8")) > 4096:
        raise ValueError()

    def unique_credentials(pairs):
        result = {}
        for name, content in pairs:
            if name not in {"username", "password"} or name in result:
                raise ValueError()
            result[name] = content
        return result

    value = json.loads(raw, object_pairs_hook=unique_credentials)
    if not isinstance(value, dict) or set(value) != {"username", "password"} or value["username"] != "ddbot":
        raise ValueError()
    password = value["password"]
    if not isinstance(password, str) or not 16 <= len(password) <= 512:
        raise ValueError()
    if any(ord(character) < 32 or ord(character) > 126 for character in password):
        raise ValueError()
    destination = os.environ["DD_AUTH_PROXY_CREDENTIALS_FILE"]
    temporary = destination + ".new"
    descriptor = os.open(temporary, os.O_WRONLY | os.O_CREAT | os.O_EXCL | getattr(os, "O_NOFOLLOW", 0), 0o600)
    created = True
    with os.fdopen(descriptor, "w", encoding="utf-8") as stream:
        json.dump(value, stream, ensure_ascii=True, separators=(",", ":"))
    os.replace(temporary, destination)
except Exception:
    if created:
        try:
            os.unlink(temporary)
        except OSError:
            pass
    print("invalid_auth_proxy_configuration", file=sys.stderr)
    raise SystemExit(1) from None
PY_AUTH_PROXY
  unset DD_AUTH_PROXY_CREDENTIALS
fi
# END_AUTH_PROXY_CONFIGURATION
if [ "${DD_LAUNCHER_HEADERS+x}" = x ]; then
  CHROME_LAUNCHER_HEADERS_FILE=/tmp/cfg/launcher-headers.json
  export CHROME_LAUNCHER_HEADERS_FILE
  python3 -I - <<'PY_LAUNCHER_HEADERS' || exit 1
import json
import os
import sys

temporary = None
created = False
try:
    allowed = {"x-dd-auth", "x-hwid", "x-dd-region", "x-requested-with"}
    raw = os.environ["DD_LAUNCHER_HEADERS"]
    if len(raw.encode("utf-8")) > 32768:
        raise ValueError()

    def unique_headers(pairs):
        result = {}
        for name, value in pairs:
            if not isinstance(name, str) or name.lower() in result:
                raise ValueError()
            result[name.lower()] = value
        return result

    value = json.loads(raw, object_pairs_hook=unique_headers)
    if not isinstance(value, dict) or set(value) != allowed:
        raise ValueError()
    for content in value.values():
        if not isinstance(content, str) or not 1 <= len(content) <= 8192:
            raise ValueError()
        if any(ord(character) < 32 or ord(character) > 126 for character in content):
            raise ValueError()
    destination = os.environ["CHROME_LAUNCHER_HEADERS_FILE"]
    temporary = destination + ".new"
    descriptor = os.open(temporary, os.O_WRONLY | os.O_CREAT | os.O_EXCL | getattr(os, "O_NOFOLLOW", 0), 0o600)
    created = True
    with os.fdopen(descriptor, "w", encoding="utf-8") as stream:
        json.dump(value, stream, separators=(",", ":"), ensure_ascii=True)
    os.replace(temporary, destination)
except Exception:
    if created:
        try:
            os.unlink(temporary)
        except OSError:
            pass
    print("invalid_launcher_headers", file=sys.stderr)
    raise SystemExit(1) from None
PY_LAUNCHER_HEADERS
  unset DD_LAUNCHER_HEADERS
fi

cp /secret/headless-bot.yaml /secret/convidadas.yaml /secret/convidadas2.yaml /secret/relay.yaml /tmp/cfg/ || exit 1
sed 's#^lua_dir:.*#lua_dir: /app/lua#' /secret/bot.yaml > /tmp/cfg/bot.yaml || exit 1
cp "/secret/$SCRIPT" /tmp/cfg/script.lua || exit 1
# arquivo de sessão | segredo; persistir antes de confirmar a assinatura
for par in sessao:COOKIE_PRINCIPAL sessao_novas:COOKIE_NOVAS sessao_matheusbox:COOKIE_MATHEUSBOX; do
  s=${par%%:*}; v=${par#*:}
  python3 -I - "$v" "/tmp/cfg/$s.json" "/data/$s.json" "/data/$s.segredo" <<'PY_COOKIE_PERSIST' || exit 1
"""Canonical inline startup helper; tests use synthetic environment/files only."""
import hashlib
import json
import os
import re
import stat
import sys
import tempfile


def valid_cookie(value):
    return (isinstance(value, str) and 16 <= len(value) <= 8192
            and all(33 <= ord(character) <= 126 and character not in ';,"\\' for character in value))


def safe_target(path):
    try:
        info = os.lstat(path)
    except FileNotFoundError:
        return
    if (not stat.S_ISREG(info.st_mode)
            or os.name != "nt" and stat.S_IMODE(info.st_mode) != 0o600):
        raise ValueError()


def normalize_legacy_signature(path):
    if os.name == "nt":
        return
    try:
        before = os.lstat(path)
    except FileNotFoundError:
        return
    if stat.S_IMODE(before.st_mode) == 0o600:
        return
    if (not stat.S_ISREG(before.st_mode) or stat.S_IMODE(before.st_mode) != 0o644
            or before.st_uid != os.geteuid() or before.st_size != 17):
        raise ValueError()
    descriptor = os.open(path, os.O_RDONLY | getattr(os, "O_NOFOLLOW", 0))
    with os.fdopen(descriptor, "rb") as stream:
        info = os.fstat(stream.fileno())
        if (not stat.S_ISREG(info.st_mode) or not os.path.samestat(before, info)
                or stat.S_IMODE(info.st_mode) != 0o644 or info.st_uid != os.geteuid()
                or info.st_size != 17 or re.fullmatch(rb"[0-9a-f]{16}\n", stream.read(18)) is None):
            raise ValueError()
        # Only the known old fingerprint format may have its mode repaired.
        # Cookie JSON files retain the strict private-file requirement below.
        os.fchmod(stream.fileno(), 0o600)
        os.fsync(stream.fileno())


def private_read(path, limit):
    try:
        before = os.lstat(path)
    except FileNotFoundError:
        return None
    safe_target(path)
    if before.st_size > limit:
        raise ValueError()
    descriptor = os.open(path, os.O_RDONLY | getattr(os, "O_NOFOLLOW", 0))
    with os.fdopen(descriptor, "rb") as stream:
        info = os.fstat(stream.fileno())
        if (not stat.S_ISREG(info.st_mode) or not os.path.samestat(before, info)
                or os.name != "nt" and stat.S_IMODE(info.st_mode) != 0o600):
            raise ValueError()
        data = stream.read(limit + 1)
    if len(data) > limit:
        raise ValueError()
    return data


def sync_directory(path):
    if os.name == "nt":
        return
    descriptor = os.open(path, os.O_RDONLY | getattr(os, "O_DIRECTORY", 0))
    try:
        os.fsync(descriptor)
    finally:
        os.close(descriptor)


def atomic_write(path, data):
    safe_target(path)
    parent = os.path.dirname(path) or "."
    descriptor, temporary = tempfile.mkstemp(prefix=".dd-cookie-", dir=parent)
    try:
        with os.fdopen(descriptor, "wb") as stream:
            os.chmod(temporary, 0o600)
            stream.write(data)
            stream.flush()
            os.fsync(stream.fileno())
        os.replace(temporary, path)
        sync_directory(parent)
    finally:
        try:
            os.unlink(temporary)
        except FileNotFoundError:
            pass


def unique_fields(pairs):
    result = {}
    for name, value in pairs:
        if name in result:
            raise ValueError()
        result[name] = value
    return result


def install_session(environment_name, current, persistent, signature):
    # Validate every supplied secret, including one whose fingerprint matches.
    secret = os.environ.get(environment_name, "")
    if secret and not valid_cookie(secret):
        raise ValueError()
    normalize_legacy_signature(signature)
    for path in (current, persistent, signature):
        safe_target(path)
    previous = private_read(signature, 128)
    previous = previous.decode("ascii").strip() if previous is not None else ""
    fingerprint = hashlib.sha256(secret.encode("ascii")).hexdigest()[:16] if secret else ""
    stored = private_read(persistent, 65536)
    changed = bool(secret) and (fingerprint != previous or stored is None)
    if changed:
        data = json.dumps({"cookie": secret}, separators=(",", ":")).encode("ascii")
        # A tag never announces a secret that has not reached durable storage.
        # If a later tag write fails, stop startup; the next run safely reapplies
        # the same secret. Never delete the previous persisted session first.
        atomic_write(persistent, data)
        atomic_write(signature, (fingerprint + "\n").encode("ascii"))
    else:
        if stored is None:
            raise ValueError()
        session = json.loads(stored, object_pairs_hook=unique_fields)
        if not isinstance(session, dict) or set(session) != {"cookie"} or not valid_cookie(session["cookie"]):
            raise ValueError()
        data = json.dumps(session, separators=(",", ":")).encode("ascii")
    atomic_write(current, data)


def run():
    try:
        if len(sys.argv) != 5:
            raise ValueError()
        install_session(*sys.argv[1:])
        return 0
    except Exception:
        # No exception details, paths, cookie values or fingerprints in logs.
        print("cookie: inicialização da sessão falhou", file=sys.stderr)
        return 1


if __name__ == "__main__":
    sys.exit(run())
PY_COOKIE_PERSIST
done
export DDBOT_API_KEY=$(head -c 24 /dev/urandom | od -An -tx1 | tr -d ' \n')
cd /tmp/cfg
GOMEMLIMIT=200MiB DD_BOT_MEMORY_DIAGNOSTICS=10s /app/ddbot serve -config /tmp/cfg/bot.yaml > /tmp/bot.log 2>&1 &
esperar() { i=0; until grep -q "$1" "$2"; do i=$((i + 1)); [ $i -gt 900 ] && { echo "não iniciou: $2"; cat "$2"; exit 1; }; sleep 0.2; done; }
esperar "bot listening" /tmp/bot.log
# BEGIN_FARM_GAME_ROUTE
python3 -I /secret/game_bridge.py > /tmp/game-bridge.log 2>&1 &
GAME_BRIDGE_PID=$!
game_bridge_deadline=$(( $(date +%s) + 15 ))
until grep -q 'game_bridge_ready' /tmp/game-bridge.log; do
  if ! kill -0 "$GAME_BRIDGE_PID" 2>/dev/null || [ "$(date +%s)" -ge "$game_bridge_deadline" ]; then
    echo "vigia: game bridge indisponivel"; exit 1
  fi
  sleep 0.2
done
# END_FARM_GAME_ROUTE
/app/ddrelay run -config /tmp/cfg/relay.yaml > /tmp/relay.log 2>&1 &
esperar "relay listening" /tmp/relay.log
AUTH_TRANSPORT=${AUTH_TRANSPORT:-launcher_chromium87}
AUTH_COORDINATION_DIR=${AUTH_COORDINATION_DIR:-/data/dd-auth-coordination}
mkdir -p -m 700 "$AUTH_COORDINATION_DIR" || exit 1
/app/ddrelay login -config /tmp/cfg/headless-bot.yaml -transport "$AUTH_TRANSPORT" -status-file /tmp/ddctl/auth-main.json -coordination-dir "$AUTH_COORDINATION_DIR" > /tmp/login.log 2>&1 &
/app/ddrelay login -config /tmp/cfg/convidadas.yaml -transport "$AUTH_TRANSPORT" -status-file /tmp/ddctl/auth-guests.json -coordination-dir "$AUTH_COORDINATION_DIR" > /tmp/login-convidadas.log 2>&1 &
/app/ddrelay login -config /tmp/cfg/convidadas2.yaml -transport "$AUTH_TRANSPORT" -status-file /tmp/ddctl/auth-guests2.json -coordination-dir "$AUTH_COORDINATION_DIR" > /tmp/login-convidadas2.log 2>&1 &
tail -F /tmp/bot.log /tmp/relay.log /tmp/login.log /tmp/login-convidadas.log /tmp/login-convidadas2.log &
# 10/11: painel e contagem do farm rodam aqui dentro (o PC pode desligar); ficam em /data/painel.
# Hora de Brasília (UTC-3, sem horário de verão). O PC só baixa /data/painel/painel.html.
PAINEL_MAQUINA=/data/painel TZ='<-03>3' nice -n 10 python3 -I /app/painel/painel.py --ao-vivo > /tmp/painel.log 2>&1 &
SEM_PROGRESSO=${SEM_PROGRESSO:-300}
PERSONAGENS=$(cat /tmp/cfg/headless-bot.yaml /tmp/cfg/convidadas.yaml /tmp/cfg/convidadas2.yaml | grep -c '^  - name:')
# Toda consulta ao relay tem prazo: um comando preso não pode travar o vigia.
ctl() { timeout 15 /app/ddrelay control -socket /tmp/ddctl/ddrelay.sock "$@"; }
controle_saude() { ctl -sessions > /dev/null 2>&1; }
conectados() {
  ctl -sessions 2>/dev/null \
    | python3 -I -c 'import json,sys
v=json.load(sys.stdin).get("value") or []
try:
    sys.dont_write_bytecode = True
    sys.path.insert(0, "/app")
    import vigia_diagnostico
    vigia_diagnostico.save_sessions(v)
except Exception: pass
print(" ".join(str(s["session"]) for s in v if s.get("game_ready")))' 2>/dev/null
}
# Pausa ou atividade do correio conta como progresso intencional do farm.
correio_ativo() {
  correio_resultado=1
  for correio_sessao in $(conectados); do
    correio_json=$(ctl -session "$correio_sessao" -eval "return correio_estado and correio_estado() or ''" 2>/dev/null) || continue
    if printf '%s' "$correio_json" | python3 -I -c '
import json, sys
try:
    resposta = json.load(sys.stdin)
    if not isinstance(resposta, dict) or resposta.get("error"):
        sys.exit(1)
    estado = resposta.get("value")
    if not isinstance(estado, str):
        sys.exit(1)
    campos = dict(c.split("=", 1) for c in estado.split() if "=" in c)
    fase = campos.get("fase", "")
    ativo = campos.get("pausado") == "1" or bool(fase and fase not in {"parado", "concluido", "erro"})
    sys.exit(0 if ativo else 1)
except Exception:
    sys.exit(1)
'; then
      correio_resultado=0
    fi
  done
  return "$correio_resultado"
}
# 08/11: cada sessão aceita no máximo 4096 consultas (-eval) enquanto vive (bot/internal/session/scripts.go,
# maxScriptRequests; o registro nunca esvazia). Com 4 consultas por personagem a cada 20 s, mais o painel, a
# fila da principal encheu em ~3 h e o vigia e o painel ficaram cegos para ela. Agora o vigia faz UMA consulta
# por personagem por volta e, se alguma fila encher, reinicia o grupo entre partidas.
# Linha por personagem em /tmp/vigia.txt: sessão|partidas|mapa|turnos|sem_confirmação|motivo (ou sessão|cheio).
CONSULTA='local g = grupo_status and grupo_status() or {}; local s = pintinho_status and pintinho_status() or {}; local t = 0; for _, v in pairs(s.my_turns or {}) do t = t + v end; local c = 0; for _, r in pairs(g.recuperacoes or {}) do if tostring(r):find("confirmation_missing", 1, true) then c = c + 1 end end; local d = {script_phase = tostring(s.phase or ""), reason = tostring(s.reason or ""), runs = (g.total or {}).runs, map_id = s.map_id, turns = t, confirmations_missing = c}; pcall(function() local f = fight.state(); d.fight_phase = f.phase; d.turn_revision = f.turn_revision; local r = room.state(); d.room_id = r.id end); return {legacy = tostring((g.total or {}).runs) .. "|" .. tostring(s.map_id) .. "|" .. t .. "|" .. c .. "|" .. tostring(s.reason or ""), diagnostic = d}'
coletar() {
  : > /tmp/vigia.txt
  : > /tmp/vigia-diagnostico.jsonl
  for n in $(conectados); do
    ctl -session $n -eval "$CONSULTA" 2>/dev/null | python3 -I -c '
import json, sys
try: r = json.load(sys.stdin)
except Exception: r = {}
e = json.dumps(r.get("error") or "")
value = r.get("value", "")
legacy = value.get("legacy", "") if isinstance(value, dict) else value
try:
    sys.dont_write_bytecode = True
    sys.path.insert(0, "/app")
    import vigia_diagnostico
    vigia_diagnostico.store_collection(sys.argv[1], r)
except Exception: pass
print(sys.argv[1] + "|" + ("cheio" if "request_limit" in e else str(legacy).replace("\n", " ")))' "$n" >> /tmp/vigia.txt
  done
  vigia_registrar snapshot poll
}
# Progresso = partidas, estágio e turnos (sem a fase: presa no convite ela alterna configurando/pausada).
progresso() { awk -F'|' '$2 != "cheio" {printf "%s/%s/%s ", $2, $3, $4}' /tmp/vigia.txt; }
# Em partida = algum personagem está num estágio (map_id). Fora disso (sala, convite, tela inicial)
# por SEM_PARTIDA segundos, o grupo reinicia: a partida sempre começa em menos de 1 min.
SEM_PARTIDA=${SEM_PARTIDA:-300}
em_partida() { awk -F'|' '$2 != "cheio" && $3 != "" && $3 != "nil" {achou = 1} END {exit !achou}' /tmp/vigia.txt; }
# Convidada que caiu e reconectou volta à tela inicial esperando convite, e a principal fica presa
# esperando os 4 na sala: o jogo não sai disso sozinho.
esperando_sala() { grep -qE "room members|invited character" /tmp/vigia.txt; }
# 07/11 19:03: a conexão da principal caiu e voltou em 6 s, mas o convite seguinte ficou sem confirmação do
# servidor e o grupo parou 7 min até o vigia de partida agir. Cada falha dessas vira uma recuperação
# "confirmation_missing" (uma a cada ~50 s); duas novas em até 3 min reiniciam o grupo.
sem_confirmacao() { awk -F'|' '$2 != "cheio" {t += $5} END {print t + 0}' /tmp/vigia.txt; }
fila_cheia() { grep -q '|cheio$' /tmp/vigia.txt; }
faltando=0; ultimo=-1; desde=$(date +%s); sala=0; partida=$(date +%s); cheia=0
confirmacoes=0; confirmacoes_hora=$(date +%s)
RENOVAR_COOKIE=${RENOVAR_COOKIE:-21600}
renovar() {
  for s in sessao sessao_novas sessao_matheusbox; do
    timeout 120 python3 -I /secret/renovar_cookie.py "/tmp/cfg/$s.json" "/data/$s.json"
  done
}
# BEGIN_LOGIN_PRESO
# 28/11: login em session_required só voltava quando o cookie mudava (renovação a cada 6 h).
# Preso há PRESO_ESPERA s: renova só o cookie desse login; repete a cada PRESO_INTERVALO s.
PRESO_ESPERA=${PRESO_ESPERA:-600}
PRESO_INTERVALO=${PRESO_INTERVALO:-1800}
PRESO_REGISTRO=${PRESO_REGISTRO:-/data/painel/vigia-login.log}
login_preso() {
  python3 -I -c 'import json, sys
try:
    preso = any(c.get("phase") == "session_required" for c in json.load(open(sys.argv[1]))["characters"])
except Exception:
    preso = False
sys.exit(0 if preso else 1)' "/tmp/ddctl/$1.json"
}
registrar_login() {
  echo "vigia: $1"
  echo "$(TZ='<-03>3' date '+%Y-%m-%d %H:%M:%S') $1" >> "$PRESO_REGISTRO" 2>/dev/null || true
}
# $1 = estado do auth_watchdog (1 = todos conectados)
renovar_presos() {
  for trio in auth-main:sessao:sessao auth-guests:sessao_novas:sessao_novas auth-guests2:sessao_matheusbox:sessao_matheusbox; do
    status=${trio%%:*}; resto=${trio#*:}; emuso=${resto%%:*}; copia=${resto#*:}
    marca=/tmp/login-preso-$status
    if [ "$1" -eq 1 ] || ! login_preso "$status"; then
      [ -f "$marca" ] && { rm -f "$marca"; registrar_login "$emuso: login saiu da espera de sessao"; }
      continue
    fi
    if [ ! -f "$marca" ]; then
      echo $(( $(date +%s) + PRESO_ESPERA )) > "$marca"
      registrar_login "$emuso: login esperando sessao"
    elif [ "$(date +%s)" -ge "$(cat "$marca")" ]; then
      echo $(( $(date +%s) + PRESO_INTERVALO )) > "$marca"
      registrar_login "$emuso: login preso; renovando o cookie"
      if timeout 120 python3 -I /secret/renovar_cookie.py "/tmp/cfg/$emuso.json" "/data/$copia.json"; then
        registrar_login "$emuso: cookie renovado"
      else
        registrar_login "$emuso: cookie nao renovado"
      fi
    fi
  done
}
rm -f /tmp/login-preso-*
# END_LOGIN_PRESO
sleep 20 && renovar
renovado=$(date +%s)
# Farm com Srmaniaco, atos1, atos2 e MatheusBox: conferência a cada 20 s.
while sleep 20; do
  if [ $(( $(date +%s) - renovado )) -ge "$RENOVAR_COOKIE" ]; then renovar; renovado=$(date +%s); fi
  if ! kill -0 "$GAME_BRIDGE_PID" 2>/dev/null; then
    echo "vigia: game bridge parou; reiniciando o grupo"; exit 1
  fi
  for p in "ddbot serve" "ddrelay run" "ddrelay login -config /tmp/cfg/headless-bot" "ddrelay login -config /tmp/cfg/convidadas.yaml" "ddrelay login -config /tmp/cfg/convidadas2"; do
    if ! pgrep -f "/app/$p" > /dev/null; then echo "vigia: processo '$p' parou; reiniciando o grupo"; vigia_registrar restart process_missing; exit 1; fi
  done
  if ! controle_saude; then echo "vigia: controle do relay indisponivel; reiniciando o grupo"; vigia_registrar restart relay_unavailable; exit 1; fi
  python3 -I /secret/auth_watchdog.py /tmp/ddctl/auth-main.json /tmp/ddctl/auth-guests.json /tmp/ddctl/auth-guests2.json
  auth_estado=$?
  if [ "$auth_estado" -ne 0 ] && [ "$auth_estado" -ne 1 ]; then echo "vigia: autenticacao ausente, vencida ou travada; reiniciando o grupo"; vigia_registrar restart authentication_invalid; exit 1; fi
  renovar_presos "$auth_estado"
  coletar
  if [ "$auth_estado" -eq 0 ]; then
    if fila_cheia; then echo "vigia: fila de consultas cheia durante recuperacao; reiniciando o grupo"; vigia_registrar restart request_limit_recovery; exit 1; fi
    echo "vigia: autenticacao aguardando recuperacao; preservando as sessoes conectadas"
    faltando=0; ultimo=-1; desde=$(date +%s); sala=0; partida=$(date +%s); cheia=0
    confirmacoes=$(sem_confirmacao); confirmacoes_hora=$(date +%s)
    continue
  fi
  online=$(conectados | wc -w)
  if [ "$online" -lt "$PERSONAGENS" ]; then faltando=$((faltando + 1)); else faltando=0; fi
  if [ "$faltando" -ge 3 ]; then echo "vigia: só $online de $PERSONAGENS personagens conectados há 1 min; reiniciando o grupo"; vigia_registrar restart characters_missing; exit 1; fi
  if fila_cheia; then
    [ "$cheia" = 0 ] && { cheia=$(date +%s); echo "vigia: fila de consultas cheia; reinicio na próxima troca de partida"; }
    if ! em_partida || [ $(( $(date +%s) - cheia )) -ge 900 ]; then echo "vigia: fila de consultas cheia; reiniciando o grupo entre partidas"; vigia_registrar restart request_limit; exit 1; fi
  fi
  if esperando_sala; then sala=$((sala + 1)); else sala=0; fi
  if [ "$sala" -ge 6 ]; then echo "vigia: principal esperando convidada/sala há 2 min; reiniciando o grupo"; vigia_registrar restart room_wait; exit 1; fi
  c=$(sem_confirmacao)
  if [ "$c" -le "$confirmacoes" ] || [ $(( $(date +%s) - confirmacoes_hora )) -ge 180 ]; then confirmacoes=$c; confirmacoes_hora=$(date +%s)
  elif [ $(( c - confirmacoes )) -ge 2 ]; then echo "vigia: comando do grupo sem confirmação do servidor ($((c - confirmacoes))x); reiniciando o grupo"; vigia_registrar restart confirmation_missing; exit 1; fi
  if correio_ativo; then desde=$(date +%s); partida=$desde; fi
  if em_partida; then partida=$(date +%s); fi
  if [ $(( $(date +%s) - partida )) -ge "$SEM_PARTIDA" ]; then echo "vigia: nenhuma partida em andamento há ${SEM_PARTIDA}s; reiniciando o grupo"; vigia_registrar restart sem_partida; exit 1; fi
  [ "$SEM_PROGRESSO" = 0 ] && continue
  agora=$(progresso)
  if [ "$agora" != "$ultimo" ]; then ultimo=$agora; desde=$(date +%s); fi
  if [ $(( $(date +%s) - desde )) -ge "$SEM_PROGRESSO" ]; then echo "vigia: nenhum turno, estágio ou partida novo em ${SEM_PROGRESSO}s; reiniciando o grupo"; vigia_registrar restart sem_progresso; exit 1; fi
done
