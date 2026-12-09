"""08/12: mail.list externo da Tribo (remoto.py lê o socket do login e entrega ao Lua)."""
import json
import unittest

import remoto


class SocketFalso:
    resposta = b""
    enviado = []

    def __init__(self, *a):
        self.dados = [SocketFalso.resposta, b""]

    def settimeout(self, s): pass
    def connect(self, caminho): SocketFalso.enviado.append(caminho)
    def sendall(self, b): SocketFalso.enviado.append(b)
    def recv(self, n): return self.dados.pop(0)
    def close(self): pass


class TesteCartas(unittest.TestCase):
    def setUp(self):
        self.socket_original = remoto.socket.socket
        remoto.socket.socket = SocketFalso
        SocketFalso.enviado = []

    def tearDown(self):
        remoto.socket.socket = self.socket_original

    def test_le_so_mochila_cheia_com_anexo(self):
        SocketFalso.resposta = json.dumps({"letters": [
            {"id": 5, "title": "Mochila cheia", "attachments": [{"template_id": 11002, "count": 3, "limited": False}]},
            {"id": 6, "title": "Mochila Cheia", "attachments": []},
            {"id": 7, "title": "Presente", "attachments": [{"template_id": 1, "count": 1, "limited": False}]}],
            "reason": ""}).encode()
        cartas, motivo = remoto.ler_cartas(82688)
        self.assertEqual(motivo, "")
        self.assertEqual([c["id"] for c in cartas], [5])
        self.assertTrue(str(SocketFalso.enviado[0]).replace("\\", "/").endswith("ddbot-mail/82688.sock"))
        self.assertEqual(SocketFalso.enviado[1], b"{}\n")

    def test_motivo_e_resposta_ruim(self):
        SocketFalso.resposta = b'{"letters": [], "reason": "request_failed"}'
        self.assertEqual(remoto.ler_cartas(1), ([], "request_failed"))
        SocketFalso.resposta = b"lixo"
        self.assertEqual(remoto.ler_cartas(1), ([], "mail_invalid_response"))

    def test_formato_lua_igual_ao_do_teste_go(self):
        fonte = remoto.lua_cartas([{"id": 5, "title": "Mochila cheia", "type": 0, "mail_type": 0,
                                    "attachments": [{"template_id": 11002, "count": 3, "limited": False}]}], "")
        esperado = ('correio_cartas_ext = {usada = false, motivo = "", cartas = {{id=5,title=%s,type=0,mail_type=0,'
                    'attachments={{template_id=11002,count=3,limited=false,Limitado=false}}}}}\nreturn #correio_cartas_ext.cartas'
                    % remoto.lua_texto("Mochila cheia"))
        self.assertEqual(fonte, esperado)

    def test_abastece_so_quem_pediu_e_so_na_tribo(self):
        chamadas = []
        remoto.avaliar, original = (lambda s, f: chamadas.append((s, f)) or (s == 11 and f == remoto.SHIM_MAIL)), remoto.avaliar
        remoto.ler_cartas, ler = (lambda pid: ([], "")), remoto.ler_cartas
        try:
            remoto.CARTAS_EXTERNAS = True
            remoto.abastecer_cartas({"82688": 11, "38268": 12})
            entregas = [s for s, f in chamadas if f.startswith("correio_cartas_ext")]
            self.assertEqual(entregas, [11])
            chamadas.clear()
            remoto.CARTAS_EXTERNAS = False
            remoto.abastecer_cartas({"82688": 11})
            self.assertEqual(chamadas, [])
        finally:
            remoto.avaliar, remoto.ler_cartas = original, ler


if __name__ == "__main__":
    unittest.main()
