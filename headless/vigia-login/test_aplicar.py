"""Testes do trecho de login preso: roda o shell de verdade, com renovar_cookie e relógio falsos.
Uso (Linux): python3 test_aplicar.py"""
import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))
import aplicar as a  # noqa: E402

MODELO = """#!/bin/sh
set -u
# /tmp/ddctl/auth-leader.json /tmp/ddctl/auth-guests1.json /tmp/ddctl/auth-guests2.json
# sessao_lider sessao_cgzinha sessao_keeneedy
sleep 20 && renovar
while sleep 20; do
  if [ "$auth_estado" -ne 0 ] && [ "$auth_estado" -ne 1 ]; then echo "x"; exit 1; fi
done
"""
LIDER = "sessao_lider.json>sessao_lider.json"


class Caso(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.d = Path(tmp.name)
        for p in ("ddctl", "cfg", "data", "secret"):
            (self.d / p).mkdir()
        self.falha = False
        self.agora = 1000
        texto = a.aplicar("olimpiadas", MODELO)
        trecho = texto[texto.index("# BEGIN_LOGIN_PRESO"):texto.index("# END_LOGIN_PRESO")]
        # A limpeza das marcas é só do início da máquina; aqui cada volta é um shell novo.
        trecho = trecho.replace("rm -f /tmp/login-preso-*", "")
        for velho, novo in (("/tmp/ddctl/", "ddctl/"), ("/tmp/login-preso-", "marca-"), ("/tmp/cfg/", "cfg/"),
                            ("/data/painel/", "data/"), ("/data/$copia", "data/$copia"), ("/secret/", "secret/")):
            assert velho in trecho, velho
            trecho = trecho.replace(velho, str(self.d) + "/" + novo)
        self.trecho = trecho
        self.renovar = self.d / "secret" / "renovar_cookie.py"
        self.fases("online", "online", "online")

    def fases(self, *fases):
        for nome, fase in zip(("auth-leader", "auth-guests1", "auth-guests2"), fases):
            (self.d / "ddctl" / (nome + ".json")).write_text(json.dumps({"characters": [{"id": 1, "phase": fase}]}))

    def volta(self, segundos=20, estado=0):
        """Uma volta do vigia, 'segundos' depois da anterior. Devolve os cookies renovados nela."""
        self.agora += segundos
        chamadas = self.d / "chamadas"
        chamadas.write_text("")
        self.renovar.write_text("import sys\nopen(%r, 'a').write(' '.join(sys.argv[1:]) + '\\n')\nsys.exit(%d)\n"
                                % (str(chamadas), int(self.falha)))
        falso = 'date() { if [ "$1" = +%%s ]; then echo %d; else command date "$@"; fi; }\n' % self.agora
        r = subprocess.run(["sh", "-c", "set -u\n" + falso + self.trecho + "\nrenovar_presos %d\necho fim" % estado],
                           capture_output=True, text=True)
        self.assertEqual((r.returncode, r.stderr), (0, ""))
        self.assertTrue(r.stdout.endswith("fim\n"))
        return [">".join(Path(p).name for p in l.split()) for l in chamadas.read_text().splitlines()]

    def registro(self):
        f = self.d / "data" / "vigia-login.log"
        return f.read_text() if f.exists() else ""

    def test_online_nao_faz_nada(self):
        self.assertEqual(self.volta(estado=1), [])
        self.assertEqual(self.registro(), "")

    def test_preso_renova_so_o_dele_em_10_min_e_repete_em_30(self):
        self.falha = True                       # manutenção: o site não devolve cookie novo
        self.fases("session_required", "online", "online")
        self.assertEqual(self.volta(), [])
        self.assertEqual(self.volta(580), [])
        self.assertEqual(self.volta(20), [LIDER])
        self.assertIn("cookie nao renovado", self.registro())
        self.assertEqual(self.volta(1780), [])
        self.falha = False
        self.assertEqual(self.volta(20), [LIDER])
        self.assertIn("sessao_lider: cookie renovado", self.registro())

    def test_voltou_e_prendeu_de_novo_conta_do_zero(self):
        self.fases("session_required", "online", "online")
        self.volta()
        self.fases("online", "online", "online")
        self.volta(700, estado=1)
        self.assertIn("saiu da espera", self.registro())
        self.fases("session_required", "online", "online")
        self.assertEqual(self.volta(5000), [])
        self.assertEqual(self.volta(600), [LIDER])

    def test_bloqueio_e_espera_do_site_nao_renovam(self):
        self.fases("blocked", "backoff", "authenticating")
        for _ in range(10):
            self.assertEqual(self.volta(1000), [])

    def test_status_ausente_ou_invalido_nao_renova(self):
        (self.d / "ddctl" / "auth-leader.json").unlink()
        (self.d / "ddctl" / "auth-guests1.json").write_text("{")
        self.volta()
        self.assertEqual(self.volta(5000), [])

    def test_dois_presos_renovam_cada_um_o_seu(self):
        self.fases("session_required", "online", "session_required")
        self.volta()
        self.assertEqual(self.volta(600), [LIDER, "sessao_keeneedy.json>sessao_keeneedy.json"])

    def test_formigueiro_usa_a_copia_sessao_atual(self):
        m = MODELO.replace("auth-leader", "auth-main") + "# sessao sessao_atual\n"
        self.assertIn("for trio in auth-main:sessao:sessao_atual; do", a.aplicar("formigueiro", m))

    def test_recusa_arquivo_diferente(self):
        for ruim in (MODELO.replace("sleep 20 && renovar", ""), MODELO.replace("sessao_keeneedy", "x"),
                     MODELO.replace("\n", "\r\n"), a.aplicar("olimpiadas", MODELO)):
            with self.assertRaises(ValueError):
                a.aplicar("olimpiadas", ruim)


if __name__ == "__main__":
    unittest.main()
