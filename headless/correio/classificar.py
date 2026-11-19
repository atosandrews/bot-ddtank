"""Lê a mochila gravada pela simulação e diz o que o bot de correio VENDERIA e MANDARIA à Coppelia.
Uso: python -I classificar.py <mochila.json> <formigueiro|pintinho|olimpiadas>"""
import json, re, sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).parent))

from regras import REGRAS, norm

bruto = Path(sys.argv[1]).read_text(encoding="utf-8")
try: texto = json.loads(bruto).get("value") or bruto
except Exception: texto = bruto
inst = REGRAS[sys.argv[2]]
nomes = json.loads((Path(__file__).parent.parent / "nomes-itens.json").read_text(encoding="utf-8"))
linhas = texto.strip().splitlines()
print(linhas[0])
vender, mandar, ficam, avisos = [], [], [], []
for l in linhas[1:]:
    bolsa, pos, tpl, qtd, lim = l.split(":")
    bolsa, pos, tpl, qtd = int(bolsa), int(pos), int(tpl), int(qtd)
    nome = nomes.get(str(tpl), f"(sem nome {tpl})")
    n = norm(nome)
    reg = (nome, qtd, bolsa, pos, tpl, lim)
    if bolsa == 0 and pos < 31:
        ficam.append(reg + ("equipado",)); continue
    if any(re.fullmatch(p, n) for p in inst["vender"]):
        if any(w in n for w in inst["proibido_vender"]):
            ficam.append(reg + ("TRAVA: não vende Dano/Armadura",)); continue
        vender.append(reg); continue
    if tpl in inst["mandar_ids"] or any(re.fullmatch(p, n) for p in inst["mandar"]):
        if lim != "0":
            ficam.append(reg + ("Limitado" if lim == "1" else "Limitado? (não confirmado)",)); continue
        mandar.append(reg); continue
    ficam.append(reg + ("SEM NOME na tabela: confirmar" if nome.startswith("(sem nome") else "",))
def mostra(t, xs, extra=False):
    print(f"\n== {t} ({len(xs)})")
    for x in sorted(xs):
        print(f"  {x[1]:>5} x {x[0]}   [bolsa {x[2]} pos {x[3]} id {x[4]}]" + (f"  <- {x[6]}" if extra and x[6] else ""))
mostra("VENDERIA", vender); mostra("MANDARIA para Coppelia", mandar); mostra("FICA na conta", ficam, True)
print(f"\nCartas para a Coppelia: {len(mandar)} (1 por item/pilha) = {len(mandar) * 100} de ouro")
