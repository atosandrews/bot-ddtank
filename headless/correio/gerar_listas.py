"""Gera bot/lua/correio_listas.lua: IDs que cada instância VENDE e MANDA à Coppelia,
a partir dos nomes (nomes-itens.json) e das regras do classificar.py.
Uso: python -I gerar_listas.py <saida.lua>"""
import json, re, sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).parent))
import importlib.util
spec = importlib.util.spec_from_file_location("cl", Path(__file__).parent / "regras.py"); cl = importlib.util.module_from_spec(spec); spec.loader.exec_module(cl)
nomes = json.loads((Path(__file__).parent.parent / "nomes-itens.json").read_text(encoding="utf-8"))
def lua_str(s): return '"' + s.replace("\\", "\\\\").replace('"', '\\"') + '"'
out = ["-- GERADO por ddbot/correio/gerar_listas.py a partir de nomes-itens.json. Não editar à mão.",
       "-- vender/mandar: [template_id] = nome. Itens com Dano (e Armadura no Formigueiro) nunca entram em vender.", "return {"]
resumo = {}
for inst, r in cl.REGRAS.items():
    vender, mandar = {}, {}
    for tid, nome in nomes.items():
        n = cl.norm(nome)
        if (any(re.fullmatch(p, n) for p in r["vender"]) and not any(w in n for w in r["proibido_vender"])
                and int(tid) not in r.get("nao_vender_ids", ())):
            vender[int(tid)] = nome
        elif any(re.fullmatch(p, n) for p in r["mandar"]):
            mandar[int(tid)] = nome
    for tid in r["mandar_ids"]:
        mandar[tid] = nomes.get(str(tid), r.get("nomes_ids", {}).get(tid, f"Item {tid}"))
    out.append(f"  {inst} = {{")
    out.append("    proibido_vender = {" + ", ".join(lua_str(w) for w in r["proibido_vender"]) + "},")
    if r.get("mandar_tudo"):
        # 08/12 (Tribo): manda todo item Ilimitado que não está em vender nem em nao_mandar.
        out.append("    mandar_tudo = true,")
        out.append("    nao_mandar = {" + ", ".join(f'["{t}"] = true' for t in sorted(r["nao_mandar_ids"])) + "},")
    for k, d in (("vender", vender), ("mandar", mandar)):
        out.append(f"    {k} = {{")
        out += [f"      [\"{t}\"] = {lua_str(nome)}," for t, nome in sorted(d.items())]
        out.append("    },")
    out.append("  },")
    resumo[inst] = (len(vender), len(mandar))
out.append("}")
Path(sys.argv[1]).write_text("\n".join(out) + "\n", encoding="utf-8", newline="\n")
print(resumo)
