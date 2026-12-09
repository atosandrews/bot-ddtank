"""Confere se o que roda nos bots do Fly é igual a esta pasta (headless/producao).

Uso (no PC, com o flyctl logado):
    python conferir.py            -> compara e lista diferenças
    python conferir.py --salvar   -> copia o que está rodando para esta pasta (depois: git add + commit)

Para cada app guarda: a imagem (com o digest) em imagens.json e cada arquivo sobreposto na máquina
(machine update --file-local) em <app>/<caminho dentro da máquina>. Não guarda a configuração inteira
da máquina (ela tem variáveis de ambiente); cookies e sessões ficam em /data, que não é copiado.
"""
import base64, hashlib, json, os, subprocess, sys

APPS = ["ddbot-formigueiro", "ddbot-formigueiro2", "ddbot-olimpiadas", "ddbot-pintinho",
        "ddbot-tribo-piatan", "ddbot-correio"]
FLY = os.path.expanduser(r"~\.fly\bin\flyctl.exe")
AQUI = os.path.dirname(os.path.abspath(__file__))


def norm(b):
    return b.replace(b"\r\n", b"\n")


def maquinas(app):
    saida = subprocess.run([FLY, "machine", "list", "-a", app, "-j"], capture_output=True,
                           stdin=subprocess.DEVNULL, check=True).stdout
    return json.loads(saida)


def main():
    salvar = "--salvar" in sys.argv
    arq_img = os.path.join(AQUI, "imagens.json")
    imagens = json.load(open(arq_img, encoding="utf-8")) if os.path.exists(arq_img) else {}
    novas, diferencas = {}, 0
    for app in APPS:
        for m in maquinas(app):
            cfg = m["config"]
            novas[app] = {"maquina": m["id"], "imagem": cfg.get("image")}
            if imagens.get(app, {}).get("imagem") != cfg.get("image"):
                diferencas += 1
                print(f"[IMAGEM] {app}: rodando {cfg.get('image')}")
            vistos = set()
            for f in cfg.get("files") or []:
                if not f.get("raw_value"):
                    continue
                dado = base64.b64decode(f["raw_value"])
                local = os.path.join(AQUI, app, f["guest_path"].lstrip("/"))
                vistos.add(os.path.normcase(os.path.abspath(local)))
                igual = os.path.exists(local) and norm(open(local, "rb").read()) == norm(dado)
                if not igual:
                    diferencas += 1
                    print(f"[ARQUIVO] {app}{f['guest_path']}: {'novo' if not os.path.exists(local) else 'diferente'}"
                          f" (sha {hashlib.sha256(norm(dado)).hexdigest()[:12]})")
                    if salvar:
                        os.makedirs(os.path.dirname(local), exist_ok=True)
                        open(local, "wb").write(dado)
            pasta = os.path.join(AQUI, app)
            for raiz, _, nomes in os.walk(pasta):
                for n in nomes:
                    p = os.path.normcase(os.path.abspath(os.path.join(raiz, n)))
                    if p not in vistos:
                        diferencas += 1
                        print(f"[SOBRANDO] {os.path.relpath(p, AQUI)} não está mais na máquina")
                        if salvar:
                            os.remove(p)
    if salvar:
        json.dump(novas, open(arq_img, "w", encoding="utf-8"), indent=2, ensure_ascii=False)
    print("tudo igual ao que roda" if diferencas == 0 else
          f"{diferencas} diferença(s)" + (" — pasta atualizada; faça o commit" if salvar else " — rode com --salvar"))


if __name__ == "__main__":
    main()
