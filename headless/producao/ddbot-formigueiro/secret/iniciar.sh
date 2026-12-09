#!/bin/sh
# Formigueiro no Fly.io. Igual ao codigo/run/bot-all.sh do PC, com três diferenças:
# - binários e Lua já vêm prontos na imagem (/app);
# - cookie: o renovado no volume (/data/sessao_atual.json) ou, na primeira vez, o segredo DD_COOKIE;
# - a chave entre bot e relay é sorteada a cada início (os dois só conversam dentro da máquina).
# Sair daqui reinicia a máquina (restart "always" no fly.toml) e faz login de novo.
set -u
# O proxy usa Chromium real para o TLS/HTTP do login; nenhuma porta é publicada.
BROWSER_PID=
XVFB_PID=
GAME_BRIDGE_PID=
CHROME_HEADLESS=${CHROME_HEADLESS:-true}
export CHROME_HEADLESS
case "$CHROME_HEADLESS" in true|false) ;; *) echo "CHROME_HEADLESS deve ser true ou false"; exit 1 ;; esac
cleanup() {
  [ -z "$GAME_BRIDGE_PID" ] || kill "$GAME_BRIDGE_PID" 2>/dev/null || true
  [ -z "$BROWSER_PID" ] || kill "$BROWSER_PID" 2>/dev/null || true
  [ -z "$XVFB_PID" ] || kill "$XVFB_PID" 2>/dev/null || true
}
trap cleanup 0
trap 'exit 0' INT TERM
display_ready() { [ -n "$XVFB_PID" ] && kill -0 "$XVFB_PID" 2>/dev/null && [ -S /tmp/.X11-unix/X99 ]; }
iniciar_display() {
  Xvfb :99 -screen 0 1280x720x24 -nolisten tcp > /tmp/xvfb.log 2>&1 &
  XVFB_PID=$!
  DISPLAY=:99
  export DISPLAY
  limite_display=$(( $(date +%s) + 10 ))
  until display_ready; do
    if ! kill -0 "$XVFB_PID" 2>/dev/null || [ "$(date +%s)" -ge "$limite_display" ]; then
      echo "display virtual de autenticação indisponível"; return 1
    fi
    sleep 0.2
  done
}
browser_ready() {
  timeout 3 python3 -I -c 'from urllib.request import urlopen; r=urlopen("http://127.0.0.1:8765/health", timeout=2); raise SystemExit(0 if r.status == 200 else 1)' > /dev/null 2>&1
}
iniciar_navegador() {
  if [ "$CHROME_HEADLESS" = false ] && [ -z "$XVFB_PID" ]; then iniciar_display || return 1; fi
  if [ -n "$BROWSER_PID" ]; then
    kill "$BROWSER_PID" 2>/dev/null || true
    limite_parada=$(( $(date +%s) + 5 ))
    while kill -0 "$BROWSER_PID" 2>/dev/null && [ "$(date +%s)" -lt "$limite_parada" ]; do sleep 0.2; done
    kill -9 "$BROWSER_PID" 2>/dev/null || true
    wait "$BROWSER_PID" 2>/dev/null || true
  fi
  python3 -I /secret/browser_proxy.py > /tmp/browser-proxy.log 2>&1 &
  BROWSER_PID=$!
  limite_browser=$(( $(date +%s) + 60 ))
  until browser_ready; do
    if ! kill -0 "$BROWSER_PID" 2>/dev/null || [ "$(date +%s)" -ge "$limite_browser" ]; then
      echo "navegador de autenticação indisponível"; return 1
    fi
    sleep 1
  done
}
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
    if (proxy.scheme != "http" or proxy.hostname != "ddbot-login-br.flycast" or proxy.port != 3128
            or proxy.username is not None or proxy.password is not None or proxy.path not in {"", "/"}
            or "?" in address or "#" in address):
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
# Credenciais observadas no cliente oficial entram somente por segredo do Fly.
# O arquivo privado e recriado a cada inicio; nenhum valor vai para argv/logs.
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
cp /secret/headless-bot.yaml /secret/formigueiro-grupo.lua /tmp/cfg/ || exit 1
# Um DD_COOKIE novo (enviar-cookie.ps1) vale mais que o renovado no disco; o mesmo de antes, não.
ASSINATURA=$(printf '%s' "${DD_COOKIE:-}" | sha256sum | cut -c1-16)
if [ -n "${DD_COOKIE:-}" ] && [ "$ASSINATURA" != "$(cat /data/cookie_segredo.txt 2>/dev/null)" ]; then
  python3 -I -c 'import json, os; json.dump({"cookie": os.environ["DD_COOKIE"]}, open("/tmp/cfg/sessao.json", "w"))' || exit 1
  rm -f /data/sessao_atual.json; echo "$ASSINATURA" > /data/cookie_segredo.txt
elif [ -s /data/sessao_atual.json ]; then
  cp /data/sessao_atual.json /tmp/cfg/sessao.json || exit 1
else
  echo "sem cookie: defina o segredo DD_COOKIE (fly secrets set DD_COOKIE=...)"; sleep 300; exit 1
fi
chmod 600 /tmp/cfg/sessao.json || exit 1
CHAVE=$(head -c 24 /dev/urandom | od -An -tx1 | tr -d ' \n')
sed "s/__CHAVE__/$CHAVE/" /secret/bot.yaml > /tmp/cfg/bot.yaml && sed "s/__CHAVE__/$CHAVE/" /secret/relay.yaml > /tmp/cfg/relay.yaml || exit 1
chmod 600 /tmp/cfg/bot.yaml /tmp/cfg/relay.yaml
export DDBOT_API_KEY=$CHAVE

cd /tmp/cfg
GOMEMLIMIT=128MiB DD_BOT_MEMORY_DIAGNOSTICS=10s /app/ddbot serve -config /tmp/cfg/bot.yaml > /tmp/bot.log 2>&1 &
esperar() { i=0; until grep -q "$1" "$2"; do i=$((i + 1)); [ $i -gt 900 ] && { echo "não iniciou: $2"; cat "$2"; exit 1; }; sleep 0.2; done; }
esperar "bot listening" /tmp/bot.log
# BEGIN_FORM_GAME_ROUTE
python3 -I /secret/game_bridge.py > /tmp/game-bridge.log 2>&1 &
GAME_BRIDGE_PID=$!
game_bridge_deadline=$(( $(date +%s) + 15 ))
until grep -q 'game_bridge_ready' /tmp/game-bridge.log; do
  if ! kill -0 "$GAME_BRIDGE_PID" 2>/dev/null || [ "$(date +%s)" -ge "$game_bridge_deadline" ]; then
    echo "vigia: game bridge indisponivel"; exit 1
  fi
  sleep 0.2
done
# END_FORM_GAME_ROUTE
/app/ddrelay run -config /tmp/cfg/relay.yaml > /tmp/relay.log 2>&1 &
esperar "relay listening" /tmp/relay.log
AUTH_TRANSPORT=${AUTH_TRANSPORT:-chrome_headless}
AUTH_COORDINATION_DIR=${AUTH_COORDINATION_DIR:-/data/dd-auth-coordination}
mkdir -p -m 700 "$AUTH_COORDINATION_DIR" || exit 1
if [ "$AUTH_TRANSPORT" = chrome_headless ]; then iniciar_navegador || exit 1; fi
/app/ddrelay login -config /tmp/cfg/headless-bot.yaml -transport "$AUTH_TRANSPORT" -status-file /tmp/ddctl/auth-main.json -coordination-dir "$AUTH_COORDINATION_DIR" > /tmp/login.log 2>&1 &
tail -F /tmp/bot.log /tmp/relay.log /tmp/login.log &
# 10/11: painel e contagem do farm rodam aqui dentro (o PC pode desligar); ficam em /data/painel.
# Hora de Brasília (UTC-3, sem horário de verão). O PC só baixa /data/painel/painel.html.
PAINEL_MAQUINA=/data/painel TZ='<-03>3' nice -n 10 python3 -I /app/painel/painel.py --ao-vivo > /tmp/painel.log 2>&1 &

SEM_PROGRESSO=${SEM_PROGRESSO:-420}
PERSONAGENS=$(grep -c '^  - name:' /tmp/cfg/headless-bot.yaml)
ctl() { timeout 15 /app/ddrelay control -socket /tmp/ddctl/ddrelay.sock "$@"; }
controle_saude() { ctl -sessions > /dev/null 2>&1; }
conectados() {
  ctl -sessions 2>/dev/null \
    | python3 -I -c 'import json,sys; v=json.load(sys.stdin).get("value") or []; print(" ".join(str(s["session"]) for s in v if s.get("game_ready")))' 2>/dev/null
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
partidas() {
  total=0
  for n in $(conectados); do
    v=$(ctl -session $n -eval 'return grupo_status and grupo_status().total.runs or 0' 2>/dev/null | grep -o '"value":[0-9]*' | cut -d: -f2)
    total=$(( total + ${v:-0} ))
  done
  echo "$total"
}
renovar() { timeout 120 python3 -I /secret/renovar_cookie.py /tmp/cfg/sessao.json /data/sessao_atual.json; }
faltando=0; ultimo=-1; desde=$(date +%s)
RENOVAR_COOKIE=${RENOVAR_COOKIE:-21600}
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
  for trio in auth-main:sessao:sessao_atual; do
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
while sleep 60; do
  if [ $(( $(date +%s) - renovado )) -ge "$RENOVAR_COOKIE" ]; then renovar; renovado=$(date +%s); fi
  if [ "$AUTH_TRANSPORT" = chrome_headless ]; then
    if [ "$CHROME_HEADLESS" = false ] && ! display_ready; then
      echo "vigia: display virtual de autenticação indisponível"; exit 1
    fi
    if ! kill -0 "$BROWSER_PID" 2>/dev/null || ! browser_ready; then
      echo "vigia: navegador indisponível; reiniciando o proxy de autenticação"
      iniciar_navegador || exit 1
    fi
  fi
  if ! kill -0 "$GAME_BRIDGE_PID" 2>/dev/null; then
    echo "vigia: game bridge parou; reiniciando o grupo"; exit 1
  fi
  for p in "ddbot serve" "ddrelay run" "ddrelay login"; do
    if ! pgrep -f "/app/$p" > /dev/null; then echo "vigia: processo '$p' parou; reiniciando o grupo"; exit 1; fi
  done
  if ! controle_saude; then echo "vigia: controle do relay indisponível; reiniciando o grupo"; exit 1; fi
  python3 -I /secret/auth_watchdog.py /tmp/ddctl/auth-main.json
  auth_estado=$?
  if [ "$auth_estado" -ne 0 ] && [ "$auth_estado" -ne 1 ]; then echo "vigia: estado de autenticação ausente, vencido ou travado; reiniciando o grupo"; exit 1; fi
  renovar_presos "$auth_estado"
  if [ "$auth_estado" -eq 0 ]; then
    echo "vigia: autenticação aguardando recuperação; preservando as sessões conectadas"
    faltando=0; ultimo=-1; desde=$(date +%s)
    continue
  fi
  online=$(conectados | wc -w)
  if [ "$online" -lt "$PERSONAGENS" ]; then faltando=$((faltando + 1)); else faltando=0; fi
  if [ "$faltando" -ge 2 ]; then echo "vigia: só $online de $PERSONAGENS personagens conectados; reiniciando o grupo"; exit 1; fi
  agora=$(partidas)
  # resumo para o painel: fly ssh console -C "cat /tmp/resumo.txt"
  echo "$(date '+%d/%m %H:%M:%S') online=$online partidas=$agora" > /tmp/resumo.txt
  if [ "$agora" != "$ultimo" ]; then ultimo=$agora; desde=$(date +%s); fi
  if correio_ativo; then desde=$(date +%s); fi
  if [ $(( $(date +%s) - desde )) -ge "$SEM_PROGRESSO" ]; then echo "vigia: nenhuma partida terminou em ${SEM_PROGRESSO}s; reiniciando o grupo"; exit 1; fi
done
