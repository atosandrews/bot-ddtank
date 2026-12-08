"""Vigia da Tribo Piatan no Fly (08/12/2026), rodando ao lado do coordenador no app ddbot-correio.

A máquina da Tribo usa restart policy "no" e o script dela para sem tentar de novo (regra do Codex, não muda).
Até aqui só o vigia do PC (ddbot\\vigia_bots.py) a religava; com o PC desligado ela ficava parada (08/12: caiu
09:34, voltou 11:06). Este faz o mesmo que o do PC, só para a Tribo: a cada 60 s lê a máquina; se ela caiu sozinha
(último 'exit' sem requested_stop, com código != 0 ou falta de memória) há 5 min ou mais, manda 'machine start'.
Parada pedida nunca é religada. Se cair de novo, religa de novo. Não consulta o bot nem o socket de controle.

Uso: python3 -I vigia_tribo.py            (laço)
     python3 -I vigia_tribo.py --uma-vez  (uma verificação, para teste)
"""
import json
import os
import subprocess
import sys
import time
from datetime import datetime, timezone

FLYCTL = os.environ.get("FLYCTL", "flyctl")
APP = "ddbot-tribo-piatan"
ESPERA_RELIGAR = 300
INTERVALO = 60


def log(texto):
    print(f"{datetime.now(timezone.utc):%Y-%m-%d %H:%M:%S}Z vigia-tribo: {texto}", flush=True)


def queda(maquina):
    """Descrição da queda, ou None se a máquina está rodando ou foi parada a pedido (igual ao vigia do PC)."""
    estado = maquina.get("state")
    if estado == "failed":
        return "falhou ao ligar"
    if estado != "stopped":
        return None
    for evento in maquina.get("events") or []:  # mais recente primeiro
        if evento.get("type") == "exit":
            saida = (evento.get("request") or {}).get("exit_event") or {}
            # O Fly omite exit_code quando é 0 e requested_stop quando é false.
            if saida.get("requested_stop") or (not saida.get("exit_code") and not saida.get("oom_killed")):
                return None
            partes = [f"código {saida['exit_code']}"] if saida.get("exit_code") else []
            if saida.get("oom_killed"):
                partes.append("sem memória")
            return "caiu sozinha" + (f" ({', '.join(partes)})" if partes else "")
        if evento.get("type") == "stop" and evento.get("source") == "user":
            return None
    return None


def segundos_desde(iso, agora=None):
    try:
        momento = datetime.fromisoformat(iso.replace("Z", "+00:00"))
    except (AttributeError, ValueError):
        return 0
    return ((agora or datetime.now(timezone.utc)) - momento).total_seconds()


def fly(*argumentos, executar=subprocess.run):
    return executar([FLYCTL, *argumentos], capture_output=True, text=True, timeout=120, stdin=subprocess.DEVNULL)


def verificar(avisadas, executar=subprocess.run, agora=None):
    """Uma volta. Devolve a lista de máquinas que mandou ligar."""
    saida = fly("machine", "list", "-a", APP, "-j", executar=executar)
    if saida.returncode != 0:
        log(f"não consegui listar as máquinas (código {saida.returncode})")
        return []
    try:
        maquinas = json.loads(saida.stdout or "[]")
    except ValueError:
        log("lista de máquinas ilegível")
        return []
    religadas = []
    for m in maquinas:
        motivo = queda(m)
        if not motivo:
            if avisadas.pop(m["id"], None) and m.get("state") == "started":
                log(f"{m['id']} voltou a rodar")
            continue
        marca = m.get("updated_at")
        if avisadas.get(m["id"]) != marca:
            avisadas[m["id"]] = marca
            log(f"{m['id']} {motivo} em {marca}; religo depois de {ESPERA_RELIGAR // 60} min")
        if segundos_desde(marca, agora) < ESPERA_RELIGAR:
            continue
        r = fly("machine", "start", m["id"], "-a", APP, executar=executar)
        if r.returncode == 0:
            log(f"{m['id']} mandei ligar de novo")
            religadas.append(m["id"])
        else:
            log(f"{m['id']} falha ao ligar (código {r.returncode}); tento na próxima volta")
    return religadas


def main(argv):
    avisadas = {}
    if "--uma-vez" in argv:
        verificar(avisadas)
        return 0
    log("ligado")
    while True:
        try:
            verificar(avisadas)
        except Exception as erro:  # noqa: BLE001 - rede/flyctl não podem matar o vigia
            log(f"erro na volta: {type(erro).__name__}")
        time.sleep(INTERVALO)


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
