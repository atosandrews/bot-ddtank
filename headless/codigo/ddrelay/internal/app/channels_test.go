package app

import (
	"context"
	"io"
	"log/slog"
	"testing"
	"time"
)

func canaisDeTeste(t *testing.T) (*channels, *time.Time) {
	t.Helper()
	relogio := time.Date(2026, 12, 3, 1, 0, 0, 0, time.UTC)
	c := newChannels(context.Background(), []string{"s:1503", "s:1505", "s:1407", "s:1401"}, 3, time.Minute, 30*time.Minute,
		slog.New(slog.NewTextHandler(io.Discard, nil)))
	c.now = func() time.Time { return relogio }
	return c, &relogio
}

// 3 quedas rápidas seguidas: troca de canal e fecha as sessões abertas (o contexto antigo é cancelado).
func TestCanalTrocaDepoisDeTresQuedasRapidas(t *testing.T) {
	c, relogio := canaisDeTeste(t)
	_, gen, antigo := c.current()
	for i := 0; i < 2; i++ {
		inicio := *relogio
		*relogio = relogio.Add(15 * time.Second)
		c.ended(gen, inicio)
	}
	if u, _, _ := c.current(); u != "s:1503" {
		t.Fatalf("trocou cedo: %s", u)
	}
	inicio := *relogio
	*relogio = relogio.Add(15 * time.Second)
	c.ended(gen, inicio)
	u, novaGen, _ := c.current()
	if u != "s:1505" || novaGen == gen {
		t.Fatalf("canal = %s, geração %d", u, novaGen)
	}
	if antigo.Err() == nil {
		t.Fatal("as sessões do canal antigo deviam fechar")
	}
}

// Sessão que dura mais que a janela zera as quedas; quedas de geração antiga não contam.
func TestCanalSessaoLongaOuAntigaNaoConta(t *testing.T) {
	c, relogio := canaisDeTeste(t)
	_, gen, _ := c.current()
	inicio := *relogio
	*relogio = relogio.Add(10 * time.Second)
	c.ended(gen, inicio)
	c.ended(gen, inicio)
	c.ended(gen, relogio.Add(-2*time.Minute)) // durou 2 min: canal bom
	c.ended(gen, inicio)
	c.ended(gen, inicio)
	if u, _, _ := c.current(); u != "s:1503" {
		t.Fatalf("trocou com sessão estável no meio: %s", u)
	}
	for i := 0; i < 5; i++ {
		c.ended(gen+7, inicio)
	}
	if u, _, _ := c.current(); u != "s:1503" {
		t.Fatalf("contou queda de outra geração: %s", u)
	}
}

// Passou por todos sem nenhuma sessão estável: fica no último por 30 min antes de girar de novo.
func TestCanalTodosFalharamEspera(t *testing.T) {
	c, relogio := canaisDeTeste(t)
	cair := func(n int) {
		for i := 0; i < n; i++ {
			_, gen, _ := c.current()
			inicio := *relogio
			*relogio = relogio.Add(15 * time.Second)
			c.ended(gen, inicio)
		}
	}
	cair(9) // 1503 -> 1505 -> 1407 -> 1401
	if u, _, _ := c.current(); u != "s:1401" {
		t.Fatalf("canal = %s", u)
	}
	cair(6)
	if u, _, _ := c.current(); u != "s:1401" {
		t.Fatalf("girou antes do descanso: %s", u)
	}
	*relogio = relogio.Add(31 * time.Minute)
	cair(3)
	if u, _, _ := c.current(); u != "s:1503" {
		t.Fatalf("depois do descanso devia voltar ao primeiro: %s", u)
	}
}

// Canal que estabiliza zera tudo: as próximas quedas começam a contar de novo do zero.
func TestCanalEstavelZera(t *testing.T) {
	c, relogio := canaisDeTeste(t)
	_, gen, _ := c.current()
	inicio := *relogio
	*relogio = relogio.Add(10 * time.Second)
	c.ended(gen, inicio)
	c.ended(gen, inicio)
	c.stable(gen)
	c.ended(gen, inicio)
	c.ended(gen, inicio)
	if u, _, _ := c.current(); u != "s:1503" {
		t.Fatalf("canal = %s", u)
	}
}
