import ast, re, sys
fonte = open(sys.argv[1], encoding="utf-8").read()
arvore = ast.parse(fonte)  # também prova que o arquivo inteiro compila
funcs = [n for n in arvore.body if isinstance(n, ast.FunctionDef) and n.name == "correio_tribo_terminou"]
ns = {"re": re}
exec(compile(ast.Module(body=funcs, type_ignores=[]), "vigia", "exec"), ns)
f = ns["correio_tribo_terminou"]
real = open(sys.argv[2], encoding="utf-8", errors="replace").read().splitlines()
I = "2026-12-09 22:00:00 rodada do correio começou"
casos = [
    ("log real de hoje (Tribo voltou às 23:09)", real, True),
    ("Tribo ainda mandando", [I, "2026-12-09 22:22:09 ddbot-tribo-piatan 82688: fase=concluido"], False),
    ("Tribo voltou", [I, "x ddbot-tribo-piatan 1733: fase=concluido", "x ddbot-tribo-piatan: voltou a farmar (4 contas)",
                      "x ddbot-formigueiro 80728: fase=concluido"], True),
    ("nova tentativa marcada para a Tribo", [I, "x ddbot-tribo-piatan: voltou a farmar (4 contas)",
                      "x nova tentativa 1/4 em 30 min: tribo-piatan 82688, formigueiro2 127760"], False),
    ("nova tentativa da Tribo em andamento", [I, "x ddbot-tribo-piatan: voltou a farmar (4 contas)",
                      "x ddbot-tribo-piatan 82688: nova tentativa 1 (iniciado)"], False),
    ("Tribo voltou depois da nova tentativa", [I, "x ddbot-tribo-piatan 82688: nova tentativa 1 (iniciado)",
                      "x ddbot-tribo-piatan: voltou a farmar (4 contas)"], True),
    ("farm da Tribo continua PARADO", [I, "x ddbot-tribo-piatan: farm continua PARADO (até 90 min) para conferência"], False),
    ("sem rodada no log", ["x ddbot-tribo-piatan: voltou a farmar (4 contas)"], False),
    ("rodada nova ainda sem Tribo", ["x ddbot-tribo-piatan: voltou a farmar (4 contas)", I], False),
    ("linha do vigia-tribo não conta", [I, "x ddbot-tribo-piatan: voltou a farmar (4 contas)",
                      "x vigia-tribo: ddbot-tribo-piatan 683e caiu sozinha"], True),
    ("terminou em depois de voltou", [I, "x ddbot-tribo-piatan: voltou a farmar (4 contas)", "x ddbot-tribo-piatan: terminou em 69 min"], True),
    ("terminou em sem voltou (farm parado)", [I, "x ddbot-tribo-piatan: farm continua PARADO (até 90 min)", "x ddbot-tribo-piatan: terminou em 69 min"], False),
    ("rodada rápida", ["x rodada RÁPIDA do correio começou", "x ddbot-tribo-piatan: voltou a farmar (4 contas)"], True),
    ("com cor ANSI", [I, "\x1b[32mx ddbot-tribo-piatan: voltou a farmar (4 contas)\x1b[0m"], True),
]
erros = 0
for nome, linhas, esperado in casos:
    obtido = f(linhas)
    ok = obtido == esperado
    erros += not ok
    print(("ok   " if ok else "ERRO ") + nome, "->", obtido)
print(f"{len(casos) - erros}/{len(casos)} ok")
sys.exit(1 if erros else 0)
