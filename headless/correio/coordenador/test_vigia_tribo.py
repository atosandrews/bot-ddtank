"""Testes offline do vigia da Tribo (sem rede): python -I -m unittest test_vigia_tribo"""
import json
import subprocess
import unittest
from datetime import datetime, timezone

import vigia_tribo as v

AGORA = datetime(2026, 12, 8, 13, 0, tzinfo=timezone.utc)


def maquina(estado, eventos, atualizada="2026-12-08T12:34:09Z"):
    return {"id": "683e2d0f301128", "state": estado, "updated_at": atualizada, "events": eventos}


def saida(**exit_event):
    return {"type": "exit", "source": "flyd", "request": {"exit_event": exit_event}}


class Falso:
    def __init__(self, maquinas, start_rc=0):
        self.maquinas, self.start_rc, self.chamadas = maquinas, start_rc, []

    def __call__(self, comando, **_):
        self.chamadas.append(comando[1:])
        if comando[1:3] == ["machine", "list"]:
            return subprocess.CompletedProcess(comando, 0, json.dumps(self.maquinas), "")
        return subprocess.CompletedProcess(comando, self.start_rc, "", "")

    def starts(self):
        return [c for c in self.chamadas if c[:2] == ["machine", "start"]]


class TesteQueda(unittest.TestCase):
    def test_queda_de_hoje_religa_depois_de_5_min(self):
        f = Falso([maquina("stopped", [saida(exit_code=1, exited_at="x")])])
        self.assertEqual(v.verificar({}, executar=f, agora=AGORA), ["683e2d0f301128"])
        self.assertEqual(f.starts(), [["machine", "start", "683e2d0f301128", "-a", "ddbot-tribo-piatan"]])

    def test_espera_5_min(self):
        f = Falso([maquina("stopped", [saida(exit_code=1)], atualizada="2026-12-08T12:57:00Z")])
        self.assertEqual(v.verificar({}, executar=f, agora=AGORA), [])
        self.assertEqual(f.starts(), [])

    def test_parada_pedida_nunca_religa(self):
        for eventos in ([saida(exit_code=1, requested_stop=True)],
                        [{"type": "stop", "source": "user"}, saida(exit_code=1)],
                        [saida(requested_stop=True)]):
            f = Falso([maquina("stopped", eventos)])
            self.assertEqual(v.verificar({}, executar=f, agora=AGORA), [])
            self.assertEqual(f.starts(), [])

    def test_saida_normal_codigo_zero_nao_religa(self):
        f = Falso([maquina("stopped", [saida(exited_at="x")])])
        self.assertEqual(v.verificar({}, executar=f, agora=AGORA), [])

    def test_sem_memoria_religa(self):
        f = Falso([maquina("stopped", [saida(oom_killed=True)])])
        self.assertEqual(v.verificar({}, executar=f, agora=AGORA), ["683e2d0f301128"])

    def test_rodando_nao_mexe(self):
        f = Falso([maquina("started", [saida(exit_code=1)])])
        self.assertEqual(v.verificar({}, executar=f, agora=AGORA), [])
        self.assertEqual(f.starts(), [])

    def test_falha_ao_ligar_tenta_de_novo(self):
        f = Falso([maquina("stopped", [saida(exit_code=1)])], start_rc=1)
        avisadas = {}
        self.assertEqual(v.verificar(avisadas, executar=f, agora=AGORA), [])
        self.assertEqual(v.verificar(avisadas, executar=f, agora=AGORA), [])
        self.assertEqual(len(f.starts()), 2)

    def test_so_age_no_app_da_tribo(self):
        f = Falso([])
        v.verificar({}, executar=f, agora=AGORA)
        self.assertEqual(f.chamadas, [["machine", "list", "-a", "ddbot-tribo-piatan", "-j"]])


if __name__ == "__main__":
    unittest.main()
