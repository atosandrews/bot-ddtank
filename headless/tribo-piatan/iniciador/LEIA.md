# Iniciador simples da Tribo (10/12/2026)

`tribo_simples.py` substitui a cadeia celeste20261204 (entry → canal 2 → painel/PACTO → contínuo → base), que
conferia hashes, manifestos, aprovação e recibo de vitória antes de ligar. Ele faz as mesmas coisas, na mesma ordem,
com os mesmos arquivos de `/secret` e os mesmos programas de `/app`:

- trava única em `/data/tribo-celeste-20261204/continuous/active.lock` (a mesma da cadeia antiga);
- confere o IP de saída fixo 209.71.127.115 (até 10 min);
- monta `/tmp/cfg` (bot.yaml, relay.yaml com 40.160.19.110:1503, 4 contas, sessões com os cookies dos secrets do Fly);
- Lua do grupo com a telemetria do estágio 2 na frente;
- liga o ddbot e o ddrelay. Inicia as contas na ordem configurada, uma por vez, com pelo menos 20 segundos entre inícios. Se uma demorar mais, aguarda a confirmação antes de iniciar a próxima. Uma queda ou recusa interrompe a sequência.
- após confirmar as quatro sessões, libera as convidadas e depois a líder. Liga o PACTO e o painel e os reinicia se caírem;
- escreve `continuous_progress` no log a cada mudança (o vigia lê).

Mantido: bloqueio de login (403/429, captcha, limite de IP, recusa) para tudo e não tenta de novo; programa
principal que cai encerra a máquina (o vigia-tribo do ddbot-correio religa).
Removido: hashes, manifestos, aprovações, recibos, diagnósticos, e a queda por linha `ERROR` do ddbot/ddrelay
(o antigo "wrapper_error") ou por falha de uma leitura do socket de controle.

## Teste offline

Em 12/12/2026, os 13 testes passaram sem rede. Quatro deles verificam o intervalo, a confirmação lenta, a queda de sessão e o cancelamento durante a espera.

Dentro da imagem de produção da Tribo (3dc4e6836af9), sem rede, com programas falsos:

```
docker run --rm --network none --entrypoint python3 -v <iniciador>:/t:ro \
  -v <producao/ddbot-tribo-piatan/secret>:/segredo:ro 3dc4e6836af9 -I /t/teste_tribo_simples.py
```

Não foi rodado no jogo.

## Referência de 10/12/2026

Os comandos abaixo se referem à máquina antiga. A validação de 12/12 usou apenas [testes e simulações](validacao-20261212/README.md). A versão anterior do iniciador está no commit `4c2247b`, em `headless/producao/ddbot-tribo-piatan/secret/celeste20261204-continuous-entry.py`.

## Trocar (só com a Tribo fora de partida importante e longe das 22h)

O comando de partida da máquina continua o mesmo; troca-se só o arquivo que ele roda:

```
fly machine update 683e2d0f301128 -a ddbot-tribo-piatan --yes \
  --file-local /secret/celeste20261204-continuous-entry.py=headless/tribo-piatan/iniciador/tribo_simples.py
```

## Voltar

Trocado em produção em 10/12 00:28. O entry antigo recusa partir entre 21:30 e 01:30.

```
fly machine update 683e2d0f301128 -a ddbot-tribo-piatan --yes \
  --file-local /secret/celeste20261204-continuous-entry.py=headless/tribo-piatan/iniciador/entry-antigo-celeste20261204-continuous-entry.py
```
