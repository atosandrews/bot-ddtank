"""Testes do coordenador das 22h com bots falsos (sem Fly, sem jogo).
Uso: python -I test_coordenador_22h.py  (dentro desta pasta)"""
import datetime
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))
import coordenador as c  # noqa: E402

c.log = lambda texto: None  # silencia o log nos testes

# Contas tiradas de c.BOTS (28/11: 12 contas; Olimpíadas com 4), para os testes não dependerem dos IDs.
TOTAL = sum(len(ps) for _, ps in c.BOTS)
N0 = len(c.BOTS[0][1])              # contas do 1º bot (Pintinho)
N1 = N0 + len(c.BOTS[1][1])         # até o fim do 2º bot (Formigueiro)
TRIBO, FORMIGUEIRO, FORMIGUEIRO2, OLIMPIADAS, PINTINHO = (ps for _, ps in c.BOTS)


class Relogio:
    def __init__(self):
        self.t = 0.0

    def __call__(self):
        return self.t

    def dormir(self, s):
        self.t += s


class FlyFalso:
    """Simula os 3 apps: cada app luta até lutas_ate[app]; preparar leva 'preparo' s depois da
    luta; mandar leva 'duracao' s."""

    def __init__(self, relogio, lutas_ate=None, preparo=60, duracao=60, offline=()):
        self.r = relogio
        self.lutas_ate = lutas_ate or {"ddbot-formigueiro": 120, "ddbot-pintinho": 400, "ddbot-olimpiadas": 200,
                                        "ddbot-olimpiadas2": 200, "ddbot-formigueiro2": 120,
                                        "ddbot-tribo-piatan": 300}
        self.preparo, self.duracao = preparo, duracao
        self.chamadas = []
        self.iniciado, self.mandou = {}, {}
        self.offline = set(str(x) for x in offline)

    def fase(self, app, p):
        t = self.r()
        if p in self.mandou:
            return "concluido" if t - self.mandou[p] >= self.duracao else "mandar"
        if p in self.iniciado:
            pronto_em = max(self.iniciado[p], self.lutas_ate[app]) + self.preparo
            return "pronto" if t >= pronto_em else "vender1"
        return "parado"

    def remoto(self, app, op, *args):
        args = tuple(str(a) for a in args)
        self.chamadas.append((self.r(), app, op) + args)
        contas = [str(p) for a, ps in c.BOTS if a == app for p in ps]
        online = [p for p in contas if p not in self.offline]
        if op == "pausar":
            return {p: "pausado" for p in online}
        if op == "liberar":
            return {p: "liberado" for p in online}
        if op == "estado":
            luta = 1 if self.r() < self.lutas_ate[app] else 0
            return {p: f"fase={self.fase(app, p)} luta={luta} pausado=1 vendidos=0 enviados=0" for p in online}
        p = args[0]
        if p in self.offline:
            return {p: "offline"}
        if op == "iniciar":
            assert args[2] == "1", "a rodada deve preparar"
            self.iniciado[p] = self.r()
            return {p: "iniciado (" + ("simulação" if args[1] == "1" else "valendo") + ")"}
        if op == "mandar":
            if self.fase(app, p) != "pronto":
                return {p: "não pronto"}
            self.mandou[p] = self.r()
            return {p: "mandando"}
        if op == "status":
            return {p: f"fase={self.fase(app, p)}\nvendidos=1 enviados=1\nvendido: Pérola x1\nenviado: Pedra x2"}
        if op == "parar":
            return {p: "ok"}
        raise AssertionError(op)


def rodar(fly, r, **kw):
    rodada = c.Rodada(fly, dormir=r.dormir, relogio=r, **kw)
    rodada.executar()
    return rodada


class TesteRodada(unittest.TestCase):
    def test_ordem_preparo_junto_e_volta_por_bot(self):
        r = Relogio()
        fly = FlyFalso(r)
        rodar(fly, r)
        inicios = [ch for ch in fly.chamadas if ch[2] == "iniciar"]
        self.assertEqual(len(inicios), TOTAL)
        self.assertTrue(all(ch[0] == 0 for ch in inicios if ch[1] == c.BOTS[0][0]))
        self.assertTrue(all(ch[4] == "0" for ch in inicios), "valendo deve passar simular=0")
        mandar = [(ch[0], ch[1], int(ch[3])) for ch in fly.chamadas if ch[2] == "mandar"]
        self.assertEqual([m[2] for m in mandar], [p for _, ps in c.BOTS for p in ps])
        # Cada bot só para de farmar e se prepara quando a última conta do anterior começa a mandar.
        n = 0
        for (ant, ps), (app, _) in zip(c.BOTS, c.BOTS[1:]):
            n += len(ps)
            t = mandar[n - 1][0]
            self.assertTrue(all(ch[0] == t for ch in inicios if ch[1] == app))
            self.assertEqual(min(ch[0] for ch in fly.chamadas if ch[1] == app and ch[2] == "pausar"), t)
        # Uma conta só manda depois da anterior concluir (09/12: menos nos bots de c.JUNTAS, que mandam juntas).
        for a, b in zip(mandar, mandar[1:]):
            if a[1] == b[1] and a[1] in c.JUNTAS:
                self.assertEqual(b[0], a[0])
            else:
                self.assertGreaterEqual(b[0] - a[0], fly.duracao)
        # Espera entre os bots.
        self.assertGreaterEqual(mandar[N0][0], mandar[N0 - 1][0] + fly.duracao + c.PAUSA_ENTRE_BOTS)
        self.assertGreaterEqual(mandar[N1][0], mandar[N1 - 1][0] + fly.duracao + c.PAUSA_ENTRE_BOTS)
        # Cada bot volta a farmar logo depois da sua vez, antes do próximo começar.
        lib = {ch[1]: ch[0] for ch in fly.chamadas if ch[2] == "liberar"}
        self.assertEqual(set(lib), {a for a, _ in c.BOTS})
        self.assertLess(lib[c.BOTS[0][0]], mandar[N0][0])
        self.assertLess(lib[c.BOTS[1][0]], mandar[N1][0])
        # Depois de liberado, o bot não é pausado de novo.
        for app, t in lib.items():
            self.assertFalse([ch for ch in fly.chamadas if ch[1] == app and ch[2] == "pausar" and ch[0] > t])
        # Pausa renovada antes de expirar.
        pausas = sorted({ch[0] for ch in fly.chamadas if ch[2] == "pausar"})
        for a, b in zip(pausas, pausas[1:]):
            self.assertLessEqual(b - a, c.PAUSA_FARM)

    def test_tempo_total_rodada_tipica(self):
        # Lutas acabam em 2 a 7 min, preparo 1,5 min, cartas ~1 min por conta.
        r = Relogio()
        fly = FlyFalso(r, preparo=90, duracao=60)
        rodar(fly, r)
        lib = {ch[1]: ch[0] for ch in fly.chamadas if ch[2] == "liberar"}
        # 24/11: o Pintinho (lutas mais longas) vai primeiro, então a fila toda leva uns minutos a mais.
        self.assertLessEqual(lib[c.BOTS[0][0]] / 60, 13)
        self.assertLessEqual(max(lib.values()) / 60, 40)
        # Farm parado de cada bot depois do 1º: preparo + a vez dele, não a fila inteira.
        for app, _ in c.BOTS[1:]:
            parou = min(ch[0] for ch in fly.chamadas if ch[1] == app and ch[2] == "pausar")
            self.assertLessEqual((lib[app] - parou) / 60, 13)

    def test_tribo_manda_as_4_juntas_e_os_outros_em_fila(self):
        # 09/12: com cartas de ~17 min por conta, a Tribo em fila levava ~70 min.
        r = Relogio()
        fly = FlyFalso(r, preparo=90, duracao=17 * 60)
        rodar(fly, r)
        mandar = [(ch[0], ch[1]) for ch in fly.chamadas if ch[2] == "mandar"]
        tribo = [t for t, app in mandar if app == "ddbot-tribo-piatan"]
        self.assertEqual(len(tribo), len(TRIBO))
        self.assertEqual(len(set(tribo)), 1, "as contas da Tribo devem começar juntas")
        lib = {ch[1]: ch[0] for ch in fly.chamadas if ch[2] == "liberar"}
        self.assertLessEqual((lib["ddbot-tribo-piatan"] - tribo[0]) / 60, 18)
        form = [t for t, app in mandar if app == "ddbot-formigueiro"]
        for a, b in zip(form, form[1:]):
            self.assertGreaterEqual(b - a, fly.duracao)
        self.assertEqual(len(fly.mandou), TOTAL)

    def test_tribo_juntas_uma_conta_nao_manda_as_outras_seguem(self):
        r = Relogio()
        fly = FlyFalso(r)
        original = fly.remoto
        fly.remoto = lambda app, op, *a: ({str(a[0]): "não pronto"} if op == "mandar" and str(a[0]) == str(TRIBO[1])
                                          else original(app, op, *a))
        rodada = rodar(fly, r)
        self.assertEqual(len(fly.mandou), TOTAL - 1)
        self.assertEqual(sum(1 for l in rodada.relatorio if l.startswith("ddbot-tribo-piatan")), len(TRIBO))

    def test_tribo_juntas_conta_travada_parada_no_limite(self):
        r = Relogio()
        fly = FlyFalso(r, duracao=c.LIMITE_CONTA + 600)
        rodar(fly, r)
        paradas = [ch for ch in fly.chamadas if ch[1] == "ddbot-tribo-piatan" and ch[2] == "parar"]
        self.assertEqual(sorted(int(ch[3]) for ch in paradas), sorted(TRIBO))

    def test_juntas_desligado_volta_para_fila(self):
        antes = c.JUNTAS
        c.JUNTAS = set()
        try:
            r = Relogio()
            fly = FlyFalso(r)
            rodar(fly, r)
            tribo = [ch[0] for ch in fly.chamadas if ch[2] == "mandar" and ch[1] == "ddbot-tribo-piatan"]
            for a, b in zip(tribo, tribo[1:]):
                self.assertGreaterEqual(b - a, fly.duracao)
        finally:
            c.JUNTAS = antes

    def test_bot_sem_nenhuma_conta_nao_trava_os_seguintes(self):
        r = Relogio()
        fly = FlyFalso(r, offline=FORMIGUEIRO)
        rodar(fly, r)
        self.assertEqual(len(fly.mandou), TOTAL - len(FORMIGUEIRO))
        self.assertEqual({ch[1] for ch in fly.chamadas if ch[2] == "liberar"}, {a for a, _ in c.BOTS})

    def test_ultima_conta_que_nao_manda_ainda_prepara_o_proximo(self):
        r = Relogio()
        fly = FlyFalso(r)
        original = fly.remoto
        fly.remoto = lambda app, op, *a: {} if op == "mandar" and a[0] == PINTINHO[-1] else original(app, op, *a)
        rodar(fly, r)
        self.assertEqual(len(fly.mandou), TOTAL - 1)

    def test_relatorio(self):
        r = Relogio()
        rodada = rodar(FlyFalso(r), r)
        texto = "\n".join(rodada.relatorio)
        self.assertIn("vendido: Pérola x1", texto)
        self.assertIn("enviado: Pedra x2", texto)
        self.assertEqual(sum(1 for l in rodada.relatorio if not l.startswith("    ")), TOTAL)

    def test_conta_offline_e_pulada(self):
        r = Relogio()
        fly = FlyFalso(r, offline=[109945])
        rodar(fly, r)
        self.assertNotIn("109945", fly.iniciado)
        self.assertEqual(len(fly.mandou), TOTAL - 1)

    def test_conta_travada_e_parada_e_segue(self):
        r = Relogio()
        fly = FlyFalso(r, duracao=10 ** 9)
        rodar(fly, r)
        self.assertEqual(sum(1 for ch in fly.chamadas if ch[2] == "parar"), TOTAL)
        self.assertEqual(len({ch[1] for ch in fly.chamadas if ch[2] == "liberar"}), len(c.BOTS))

    def test_erro_no_meio_libera_o_farm(self):
        r = Relogio()
        fly = FlyFalso(r)
        original = fly.remoto

        def quebra(app, op, *a):
            if op == "mandar" and app == "ddbot-pintinho":
                raise RuntimeError("falha")
            return original(app, op, *a)
        fly.remoto = quebra
        with self.assertRaises(RuntimeError):
            c.Rodada(fly, dormir=r.dormir, relogio=r).executar()
        # Os outros bots nem chegaram a ser pausados; todo bot pausado volta.
        pausados = {ch[1] for ch in fly.chamadas if ch[2] == "pausar"}
        self.assertEqual({ch[1] for ch in fly.chamadas if ch[2] == "liberar"}, pausados)

    def test_sem_voltar_deixa_farm_parado(self):
        r = Relogio()
        fly = FlyFalso(r)
        rodar(fly, r, voltar=False)
        self.assertNotIn("liberar", {ch[2] for ch in fly.chamadas})
        self.assertEqual(len(fly.mandou), TOTAL)
        self.assertEqual(len([ch for ch in fly.chamadas if ch[2:] == ("pausar", "5400")]), len(c.BOTS))

    def test_simulacao_nao_pausa(self):
        r = Relogio()
        fly = FlyFalso(r)
        rodar(fly, r, simular=True)
        ops = {ch[2] for ch in fly.chamadas}
        self.assertNotIn("pausar", ops)
        self.assertNotIn("liberar", ops)
        self.assertTrue(all(ch[4] == "1" for ch in fly.chamadas if ch[2] == "iniciar"))

    def test_proxima_rodada_22h_brasilia(self):
        utc = datetime.timezone.utc
        alvo = c.proxima_rodada(datetime.datetime(2026, 11, 19, 23, 0, tzinfo=utc))
        self.assertEqual((alvo.day, alvo.hour, alvo.minute), (19, 22, 0))
        alvo = c.proxima_rodada(datetime.datetime(2026, 11, 20, 1, 30, tzinfo=utc))
        self.assertEqual((alvo.day, alvo.hour), (20, 22))


class FlyRapido(FlyFalso):
    """No modo rápido cada conta roda inteira (sem preparar); termina em 'duracao' s."""

    def remoto(self, app, op, *args):
        if op == "iniciar":
            args = tuple(str(a) for a in args)
            self.chamadas.append((self.r(), app, op) + args)
            assert args[2] == "0", "o modo rápido não separa preparar e mandar"
            if args[0] in self.offline:
                return {args[0]: "offline"}
            self.mandou[args[0]] = self.r()
            return {args[0]: "iniciado (valendo)"}
        return super().remoto(app, op, *args)


class TesteRapido(unittest.TestCase):
    def test_todas_juntas_e_volta_por_bot(self):
        r = Relogio()
        fly = FlyRapido(r, duracao=300)
        rodada = c.Rodada(fly, dormir=r.dormir, relogio=r)
        rodada.executar_rapido()
        inicios = [ch for ch in fly.chamadas if ch[2] == "iniciar"]
        self.assertEqual(len(inicios), TOTAL)
        self.assertTrue(all(ch[0] == 0 for ch in inicios), "todas começam juntas")
        self.assertFalse([ch for ch in fly.chamadas if ch[2] == "mandar"])
        lib = {ch[1]: ch[0] for ch in fly.chamadas if ch[2] == "liberar"}
        self.assertEqual(set(lib), {a for a, _ in c.BOTS})
        self.assertLessEqual(max(lib.values()), 300 + 2 * c.CONSULTA)
        self.assertEqual(sum(1 for l in rodada.relatorio if not l.startswith("    ")), TOTAL)

    def test_conta_travada_parada_no_limite(self):
        r = Relogio()
        fly = FlyRapido(r, duracao=10 ** 9)
        c.Rodada(fly, dormir=r.dormir, relogio=r).executar_rapido()
        self.assertEqual(sum(1 for ch in fly.chamadas if ch[2] == "parar"), TOTAL)
        self.assertEqual({ch[1] for ch in fly.chamadas if ch[2] == "liberar"}, {a for a, _ in c.BOTS})


class FlyComFalha(FlyRapido):
    """Modo rápido em que algumas contas terminam com erro (cartas ignoradas) na 1ª passada e
    dão certo quando rodam sozinhas."""

    def __init__(self, relogio, falham, **kw):
        super().__init__(relogio, **kw)
        self.falham = set(str(p) for p in falham)
        self.vezes = {}
        self.falha_ate = 1          # quantas rodadas seguidas a conta falha

    def remoto(self, app, op, *args):
        if op == "iniciar":
            p = str(args[0])
            self.vezes[p] = self.vezes.get(p, 0) + 1
            if self.vezes[p] > 1:
                outras = [q for a, ps in c.BOTS if a == app for q in map(str, ps) if q != p]
                for q in outras:
                    self.conferir_parada(app, q)
        return super().remoto(app, op, *args)

    def conferir_parada(self, app, q):
        assert self.fase(app, q) not in ("mandar", "vender1"), f"{q} rodando junto da repescagem"

    def fase(self, app, p):
        f = super().fase(app, p)
        if f == "concluido" and p in self.falham and self.vezes.get(p, 0) <= self.falha_ate:
            return "erro"
        return f


class TesteRepescagem(unittest.TestCase):
    def test_conta_com_erro_roda_de_novo_sozinha_antes_de_liberar(self):
        r = Relogio()
        falham = PINTINHO[1:] + OLIMPIADAS[1:]
        fly = FlyComFalha(r, falham, duracao=120)
        rodada = c.Rodada(fly, dormir=r.dormir, relogio=r)
        rodada.executar_rapido()
        for p in falham:
            self.assertEqual(fly.vezes[str(p)], 2, f"{p} devia rodar 2 vezes")
        for p in (80728, 14065, 38878):
            self.assertEqual(fly.vezes[str(p)], 1)
        # Pintinho: 1ª passada junta (120 s) + uma repescagem por conta não líder, uma por vez; liberado só depois.
        lib = {ch[1]: ch[0] for ch in fly.chamadas if ch[2] == "liberar"}
        rep = [ch[0] for ch in fly.chamadas if ch[2] == "iniciar" and ch[1] == "ddbot-pintinho" and ch[0] > 0]
        self.assertEqual(len(rep), len(PINTINHO) - 1)
        self.assertGreater(lib["ddbot-pintinho"], max(rep))
        self.assertLess(lib["ddbot-formigueiro"], min(rep) + 1, "Formigueiro sem erro não espera os outros")
        self.assertTrue(any("repescagem sozinha" in l for l in rodada.relatorio))

    def test_repesca_so_uma_vez(self):
        r = Relogio()
        fly = FlyComFalha(r, [116432], duracao=60)
        orig = fly.fase
        fly.fase = lambda app, p: "erro" if p == "116432" and orig(app, p) == "concluido" else orig(app, p)
        c.Rodada(fly, dormir=r.dormir, relogio=r).executar_rapido()
        self.assertEqual(fly.vezes["116432"], 2)

    def test_sobrou_item_tambem_repesca(self):
        self.assertTrue(c.precisa_repescar({"fase": "concluido", "sobrou": "3"}))
        self.assertFalse(c.precisa_repescar({"fase": "concluido", "sobrou": "0"}))
        self.assertFalse(c.precisa_repescar({"fase": "concluido"}))
        self.assertTrue(c.precisa_repescar({"fase": "erro"}))


class TesteNovasTentativas(unittest.TestCase):
    def test_conta_que_falha_na_noite_e_tentada_de_novo_ate_dar_certo(self):
        r = Relogio()
        fly = FlyComFalha(r, [116432, OLIMPIADAS[1]], duracao=120)
        fly.falha_ate = 3           # falha às 22h, na repescagem e na 1ª nova tentativa
        rodada = c.Rodada(fly, dormir=r.dormir, relogio=r)
        rodada.executar_rapido()
        self.assertEqual(sorted(rodada.pendentes), [("ddbot-olimpiadas", OLIMPIADAS[1]), ("ddbot-pintinho", 116432)])
        fim_noite = r()
        chamadas_noite = len(fly.chamadas)
        sobra = c.retentar(rodada, dormir=r.dormir, relogio=r)
        self.assertEqual(sobra, [])
        self.assertEqual(fly.vezes["116432"], 4)
        self.assertEqual(fly.vezes[str(OLIMPIADAS[1])], 4)
        novas = fly.chamadas[chamadas_noite:]
        inicios = [ch for ch in novas if ch[2] == "iniciar"]
        self.assertEqual(len(inicios), 4)
        self.assertGreaterEqual(inicios[0][0] - fim_noite, c.INTERVALO_TENTATIVA, "espera 30 min antes")
        # Só os bots com conta pendente pausam; o Formigueiro segue farmando.
        self.assertEqual({ch[1] for ch in novas if ch[2] == "pausar"}, {"ddbot-pintinho", "ddbot-olimpiadas"})
        lib = {ch[1] for ch in novas if ch[2] == "liberar"}
        self.assertEqual(lib, {"ddbot-pintinho", "ddbot-olimpiadas"})

    def test_desiste_depois_das_tentativas_extras_e_libera(self):
        r = Relogio()
        fly = FlyComFalha(r, [80711], duracao=60)
        fly.falha_ate = 99
        rodada = c.Rodada(fly, dormir=r.dormir, relogio=r)
        rodada.executar_rapido()
        sobra = c.retentar(rodada, dormir=r.dormir, relogio=r)
        self.assertEqual(sobra, [("ddbot-formigueiro", 80711)])
        self.assertEqual(fly.vezes["80711"], 2 + c.TENTATIVAS_EXTRA)
        ultima_pausa = max(ch[0] for ch in fly.chamadas if ch[2] == "pausar")
        ultima_liberacao = max(ch[0] for ch in fly.chamadas if ch[2] == "liberar")
        self.assertGreaterEqual(ultima_liberacao, ultima_pausa, "o farm sempre volta no fim")

    def test_primeira_conta_offline_nao_descarta_as_outras(self):
        r = Relogio()
        fly = FlyComFalha(r, PINTINHO[1:], duracao=60)
        fly.falha_ate = 2           # falham às 22h e na repescagem
        rodada = c.Rodada(fly, dormir=r.dormir, relogio=r)
        rodada.executar_rapido()
        fly.offline = {"116432"}    # na nova tentativa a 1ª pendente está offline
        sobra = c.retentar(rodada, dormir=r.dormir, relogio=r)
        self.assertEqual(fly.vezes["116433"], 3)
        self.assertEqual(fly.vezes[str(PINTINHO[3])], 3)
        self.assertEqual(sobra, [("ddbot-pintinho", 116432)])

    def test_novas_tentativas_em_fila_uma_conta_e_um_bot_por_vez(self):
        # 27/11 (versão do Fly): fila única na ordem de BOTS; só o bot da vez fica pausado.
        r = Relogio()
        pendentes = [OLIMPIADAS[1], PINTINHO[1], FORMIGUEIRO[1], PINTINHO[2]]
        fly = FlyComFalha(r, pendentes, duracao=60)
        fly.falha_ate = 2           # falham às 22h e na repescagem; dão certo na 1ª nova tentativa
        rodada = c.Rodada(fly, dormir=r.dormir, relogio=r)
        rodada.executar_rapido()
        n = len(fly.chamadas)
        self.assertEqual(c.retentar(rodada, dormir=r.dormir, relogio=r), [])
        novas = fly.chamadas[n:]
        ordem = [int(ch[3]) for ch in novas if ch[2] == "iniciar"]
        self.assertEqual(ordem, [FORMIGUEIRO[1], OLIMPIADAS[1], PINTINHO[1], PINTINHO[2]])
        # Nunca dois bots pausados ao mesmo tempo: cada bot é liberado antes do próximo pausar.
        pausado = None
        for ch in novas:
            if ch[2] == "pausar":
                self.assertIn(pausado, (None, ch[1]), "dois bots pausados juntos")
                pausado = ch[1]
            elif ch[2] == "liberar":
                pausado = None
        self.assertIsNone(pausado, "o farm sempre volta no fim")

    def test_parada_sem_confirmacao_nao_comeca_a_proxima(self):
        r = Relogio()
        fly = FlyComFalha(r, [PINTINHO[1], PINTINHO[2]], duracao=60)
        fly.falha_ate = 2
        rodada = c.Rodada(fly, dormir=r.dormir, relogio=r)
        rodada.executar_rapido()
        # Na nova tentativa a 1ª trava e o "parar" não é confirmado.
        trava = str(PINTINHO[1])
        fase = fly.fase
        fly.fase = lambda app, p: "mandar" if p == trava and fly.vezes.get(p, 0) >= 3 else fase(app, p)
        original = fly.remoto
        fly.remoto = lambda app, op, *a: {} if op == "parar" else original(app, op, *a)
        sobra = c.retentar(rodada, dormir=r.dormir, relogio=r)
        self.assertEqual(fly.vezes[str(PINTINHO[2])], 2, "não pode começar com a anterior talvez rodando")
        self.assertIn(("ddbot-pintinho", PINTINHO[1]), sobra)
        self.assertIn(("ddbot-pintinho", PINTINHO[2]), sobra)

    def test_sem_pendentes_nao_faz_nada(self):
        r = Relogio()
        fly = FlyRapido(r, duracao=60)
        rodada = c.Rodada(fly, dormir=r.dormir, relogio=r)
        rodada.executar_rapido()
        n = len(fly.chamadas)
        self.assertEqual(c.retentar(rodada, dormir=r.dormir, relogio=r), [])
        self.assertEqual(len(fly.chamadas), n)


class TesteFilaPintinhoPrimeiro(unittest.TestCase):
    """24/11: a rodada diária é a fila; 08/12: a Tribo manda antes dos outros (volta a jogar primeiro)."""

    def test_ordem_pedida_tribo_primeiro(self):
        self.assertEqual([app for app, _ in c.BOTS], ["ddbot-tribo-piatan", "ddbot-formigueiro", "ddbot-formigueiro2",
                                                      "ddbot-olimpiadas", "ddbot-pintinho"])

    def test_pintinho_manda_antes_de_todos(self):
        # Nome antigo; hoje o primeiro da fila é a Tribo.
        r = Relogio()
        fly = FlyFalso(r)
        rodar(fly, r)
        mandar = [ch for ch in fly.chamadas if ch[2] == "mandar"]
        self.assertEqual({ch[1] for ch in mandar[:N0]}, {"ddbot-tribo-piatan"})
        primeira_outro = min(ch[0] for ch in mandar if ch[1] != "ddbot-tribo-piatan")
        ultima_pintinho = max(ch[0] for ch in mandar if ch[1] == "ddbot-tribo-piatan")
        self.assertGreaterEqual(primeira_outro, ultima_pintinho + fly.duracao + c.PAUSA_ENTRE_BOTS)

    def test_conta_com_erro_na_fila_entra_nas_novas_tentativas(self):
        r = Relogio()
        fly = FlyFalso(r)
        orig = fly.fase
        fly.fase = lambda app, p: "erro" if p == "116432" and orig(app, p) == "concluido" else orig(app, p)
        rodada = rodar(fly, r)
        self.assertEqual(rodada.pendentes, [("ddbot-pintinho", 116432)])

    def test_conta_que_nao_terminou_tambem_fica_pendente(self):
        r = Relogio()
        fly = FlyFalso(r, duracao=c.LIMITE_CONTA + 600)   # nunca conclui: é parada no limite
        rodada = rodar(fly, r)
        self.assertIn(("ddbot-pintinho", 14065), rodada.pendentes)

    def test_conta_offline_as_22h_roda_nas_novas_tentativas(self):
        # 28/11: a Zeconfusso não iniciou às 22h e ficou sem correio a noite toda.
        r = Relogio()
        pid = OLIMPIADAS[0]
        for metodo in ("executar", "executar_rapido"):
            with self.subTest(metodo):
                fly = FlyFalso(r, offline=[pid]) if metodo == "executar" else FlyRapido(r, offline=[pid])
                rodada = c.Rodada(fly, dormir=r.dormir, relogio=r)
                getattr(rodada, metodo)()
                self.assertEqual(rodada.pendentes, [("ddbot-olimpiadas", pid)])
                self.assertTrue(any(f"{pid}: não rodou (offline)" in l for l in rodada.relatorio))
                novo = FlyComFalha(r, [], duracao=60)       # a conta voltou a ficar online
                rodada.fly = novo
                self.assertEqual(c.retentar(rodada, dormir=r.dormir, relogio=r), [])
                self.assertEqual(novo.vezes, {str(pid): 1})

    def test_sem_resposta_ao_iniciar_para_a_conta_e_fica_pendente(self):
        r = Relogio()
        fly = FlyFalso(r)
        original = fly.remoto

        def perde(app, op, *a):
            resposta = original(app, op, *a)
            return {} if op == "iniciar" and str(a[0]) == str(OLIMPIADAS[0]) else resposta
        fly.remoto = perde
        rodada = rodar(fly, r)
        self.assertEqual(rodada.pendentes, [("ddbot-olimpiadas", OLIMPIADAS[0])])
        paradas = [ch[3] for ch in fly.chamadas if ch[2] == "parar"]
        self.assertEqual(paradas, [str(OLIMPIADAS[0])])

    def test_simulacao_nao_deixa_pendente(self):
        r = Relogio()
        self.assertEqual(rodar(FlyFalso(r, offline=[OLIMPIADAS[0]]), r, simular=True).pendentes, [])

    def test_servico_usa_fila_por_padrao(self):
        fonte = Path(c.__file__).read_text(encoding="utf-8")
        self.assertIn('os.environ.get("RODADA", "fila") == "rapida"', fonte)


class TesteTrava(unittest.TestCase):
    def test_segunda_rodada_nao_roda_junto(self):
        import os
        import tempfile
        c.TRAVA = Path(tempfile.mkdtemp()) / "trava"
        c.TRAVA.write_text(str(os.getppid()))  # processo vivo que não é este
        rodou = []
        c.com_trava(lambda: rodou.append(1))
        self.assertEqual(rodou, [])
        c.TRAVA.unlink()
        c.com_trava(lambda: rodou.append(1))
        self.assertEqual(rodou, [1])
        self.assertFalse(c.TRAVA.exists())


class TesteRemoto(unittest.TestCase):
    def test_senha_escapada_e_nao_impressa(self):
        import remoto
        self.assertEqual(remoto.lua_texto("12"), r'"\49\50"')
        self.assertEqual(remoto.lua_texto('a"' + chr(92)), r'"\97\34\92"')


if __name__ == "__main__":
    unittest.main()
