# Tribo Piatan (Difícil): montar a imagem do 5º bot, sem ligar

Trabalhe só com uma pasta nova (por exemplo `ddbot\fly-tribo` e `ddbot\tribo`). **Não altere nem reinicie** Pintinho,
Formigueiro, Olimpíadas e Olimpíadas 2, e não faça deploy entre 21:30 e 01:30. Não mostre cookies, senhas ou tokens.
Criar app, volume ou máquina no Fly tem custo: peça a confirmação do usuário antes. Não ligue o bot de vez antes de uma
partida de teste acompanhada pelo usuário.

**O login não faz parte deste texto.** Ele fica com o usuário. Se o site ou o servidor recusar ou bloquear o login, pare e
avise; não tente contornar.

## 1. Origem
Worktree `C:\Users\ATOS I\source\repos\ddtank-context\.claude\worktrees\ultima-conversa-travou-4148c3`, último commit da branch (commits locais, sem push). Em `headless/`:

| O quê | De onde | Para onde na imagem |
|---|---|---|
| bot e relay | `codigo/` (recompilar: novo comando da arma secundária, commit cc81962) | `/app/ddbot`, `/app/ddrelay` |
| Lua base | `codigo/bot/lua/` | `/app/lua/` |
| Lua da Tribo | `tribo-piatan/lua/` | por cima de `/app/lua/` |
| script do grupo | `tribo-piatan/tribo-grupo.lua` | `/secret/` (variável `SCRIPT`) |
| PACTO | `tribo-piatan/pacto.py` | `/app/pacto.py` |
| painel | `tribo-piatan/painel_tribo.py`, `coletor_fly.py` | `/app/painel/painel.py`, `/app/painel/coletor_fly.py` |
| nomes dos itens | `nomes-itens.json` | `/app/painel/nomes.json` |

Modelo: `fly-olimpiadas/` (Dockerfile, preparar.sh, iniciar.sh), sem `bot.yaml` próprio novo. Antes de usar, compare
`headless/codigo` com o `codigo` que está publicado e liste as diferenças; a Tribo não usa o patch dos balões.

Hashes sha256 (16 primeiros; LF):
- `lua/instances/tribo.lua` 87c12f1ba0324f6b
- `lua/data/maps.lua` 4113f06c81d769e3
- `lua/data/terrain/1122.lua` 7328ed3b5ddfc9ac, `1123.lua` cda9318c043f94f6, `1124.lua` c46d88b42c283b00, `1126.lua` 2eebf87d9c08d6a3
- `tribo-grupo.lua` 910072ecb369fedf (muda depois de preencher a instância)
- `pacto.py` 737061f14d4d2f62, `painel_tribo.py` 0c60ce22eeac0729, `coletor_fly.py` 7302f2879a3aa537

Hash diferente por fim de linha: confira com `git show HEAD:headless/tribo-piatan/<arquivo>`.

## 2. iniciar.sh (a partir do da Olimpíadas)
- Vigia: trocar `olimpiadas_status` por `tribo_status` em `CONSULTA`.
- Na pasta de configuração, os nomes que o painel lê são `headless-bot.yaml`, `convidadas.yaml` e `convidadas2.yaml`, nesta
  ordem, com a **guguboy primeiro** (os arquivos podem ser cópias dos usados no login).
- Subir também, com os **IDs do jogo** na ordem guguboy, billygirl, CLTCasado, destruidorOO:
  `python3 -I /app/pacto.py servico <id1>,<id2>,<id3>,<id4> > /tmp/pacto.log 2>&1 &`
- O `pacto.py` parar não pode derrubar o bot, mas precisa aparecer no log.
- `SENHA_MOCHILA_<id do jogo>`: secret do Fly, digitado pelo usuário, só das contas com senha.
- `COM_SENHA=<id,id>`: IDs do jogo das contas que têm senha. Conta em `COM_SENHA` sem o secret tem as idas puladas.

## 3. Falta preencher antes de rodar
Os IDs do jogo já estão no `tribo-grupo.lua`: guguboy 82688, billygirl 82614, CLTCasado 5882, destruidorOO 1733 (os do bloco
de notas são os números do link do site). `tribo-grupo.lua` para com erro enquanto `MAPA` não for preenchido; não contorne o
assert. O Claude preenche e testa depois que o usuário passar:
- o **número da instância**, achado com uma sonda como `olimpiadas/sonda.lua`: líder guguboy, sem usar o PACTO
  (`flag_2 = false`) e sem marcar nada pago. Só registrar o número e os mapas (esperados: 1122, 1123, 1124, 1126).

## 4. Regras que não podem mudar
- PACTO: nunca marcar com contador 0 ou desconhecido; nunca comprar cartas nem gastar cupons.
- A Tribo fica **fora do correio e do coordenador**: não enviar nem vender nada até o usuário ver os itens no painel.
- Nenhuma das 4 contas aberta em outro lugar ao mesmo tempo.

## 5. O que me devolver
1. Diferenças entre `headless/codigo` e o publicado.
2. Resultado do build e os hashes dos arquivos dentro da imagem.
3. `python3 pacto.py` sem argumentos mostrando só a ajuda, e o teste `python test_painel.py` e `python test_pacto.py`.
4. Confirmação de que os 4 bots atuais não foram alterados nem reiniciados.
