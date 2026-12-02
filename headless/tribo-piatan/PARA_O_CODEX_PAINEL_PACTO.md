# Tribo Piatan: ligar o painel e o PACTO na máquina de teste

Máquina `683e2d0f301128` (app `ddbot-tribo-piatan`). O farm já funciona: a 1ª partida venceu os 4 estágios (1122, 1123,
1124, 1126) às 16:54. Falta o painel e o PACTO. **Não mexa no login** nem nos arquivos de login, e não mostre cookies,
senhas ou tokens. Não altere nem reinicie Pintinho, Formigueiro, Olimpíadas e Olimpíadas 2. Nada de deploy ou restart
entre 21:30 e 01:30.

## 1. Arquivos (commit 9d1300e da branch `claude/ultima-conversa-travou-4148c3`, pasta `headless/`)
| Origem | Destino na máquina | sha256 (16 primeiros, LF) |
|---|---|---|
| `tribo-piatan/painel_tribo.py` | `/app/painel/painel.py` | f77f53b633b034e1 |
| `tribo-piatan/coletor_fly.py` | `/app/painel/coletor_fly.py` | 7302f2879a3aa537 |
| `nomes-itens.json` | `/app/painel/nomes.json` | (conferir com o commit) |
| `tribo-piatan/pacto.py` | `/app/pacto.py` | 737061f14d4d2f62 |

Se a imagem do teste já tiver algum deles, confira o hash antes de trocar.

## 2. Subir junto com o bot (no script de início do teste)
```sh
PAINEL_MAQUINA=/data/painel TZ='<-03>3' nice -n 10 python3 -I /app/painel/painel.py --ao-vivo > /tmp/painel.log 2>&1 &
python3 -I /app/pacto.py servico 82688,82614,5882,1733 > /tmp/pacto.log 2>&1 &
```
- `COM_SENHA=82688,5882,1733` e os secrets `SENHA_MOCHILA_82688`, `SENHA_MOCHILA_5882` e `SENHA_MOCHILA_1733` (já
  cadastrados como Staged) precisam chegar ao processo do `pacto.py`. Sem o secret, as idas daquela conta são puladas,
  o que é seguro.
- O painel lê os nomes dos personagens de `/tmp/cfg/headless-bot.yaml`, `convidadas.yaml` e `convidadas2.yaml`, com a
  guguboy primeiro. Se o teste usa outros nomes de arquivo, adapte só a leitura dos nomes, sem copiar cookies para
  outro lugar.
- Se o `pacto.py` ou o painel pararem, o bot não pode cair, mas isso precisa aparecer no log.

## 3. Cuidados
- **Memória:** hoje sobram cerca de 97 MB livres de 461 MB. Depois de ligar, confira `free -m`. Se ficar abaixo de
  60 MB, desligue o painel primeiro e me avise.
- **PACTO:** nunca marcar com contador 0 ou desconhecido; nunca comprar cartas nem gastar cupons. As 4 contas estão com
  `livre=2` hoje, então, ao ligar, as próximas 8 partidas vão direto ao último estágio, cada conta como dona da sala na
  sua vez. Depois volta a guguboy como dona fixa, do estágio 1 ao 4.
- A Tribo continua **fora do correio e do coordenador**.

## 4. O que me devolver
1. Hashes dos 4 arquivos dentro da máquina.
2. `ps` mostrando `painel.py` e `pacto.py` rodando, e `free -m`.
3. As primeiras linhas de `/tmp/pacto.log` (devem dizer qual conta virou dona e "último estágio ligado").
4. Confirmação de que os outros 4 bots não foram alterados nem reiniciados.
