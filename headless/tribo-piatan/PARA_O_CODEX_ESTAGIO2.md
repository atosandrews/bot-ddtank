# Tribo Piatan: estágio 2 (Ervilha Mágica), regra final

Commit `26aa1e2` da branch `claude/ultima-conversa-travou-4148c3` (local, sem push). Não mostre cookies, senhas ou tokens.
Não altere os outros bots. O login fica como está. A Tribo está fora do correio e da regra das 21:30–01:30 (decisão do
usuário).

## Regra do usuário (02/12)
1. A 1ª conta acerta o Airan; se ele não morrer, a próxima também bate, até ele morrer.
2. A conta seguinte voa para a frente da planta. **Só ela voa.**
3. Depois, todas só jogam o Dom de anjo na planta até acabar a partida (recarregando, passa a vez). Ninguém ataca mobs.

## O que mudou no bot
- Na partida das 21:54 as 4 contas voaram. Agora voa só a primeira conta a jogar com o Airan morto e sem nenhuma conta
  já na frente da planta (do lado do mob mais perto, antes dele). Cada conta voa no máximo uma vez por estágio 2.
- Saiu o "voar de novo quando um mob fica entre a conta e a planta": depois do voo é só Dom.
- O pouso continua o mesmo (240 px da planta, 80 px antes do mob, nunca a menos de 100 px da planta).
- Testes novos em `tribo_test.go`; `go test ./...` em `headless/codigo/bot` passa.

## O que fazer
1. Troque o `tribo.lua` da máquina pelo `headless/tribo-piatan/lua/instances/tribo.lua` do commit 26aa1e2
   (sha256, LF: `26debf9b8a101dc02f7c36f28b83fdea1fb5b42d863fa7610929be9ec67cb292`). Os outros arquivos não mudaram.
2. Religue a Tribo no canal que funciona, com o painel e o PACTO, como antes.

## Sobre `hp` e `pending_hp`
Vocês viram que a vida efetiva está em `pending_hp`. O estágio 2 já usa `pending_hp` quando existe. Se em outro ponto
(estágio 1, escolha de alvo, contagem de mobs vivos) o bot usar só `hp`, me mande onde, que eu corrijo.

## O que me devolver
1. Hash do `tribo.lua` na máquina.
2. Das primeiras partidas no estágio 2: quem voou, onde pousou, quantos Dons cada conta jogou e se a planta encheu.
