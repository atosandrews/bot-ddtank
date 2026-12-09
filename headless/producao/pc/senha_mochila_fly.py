"""Pede a senha da mochila (sem mostrar) e grava como segredo no Fly. Não salva em arquivo nem no histórico."""
import getpass
import subprocess
from pathlib import Path

APP, NOME = "ddbot-olimpiadas2", "SENHA_MOCHILA_9572"
print(f"App: {APP}\nConta: RaaTatuador01 (ID do jogo 9572)\n")
print("Digite a senha da mochila e aperte Enter. Nada aparece enquanto digita.\n")
senha = getpass.getpass("Senha: ")
if not senha or senha != getpass.getpass("Digite de novo: "):
    print("\nVazia ou diferente. NADA foi salvo. Feche e abra de novo.")
else:
    r = subprocess.run([str(Path.home() / ".fly/bin/flyctl.exe"), "secrets", "import", "-a", APP, "--stage"],
                       input=f"{NOME}={senha}\n", text=True, encoding="utf-8", capture_output=True)
    print("\nSALVO no Fly." if r.returncode == 0 else f"\nNão salvou (código {r.returncode}).")
input("\nAperte Enter para fechar.")
