"""Gera painel_tribo.py e coletor_fly.py a partir dos do Pintinho (os originais não mudam).

Diferenças: lê tribo_status(), mostra o número de cada item (para escolher a lista do correio) e o estado do PACTO.
"""
from pathlib import Path

AQUI = Path(__file__).parent
src = (AQUI.parent / "pintinho" / "painel_pintinho.py").read_bytes().decode("utf-8").replace("\r\n", "\n")


def troca(a, b, n=1):
    global src
    assert src.count(a) == n, (src.count(a), a)
    src = src.replace(a, b)


troca('"""Painel do Pintinho (cópia do painel do Formigueiro, que não muda).',
      '"""Painel da Tribo Piatan. GERADO por fazer_painel.py a partir do painel do Pintinho: não editar à mão.')
troca("pintinho_status and pintinho_status()", "tribo_status and tribo_status()")
troca('CONTAINER = "Fly ddbot-pintinho"', 'CONTAINER = "Fly ddbot-tribo-piatan"')
troca('APP = "ddbot-pintinho"', 'APP = "ddbot-tribo-piatan"')
troca("<title>Painel Pintinho</title>", "<title>Painel Tribo Piatan</title>")
troca("Farm do Pintinho Difícil", "Farm da Tribo Piatan Difícil")
troca("# 09/11: o Pintinho roda no Fly.io (app ddbot-pintinho); os dados vêm por UMA conexão ssh por atualização,\n"
      "# rodando coletor_fly.py lá dentro. Versão que lia o Docker do PC: painel_pintinho.py.antes-fly.\n",
      "# Os dados vêm por UMA consulta por atualização (coletor_fly.py). O nome do app no Fly é provisório.\n")
troca("runs = t.runs, wins", "pacto = pacto_estado and pacto_estado(), runs = t.runs, wins")
# O mesmo nome pode ter mais de um número (masculino e feminino): mostra os dois.
troca('soma[nomes.get(str(template), f"item {template}")] += int(quantidade)',
      'soma[f"{nomes.get(str(template), \'item\')} [{template}]"] += int(quantidade)')
troca('''def personagens():
''', '''def pacto(texto):
    """Linha do PACTO a partir de pacto_estado() ("id=1 livre=2 quebrado=0 ...")."""
    d = dict(par.split("=", 1) for par in str(texto or "").split() if "=" in par)
    if not d:
        return None
    livre = d.get("livre", "nil")
    linha = "PACTO: " + ("vezes grátis ainda não informadas" if livre == "nil" else f"{livre} vez(es) grátis")
    if d.get("dono") and d.get("dono") == d.get("id"):
        linha += ", dona da sala"
    if d.get("quebrado") == "1":
        linha += " (!! parado até o próximo login)"
    return linha


def personagens():
''')
troca('''        if info.get("reason"):
''', '''        linha_pacto = pacto(info.get("pacto"))
        if linha_pacto:
            linhas_p.append(linha_pacto)
        if info.get("reason"):
''')
(AQUI / "painel_tribo.py").write_bytes(src.encode("utf-8"))
col = (AQUI.parent / "pintinho" / "coletor_fly.py").read_bytes().replace(b"\r\n", b"\n")
(AQUI / "coletor_fly.py").write_bytes(col)
