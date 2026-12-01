"""Testes do pacto.py com contas de mentira. Uso: python -I test_pacto.py"""
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))
import pacto  # noqa: E402

ORDEM = ["1", "2", "3", "4"]


def e(pid, livre=2, dono="1", **k):
    d = {"id": pid, "livre": str(livre), "quebrado": "0", "aguardando": "nil", "dono": dono, "pedido": "nil", "ativo": "0",
         "destravada": "0", "fase": "home", "pausado": "0"}
    d.update(k)
    return d


def todos(livres=(2, 2, 2, 2), dono="1", **k):
    return {p: e(p, n, dono, **k) for p, n in zip(ORDEM, livres)}


class Jogo:
    """4 contas: definir() troca o dono na hora; cada jogo da dona gasta uma vez."""

    def __init__(self, livres):
        self.c = {p: e(p, n) for p, n in zip(ORDEM, livres)}
        self.lutas, self.evals = [], []

    def pegar(self):
        return {p: p for p in self.c}

    def rodar(self, pid, fonte):
        self.evals.append(fonte)
        c = self.c[pid]
        if "pacto_estado" in fonte:
            return " ".join(f"{k}={v}" for k, v in c.items())
        if "pacto_definir" in fonte:
            dono, ativo = fonte.split("(")[1].rstrip(")").split(", ")
            c["dono"], c["ativo"] = dono, "1" if ativo == "true" else "0"
            return "ok"
        if "pacto_destravar" in fonte:
            c["destravada"] = "1"
            return "ok"

    def partida(self):
        donos = {c["dono"] for c in self.c.values()}
        assert len(donos) == 1, donos
        d = self.c[donos.pop()]
        final = d["ativo"] == "1" and int(d["livre"]) > 0
        if final:
            d["livre"] = str(int(d["livre"]) - 1)
        self.lutas.append((d["id"], final))


class Testes(unittest.TestCase):
    def test_dia_inteiro_8_idas_e_depois_dono_fixo(self):
        j = Jogo((2, 2, 2, 2))
        for _ in range(11):
            pacto.volta(ORDEM, set(), {}, lambda t: None, j.pegar, j.rodar)
            j.partida()
        self.assertEqual(j.lutas, [(p, True) for p in ORDEM for _ in range(2)] + [("1", False)] * 3)

    def test_so_quem_tem_vez_vira_dona(self):
        self.assertEqual(pacto.escolher(todos((0, 0, 1, 0)), ORDEM), ("3", True))
        self.assertEqual(pacto.escolher(todos((0, 0, 0, 0), dono="3"), ORDEM), ("1", False))

    def test_contador_desconhecido_nao_usa(self):
        s = todos((0, 0, 0, 0))
        s["2"]["livre"] = "nil"
        self.assertEqual(pacto.escolher(s, ORDEM), ("1", False))

    def test_nao_mexe_sem_as_4_na_pausa_ou_no_meio_da_troca(self):
        s = todos()
        del s["4"]
        self.assertIsNone(pacto.escolher(s, ORDEM))
        self.assertIsNone(pacto.escolher(todos(pausado="1"), ORDEM))
        s = todos()
        s["2"]["pedido"] = "3"
        self.assertIsNone(pacto.escolher(s, ORDEM))
        s = todos()
        s["2"]["dono"] = "3"
        self.assertIsNone(pacto.escolher(s, ORDEM))

    def test_dona_termina_antes_de_passar(self):
        self.assertEqual(pacto.escolher(todos((2, 1, 2, 2), dono="2"), ORDEM), ("2", True))
        s = todos((2, 0, 2, 2), dono="2")
        s["2"]["aguardando"] = "1"
        self.assertEqual(pacto.escolher(s, ORDEM), ("2", True))
        s["2"]["quebrado"] = "1"
        self.assertEqual(pacto.escolher(s, ORDEM), ("1", True))

    def test_quebrado_nao_usa(self):
        s = todos((2, 2, 0, 0))
        s["1"]["quebrado"] = "1"
        self.assertEqual(pacto.escolher(s, ORDEM), ("2", True))

    def test_senha(self):
        self.assertEqual(pacto.escolher(todos((2, 2, 0, 0)), ORDEM, {"1"}, {}), ("2", True))
        self.assertEqual(pacto.escolher(todos((2, 2, 0, 0)), ORDEM, {"1"}, {"1": "x"}), ("1", True))
        j, saidas = Jogo((2, 0, 0, 0)), []
        pacto.volta(ORDEM, {"1"}, {"1": "abc"}, saidas.append, j.pegar, j.rodar)
        self.assertTrue(any("pacto_destravar" in f for f in j.evals))
        self.assertFalse(any("abc" in f for f in j.evals + saidas), "a senha vai escapada e nunca no log")

    def test_conta_que_reconectou_volta_tudo_ao_dono_fixo(self):
        j = Jogo((0, 0, 0, 0))
        j.c["1"]["dono"] = j.c["2"]["dono"] = "3"
        self.assertTrue(pacto.consertar_meio_caminho(ORDEM, j.pegar, j.rodar))
        self.assertEqual({c["dono"] for c in j.c.values()}, {"1"})
        self.assertFalse(pacto.consertar_meio_caminho(ORDEM, j.pegar, j.rodar))

    def test_definir_igual_nao_repete(self):
        j = Jogo((0, 0, 0, 0))
        pacto.volta(ORDEM, set(), {}, lambda t: None, j.pegar, j.rodar)
        self.assertFalse(any("pacto_definir" in f for f in j.evals))


if __name__ == "__main__":
    unittest.main()
