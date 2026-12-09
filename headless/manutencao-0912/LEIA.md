# Manutenção de 09/12/2026: o servidor do jogo mudou de IP

## O que aconteceu
Depois da manutenção, os bots faziam o login no site, mas a conexão com o jogo caía em segundos.
Capturei o login do cliente oficial no PC do usuário com pktmon, que só grava estrutura. A captura mostrou
o jogo conectando em **40.160.19.110:1401**. O endereço antigo era 52.223.30.208. A versão do cliente
(5498628) e o formato do login continuam iguais. As portas 1401, 1407, 1503 e 1505 estão abertas no IP novo.

## O que foi trocado (Claude, 09/12, com o ok do usuário)
- **Gateways de saída**: `ddbot-login-olimpiadas`, `ddbot-login-br` (as 2 máquinas), `ddbot-login-formigueiro2`
  e `ddbot-login-olimpiadas2`.
  - Base: fonte `formigueiro2-game-egress-20261205/source`. Reproduzi byte a byte o binário que estava no ar,
    `9981f187…` (go1.26.0, `-trimpath -ldflags="-s -w"`, CGO_ENABLED=0).
  - Mudança: só a lista de destinos de jogo, de `52.223.30.208:{1407,1503}` para `40.160.19.110:{1407,1503}`.
    Ver `gateway-ip-novo.patch`; o teste agora exige que o IP antigo seja recusado.
  - Binário novo `cd2bc1f7…`, com `go test` OK. Tag `ip-40-160-20261209` em cada app.
  - Imagens anteriores, para voltar atrás: `ddbot-login-olimpiadas@sha256:5979573d…` e
    `ddbot-login-{br,formigueiro2,olimpiadas2}@sha256:164f370a…`.
- **`/secret/game_bridge.py`** de Formigueiro, Formigueiro 2, Olimpíadas e Pintinho: `TARGETS` aponta para
  40.160.19.110 (só o IP mudou).
- Resultado: as 16 contas dos 4 bots confirmaram o login no jogo, às 05:0x UTC.

## Tribo Piatan (Claude, 09/12 ~05:30 UTC, autorizado pelo usuário)
- A única mudança de conteúdo foi em `/secret/celeste20261204-relay.yaml`: `upstream: 52.223.30.208:1503`
  passou para `40.160.19.110:1503`. A imagem não mudou (`3dc4e683…`).
- Os hashes foram propagados até um ponto fixo, num total de 15 arquivos `celeste20261204-*`. Isso inclui os
  hashes internos do recibo `first-real-victory.json`, que valem para o texto embutido do resultado e da
  revisão. A tentativa de 08/12 falhou exatamente aí: o `--execute` reprovava o recibo.
- Checagem offline na própria imagem, sem rede: modo estático `continuous_static_ready_no_start`,
  `validate_receipt` OK e `validate_authorization` OK.
- No ar: `--execute` aceito, as 4 contas em `game_ready` e `continuous_four_accounts_released`.
- `OLD`/`NEW` em `channel2.py` e `tribo_canal2_entry.py` não são usados no código e ficaram como estavam.
