# Tribo Piatan: correção do estágio 2 (Ervilha Mágica)

Commit `74d7a9a` da branch `claude/ultima-conversa-travou-4148c3` (local, sem push). Não mostre cookies, senhas ou tokens.
Não altere os outros bots. Nada de deploy ou restart entre 21:30 e 01:30. O login fica como está.

## O que mudou (regra do usuário, 02/12)
- Depois do Airan, só Dom de anjo na planta; nunca atacar os mobs.
- Mob entre a conta e a planta pega o Dom: o voo pousa **antes do mob** mais perto da planta (80 px dele) e
  **não colado nela** (100 px ou mais); sem espaço, pousa do outro lado da planta.
- Se um mob ficar entre a conta e a planta, a conta voa de novo, mesmo com o Dom pronto (Dom no turno seguinte).
- Incluí a sua correção do observador do Dom (só `ServerToClient` confirma).

## O que fazer
1. Na Tribo, **troque o `tribo_s2_engine.lua` do teste pelo `headless/tribo-piatan/lua/instances/tribo.lua` do commit
   74d7a9a** (sha256 16 primeiros, LF: `1fa0d14025a5b76b`). Ele já tem o estágio 2 novo; não reaplique o patch antigo
   do `plant_flown`.
2. Os outros arquivos da Tribo não mudaram: `tribo-grupo.lua` be1102dcb6cf94fc, `pacto.py` 737061f14d4d2f62,
   `painel_tribo.py` f77f53b633b034e1, `coletor_fly.py` 7302f2879a3aa537.
3. Testes: `go test ./...` em `headless/codigo/bot` passam (inclusive 3 testes novos do estágio 2 em `tribo_test.go`).
4. Ligue a Tribo só quando o usuário pedir, no canal que estiver funcionando, com o painel e o PACTO.

## O que me devolver
1. Hash do `tribo.lua` dentro da máquina.
2. Se possível, a telemetria do estágio 2 nas primeiras partidas (posição de cada conta, dos mobs e da planta, pouso do
   voo e cura). Os valores 240/80/100 px ainda precisam ser calibrados no jogo.
