# Correio: resolver o captcha pendente (falha de 02/12)

Não mostre cookies, senhas ou tokens. O login fica como está. Não mexa na Tribo Piatan.
**Troca só fora da janela do correio:** depois das 01:30 e antes das 21:30.

## O que aconteceu em 02/12
6 contas mandaram 0 cartas: fakeddt1, eliseu e Guestf95c4 (Formigueiro), cgzinha150, cgzinha160 e Keeneedy
(Olimpíadas). Em todas, toda carta voltou com "Você tem um captcha pendente." (linhas `diag:` em
`/data/correio-relatorios/2026-12-02/*.txt`), e depois de 5 min: `fase=erro`. Só o dono da sala mandou.
Causa: quem resolve captcha é o script do farm, e na pausa do correio o farm não roda; o `correio.lua` não
tinha nada de captcha.

## A correção (branch `claude/ultima-conversa-travou-4148c3`, local, sem push)
`headless/codigo/bot/lua/correio.lua` (sha256, LF: `c16fcdeec1b6d80ef61264408a479cd64b3d6eca4bf657ef2dadb093859b2781`):
- Com o farm parado pelo correio (na vez da conta ou na pausa do coordenador), se `captcha.state().required`, o
  correio não manda nada e resolve com `captcha.solve()` + `captcha.answer()`, como o farm: uma resposta por
  imagem; errou, espera a imagem nova (revisão nova). Mesmos reenvios só para `stale_state`/`packet_boundary_unavailable`.
- Carta ignorada por causa do captcha volta à fila sem contar falha.
- Captcha pendente por 5 min com o correio ativo: `fase=erro` com o motivo "captcha pendente por 5 min".
- Relatório ganha a linha `captcha: N resposta(s), N resolvido(s)` e avisa se o jogo disse "captcha pendente".
- 4 testes novos em `internal/script/correio_captcha_test.go`; `go test ./...` passa.

## Atenção às versões no Fly (conferido hoje, só leitura)
- Olimpíadas e Olimpíadas 2: `/app/lua/correio.lua` = f9cc4a59… (igual ao repositório antes desta correção).
- Pintinho e Formigueiro: 4a30ae2e…, uma versão anterior **sem a fusão**; o resto é igual. A fusão só age na
  Olimpíadas, então o arquivo novo serve para os 4.

## O que fazer
1. Fora da janela do correio, troque `/app/lua/correio.lua` nos 4 bots (Pintinho, Formigueiro, Olimpíadas,
   Olimpíadas 2) pelo arquivo do hash acima, do jeito que vocês já trocam (imagem ou arquivo), e recarregue o script.
2. `correio_listas.lua` não mudou (5d51e310…).
3. Não rode correio fora de hora para testar.

## O que me devolver
1. O hash do `correio.lua` em cada um dos 4 bots.
2. Depois do correio das 22h: as linhas `fase=` e `captcha:` de cada relatório.
3. Os itens das 6 contas de 02/12 continuam na mochila e vão no próximo correio, nada a fazer à mão.
