package app

import (
	"context"
	"log/slog"
	"sync"
	"time"
)

// Troca de canal (pedido do usuário, 03/12). Em 02/12 duas contas da Olimpíadas entravam no site e o servidor
// do jogo derrubava a conexão ~15 s depois ("read: connection timed out") no canal 2, por mais de 20 minutos.
// Com vários canais configurados (relay.upstreams), várias sessões seguidas que caem logo depois de conectar
// fazem o relay passar ao próximo canal. Todas as sessões abertas são fechadas: as 4 contas do grupo se
// reconectam juntas no canal novo (sala só junta contas do mesmo canal). Depois de tentar todos os canais sem
// nenhuma sessão estável, fica no último por "rest" antes de girar de novo.
type channels struct {
	mu        sync.Mutex
	list      []string
	index     int
	threshold int           // quedas rápidas seguidas que trocam o canal
	window    time.Duration // sessão que dura isto é estável
	rest      time.Duration // depois de passar por todos sem sucesso
	failures  int
	switches  int
	exhausted time.Time
	gen       uint64
	parent    context.Context
	ctx       context.Context
	cancel    context.CancelFunc
	now       func() time.Time
	logger    *slog.Logger
}

func newChannels(parent context.Context, list []string, threshold int, window, rest time.Duration, logger *slog.Logger) *channels {
	ctx, cancel := context.WithCancel(parent)
	return &channels{parent: parent, list: list, threshold: threshold, window: window, rest: rest, ctx: ctx, cancel: cancel,
		now: time.Now, logger: logger}
}

// current: canal da próxima sessão, a geração e o contexto que fecha a sessão quando o canal trocar.
func (c *channels) current() (string, uint64, context.Context) {
	c.mu.Lock()
	defer c.mu.Unlock()
	return c.list[c.index], c.gen, c.ctx
}

// stable: uma sessão desta geração passou da janela; o canal funciona.
func (c *channels) stable(gen uint64) {
	c.mu.Lock()
	defer c.mu.Unlock()
	if gen == c.gen {
		c.failures, c.switches = 0, 0
		c.exhausted = time.Time{}
	}
}

// ended: uma sessão desta geração terminou (ou nem conectou). Rápida demais conta como queda.
func (c *channels) ended(gen uint64, started time.Time) {
	c.mu.Lock()
	defer c.mu.Unlock()
	if gen != c.gen || len(c.list) < 2 {
		return
	}
	if c.now().Sub(started) >= c.window {
		c.failures = 0
		return
	}
	c.failures++
	if c.failures < c.threshold {
		return
	}
	if c.switches >= len(c.list)-1 {
		if c.exhausted.IsZero() {
			c.exhausted = c.now()
			c.logger.Warn("relay channels all failed; staying", "upstream", c.list[c.index])
			return
		}
		if c.now().Sub(c.exhausted) < c.rest {
			return
		}
		c.switches, c.exhausted = 0, time.Time{}
	}
	from := c.list[c.index]
	c.index = (c.index + 1) % len(c.list)
	c.switches++
	c.failures = 0
	c.gen++
	c.cancel()
	c.ctx, c.cancel = context.WithCancel(c.parent)
	c.logger.Warn("relay channel switched", "from", from, "to", c.list[c.index], "quick_failures", c.threshold)
}
