"""Escolhe o dono da sala da Tribo Piatan (roda DENTRO da máquina do bot, ao lado do ddbot).

Cada conta tem 2 idas grátis por dia ao último estágio, e só valem para a dona da sala: a cada volta pergunta o contador às
4 contas e, enquanto alguma tiver vez, ela é a dona; depois volta o dono fixo (a primeira da lista). Quem marca a opção é o
script do grupo, que confere o contador de novo na hora. Nunca imprime senha.

Uso: python3 -I pacto.py servico <id1,id2,id3,id4> | uma-vez <ids>
Conta com senha da mochila: secret SENHA_MOCHILA_<id>; sem o secret e com COM_SENHA=<id,id>, as idas dela são puladas.
"""
import json
import os
import subprocess
import sys
import time

DDRELAY = os.environ.get("DDRELAY", "/app/ddrelay")
SOCK = os.environ.get("SOCK", "/tmp/ddctl/ddrelay.sock")
# Cada sessão do bot aceita no máximo 4096 consultas enquanto vive: uma por volta, e voltas longas quando não há PACTO.
INTERVALO = 20
INTERVALO_PARADO = 120


def ctl(*argumentos, entrada=None):
    try:
        r = subprocess.run([DDRELAY, "control", "-socket", SOCK, *argumentos], input=entrada, capture_output=True,
                           text=True, timeout=20)
        linhas = [l for l in r.stdout.splitlines() if l.strip().startswith("{")]
        return json.loads(linhas[-1]) if linhas else {}
    except Exception:
        return {}


def sessoes():
    return {str(s["character_id"]): s.get("session") for s in ctl("-sessions").get("value") or []
            if s.get("game_ready") and s.get("character_id") is not None}


def avaliar(sessao, fonte):
    # Pelo stdin: a senha nunca aparece na linha de comando.
    r = ctl("-session", str(sessao), "-eval-file", "/dev/stdin", entrada=fonte)
    return r.get("value") if r.get("ok") else None


def campos(texto):
    return dict(p.split("=", 1) for p in str(texto or "").split() if "=" in p)


def lua_texto(valor):
    return '"' + "".join("\\%d" % b for b in valor.encode("utf-8")) + '"'


def tem_vez(e, pid, com_senha, senhas):
    """A conta pode ser dona para o PACTO agora?"""
    if not e.get("livre", "").isdigit() or int(e["livre"]) <= 0 or e.get("quebrado") == "1":
        return False
    return pid not in com_senha or pid in senhas


def escolher(estados, ordem, com_senha=(), senhas=()):
    """(dono, pacto ligado) ou None para não mexer: só decide com as 4 contas respondendo e fora da pausa do correio."""
    if any(pid not in estados or estados[pid].get("pausado") == "1" or not estados[pid].get("id") for pid in ordem):
        return None
    donos = {estados[pid].get("dono") for pid in ordem}
    if len(donos) == 1 and all(estados[pid].get("pedido", "nil") == "nil" for pid in ordem):
        atual = donos.pop()
        # A dona atual termina as idas dela (inclusive a que espera o contador baixar) antes de passar a vez.
        if atual in estados and (estados[atual].get("aguardando", "nil") != "nil" and estados[atual].get("quebrado") != "1"
                                 or tem_vez(estados[atual], atual, com_senha, senhas)):
            return atual, True
    else:
        return None          # troca em andamento: espera as 4 concordarem
    for pid in ordem:
        if tem_vez(estados[pid], pid, com_senha, senhas):
            return pid, True
    return ordem[0], False


def ler(ordem, pegar=sessoes, rodar=avaliar):
    s = pegar()
    return s, {pid: campos(rodar(s[pid], "if pacto_estado then return pacto_estado() end")) for pid in ordem if pid in s}


def intervalo(escolha):
    """20 s só com o PACTO em uso ou numa troca; sem vez grátis (quase o dia todo), 2 min."""
    return INTERVALO_PARADO if escolha is not None and not escolha[1] else INTERVALO


def volta(ordem, com_senha, senhas, avisar=print, pegar=sessoes, rodar=avaliar, lido=None):
    s, estados = lido or ler(ordem, pegar, rodar)
    escolha = escolher(estados, ordem, com_senha, senhas)
    if escolha is None:
        return None
    dono, ativo = escolha
    if ativo and dono in senhas and estados[dono].get("destravada") != "1":
        rodar(s[dono], "return pacto_destravar(%s)" % lua_texto(senhas[dono]))
    mudou = False
    for pid in ordem:
        e = estados[pid]
        if e.get("dono") != dono or (e.get("ativo") == "1") != ativo:
            rodar(s[pid], "return pacto_definir(%d, %s)" % (int(dono), "true" if ativo else "false"))
            mudou = True
    if mudou:
        avisar("pacto: dona %s, último estágio %s" % (dono, "ligado" if ativo else "desligado"))
    return escolha


def consertar_meio_caminho(ordem, pegar=sessoes, rodar=avaliar, lido=None):
    """Contas com donos diferentes e nenhuma troca pendente (uma conta reconectou): todas voltam ao dono fixo."""
    s, estados = lido or ler(ordem, pegar, rodar)
    if len(estados) == len(ordem) and all(e.get("pedido", "nil") == "nil" and e.get("pausado") != "1" for e in estados.values()) \
            and len({e.get("dono") for e in estados.values()}) > 1:
        for pid in ordem:
            rodar(s[pid], "return pacto_definir(%d, false)" % int(ordem[0]))
        return True
    return False


def main(argv):
    ordem = [x for x in (argv[1] if len(argv) > 1 else "").split(",") if x.isdigit()]
    if len(ordem) != 4 or argv[0] not in ("servico", "uma-vez"):
        raise SystemExit(__doc__)
    com_senha = {x for x in os.environ.get("COM_SENHA", "").split(",") if x}
    senhas = {pid: os.environ["SENHA_MOCHILA_" + pid] for pid in ordem if os.environ.get("SENHA_MOCHILA_" + pid)}
    while True:
        escolha = None
        try:
            lido = ler(ordem)
            if not consertar_meio_caminho(ordem, lido=lido):
                escolha = volta(ordem, com_senha, senhas, lambda t: print(t, flush=True), lido=lido)
        except Exception as erro:  # noqa: BLE001 - o bot segue farmando sem o PACTO
            print("pacto: %s" % type(erro).__name__, flush=True)
        if argv[0] == "uma-vez":
            return
        time.sleep(intervalo(escolha))


if __name__ == "__main__":
    main(sys.argv[1:])
