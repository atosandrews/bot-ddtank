# Tribo Piatan | Latência e intervalo de entrada

12 de dezembro de 2026 · ddbot-tribo-piatan

## Ping até o endereço das partidas

Ashburn (iad) teve a menor mediana. Cada região usou uma máquina temporária do Fly com 2 CPUs compartilhadas e 512 MB. Foram cinco pings ICMP por região, sem login e sem IP exclusivo. O resultado mede a rede até o endereço configurado do canal 2. A resposta do jogo durante uma luta pode ser diferente.

| Região | Cinco amostras (ms) | Mediana (ms) | Perda |
|---|---|---:|---:|
| Ashburn (iad) | 2,687 · 2,608 · 2,551 · 2,523 · 2,487 | 2,551 | 0% |
| San José (sjc) | 67,324 · 67,341 · 67,371 · 67,401 · 67,222 | 67,341 | 0% |
| Londres (lhr) | 82,181 · 82,146 · 82,122 · 82,338 · 82,181 | 82,181 | 0% |
| Frankfurt (fra) | 88,003 · 87,801 · 87,724 · 87,698 · 87,966 | 87,801 | 0% |
| Tóquio (nrt) | 178,966 · 178,808 · 178,909 · 178,783 · 178,876 | 178,876 | 0% |
| Singapura (sin) | 253,894 · 253,733 · 253,731 · 253,794 · 253,803 | 253,794 | 0% |

As seis máquinas foram removidas. A conferência final no Fly encontrou zero máquinas, volumes, IPs e segredos no app. O Fly pode cobrar os segundos usados pelos testes.

## Intervalo entre os logins

O iniciador aguarda a confirmação da conta anterior e um mínimo de 20 segundos entre inícios. Um login lento desloca os seguintes. Se houver recusa, queda ou cancelamento, a fila para. Não há espera adicional após a última conta.

| Conta | Início simulado, com relógio real |
|---|---:|
| 1 | 0,00000 s |
| 2 | 20,00027 s |
| 3 | 40,00054 s |
| 4 | 60,00080 s |

Os 13 testes do iniciador passaram no Linux sem rede, incluindo quatro novos casos. Uma simulação independente usou o código atualizado das quatro contas no contêiner local com as conexões substituídas por processos falsos.

O código e o manifesto foram atualizados localmente. A imagem anterior permaneceu intacta. O arquivo fly-iad-preflight.toml foi validado com flyctl config validate --strict. Durante essas medições não houve publicação do bot, conexão de conta ou partida. A autenticação para uma execução real continua pendente.

## Simulação em Ashburn

Teste de 12/12/2026 no app ddbot-tribo-piatan.

Uma máquina temporária rodou a lógica de espera do iniciador com quatro contas fictícias, sem cliente do jogo, cookies ou senhas. O Fly confirmou a região iad, duas CPUs compartilhadas e 512 MB de RAM. A máquina usou armazenamento temporário.

| Conta simulada | Início | Intervalo anterior |
|---|---:|---:|
| 1 | 0,0000 s | — |
| 2 | 20,0003 s | 20,0003 s |
| 3 | 40,0005 s | 20,0002 s |
| 4 | 60,0007 s | 20,0002 s |

A verificação dos 24 arquivos ocorreu localmente no contêiner sem rede. No Fly, a simulação mediu a espera pelo relógio real com confirmação imediata. O login, o consumo em partidas e a operação contínua permanecem sem teste nessa região.

Após a remoção da máquina, o inventário do Fly indicou zero máquinas, volumes, endereços IP reservados e segredos. O Fly pode cobrar o tempo do teste.

## Escopo e reprodução

São Paulo (gru) recusou novos recursos. A validação de infraestrutura seguiu em Ashburn (iad).
O arquivo `fly-iad-preflight.toml` registra o perfil de validação da imagem local. A imagem não faz parte deste diretório. O teste temporário de intervalo usou somente o script `iad-intervalo.py`, sem volume ou IP exclusivo.

Para repetir a simulação em Linux com quatro processos fictícios, use um dos comandos abaixo nesta pasta. A segunda opção leva cerca de um minuto.

```sh
FLY_REGION=iad LOCAL_DRYRUN=1 python3 -I iad-intervalo.py
FLY_REGION=iad python3 -I iad-intervalo.py
```

Para conferir a sintaxe da configuração sem publicar nada, execute `flyctl config validate --strict --config fly-iad-preflight.toml`.

Os testes individuais de conexão feitos no computador ocorreram separadamente. Cada sessão foi encerrada sem iniciar partida. O teste no Fly não verificou a autenticação do grupo.

## Aba inicial do navegador

O experimento local preservou a última aba em branco com a janela visível. Em modo sem janela, o navegador continua descartando a aba inicial. O arquivo `browser/aba-inicial.patch` registra a mudança isolada sobre `headless/codigo/run/browser_proxy.py` de `feature/ajusta-bot-cf` no commit `959a479`. A alteração ficou na cópia de teste.

Para repetir os dois testes com páginas falsas, use um ambiente Python com Playwright. Defina `PROBE_BROWSER_SOURCE` com o caminho da cópia corrigida e execute `python -I -B browser/verificar_aba_inicial.py` nesta pasta. Os testes dispensam navegador e conexão com o jogo.
