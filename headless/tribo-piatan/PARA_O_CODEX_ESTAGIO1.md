# Tribo Piatan: estágio 1 lento (inimigo que não perde vida), 03/12

Branch `claude/ultima-conversa-travou-4148c3` (local, sem push). Não mostre cookies, senhas ou tokens. Não altere os
outros bots nem o login. A Tribo está fora do correio e da regra das 21:30–01:30.

## O problema (medido na máquina em 03/12)
Partidas de ~20 min: o estágio 1 (mapa 1122) leva 8–13 min em vez de ~2 em 7 de 17 partidas. Registro ao vivo das
4 contas (02:35–02:40 BRT): sobram inimigos com o **mesmo id, a mesma vida e a mesma posição** por minutos
(`Aruan#87 hp=20000 pending_hp=5526 @822,581`, `Airan#58 pending_hp=512 @1293,477`) e **as 4 contas miram neles**
(`target_id` 87 em todas, 7 turnos seguidos), enquanto o Airan vivo de verdade (#88) anda e não morre. Só destravava
no 20º turno (`stuck_turns`), quando a mira alterna.

## O que mudou
- `unhurt_skip = {["1122"] = 2}`: se a conta já atirou 2 vezes no mesmo id e a vida dele não mudou, ele sai da lista de
  alvos dela (enquanto a vida continuar igual). Um que nasce tem id novo ou vida diferente e conta do zero (ponto do
  usuário). Se só sobrar ele, continua sendo alvo. Só no estágio 1.
- `tribo_status().unhurt_note` mostra quem está sendo pulado.
- Testes novos `tribo_travado_test.go` (falham sem a mudança); os testes da Tribo passam.

## O que fazer
1. **Entre partidas** (fase `home`/`starting`, não no meio da luta), troque o `tribo.lua` da máquina pelo
   `headless/tribo-piatan/lua/instances/tribo.lua` deste commit (sha256, LF:
   `0e44b247acf188301d6c55a6e0121b9dff9fd03213ec302389f64126b14296e2`). Só esse arquivo muda.
2. Religue como antes (canal 2, painel e PACTO).
3. Avise que o painel da Tribo foi parado às 01:28 BRT por memória (60 MB livres de 512 MB): o farm seguiu, mas o painel
   está congelado. Diga se dá para religar sem risco.

## O que me devolver
1. Hash do `tribo.lua` na máquina.
2. A duração do estágio 1 nas próximas partidas e qualquer `unhurt_note` que aparecer.
