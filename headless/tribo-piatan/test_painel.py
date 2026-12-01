"""Painel da Tribo com dados simulados (não conecta em nada): python test_painel.py"""
import json, os, subprocess, sys, tempfile
from pathlib import Path

AQUI = Path(__file__).parent
with tempfile.TemporaryDirectory() as d:
    t = Path(d)
    nomes = ["guguboy", "billygirl", "CLTCasado", "destruidorOO"]
    fonte = (AQUI / "painel_tribo.py").read_text(encoding="utf-8")
    fonte = fonte.replace('Path("/tmp/cfg")', f"Path({str(t)!r})")
    i = fonte.rindex('if "--zerar" in sys.argv:')
    (t / "painel.py").write_text(fonte[:i] + "coletar = lambda: None\n_COLETA.update(json.load(open(AQUI / 'dados.json', encoding='utf-8')))\nmain()\n", encoding="utf-8")
    (t / "nomes.json").write_text(json.dumps({"100": "Pérola", "201": "Baú", "202": "Baú"}), encoding="utf-8")
    (t / "headless-bot.yaml").write_text("".join(
        f"  - name: {n}\n    id: {k}\n    website_id: 1\n    upstream: s1\n" for k, n in enumerate(nomes, 1)), encoding="utf-8")
    login = [json.dumps({"character_id": k, "msg": "headless game login confirmed", "time": "2026-12-01T12:00:00.000000000Z"}) for k in range(1, 5)]
    def conta(k, runs, livre, quebrado=0):
        return {"id": k, "phase": "home", "runs": runs, "wins": runs, "losses": 0,
                "pacto": f"id={k} livre={livre} quebrado={quebrado} aguardando=nil dono=1 pedido=nil ativo=1 destravada=0 fase=home pausado=0",
                "deliveries": {"total": {"received": {"100": 3, "201": 1, "202": 2, "999": 4}}}, "grupo": {}}
    def rodar(bot):
        (t / "dados.json").write_text(json.dumps({"estado": "running", "login": login, "bot": bot}), encoding="utf-8")
        r = subprocess.run([sys.executable, str(t / "painel.py")], env={**os.environ, "PAINEL_MAQUINA": str(t / "out"), "PYTHONUTF8": "1"},
                           capture_output=True, text=True, encoding="utf-8")
        assert r.returncode == 0, r.stderr
        return (t / "out" / "painel.html").read_text(encoding="utf-8")
    h = rodar({"1": conta(1, 2, 0), "2": conta(2, 2, 2), "3": conta(3, 2, "nil"), "4": conta(4, 2, 1, 1)})
    for x in nomes + ["Pérola [100] × 3", "Baú [201] × 1", "Baú [202] × 2", "item [999] × 4", "Pérola [100] × 12",
                      "Personagens online: 4 de 4", "0 vez(es) grátis, dona da sala", "2 vez(es) grátis", "ainda não informadas",
                      "parado até o próximo login", "vitórias 2, derrotas 0"]:
        assert x in h, x
    # o bot reiniciou e zerou os contadores: o que já foi ganho continua somado
    h = rodar({str(k): conta(k, 1, 2) for k in range(1, 5)})
    assert "Pérola [100] × 24" in h and "vitórias 3" in h, "contagem perdida no reinício"
    # conta sem resposta não apaga a contagem
    h = rodar({})
    assert "Pérola [100] × 24" in h
print("painel: OK")
