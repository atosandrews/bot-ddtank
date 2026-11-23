package script

import (
	"strings"
	"testing"

	lua "github.com/yuin/gopher-lua"
)

func estadoCorreio(t *testing.T, L *lua.LState) string {
	t.Helper()
	if err := L.DoString(`__e = correio_estado()`); err != nil {
		t.Fatal(err)
	}
	return L.GetGlobal("__e").String()
}

// 22/11 às 22h: o jogo ignorou as cartas de 6 contas e o correio desistiu em 24 s (0 enviados).
// Agora espera e tenta de novo; quando o jogo volta a aceitar, manda tudo.
func TestCorreioEnvioIgnoradoUmTempo(t *testing.T) {
	m := carregarMochila(t)
	m.ignorarEnviosAte = 150 // 2,5 min ignorando as cartas
	L := rodarCorreio(t, m, `correio_iniciar({simular = false})`)
	defer L.Close()
	status := statusCorreio(t, L)
	if fase := L.GetField(L.GetGlobal("C"), "fase").String(); fase != "concluido" {
		t.Fatalf("fase = %s\n%s", fase, status)
	}
	if m.ignorados == 0 || len(m.enviados) == 0 {
		t.Fatalf("ignorados=%d enviados=%d", m.ignorados, len(m.enviados))
	}
	if e := estadoCorreio(t, L); !strings.Contains(e, "sobrou=0") {
		t.Fatalf("sobrou item da lista: %s\n%s", e, status)
	}
	if strings.Contains(status, "ficou na mochila") {
		t.Fatalf("relatório diz que ficou item:\n%s", status)
	}
	t.Logf("ignorou %d cartas, depois mandou %d", m.ignorados, len(m.enviados))
}

// Se o jogo nunca aceitar, para com erro depois de 5 min sem progresso e o relatório lista o que ficou.
func TestCorreioEnvioSempreIgnoradoRelataSobra(t *testing.T) {
	m := carregarMochila(t)
	m.ignorarEnviosAte = -1
	L := rodarCorreio(t, m, `correio_iniciar({simular = false})`)
	defer L.Close()
	status := statusCorreio(t, L)
	if fase := L.GetField(L.GetGlobal("C"), "fase").String(); fase != "erro" {
		t.Fatalf("fase = %s\n%s", fase, status)
	}
	if !strings.Contains(status, "sem progresso por 5 min") || !strings.Contains(status, "ficou na mochila: ") {
		t.Fatalf("relatório sem motivo ou sem a sobra:\n%s", status)
	}
	if e := estadoCorreio(t, L); strings.Contains(e, "sobrou=0") {
		t.Fatalf("estado devia contar a sobra: %s", e)
	}
	// Não pode martelar o jogo: com a espera crescente, poucas tentativas em 5 min.
	if m.ignorados > 20 {
		t.Fatalf("tentou %d vezes em 5 min", m.ignorados)
	}
}
