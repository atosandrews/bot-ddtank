# Bot Tribo Piatan (Difícil) — regras para aprovação

Situação em 01/12/2026: 4 estágios, PACTO (pacto.py) e script do grupo (tribo-grupo.lua) programados e testados só offline; painel, correio e imagem do Fly pendentes.

Fontes: explicação do usuário (30/11 e 01/12), vídeo `DDClássico 2026-11-30 22-53-37.mp4` (só a tela da CLTCasado,
congelada nos turnos das outras; termina com o Soolan em 6%) e o cliente/cache local lidos offline.

## Geral
- Ordem de turno vista nas lutas de 01/12: guguboy, CLTCasado, destruidorOO, billygirl, depois os inimigos.
- Contas em x diferente podem acertar umas às outras: alinhar no mesmo ponto (andar um pouco) ou simular o tiro e recusar
  trajetória que acerte aliado (vale também para o Dom de anjo).
- Contas: CLTCasado (dona da sala), destruidorOO, billygirl e guguboy; todas com Dom de anjo.
- 4 contas, todas atacam; 4 estágios; repete do começo. Se uma morre, o grupo continua.
- Teclas: 2 = tridente (x3), 3 = +1, 4 a 8 = dano 50/40/30/20/10%, 9 = Max (preenche a energia que sobrou).
  "Danos" = +1 e Max, como no Pintinho.
- Cartas: a mesma quantidade de sempre, escolha aleatória.

## PACTO: direto ao último estágio (01/12)
- Só estas 4 contas (guguboy, billygirl, CLTCasado, destruidorOO); nenhum outro bot faz isso.
- Cada conta tem 2 vezes grátis por dia, e só vale para o dono da sala: 8 idas diretas ao estágio 4 por dia no grupo.
- Ordem: a conta que tem vezes cria a sala (dona), as outras 3 entram, vai 2 vezes ao último estágio; depois a próxima
  conta cria a sala, até as 4 terminarem. Então segue as lutas normais (4 estágios) com dono fixo.
  IDs no jogo (cache do jogo no PC): guguboy 82688, billygirl 82614, CLTCasado 5882, destruidorOO 1733. Instância
  3 (imagem de seleção do jogo no cache do PC: image/map/portugal/3/ = "Tribo Piatan", estágios 1 a 4).
  Dona fixa das lutas normais: guguboy (usuário, 01/12). Nos vídeos quem criava a sala era a CLTCasado.
- Senhas da mochila das 4 contas: o usuário resolve com o Codex, direto no Fly.
  Com senha (usuário, 01/12): guguboy, CLTCasado e destruidorOO -> COM_SENHA=82688,5882,1733. billygirl não tem.
- Correio: primeiro rodar e ver os itens no painel; o usuário escolhe depois. Até lá não enviar nem vender nada, e a Tribo
  fica fora do coordenador do correio.
- Técnico: RoomSetup com flag2 = true; contador `free_boss_count` (pacote 67), conferido antes de cada ida.
  Com 0 ou sem leitura do contador, NUNCA marcar (pode cobrar). Depois de cada ida, exigir que o contador tenha baixado.
- No vídeo de 01/12 a conta dona tinha a mochila travada e o jogo pediu a senha da mochila ao marcar o último estágio.
  Conta com senha: destravar antes (secret SENHA_MOCHILA_<id> no Fly, como no correio); sem a senha, pular as idas dela.
- As vezes voltam à meia-noite (Brasília, usuário 01/12): depois dela, conferir entre as partidas; conferir também no login.

## Estágio 1 (mapa 1122): matar 20
- +1 + tridente + Max. Escolher o tiro que pega mais mobs.

## Estágio 2 (mapa 1123): Ervilha Mágica até 100%
- Rodada 1: quem joga primeiro mata o Airam roxo (+1 + Max, mirando exatamente nele); os outros três jogam
  o Dom de anjo na planta. Se ele não morrer, o próximo também bate (e o seguinte, até morrer).
- Rodada 2: quem matou o Airam joga o Dom de anjo; quem já jogou voa para a frente da planta (entre ela e os mobs),
  qualquer conta serve, para os mobs não baterem nela.
- Depois: Dom de anjo sempre que recarregar (2 turnos); recarregando, passa a vez. Quem está na frente da planta
  fica parado ali até o fim: a conta aguenta os mobs.
- 01/12: o Airam morreu no 1º tiro, não bateu na planta, e os 4 Dons de anjo (o 4º, da guguboy, na rodada 9) bastaram;
  não precisou voar. Se a planta chegar a 100%, acaba.
- Vídeo: cura de 1.426 (de 58% para 70%) por Dom de anjo; gasta 110 de energia.
- 02/12 (usuário, depois da derrota das 17:42 com as 4 contas vivas): nunca atacar os mobs, só o Airan no começo.
  Mob entre a conta e a planta pega o Dom, então o voo pousa **antes do mob** mais perto da planta, mas **não colado
  nela** (bot: 240 px da planta, no máximo a 80 px antes desse mob, nunca a menos de 100 px da planta; sem espaço, do
  outro lado). Valores a calibrar no jogo.
- 02/12, regra final do usuário: a 1ª conta acerta o Airan (até ele morrer); a conta seguinte voa para a frente da
  planta (**só ela**); depois todas só jogam o Dom de anjo até acabar a partida (recarregando, passa a vez). No bot:
  voa a primeira conta a jogar com o Airan morto e sem nenhuma conta já na frente da planta; cada conta voa no máximo
  uma vez por estágio 2.

## Estágio 3 (mapa 1124): 2 irmãos
- +1 + Max, sem tridente.
- Os dois precisam morrer na mesma rodada das 4 contas; se só um morre, ele ressuscita com pouca vida.
  Então: baixar os dois e só matar um quando as contas que ainda jogam na rodada conseguem matar o outro.
- 01/12: guguboy e destruidorOO batem no da direita, CLTCasado e billygirl no da esquerda (ordem de turno); os dois
  morreram na mesma rodada (12 e 13). O da direita cai primeiro e o da esquerda logo em seguida.
- Totem azul: a conta não muda o ângulo. Totem amarelo: menos vigor. Morre com 1 acerto de qualquer conta.
- Proposta: com o azul, calcular só a força no ângulo travado; sem tiro possível, quebrar o totem. Amarelo: ignorar.

## Estágio 4 (mapa 1126): Soolan, 2 formas
- Sempre no Soolan; ignorar mobs, totens (de vida e de explosão, este só dá um dano leve) e a Ervilha.
- À esquerda do chefe: +1 + tridente + Max. À direita dele: +1 + Max, sem tridente (usuário, 01/12). Com POW: +1 + Max + POW.
- Skill que espalha, no turno do chefe: fala "Onde poderá se esconder? Fique do meu lado!" e as 4 contas mudam de lugar.
  Depois vêm os turnos das 4 contas e, no turno seguinte do chefe, "A fúria de Piatan!" (a candidata ao hit kill).
- Perto: andar para o lado que afasta mais e atirar com o que sobrar. Longe: atacar.
- Quem anda sai do alcance ANTES de usar item (a energia do item faz falta para andar).
- Medidas do vídeo (01/12, px do jogo, aproximadas): na "fúria de Piatan" da 1ª luta, as contas mais próximas estavam a
  cerca de 345-355 px e sobreviveram. Na 3ª luta a guguboy caiu embaixo do chefe (~0 px), andou ~255 px (energia 366 -> 78)
  e atirou só com 30%; a luta acabou antes da fúria, então 255 px NÃO está provado como seguro.
- Alvo do bot: ficar a 350 px ou mais; registrar posição de cada conta e do chefe, e mortes, para achar o alcance certo.

## Dados já obtidos (offline)
- Terrenos em `lua/data/terrain/`: 1122, 1123, 1124 e 1126 (dead.png do cache local; o contorno bate com o vídeo).
  O catálogo `maps.lua` diz 1620x810 para o 1122, e o terreno tem 1600x800: conferir antes de usar.
- Dom de anjo (item 17001): energia 110, recarga 2 turnos. Comando da arma secundária no cliente:
  pacote de luta (GAME_CMD) com o byte 84 (USE_DEPUTY_WEAPON), sem argumentos. Depois dele atira-se normalmente.
  `fight.use_deputy_weapon()` criado no bot e no relay, com testes offline (não testado no jogo).

- Projétil do Dom de anjo: 64 (massa 10, peso 70, vento 240), já no catálogo. Voar: item 10016, já usado no Pintinho.

## Falta
- Códigos dos mobs, chefes e totens e a ordem dos turnos (gravação de uma partida).
- O ponto em frente da planta onde pousar (o voo do Pintinho cai 120 a 250 px antes do alvo).
- Instância (map_id da sala): 3; falta ver na partida de teste os mapas 1122, 1123, 1124 e 1126.
