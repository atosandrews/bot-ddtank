# O que está rodando de verdade (retrato da produção)

Esta pasta é a **fonte única** do que roda nos bots. Ela vale mais do que qualquer outra cópia: as pastas antigas
do repositório, `C:\Users\ATOS I\ddbot` e as pastas de trabalho do Codex em `Documents\Codex\...\work`.

- `imagens.json`: a imagem (com digest) de cada app do Fly.
- `<app>/...`: cada arquivo sobreposto na máquina (`machine update --file-local`), no mesmo caminho de dentro
  da máquina. Por exemplo, `ddbot-olimpiadas/app/lua/instances/olimpiadas.lua`.
- `pc/`: scripts do PC que não tinham cópia no repositório (vigia e painéis).
- **Fora daqui:** cookies, sessões e senhas. Eles ficam em `/data` nas máquinas ou em arquivos locais e nunca
  entram no git.

## Rotina para não rodar versão velha

1. Depois de qualquer mudança nos bots, feita por Claude ou pelo Codex, rode
   `python headless\producao\conferir.py`.
2. Se ele mostrar diferenças, rode `python headless\producao\conferir.py --salvar` e faça o commit.
3. Para mudar um bot, parta **desta pasta**, e não de cópias antigas. Depois de subir, rode o passo 1 de novo.

Retrato tirado em 09/12/2026, após a manutenção do IP novo (40.160.19.110) e a correção da Olimpíadas.
