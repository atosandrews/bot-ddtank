# Relay: troca automática de canal quando o servidor derruba as contas (pedido do usuário, 03/12)

Não mostre cookies, senhas ou tokens. **Não mexa no login** (headless-bot.yaml, convidadas*.yaml, cookies): os
personagens continuam conectando no relay local 127.0.0.1:11401; só o `relay.yaml` muda.
Deploy/restart só **depois das 01:30 e antes das 21:30**.

## Por quê
Em 02/12, das 22:59 às 23:17, a 6203 e a Keeneedy (Olimpíadas) passavam no Login.ashx (200) e o servidor do jogo
derrubava a conexão ~15 s depois (`relay session failed ... 52.223.30.208:1503: read: connection timed out`), mais
de 20 vezes; o grupo ficou parado. A Tribo caiu às 23:03 (`session_drop`). O usuário quer que, nessa
instabilidade, o bot tente os outros canais.

## O que mudou (branch `claude/ultima-conversa-travou-4148c3`, local, sem push)
`headless/codigo/ddrelay/internal/app/`: `channels.go` (novo), `config.go`, `proxy_config.go`, `proxy_runtime.go`
e testes (`channels_test.go`, `config_test.go`). `go test ./...` em `codigo/ddrelay` passa.
- Novo no `relay.yaml`: `upstreams:` (lista de canais), `switch_after:` (padrão 3) e `stable_after_s:` (padrão 60).
  O `upstream:` continua sendo o primeiro canal. Sem `upstreams`, nada muda.
- 3 sessões seguidas que caem (ou nem conectam) antes de 60 s → passa ao próximo canal da lista e **fecha todas as
  sessões abertas**, para as 4 contas do grupo voltarem juntas no mesmo canal (a sala só junta contas do mesmo
  canal). Os logins já tentam de novo sozinhos (~1 min).
- Sessão que fica 60 s conectada = canal bom, zera a contagem.
- Passou por todos os canais sem nenhuma sessão estável: fica no último e só gira de novo depois de 30 min.
- Logs: `relay channel switched` (from/to) e `relay channels all failed; staying`.
- 403, captcha ou recusa do site acontecem no login HTTP, antes do relay: isso não troca canal e continua parando
  como hoje.

## O que fazer
1. Confirme no cliente/lista de servidores as portas dos canais 3 e 4. Hoje sei: canal 1 = 52.223.30.208:1401,
   canal 2 = 52.223.30.208:1503. O exemplo do relay tem também 1505 e 1407; **não use porta que não for canal
   confirmado**.
2. Gere a imagem com o `ddrelay` novo e, em cada bot (Pintinho, Formigueiro, Olimpíadas, Olimpíadas 2 e Tribo), ponha
   no `relay.yaml`:
   ```yaml
   relay:
     upstream: 52.223.30.208:1503      # canal 2, o atual
     upstreams: [<canal 3>, <canal 4>, 52.223.30.208:1401]
   ```
   Canal 1 por último, porque o usuário disse que ele não estava funcionando.
3. Junto com isso pode ir o `correio.lua` do `PARA_O_CODEX_CAPTCHA.md` (mesma janela de horário).

## O que me devolver
1. As portas dos canais 3 e 4 e o `relay.yaml` de cada bot (sem segredos).
2. O hash do `ddrelay` em cada máquina.
3. Qualquer linha `relay channel switched` que aparecer nos logs.
