# Protocolo do correio, venda e mochila (lido do cliente do jogo)

Fonte: cliente do jogo no cache do launcher (`AppData\Roaming\DDClassico\Cache\f_000027`, SWF LZMA),
desmontado com `abc_desmontar.py` em 19/11/2026. **Inspeção estática: nada foi testado no jogo ainda.**

| Ação | Código | Campos enviados (em ordem) | Quem chama no cliente |
|---|---|---|---|
| Enviar carta | 116 SEND_MAIL | UTF apelido, UTF título, UTF conteúdo, bool pago, int horas, int dinheiro; depois 4 anexos: byte bolsa + int posição (vazio = byte 0, int -1) | `GameSocketOut.sendEmail` |
| Receber anexos | 113 GET_MAIL_ATTACHMENT | int id da carta, byte tipo | `MailManager.getAnnexToBag` |
| Marcar lida | 114 UPDATE_MAIL | int id | `sendUpdateMail` |
| Vender da mochila | 127 REClAIM_GOODS | byte bolsa, int posição, int quantidade | `SellGoodsFrame.ok` (botão Vender) |
| Arrumar mochila | 124 CHANGE_PLACE_GOODS_ALL | já usado pelo bot | `sendMoveGoodsAll` |
| Destravar mochila | 25 BAG_LOCKED | senha (UTF) + tipo 2 + outros campos UTF/int — conferir | `ServerRouteManager.releaseLock` |
| Caldeirão: retirar | 410 CAULDRON | byte 6, int, int | `CauldronManager.requestWithdraw` |
| Resposta do correio | 117 MAIL_RESPONSE | servidor → cliente | — |

- Lista de cartas: HTTP `LoadUserMail.ashx` (mesmo servidor de requisições do `Login.ashx` que o relay já usa), com a chave da sessão.
- Cliente escreve até 4 anexos por carta (`MailManager.NUM_OF_WRITING_DIAMONDS = 4`), mas a tela mostrou 1 espaço; conferir antes de usar mais de 1.
- Item: `bound` = Limitado (não enviar), `template_id`, `count`, `place` vêm no pacote 64 já decodificado pelo relay.
