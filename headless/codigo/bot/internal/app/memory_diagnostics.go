package app

import (
	"context"
	"log/slog"
	"os"
	"runtime"
	"runtime/debug"
	"runtime/metrics"
	"time"

	"go.uber.org/fx"
)

const memoryDiagnosticsEnv = "DD_BOT_MEMORY_DIAGNOSTICS"

func memoryDiagnosticsInterval(value string) (time.Duration, error) {
	if value == "" {
		return 0, nil
	}

	interval, err := time.ParseDuration(value)
	if err != nil || interval < time.Second || interval > time.Minute {
		return 0, &ConfigurationError{
			Field:  memoryDiagnosticsEnv,
			Reason: "must be a duration between 1s and 1m",
		}
	}

	return interval, nil
}

// registerMemoryDiagnostics is invoked only by ddbot serve. It does not change
// runtime memory limits, GC settings, listeners, or the logger configuration.
func registerMemoryDiagnostics(lifecycle fx.Lifecycle, logger *slog.Logger) error {
	interval, err := memoryDiagnosticsInterval(os.Getenv(memoryDiagnosticsEnv))
	if err != nil {
		return err
	}
	if interval == 0 {
		return nil
	}

	var cancel context.CancelFunc
	var done chan struct{}
	lifecycle.Append(fx.Hook{
		OnStart: func(context.Context) error {
			// The Fx startup context expires after startup; the worker lives until
			// its own lifecycle stop hook cancels this context.
			var ctx context.Context
			ctx, cancel = context.WithCancel(context.Background())
			done = make(chan struct{})
			go func() {
				defer close(done)
				runMemoryDiagnostics(ctx, interval, logger)
			}()
			return nil
		},
		OnStop: func(ctx context.Context) error {
			cancel()
			select {
			case <-done:
				return nil
			case <-ctx.Done():
				return ctx.Err()
			}
		},
	})
	return nil
}

func runMemoryDiagnostics(ctx context.Context, interval time.Duration, logger *slog.Logger) {
	ticker := time.NewTicker(interval)
	defer ticker.Stop()
	observeMemoryDiagnostics(ctx, ticker.C, logger)
}

func observeMemoryDiagnostics(ctx context.Context, ticks <-chan time.Time, logger *slog.Logger) {
	for {
		select {
		case <-ctx.Done():
			return
		case <-ticks:
			if ctx.Err() != nil {
				return
			}
			logMemoryDiagnostics(ctx, logger)
		}
	}
}

func logMemoryDiagnostics(ctx context.Context, logger *slog.Logger) {
	var memory runtime.MemStats
	runtime.ReadMemStats(&memory)
	samples := [...]metrics.Sample{
		{Name: "/gc/heap/live:bytes"},
		{Name: "/cpu/classes/gc/total:cpu-seconds"},
		{Name: "/cpu/classes/total:cpu-seconds"},
	}
	metrics.Read(samples[:])

	// All fields are fixed-size numeric runtime counters. The existing JSON
	// logger writes one bounded line to stderr, without account or payload data.
	logger.LogAttrs(ctx, slog.LevelInfo, "bot_memory",
		slog.Uint64("HeapAlloc", memory.HeapAlloc),
		slog.Uint64("HeapLive", samples[0].Value.Uint64()),
		slog.Uint64("HeapInuse", memory.HeapInuse),
		slog.Uint64("HeapSys", memory.HeapSys),
		slog.Uint64("HeapReleased", memory.HeapReleased),
		slog.Uint64("Sys", memory.Sys),
		slog.Uint64("NextGC", memory.NextGC),
		slog.Uint64("NumGC", uint64(memory.NumGC)),
		slog.Uint64("TotalAlloc", memory.TotalAlloc),
		slog.Float64("GCCPUFraction", memory.GCCPUFraction),
		slog.Float64("GCCPUSeconds", samples[1].Value.Float64()),
		slog.Float64("TotalCPUSeconds", samples[2].Value.Float64()),
		slog.Int("Goroutines", runtime.NumGoroutine()),
		slog.Int64("MemoryLimit", debug.SetMemoryLimit(-1)),
	)
}
