import json, re, sys, collections, os
S = os.path.dirname(os.path.abspath(__file__))
NOMES = json.load(open(r"C:\Users\ATOS I\source\repos\ddtank-context\.claude\worktrees\ultima-conversa-travou-4148c3\headless\nomes-itens.json", encoding="utf-8"))
NOVA = sys.argv[1] if len(sys.argv) > 1 else "2026-11-25_2318"
BASE = "2026-11-24_2258"
APPS = {
    "ddbot-formigueiro": {"109945": "fakeddt1", "13719": "eliseu", "80711": "Guestf95c4", "80728": "xNoob_Troublex"},
    "ddbot-pintinho": {"14065": "Srmaniaco", "116432": "atos1", "116433": "atos2"},
}
IGN = {"Moedas de ouro"}

def nome(t):
    return NOMES.get(str(t), "t" + str(t))

def mochilas(app, foto):
    out = {}
    for ln in open(os.path.join(S, app, "auditoria", foto, "mochilas.txt"), encoding="utf-8"):
        ln = ln.strip()
        if not ln:
            continue
        v = json.loads(ln)["value"]
        parts = v.split(";")
        pid = re.search(r"id=(\d+)", parts[0]).group(1)
        c = collections.Counter(); extra = ""
        for p in parts[1:]:
            m = re.match(r"(\d+):(\d+)=(\d+)$", p)
            if m:
                c[nome(m.group(2))] += int(m.group(3))
            else:
                extra += p
        out[pid] = (c, extra, parts[0])
    return out

def painel(app, foto):
    d = json.load(open(os.path.join(S, app, "auditoria", foto, "farm.json"), encoding="utf-8"))
    out = {}
    for k, v in d["personagens"].items():
        c = collections.Counter()
        for part in ("base", "ultimo"):
            for n, q in v[part]["itens"].items():
                c[n] += q
        out[k] = (v["base"]["runs"] + v["ultimo"]["runs"], c)
    return out, len(d["marcos"]), d["marcos"][-1]

LRE = re.compile(r"^(vendido|enviado|retirado do Caldeirão|recebido do correio|ficou na mochila): (.*) x(\d+)$")

def relatorio(app, pid, dia="2026-11-25"):
    p = os.path.join(S, app, "correio-relatorios", dia, pid + ".txt")
    tent = []
    for ln in open(p, encoding="utf-8"):
        ln = ln.rstrip("\n")
        if re.match(r"^\d\d:\d\d:\d\d$", ln):
            tent.append({"hora": ln, "fase": "", "c": collections.defaultdict(collections.Counter), "avisos": collections.Counter()})
            continue
        if not tent:
            continue
        t = tent[-1]
        if ln.startswith("fase="):
            t["fase"] = ln
        m = LRE.match(ln)
        if m:
            t["c"][m.group(1)][m.group(2)] += int(m.group(3))
        elif ln.startswith("aviso:"):
            t["avisos"][ln] += 1
    return tent

res = {}
for app, ids in APPS.items():
    mb, mn = mochilas(app, BASE), mochilas(app, NOVA)
    (pb, nmb, lmb), (pn, nmn, lmn) = painel(app, BASE), painel(app, NOVA)
    print("#" * 70, app, "marcos", nmb, "->", nmn, lmb, lmn)
    for pid, per in ids.items():
        tent = relatorio(app, pid)
        env, ven, ret, rec = collections.Counter(), collections.Counter(), collections.Counter(), collections.Counter()
        for t in tent:
            env += t["c"]["enviado"]; ven += t["c"]["vendido"]; ret += t["c"]["retirado do Caldeirão"]; rec += t["c"]["recebido do correio"]
        ficou = tent[-1]["c"]["ficou na mochila"] if tent else collections.Counter()
        b, n = mb[pid][0], mn[pid][0]
        runs_b, drops_b = pb[per]; runs_n, drops_n = pn[per]
        drops = collections.Counter({k: drops_n[k] - drops_b.get(k, 0) for k in drops_n})
        nomes = (set(env) | set(ven) | set(ficou) | set(k for k, q in drops.items() if q)) - IGN
        linhas = []
        tot = collections.Counter()
        for it in sorted(nomes):
            d_moch = n.get(it, 0) - b.get(it, 0)
            ganho = d_moch + env[it] + ven[it] - ret[it]
            dif = ganho - drops.get(it, 0)
            linhas.append((it, b.get(it, 0), n.get(it, 0), env[it], ven[it], ret[it], rec[it], ganho, drops.get(it, 0), dif))
        res[pid] = dict(app=app, per=per, runs=(runs_b, runs_n), tent=[(t["hora"], t["fase"], dict(t["avisos"])) for t in tent],
                        linhas=linhas, env=sum(env.values()), ven=sum(ven.values()), ret=sum(ret.values()), rec=sum(rec.values()),
                        extra=(mb[pid][1], mn[pid][1], mb[pid][2], mn[pid][2]))
        print("=" * 60)
        print(pid, per, "partidas", runs_b, "->", runs_n, "=", runs_n - runs_b, "| extra", mb[pid][1], "/", mn[pid][1], mb[pid][2], mn[pid][2])
        for t in tent:
            print("  tentativa", t["hora"], t["fase"][:110])
        print("  %-52s %6s %6s %5s %4s %4s %4s %6s %6s %6s" % ("item", "base", "nova", "env", "vend", "cald", "rcb", "ganho", "painel", "dif"))
        for l in linhas:
            flag = "  <<<" if l[-1] != 0 else ""
            print("  %-52s %6d %6d %5d %4d %4d %4d %6d %6d %6d%s" % (l[0][:52],) + l[1:] if False else "  %-52s %6d %6d %5d %4d %4d %4d %6d %6d %6d%s" % (l[0][:52], *l[1:], flag))
json.dump(res, open(os.path.join(S, "res-" + NOVA + ".json"), "w", encoding="utf-8"), ensure_ascii=False, indent=1)
