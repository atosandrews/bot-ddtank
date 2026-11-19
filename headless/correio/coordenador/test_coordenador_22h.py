"""Testes do coordenador das 22h com bots falsos (sem Fly, sem jogo).
Uso: python -I -m unittest test_coordenador_22h  (dentro desta pasta)"""
import datetime
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))
import coordenador as c  # noqa: E402


class Relogio:
    def __init__(self):
        self.t = 0.0

    def __call__(self):
        return self.t

    def dormir(self, s):
        self.t += s


class FlyFalso:
    """Simula os 3 apps: cada conta luta até t=lutas_ate; o correio de uma conta
    termina 'duracao' segundos depois de iniciado."""

    def __init__(self, relogio, lutas_ate=40, duracao=60, offline=()):
        self.r, self.lutas_ate, self.duracao = relogio, lutas_ate, duracao
        self.chamadas = []
        self.iniciado = {}
        self.pausado = set()
        self.offline = set(str(x) for x in offline)

    def remoto(self, app, op, *args):
        args = tuple(str(a) for a in args)
        self.chamadas.append((self.r(), app, op) + tuple(str(a) for a in args))
        contas = [str(p) for a, ps in c.BOTS if a == app for p in ps]
        online = [p for p in contas if p not in self.offline]
        if op == "pausar":
            self.pausado.update(online)
            return {p: "pausado" for p in online}
        if op == "liberar":
            self.pausado.difference_update(online)
            return {p: "liberado" for p in online}
        if op == "estado":
            out = {}
            for p in online:
                luta = 1 if self.r() < self.lutas_ate else 0
                fase = "parado"
                if p in self.iniciado:
                    fase = "concluido" if self.r() - self.iniciado[p] >= self.duracao else "mandar"
                out[p] = f"fase={fase} luta={luta} pausado={1 if p in self.pausado else 0} vendidos=0 enviados=0"
            return out
        if op == "iniciar":
            p = args[0]
            if p in self.offline:
                return {p: "offline"}
            self.iniciado[p] = self.r()
            return {p: "iniciado (" + ("simulação" if str(args[1]) == "1" else "valendo") + ")"}
        if op == "parar":
            return {args[0]: "ok"}
        raise AssertionError(op)


def rodar(**kw):
    r = Relogio()
    fly = FlyFalso(r, **kw)
    c.Rodada(fly, simular=kw.pop("simular", False) if "simular" in kw else False,
             dormir=r.dormir, relogio=r).executar()
    return fly


class TesteRodada(unittest.TestCase):
    def test_ordem_pausas_e_liberar(self):
        r = Relogio()
        fly = FlyFalso(r)
        c.Rodada(fly, dormir=r.dormir, relogio=r).executar()
        inicios = [ch for ch in fly.chamadas if ch[2] == "iniciar"]
        ordem = [int(ch[3]) for ch in inicios]
        self.assertEqual(ordem, [p for _, ps in c.BOTS for p in ps])
        self.assertTrue(all(ch[4] == "0" for ch in inicios), "valendo deve passar simular=0")
        # Nenhuma conta começa antes das lutas acabarem.
        self.assertGreaterEqual(inicios[0][0], fly.lutas_ate)
        # Uma conta só começa depois da anterior concluir (60 s cada).
        for a, b in zip(inicios, inicios[1:]):
            self.assertGreaterEqual(b[0] - a[0], fly.duracao)
        # Pausa de 2 min entre os bots: 1ª conta do Pintinho >= fim da última do Formigueiro + 120.
        ultima_formigueiro = inicios[3][0] + fly.duracao
        self.assertGreaterEqual(inicios[4][0], ultima_formigueiro + c.PAUSA_ENTRE_BOTS)
        self.assertGreaterEqual(inicios[8][0], inicios[7][0] + fly.duracao + c.PAUSA_ENTRE_BOTS)
        # Farm pausado o tempo todo (renovado) e liberado no fim nos 3 apps.
        self.assertEqual([ch[1] for ch in fly.chamadas[-3:]], [a for a, _ in c.BOTS])
        self.assertTrue(all(ch[2] == "liberar" for ch in fly.chamadas[-3:]))
        pausas = [ch[0] for ch in fly.chamadas if ch[2] == "pausar"]
        for a, b in zip(pausas, pausas[1:]):
            self.assertLessEqual(b - a, c.PAUSA_FARM, "a pausa expiraria antes de ser renovada")

    def test_conta_offline_e_pulada(self):
        r = Relogio()
        fly = FlyFalso(r, offline=[109945])
        c.Rodada(fly, dormir=r.dormir, relogio=r).executar()
        self.assertNotIn("109945", fly.iniciado)
        self.assertEqual(len(fly.iniciado), 11)

    def test_conta_travada_e_parada_e_segue(self):
        r = Relogio()
        fly = FlyFalso(r, duracao=10 ** 9)
        c.Rodada(fly, dormir=r.dormir, relogio=r).executar()
        self.assertEqual(sum(1 for ch in fly.chamadas if ch[2] == "parar"), 12)
        self.assertEqual(fly.chamadas[-1][2], "liberar")

    def test_erro_no_meio_libera_o_farm(self):
        r = Relogio()
        fly = FlyFalso(r)
        original = fly.remoto

        def quebra(app, op, *a):
            if op == "iniciar" and app == "ddbot-pintinho":
                raise RuntimeError("falha")
            return original(app, op, *a)
        fly.remoto = quebra
        with self.assertRaises(RuntimeError):
            c.Rodada(fly, dormir=r.dormir, relogio=r).executar()
        self.assertEqual([ch[2] for ch in fly.chamadas[-3:]], ["liberar"] * 3)

    def test_sem_voltar_deixa_farm_parado(self):
        r = Relogio()
        fly = FlyFalso(r)
        c.Rodada(fly, dormir=r.dormir, relogio=r, voltar=False).executar()
        self.assertNotIn("liberar", {ch[2] for ch in fly.chamadas})
        self.assertEqual([ch[2:] for ch in fly.chamadas[-3:]], [("pausar", "5400")] * 3)
        self.assertEqual(len(fly.iniciado), 12)

    def test_simulacao_nao_pausa(self):
        r = Relogio()
        fly = FlyFalso(r)
        c.Rodada(fly, simular=True, dormir=r.dormir, relogio=r).executar()
        ops = {ch[2] for ch in fly.chamadas}
        self.assertNotIn("pausar", ops)
        self.assertNotIn("liberar", ops)
        self.assertTrue(all(ch[4] == "1" for ch in fly.chamadas if ch[2] == "iniciar"))

    def test_proxima_rodada_22h_brasilia(self):
        utc = datetime.timezone.utc
        # 19/11 20:00 em Brasília = 23:00 UTC -> hoje 22:00
        alvo = c.proxima_rodada(datetime.datetime(2026, 11, 19, 23, 0, tzinfo=utc))
        self.assertEqual((alvo.day, alvo.hour, alvo.minute), (19, 22, 0))
        # 19/11 22:30 em Brasília = 20/11 01:30 UTC -> amanhã 22:00
        alvo = c.proxima_rodada(datetime.datetime(2026, 11, 20, 1, 30, tzinfo=utc))
        self.assertEqual((alvo.day, alvo.hour), (20, 22))


class TesteRemoto(unittest.TestCase):
    def test_senha_escapada_e_nao_impressa(self):
        import remoto
        self.assertEqual(remoto.lua_texto("12"), r'"\49\50"')
        self.assertEqual(remoto.lua_texto('a"' + chr(92)), r'"\97\34\92"')


if __name__ == "__main__":
    unittest.main()
