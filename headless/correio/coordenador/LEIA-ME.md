# Coordenador do correio (ddbot-correio)

Todo dia às **22h (Brasília)**. Desde 24/11 a rodada diária é a **fila** abaixo, com o **Pintinho
primeiro** (teste: as cartas do Pintinho passam quando nenhum bot mandou antes?). As contas com erro
ou item na mochila entram nas novas tentativas (a cada 30 min, até 4), numa fila única na ordem
da rodada: uma conta por vez e só o bot da vez pausado; se o fim da conta anterior não for
confirmado, a próxima não começa (a tentativa é adiada). `RODADA=rapida` volta à
rodada rápida de 21/11 (todas as contas juntas, `executar_rapido`).

1. Pausa o farm de todas as contas: cada uma termina a luta atual e não começa outra.
2. Todas as contas **vendem as pérolas e arrumam a mochila ao mesmo tempo** (nenhuma carta ainda).
3. **Pintinho** (desde 24/11; antes era o Formigueiro): uma conta por vez manda as cartas à Coppelia (1 por segundo), tira os besouros
   do Caldeirão e **recebe os anexos das cartas "Mochila cheia"** (em lotes: recebe até a mochila
   quase encher, vende, arruma e manda, repete); terminou, o bot **volta a farmar**.
   A lista de cartas vem de `mail.list()` (Codex, ver `../MAIL_LIST.md`).
4. Pausa de **2 minutos**. **Formigueiro** do mesmo jeito e volta a farmar. 2 minutos. **Olimpíadas**.
5. No log fica um **RELATÓRIO** por conta: vendido, enviado, retirado do Caldeirão e avisos
   (`fly logs -a ddbot-correio`).

Tempo típico: Formigueiro volta ~6-8 min depois das 22h, Pintinho ~14 min, Olimpíadas ~20 min.

Segurança: a pausa do farm vale 15 min e o coordenador renova; se ele cair, o farm volta
sozinho. Conta que passar de 15 min é parada e a rodada segue. A senha da mochila fica nos
secrets de cada bot (`SENHA_MOCHILA_<id>`) e nunca sai de lá.

## Arquivos
- `coordenador.py`: o serviço (roda neste app).
- `remoto.py`: vai pelo stdin para a máquina de cada bot e fala com o relay local.
- `test_coordenador_22h.py`: testes com bots falsos (`python -I test_coordenador_22h.py`).

## Comandos (no app ddbot-correio)
- Ver o estado de todas as contas: `fly ssh console -a ddbot-correio -C "python3 -I /app/coordenador.py estado"`
- Simular agora (não vende, não manda, não pausa): `... -C "python3 -I /app/coordenador.py simular"`
- Rodar valendo agora: `... -C "python3 -I /app/coordenador.py agora"`
- Logs: `fly logs -a ddbot-correio`

## Requisitos nos bots
- Lua com `correio_pausar`, `correio_liberar`, `correio_estado` (correio.lua) e a pausa
  `farm_pausado()` nos 3 scripts de farm.
- O agendador antigo de 23 h (`correio-agendador.py`) **desligado**, para não rodar em dobro.
