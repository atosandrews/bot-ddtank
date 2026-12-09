# Motor da Olimpíadas que roda na máquina do Fly

`instances/olimpiadas.lua` é o arquivo que roda na máquina `ddbot-olimpiadas`. Ele sobrepõe o arquivo da imagem
por meio de `--file-local /app/lua/instances/olimpiadas.lua=...`.

- **Base:** o arquivo da imagem em produção (sha256 do conteúdo, sem CR, `3fc636c5…`). É a mesma versão de
  `ddbot/fly-olimpiadas/contexto`. **Não** é o `../lua/instances/olimpiadas.lua` deste repositório, que tem
  mudanças de 13/11 (`skip_when` e tiro pelas costas do chefe) que nunca subiram.
- **Mudança de 09/12:** na derrota das 08:56 (mapa 1168), o tiro de "melhor esforço" na Mesa dos Juízes saiu
  igual por 5 turnos sem tirar vida. Agora, quando um tiro sem trajetória certa não tira vida do alvo, aquele
  ângulo fica proibido naquele lugar (mapa, alvo e posição em blocos de 10 px), e a mira escolhe outro ângulo
  da lista. Se todos já falharam, a lista recomeça. Tiros com trajetória certa não mudam.
- **Teste:** `codigo/bot/internal/script/olimpiadas_esforco_test.go`. Ele reproduz a cena real, e o primeiro
  tiro sai -65/503, como no registro da derrota. A versão antiga repete o tiro e reprova o teste.
