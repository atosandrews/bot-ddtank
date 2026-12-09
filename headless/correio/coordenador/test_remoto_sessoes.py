"""08/12: sessões sem character_id (relay da Tribo) viram personagem por player.state().id, uma vez por sessão."""
import json
import os
import tempfile
import unittest
from pathlib import Path

import remoto


class TesteSessoes(unittest.TestCase):
    def setUp(self):
        self.pasta = tempfile.TemporaryDirectory()
        remoto.IDENTIDADES = Path(self.pasta.name) / "s.json"
        self.chamadas = []
        self.lista = [{"session": 11, "game_ready": True, "bot_attached": True},
                      {"session": 12, "game_ready": True},
                      {"session": 13, "game_ready": False},
                      {"session": 14, "game_ready": True, "character_id": 5882}]
        ids = {"11": 82688, "12": 38268}

        def ctl(*a, entrada=None):
            self.chamadas.append(a)
            if a == ("-sessions",):
                return {"value": self.lista}
            if a[0] == "-session" and a[2] == "-eval":
                return {"ok": True, "value": ids[a[1]]} if a[1] in ids else {"ok": False, "error": "x"}
            return {}
        remoto.ctl = ctl

    def tearDown(self):
        self.pasta.cleanup()

    def test_pergunta_quem_falta_e_guarda(self):
        self.assertEqual(remoto.sessoes(), {"82688": 11, "38268": 12, "5882": 14})
        evals = [c for c in self.chamadas if "-eval" in c]
        self.assertEqual(len(evals), 2)
        self.assertEqual(json.loads(remoto.IDENTIDADES.read_text()), {"11": 82688, "12": 38268})
        self.chamadas.clear()
        self.assertEqual(remoto.sessoes(), {"82688": 11, "38268": 12, "5882": 14})
        self.assertEqual([c for c in self.chamadas if "-eval" in c], [], "segunda vez não pergunta de novo")

    def test_resposta_invalida_fica_fora(self):
        self.lista = [{"session": 99, "game_ready": True}]
        self.assertEqual(remoto.sessoes(), {})


if __name__ == "__main__":
    unittest.main()
