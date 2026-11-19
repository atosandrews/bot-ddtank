# Coordenador do correio (ddbot-correio)

Todo dia às **22h (Brasília)**:

1. Pausa o farm das 12 contas: cada uma termina a luta atual e não começa outra.
2. Espera nenhuma conta estar lutando (no máximo 15 min).
3. **Formigueiro**: uma conta por vez roda o correio (vende pérolas, arruma a mochila,
   tira besouros do Caldeirão, manda as cartas à Coppelia, 1 por segundo).
4. Pausa de **2 minutos**. **Pintinho** do mesmo jeito. Pausa de 2 minutos. **Olimpíadas**.
5. Libera o farm das 12 contas (sempre, mesmo se algo falhar).

Segurança: a pausa do farm vale 15 min e o coordenador renova; se ele cair, o farm volta
sozinho. Conta que passar de 15 min é parada e a rodada segue. A senha da mochila fica nos
secrets de cada bot (`SENHA_MOCHILA_<id>`) e nunca sai de lá.

## Arquivos
- `coordenador.py`: o serviço (roda neste app).
- `remoto.py`: vai pelo stdin para a máquina de cada bot e fala com o relay local.
- `test_coordenador_22h.py`: testes com bots falsos (`python -I test_coordenador_22h.py`).

## Comandos (no app ddbot-correio)
- Ver o estado das 12 contas: `fly ssh console -a ddbot-correio -C "python3 -I /app/coordenador.py estado"`
- Simular agora (não vende, não manda, não pausa): `... -C "python3 -I /app/coordenador.py simular"`
- Rodar valendo agora: `... -C "python3 -I /app/coordenador.py agora"`
- Logs: `fly logs -a ddbot-correio`

## Requisitos nos bots
- Lua com `correio_pausar`, `correio_liberar`, `correio_estado` (correio.lua) e a pausa
  `farm_pausado()` nos 3 scripts de farm.
- O agendador antigo de 23 h (`correio-agendador.py`) **desligado**, para não rodar em dobro.
