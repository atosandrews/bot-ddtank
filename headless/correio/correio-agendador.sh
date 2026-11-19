#!/bin/sh
# Agendador do bot de correio: a cada 23 h (contadas em /data, sobrevivem a reinícios da máquina)
# dispara correio_iniciar() em cada personagem conectado. A rotina roda dentro do script do farm
# (lua/correio.lua) e não para o farm.
# Senha da mochila: secret SENHA_MOCHILA_<id do personagem> (ex.: SENHA_MOCHILA_14065). Nunca em arquivo.
# Variáveis: DDRELAY (padrão /app/ddrelay), SOCK (padrão /tmp/ddctl/ddrelay.sock),
#            PASTA (padrão /data/correio), INTERVALO_H (padrão 23), SIMULAR=1 para só planejar.
DDRELAY=${DDRELAY:-/app/ddrelay}
SOCK=${SOCK:-/tmp/ddctl/ddrelay.sock}
PASTA=${PASTA:-/data/correio}
INTERVALO=$(( ${INTERVALO_H:-23} * 3600 ))
mkdir -p "$PASTA"
ctl() { timeout 15 "$DDRELAY" control -socket "$SOCK" "$@"; }
log() { echo "$(date -u +%FT%TZ) $*" >> "$PASTA/agendador.log"; }
sessoes() {
  ctl -sessions 2>/dev/null | python3 -I -c 'import json,sys
for s in json.load(sys.stdin).get("value") or []:
    if s.get("game_ready"): print(s["session"], s.get("character_id"))' 2>/dev/null
}
while true; do
  sleep 600
  ultimo=$(cat "$PASTA/ultimo" 2>/dev/null || echo 0)
  agora=$(date +%s)
  [ $((agora - ultimo)) -ge "$INTERVALO" ] || continue
  lista=$(sessoes)
  [ -n "$lista" ] || continue
  echo "$lista" | while read -r sessao personagem; do
    senha=$(printenv "SENHA_MOCHILA_$personagem" 2>/dev/null)
    if [ -n "$SIMULAR" ]; then opcoes="simular = true"; else opcoes="simular = false"; fi
    [ -n "$senha" ] && opcoes="$opcoes, senha = $(python3 -I -c 'import json,sys; print(json.dumps(sys.argv[1]))' "$senha")"
    r=$(ctl -session "$sessao" -eval "if correio_iniciar then return correio_iniciar({$opcoes}) end return 'sem correio'" 2>/dev/null \
        | python3 -I -c 'import json,sys
try: r=json.load(sys.stdin); print(r.get("value") or r.get("error"))
except Exception: print("sem resposta")')
    log "personagem $personagem: $r"
  done
  echo "$agora" > "$PASTA/ultimo"
done
