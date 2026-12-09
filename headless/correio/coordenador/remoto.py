"""Roda DENTRO da máquina de um bot (enviado pelo coordenador via `fly ssh console`, pelo stdin).
Fala com o relay local e devolve uma linha "RESULTADO {json}". Nunca imprime senha.

Uso: python3 -I - <operação> [argumentos]
  estado                   correio_estado() de cada personagem conectado
  pausar <segundos>        correio_pausar(segundos) em todos (o farm para entre lutas)
  liberar                  correio_liberar() em todos (o farm volta)
  iniciar <id> <simular> [preparar]
                           correio_iniciar() só nesse personagem (simular e preparar = 0 ou 1);
                           a senha da mochila vem do secret SENHA_MOCHILA_<id>, se existir
  mandar <id>              correio_mandar(): a conta preparada começa a mandar as cartas
  status <id>              correio_status() completo (para o relatório); também grava em
                           /data/correio-relatorios/<data>/<id>.txt (o log do Fly só guarda 100 linhas)
  parar <id>               correio_parar() só nesse personagem
"""
import datetime
import json
import os
import socket
import subprocess
import sys
from pathlib import Path

RELATORIOS = Path(os.environ.get("RELATORIOS", "/data/correio-relatorios"))
GUARDAR_DIAS = 30
DDRELAY = os.environ.get("DDRELAY", "/app/ddrelay")
SOCK = os.environ.get("SOCK", "/tmp/ddctl/ddrelay.sock")


def ctl(*argumentos, entrada=None):
    try:
        r = subprocess.run([DDRELAY, "control", "-socket", SOCK, *argumentos], input=entrada,
                           capture_output=True, text=True, timeout=20)
        linhas = [l for l in r.stdout.splitlines() if l.strip().startswith("{")]
        return json.loads(linhas[-1]) if linhas else {}
    except Exception:
        return {}


IDENTIDADES = Path(os.environ.get("IDENTIDADES", "/tmp/correio-sessoes.json"))


def identidade(sessao):
    """08/12: o relay da Tribo não põe character_id no -sessions (o PACTO pergunta player.state().id).
    Pergunta uma vez por sessão e guarda em /tmp: o número da sessão muda a cada login."""
    try:
        conhecidas = json.loads(IDENTIDADES.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        conhecidas = {}
    if str(sessao) in conhecidas:
        return conhecidas[str(sessao)]
    r = ctl("-session", str(sessao), "-eval", "return player.state().id")
    valor = r.get("value") if r.get("ok") else None
    if not isinstance(valor, int) or isinstance(valor, bool) or valor <= 0:
        return None
    conhecidas[str(sessao)] = valor
    try:
        IDENTIDADES.write_text(json.dumps(conhecidas), encoding="utf-8")
    except OSError:
        pass
    return valor


def sessoes():
    """{id do personagem (str): número da sessão} das sessões prontas para jogar."""
    resultado = {}
    for s in ctl("-sessions").get("value") or []:
        if not s.get("game_ready") or s.get("session") is None:
            continue
        pid = s.get("character_id")
        if pid is None:
            pid = identidade(s["session"])
        if pid is not None:
            resultado[str(pid)] = s.get("session")
    return resultado


def avaliar(sessao, fonte):
    # O código vai pelo stdin: a senha nunca aparece na linha de comando.
    r = ctl("-session", str(sessao), "-eval-file", "/dev/stdin", entrada=fonte)
    if r.get("ok"):
        return r.get("value")
    return "erro: " + str(r.get("error") or "sem resposta")[:200]


def guardar_relatorio(pid, texto):
    """Grava o relatório da conta no volume do bot (sobrevive a reinícios); apaga os de mais de 30 dias."""
    try:
        agora = datetime.datetime.now(datetime.timezone(datetime.timedelta(hours=-3)))
        pasta = RELATORIOS / agora.strftime("%Y-%m-%d")
        pasta.mkdir(parents=True, exist_ok=True)
        # Acrescenta: a repescagem da mesma noite fica abaixo da 1ª passada.
        with open(pasta / (pid + ".txt"), "a", encoding="utf-8") as f:
            f.write(agora.strftime("%H:%M:%S") + "\n" + str(texto) + "\n\n")
        limite = (agora - datetime.timedelta(days=GUARDAR_DIAS)).strftime("%Y-%m-%d")
        for antiga in RELATORIOS.iterdir():
            if antiga.is_dir() and antiga.name < limite:
                for f in antiga.iterdir():
                    f.unlink()
                antiga.rmdir()
    except OSError:
        pass


def lua_texto(valor):
    """String Lua com cada byte escapado (\\ddd): segura para qualquer senha."""
    return '"' + "".join("\\%d" % b for b in valor.encode("utf-8")) + '"'


# 08/12: o ddbot aprovado da Tribo não tem mail.list (a trava do Codex fixa o binário), mas o
# ddrelay-login dela já serve as cartas em /tmp/ddbot-mail/<id>.sock. Aqui o remoto.py faz o papel do
# mail.list: o Lua ganha um mail.list "externo" que devolve "pending" e marca o pedido; na próxima
# chamada do coordenador lemos o socket e entregamos a lista. Só na Tribo e só se não houver mail nativo.
CARTAS_EXTERNAS = os.environ.get("CARTAS_EXTERNAS", "1" if os.environ.get("FLY_APP_NAME") == "ddbot-tribo-piatan" else "0") == "1"
MAIL_DIR = Path(os.environ.get("MAIL_DIR", "/tmp/ddbot-mail"))
TITULO_COLETA = "mochila cheia"
MAX_CARTAS = 300
SHIM_MAIL = """if mail == nil or (type(mail) == "table" and mail.externo) then
  if mail == nil then
    mail = {externo = true, list = function()
      local l = correio_cartas_ext
      if l and not l.usada then
        l.usada = true
        correio_cartas_pedido = false
        return l.cartas, l.motivo
      end
      correio_cartas_pedido = true
      return {}, "pending"
    end}
  end
  return correio_cartas_pedido == true
end
return false"""


def ler_cartas(pid):
    """Lista do socket local do login (mesmo protocolo do LocalClient do Go): manda {} e lê o JSON."""
    try:
        s = socket.socket(getattr(socket, "AF_UNIX", 1), socket.SOCK_STREAM)
        s.settimeout(12)
        s.connect(str(MAIL_DIR / (str(int(pid)) + ".sock")))
        s.sendall(b"{}\n")
        partes = []
        while True:
            b = s.recv(65536)
            if not b:
                break
            partes.append(b)
        s.close()
    except OSError:
        return [], "mail_unavailable"
    try:
        r = json.loads(b"".join(partes) or b"{}")
    except ValueError:
        return [], "mail_invalid_response"
    if not isinstance(r, dict) or not isinstance(r.get("letters"), list):
        return [], "mail_invalid_response"
    if r.get("reason"):
        return [], str(r["reason"])[:60]
    cartas = [c for c in r["letters"] if isinstance(c, dict) and TITULO_COLETA in str(c.get("title", "")).lower()
              and c.get("attachments")]
    return cartas[:MAX_CARTAS], ""


def lua_cartas(cartas, motivo):
    linhas = []
    for c in cartas:
        anexos = ",".join("{template_id=%d,count=%d,limited=%s,Limitado=%s}" % (
            int(a.get("template_id", 0)), int(a.get("count", 0)), "true" if a.get("limited") else "false",
            "true" if a.get("limited") else "false") for a in c.get("attachments") or [] if isinstance(a, dict))
        linhas.append("{id=%d,title=%s,type=%d,mail_type=%d,attachments={%s}}" % (
            int(c.get("id", 0)), lua_texto(str(c.get("title", ""))), int(c.get("type", 0) or 0),
            int(c.get("mail_type", 0) or 0), anexos))
    return "correio_cartas_ext = {usada = false, motivo = %s, cartas = {%s}}\nreturn #correio_cartas_ext.cartas" % (
        lua_texto(motivo), ",\n".join(linhas))


def abastecer_cartas(alvos):
    """alvos: {pid: sessão}. Instala o mail.list externo e entrega a lista a quem pediu."""
    if not CARTAS_EXTERNAS:
        return
    for pid, sessao in alvos.items():
        if avaliar(sessao, SHIM_MAIL) is True:
            cartas, motivo = ler_cartas(pid)
            avaliar(sessao, lua_cartas(cartas, motivo))


def todos(fonte):
    alvos = sessoes()
    abastecer_cartas(alvos)
    return {pid: avaliar(sessao, fonte) for pid, sessao in alvos.items()}


def principal(argv):
    op = argv[0] if argv else ""
    if op == "estado":
        return todos("if correio_estado then return correio_estado() end return 'sem correio'")
    if op == "pausar":
        segundos = int(argv[1])
        return todos("if correio_pausar then return correio_pausar(%d) end return 'sem correio'" % segundos)
    if op == "liberar":
        return todos("if correio_liberar then return correio_liberar() end return 'sem correio'")
    if op in ("iniciar", "parar", "mandar", "status"):
        pid = str(int(argv[1]))
        sessao = sessoes().get(pid)
        if sessao is None:
            return {pid: "offline"}
        if op != "parar":
            abastecer_cartas({pid: sessao})
        if op == "parar":
            return {pid: avaliar(sessao, "if correio_parar then return correio_parar() end return 'sem correio'")}
        if op == "mandar":
            return {pid: avaliar(sessao, "if correio_mandar then return correio_mandar() end return 'sem correio'")}
        if op == "status":
            texto = avaliar(sessao, "if correio_status then return correio_status() end return 'sem correio'")
            guardar_relatorio(pid, texto)
            return {pid: texto}
        simular = "true" if argv[2] == "1" else "false"
        preparar = ", preparar = true" if len(argv) > 3 and argv[3] == "1" else ""
        senha = os.environ.get("SENHA_MOCHILA_" + pid, "")
        extra = (", senha = " + lua_texto(senha)) if senha else ""
        fonte = "if not correio_iniciar then return 'sem correio' end return correio_iniciar({simular = %s%s%s})" % (simular, preparar, extra)
        return {pid: avaliar(sessao, fonte)}
    raise SystemExit("operação desconhecida")


if __name__ == "__main__":
    print("RESULTADO " + json.dumps(principal(sys.argv[1:]), ensure_ascii=False))
