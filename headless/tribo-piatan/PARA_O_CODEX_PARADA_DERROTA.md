# Tribo Piatan: máquina parou às 17:53 e uma derrota no estágio 2

Não mostre cookies, senhas ou tokens. Não altere nem reinicie Pintinho, Formigueiro, Olimpíadas e Olimpíadas 2. Nada de
deploy ou restart entre 21:30 e 01:30. Se o site ou o servidor recusar ou bloquear o login, pare e avise; não contorne.

## 1. Máquina parada (683e2d0f301128)
- 17:52: update para o painel e o PACTO (`/secret/tribo-painel-pacto.py --execute`).
- 17:53:35: guguboy (82688) com `playgame/84324` e `Login.ashx` em 200.
- 17:53:50: `game_connection_failure` / `game_connection_ended` → `fatal_event_stop_requested_no_retry` → máquina
  parada (restart policy `no`).

Peço:
1. A causa da queda da conexão. Uma hipótese é que a sessão anterior da guguboy ainda estava ativa no servidor quando a
   máquina voltou; confira, sem contornar nenhum bloqueio.
2. Antes de religar: esperar a sessão antiga expirar e não ter nenhuma das 4 contas aberta em outro lugar.
3. Ao religar, mantenha o painel e o PACTO do texto anterior.

## 2. Derrota às 17:42 (5ª partida, mapa 1123, Ervilha Mágica)
Do painel no PC: as 4 contas vivas e com a vida cheia, então a planta foi destruída. As 4 contas voaram para a frente da
planta (pousaram em x=880..957; planta em 1190), uma Aruana ficou em x=1134, colada na planta, e nos turnos 2 a 4
várias contas atiraram no alvo 5 (1696 de vida, em 873,564) sem tirar vida.

Pela especificação, só uma conta vai para a frente da planta; as outras jogam o Dom de anjo sempre que recarregar.

Peço, só leitura e sem religar só por isso:
1. Os eventos dessa partida em `/data/tribo-continuous/continuous20261202-farm1/events.jsonl` (de 17:30 a 17:43).
2. O arquivo `/app/lua/tribo_s2_engine.lua` que o teste usa e a diferença dele para `headless/tribo-piatan/lua/instances/tribo.lua`
   (commit 9d1300e). Eu reviso a lógica do estágio 2 com isso.

## 3. Mochila de equipamentos
Os Baús de Cartão da Tribo caem na mochila de equipamentos. guguboy (221) e CLTCasado (230) estão cheias, e os baús delas
estão indo para o Correio. O usuário vai esvaziar à mão: antes, pare a máquina; depois, ele avisa para religar.

## O que me devolver
1. Causa provável da queda e se a máquina foi religada (com `ps` mostrando painel e PACTO).
2. Os eventos da derrota e o `tribo_s2_engine.lua`.
3. Confirmação de que os outros 4 bots não foram alterados.
