"""Acrescenta ao iniciar.sh de um bot a renovação do cookie quando o login fica preso.

28/11: depois da manutenção do jogo a Olimpíadas ficou quase 5 h a mais parada. Causa mais provável
(o log se perdeu): o login do Zeconfusso foi tratado como cookie vencido (fase session_required) e
esperou a renovação de 6 h. Com o trecho, um login em session_required por 10 min renova o cookie
DELE e repete a cada 30 min. As fases blocked e backoff (bloqueios e esperas do site ou do jogo)
não são tocadas.

Uso: python -I aplicar.py <pintinho|formigueiro|olimpiadas> <iniciar.sh de origem> <destino>
Partir sempre do /secret/iniciar.sh que está no Fly: as cópias dos repositórios são diferentes.
Só muda o arquivo de destino; para com erro, sem gravar, se algum ponto de encaixe não for único.
"""
import re
import sys
from pathlib import Path

# arquivo de status do login : cookie em uso : cópia no volume (conferidos no Fly em 29/11)
LOGINS = {
    "pintinho": [("auth-main", "sessao", "sessao"),
                 ("auth-guests", "sessao_novas", "sessao_novas"),
                 ("auth-guests2", "sessao_matheusbox", "sessao_matheusbox")],
    "formigueiro": [("auth-main", "sessao", "sessao_atual")],
    "olimpiadas": [("auth-leader", "sessao_lider", "sessao_lider"),
                   ("auth-guests1", "sessao_cgzinha", "sessao_cgzinha"),
                   ("auth-guests2", "sessao_keeneedy", "sessao_keeneedy")],
}
TRECHO = r'''# BEGIN_LOGIN_PRESO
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
  for trio in @LOGINS@; do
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
'''
ANTES_DO_LACO = re.compile(r"^sleep 20 && renovar$", re.M)
ESTADO = re.compile(r'^  if \[ "\$auth_estado" -ne 0 \] && \[ "\$auth_estado" -ne 1 \]; then .*exit 1; fi$', re.M)


def aplicar(bot, texto):
    if "BEGIN_LOGIN_PRESO" in texto:
        raise ValueError("o trecho já está aplicado")
    if "\r" in texto:
        raise ValueError("o arquivo tem CRLF; use o que está no Fly")
    for nome, padrao in (("sleep 20 && renovar", ANTES_DO_LACO), ("teste do auth_estado", ESTADO)):
        if len(padrao.findall(texto)) != 1:
            raise ValueError("ponto de encaixe ausente ou repetido: " + nome)
    for status, emuso, copia in LOGINS[bot]:
        for nome in (f"/tmp/ddctl/{status}.json", emuso, copia):
            if not re.search(re.escape(nome) + r"(?![\w])", texto):
                raise ValueError("login diferente do esperado: " + nome)
    trecho = TRECHO.replace("@LOGINS@", " ".join(":".join(t) for t in LOGINS[bot]))
    texto = ANTES_DO_LACO.sub(lambda m: trecho + m.group(0), texto)
    return ESTADO.sub(lambda m: m.group(0) + '\n  renovar_presos "$auth_estado"', texto)


def main(argv):
    if len(argv) != 3 or argv[0] not in LOGINS:
        raise SystemExit(__doc__)
    texto = aplicar(argv[0], Path(argv[1]).read_bytes().decode("utf-8"))
    Path(argv[2]).write_bytes(texto.encode("utf-8"))
    print("ok")


if __name__ == "__main__":
    main(sys.argv[1:])
