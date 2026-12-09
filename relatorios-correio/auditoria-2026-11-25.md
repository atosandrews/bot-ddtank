# Auditoria do correio — limpeza de 25/11/2026 (22h)

Auditoria **só de leitura**, feita às 23:15–23:25 de 25/11 (horário de Brasília). Não parei, reiniciei nem liberei máquinas, não rodei o correio e não mexi em código, secrets nem configurações. Só usei `flyctl logs`, `cat`/`tar` dos relatórios e das fotos, `correio_estado()` (leitura) e `sh /data/auditoria/foto.sh`.

- **Foto base:** `/data/auditoria/2026-11-24_2258/` (24/11 22:58), em ddbot-formigueiro e ddbot-pintinho.
- **Foto nova:** `/data/auditoria/2026-11-25_2318/` (25/11 23:18), criada agora nos dois apps. Antes da foto, `correio_estado()` mostrava todas as contas em `parado` ou `erro`, então nenhuma estava no meio do correio.
- **ddbot-olimpiadas:** a máquina `837ddda792ed18` está **parada** desde 24/11 19:10 UTC. Só registrei.
- **Fórmula:** ganho estimado = (mochila nova − mochila base) + enviado + vendido − retirado do Caldeirão. Ele é comparado com os drops do painel, calculados como (base+ultimo) da foto nova − (base+ultimo) da foto base. Ficam de fora o ouro e os itens que não aparecem nem nos relatórios nem nos drops do painel. Isso deixa de fora os equipamentos e os itens Limitados.
- O script e as saídas brutas, item por item, estão em `relatorios-correio/auditoria-2026-11-25-dados/`: `audit.py`, `audit-2318.txt`, `res-2026-11-25_2318.json` e `correio-log-2315.txt`.

## Resultado em uma frase

**A limpeza de 25/11 NÃO fechou 100%**: 109945 (fakeddt1) ficou com 151–158 Pedra de Dragão Verde nv1 na mochila, e 80711 (Guestf95c4) não mandou nada. **Mas não houve perda de recursos**: em nenhuma das 7 contas falta item em relação ao que o painel registrou como drop. Todas as diferenças são ≥ 0.

## Coordenador (ddbot-correio)

`flyctl logs -a ddbot-correio --no-tail`, cópia salva em `auditoria-2026-11-25-dados/correio-log-2315.txt`. O log só guarda 100 linhas, e o **começo da rodada (linha do modo) já tinha saído do buffer**.

- **Modo fila, Pintinho primeiro:** é *inferido*, não visto no log. Os relatórios do Pintinho terminam às 22:03, 22:06 e 22:10, antes dos do Formigueiro (22:15–22:18). Pelos marcos, o Pintinho ficou sem partidas de 22:00 a 22:21 e o Formigueiro de 21:57 a 22:28.
- **Pintinho:** as 3 contas terminaram em `concluido` (14065 às 22:03, 116432 às 22:06, 116433 às 22:10).
- **Formigueiro:** 80728 terminou em `concluido` às 22:15 e 13719 às 22:18. **109945 e 80711 terminaram em `erro`** (22:16 e 22:18, "sem progresso por 5 min").
- **Nova tentativa 1:**
  - 109945 às 22:48, `erro` às 22:55: mandou 13 dos 14 itens e travou em "mandar Pedra de Dragão Verde nível 1".
  - 80711 às 22:55, `erro` às 23:01: não mandou nada; travou em Baú Mágico Vermelho e depois em Baú Mágico Azul.
- **23:01:33:** "voltou a farmar (4 contas)" e "nova tentativa 2/4 em 30 min: formigueiro 109945, formigueiro 80711". A tentativa 2 cai por volta de 23:31, **depois desta foto**, e o resultado dela não entra nesta auditoria.

## Tabela por conta

Período: 24/11 22:58 → 25/11 23:18. "Ficou" é o total dos itens acompanhados que está na mochila na foto nova (inclui drops que caíram depois da limpeza). "Dif." é ganho estimado − drops do painel. "rcb" é o que veio do correio.

| Conta | App | Partidas (painel) | Ganho estimado | Drops do painel | Enviado | Vendido | Ficou na mochila | Dif. | Dif. sem o "recebido do correio" | Fim da limpeza |
|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---|
| 80728 xNoob_Troublex | formigueiro | 539 | 2381 | 2232 | 2344 | 92 | 146 | +149 | −1 (Besouro, ver nota) | concluido 22:15 |
| 13719 eliseu | formigueiro | 539 | 2321 | 2274 | 2334 | 87 | 325 | +47 | 0 | concluido 22:18 |
| 109945 fakeddt1 | formigueiro | 539 | 2237 | 2232 | 2039 | 88 | 207 (158 Dragão Verde nv1) | +5 | +5 | **erro** (2 tentativas) |
| 80711 Guestf95c4 | formigueiro | 539 | 2284 | 2282 | **0** | 84 | **2355** | +2 | +2 | **erro** (2 tentativas) |
| 14065 Srmaniaco | pintinho | 176 | 1990 | 1979 | 1898 | 19 | 644* | +11 | +1 | concluido 22:03 |
| 116432 atos1 | pintinho | 177 | 2018 | 2015 | 1950 | 19 | 79 | +3 | +1 | concluido 22:06 |
| 116433 atos2 | pintinho | 177 | 1982 | 1979 | 1955 | 15 | 69 | +3 | +1 | concluido 22:10 |

\* No Srmaniaco, a maior parte do que ficou são pedras nv2 (≈490). Elas já estavam na base e ficaram porque **não estão na lista de envio dele**. Os relatórios dele de 24/11 e 25/11 não as mandam.

Nota sobre o 80728: o "Besouro x1 recebido do correio" é o mesmo "Besouro x1 retirado do Caldeirão" e foi enviado. Por isso a coluna sem o "recebido do correio" dá −1 sem ser perda.

## Problemas encontrados (com evidência)

### 1. 80711 (Guestf95c4) não mandou nada à Coppelia — CONFIRMADO
- `ddbot-formigueiro:/data/correio-relatorios/2026-11-25/80711.txt`, bloco das 22:18:44: `vendidos=82 enviados=0`, com 4 avisos "sem confirmação: mandar Baú de Cartão da Rainha do Formigueiro".
- O mesmo arquivo, bloco das 23:01:32: `vendidos=2 enviados=0`, com 3 avisos sobre o Baú Mágico Vermelho e 2 sobre o Azul.
- Foto nova: estão na mochila 433 Rainha, 445 Vermelho, 399 Azul, 189 Dragão Verde nv1, 170 Suzaku nv1, 184 Tartaruga nv1, 166 Tigre nv1, 57 fortalecimento nv1, 43 fortalecimento nv2, 2 Super Pérola de atributo – Dano e 4 Poção de EXP nv2. São **itens da lista de envio que ficaram na mochila**.
- Não é perda: cada item fecha com o painel (diferenças de +1 em Tigre Branco nv2 e em Algemas). Mas é a **2ª noite seguida** em que essa conta trava no envio de baús. O relatório de 24/11 de 80711 é o menor da pasta (2,5 KB).

### 2. 109945 (fakeddt1) não fechou: Dragão Verde nv1 não saiu — CONFIRMADO
- Bloco das 22:16:12 de `.../2026-11-25/109945.txt`: `enviados=0`, travado em "mandar Baú de Cartão da Rainha do Formigueiro".
- Bloco das 22:55:32 (tentativa 1): 13 itens enviados (Rainha 426, Vermelho 503, Azul 344 e todas as pedras), mas `ficou na mochila: Pedra de Dragão Verde nível 1 x151`, com 8 avisos "sem confirmação".
- Foto nova: 158 Dragão Verde nv1 (as 151 de antes mais 7 que caíram depois). O ganho é 152 e o painel diz 152 (dif. 0).
- A tentativa 1 mandou a Rainha 426, e a mochila da base mais os drops batem com 426 enviadas e 7 na mochila. Isso indica que os comandos "sem confirmação" da 1ª passada **não chegaram a enviar nada**: não há envio fantasma nem item sumido.

### 3. Envios "sem confirmação" não causaram sumiço — CONFIRMADO
- Em todas as contas, nenhum item tem diferença negativa (ganho < drops). Nenhum item que o painel diz que caiu está faltando entre mochila, enviado e vendido.

### 4. "Recebido do correio" explica quase todo o excedente sobre o painel — CONFIRMADO no número, causa SUPOSTA
- No 80728 são 91 cartas e 150 itens; no 13719, 32 cartas e 47 itens. Em todos os itens, a dif. é igual ao que foi recebido do correio (ex.: 80728 Suzaku nv1: dif. +24 = rcb 24; Vermelho: +22 = rcb 22).
- Suposição: são drops que foram para o correio com a mochila cheia, ou recompensas que chegam por carta, e o painel não os conta. Não é perda; é contagem a menos no painel.
- No 80728, o relatório termina com `aviso: lista de cartas indisponível: request_failed`. Na foto nova a conta está com `cartas=0 anexos=0`, então não ficou carta com anexo para trás.

### 5. Pequenas sobras de +1 a +4 sem "recebido do correio" — SUPOSIÇÃO: contagem atrasada do painel
- 109945: Baú Vermelho +4 e Suzaku nv2 +1. 80711: Tigre Branco nv2 +1 e Pérola de ataque Algemas +1. 14065, 116432 e 116433: +1 cada (Tartaruga nv2, Tigre nv2 e Nv2 Porção de Prática / fortalecimento nv4, que são justamente os itens recebidos por carta).
- Sempre positivas: há mais item na mochila do que o painel contou. Vai na mesma linha de `recuperacoes.jsonl` e das coletas não confirmadas. Não é vazamento.

### 6. Itens chegando na mochila logo depois do envio (o caso do atos2 em 24/11) — NÃO SE REPETIU COMO PERDA; o momento exato é INCONCLUSIVO
- Os 13 Baú Pintinho com Casca e os 11 Galinha Gorda que sobraram no atos2 ontem **foram enviados hoje**. Estão na base (13 e 11) e o cálculo fecha: Pintinho com ganho 404 contra painel 404, Galinha com 241 contra 241. Nada se perdeu.
- Hoje, nenhuma conta do Pintinho terminou com "ficou na mochila" de item da lista. O que está na mochila na foto nova é **drop posterior à limpeza**:
  - Srmaniaco: o contador `ultimo` zerou no reinício das 22:11:55 (watchdog `restart reason=confirmation_missing`, em `vigia-eventos.jsonl`). As 7 partidas desde então deram 45 Ovos, 31 Pintinho e 8 Galo, que é **exatamente** o que está na mochila (45, 31 e 8).
  - atos1 e atos2: o `ultimo` zerou de novo por volta das 23:12 (1 partida). Por isso não dá para separar o que caiu nos minutos logo depois do envio (22:06/22:10) do que caiu nas partidas 472–476 (22:21–22:52). Mesmo assim, todos os itens batem com o painel (dif. 0).
- O Srmaniaco recebeu 8 Ovos por carta durante a limpeza e os reenviou (`recebido do correio: ... Ovos Podres Burrinhos x8`, enviado x8). É o mesmo padrão de "chegou depois", só que tratado dentro da própria limpeza.

### 7. Contas com as mesmas partidas e ganho diferente — OBSERVAÇÃO, não vazamento
- **Formigueiro (539 partidas cada):** o ganho total vai de 2237 a 2381. Na Rainha, a faixa é 418–465; no Azul, 340–409; no Vermelho, 379–501. É variação de sorte, e o painel confirma cada número.
- **Pintinho (176/177 partidas):** atos2 tirou **100 pílulas do espírito de luta**, contra 206 do Srmaniaco e 221 do atos1. O painel também conta 100, então não é perda no correio. Já é a 3ª noite com atos2 abaixo dos outros (23/11: 142 contra 188/166). Vale checar se é limite diário ou alguma regra do jogo para essa conta.

### 8. Outros registros
- O ddbot-pintinho reiniciou às 22:11:55 (watchdog, `confirmation_missing`), logo depois do fim da limpeza, e a máquina aparece atualizada às 01:11:57Z. A do ddbot-formigueiro aparece atualizada às 01:24:58Z (22:24 local), mas o `correio_estado` de 109945 e 80711 seguiu em `erro`.
- O ddbot-olimpiadas está parado (stopped desde 24/11).
- 117364 (atos3, banida): o painel segue com os contadores congelados (230+28). Não há mochila nem relatório para ela hoje.

## O que é inspeção confirmada e o que é suposição

| Afirmação | Status |
|---|---|
| Nenhum item sumiu entre as fotos, em nenhuma conta (todas as dif. ≥ 0) | Confirmado: cálculo item a item sobre mochilas, relatórios e painel |
| 80711 mandou 0 itens; 109945 deixou Dragão Verde nv1 | Confirmado: relatórios, log do coordenador e foto nova |
| Os comandos "sem confirmação" da 1ª passada do 109945 não enviaram nada | Confirmado pela conta (mochila e drops batem com o envio da 2ª passada) |
| Os itens "enviados" chegaram de fato à Coppelia | **Não verificado**: não abri a caixa da Coppelia. A mochila só mostra que os itens saíram e que a saída bate com o relatório |
| Modo fila com Pintinho primeiro | Inferido pelos horários; a linha do modo saiu do log |
| O excedente "recebido do correio" vem de drops que caíram no correio | Suposição |
| As sobras de +1 a +4 vêm de atraso na contagem do painel | Suposição |
| atos2 tira menos pílulas por regra do jogo | Suposição; a diferença é real e o painel concorda |
| Resultado da tentativa 2 (≈23:31) de 109945 e 80711 | Fora desta auditoria |

## Conclusão
- **A limpeza de 25/11 fechou 100%?** **Não.** Fechou em 5 de 7 contas. 80711 ficou com tudo na mochila (≈2350 itens da lista) e 109945 com 158 Dragão Verde nv1. Ainda restam as tentativas 2 a 4.
- **Houve perda de recursos?** **Não foi encontrada nenhuma.** Todo drop registrado pelo painel está na mochila, foi enviado ou foi vendido, em todas as contas e em todos os itens acompanhados.
