package app

import (
	"bytes"
	"context"
	"encoding/json"
	"errors"
	"log/slog"
	"runtime/metrics"
	"strings"
	"testing"
	"time"

	"go.uber.org/fx"
)

func TestMemoryDiagnosticsInterval(t *testing.T) {
	for _, test := range []struct {
		name     string
		value    string
		interval time.Duration
		invalid  bool
	}{
		{name: "disabled by default"},
		{name: "ten seconds", value: "10s", interval: 10 * time.Second},
		{name: "minimum", value: "1s", interval: time.Second},
		{name: "maximum", value: "1m", interval: time.Minute},
		{name: "zero", value: "0", invalid: true},
		{name: "negative", value: "-10s", invalid: true},
		{name: "too frequent", value: "999ms", invalid: true},
		{name: "too slow", value: "61s", invalid: true},
		{name: "invalid", value: "private-account-data", invalid: true},
	} {
		t.Run(test.name, func(t *testing.T) {
			interval, err := memoryDiagnosticsInterval(test.value)
			if test.invalid {
				var configError *ConfigurationError
				if !errors.As(err, &configError) || configError.Field != memoryDiagnosticsEnv {
					t.Fatalf("error = %v, want diagnostics configuration error", err)
				}
				if strings.Contains(err.Error(), test.value) {
					t.Fatalf("configuration error exposed the environment value: %s", err)
				}
				return
			}
			if err != nil || interval != test.interval {
				t.Fatalf("interval, error = %v, %v; want %v, nil", interval, err, test.interval)
			}
		})
	}
}

type memoryDiagnosticsLifecycle struct{ hooks []fx.Hook }

func (l *memoryDiagnosticsLifecycle) Append(hook fx.Hook) { l.hooks = append(l.hooks, hook) }

func TestRegisterMemoryDiagnosticsDisabledAndInvalid(t *testing.T) {
	for _, value := range []string{"", "-10s", "sensitive value"} {
		t.Run(value, func(t *testing.T) {
			t.Setenv(memoryDiagnosticsEnv, value)
			lifecycle := &memoryDiagnosticsLifecycle{}
			var output bytes.Buffer
			err := registerMemoryDiagnostics(lifecycle, slog.New(slog.NewJSONHandler(&output, nil)))
			if (err != nil) != (value != "") {
				t.Fatalf("error = %v for value %q", err, value)
			}
			if len(lifecycle.hooks) != 0 || output.Len() != 0 {
				t.Fatal("disabled or invalid diagnostics installed a hook or wrote output")
			}
		})
	}
}

func TestMemoryDiagnosticsLifecycleStopsWithoutWaitingForTick(t *testing.T) {
	t.Setenv(memoryDiagnosticsEnv, "10s")
	lifecycle := &memoryDiagnosticsLifecycle{}
	var output bytes.Buffer
	if err := registerMemoryDiagnostics(lifecycle, slog.New(slog.NewJSONHandler(&output, nil))); err != nil {
		t.Fatal(err)
	}
	if len(lifecycle.hooks) != 1 {
		t.Fatalf("hooks = %d, want one", len(lifecycle.hooks))
	}

	startup, cancelStartup := context.WithCancel(context.Background())
	if err := lifecycle.hooks[0].OnStart(startup); err != nil {
		t.Fatal(err)
	}
	cancelStartup()
	shutdown, cancelShutdown := context.WithTimeout(context.Background(), time.Second)
	defer cancelShutdown()
	if err := lifecycle.hooks[0].OnStop(shutdown); err != nil {
		t.Fatalf("stop did not cancel and join the worker: %v", err)
	}
	if output.Len() != 0 {
		t.Fatalf("unexpected output before the first tick: %s", output.String())
	}
}

func TestMemoryDiagnosticsTickWritesBoundedRuntimeJSONAndCancels(t *testing.T) {
	before := memoryDiagnosticsGCSettings()
	ticks := make(chan time.Time)
	output := make(chan []byte, 1)
	logger := slog.New(slog.NewJSONHandler(memoryDiagnosticsWriter{output: output}, nil))
	ctx, cancel := context.WithCancel(context.Background())
	defer cancel()
	done := make(chan struct{})
	go func() {
		defer close(done)
		observeMemoryDiagnostics(ctx, ticks, logger)
	}()

	select {
	case ticks <- time.Time{}:
	case <-time.After(time.Second):
		t.Fatal("worker did not receive a tick")
	}
	var line []byte
	select {
	case line = <-output:
	case <-time.After(time.Second):
		t.Fatal("worker did not emit a sample")
	}
	cancel()
	select {
	case <-done:
	case <-time.After(time.Second):
		t.Fatal("worker did not exit when canceled")
	}

	if len(line) > 1024 || bytes.Count(line, []byte("\n")) != 1 || line[len(line)-1] != '\n' {
		t.Fatalf("sample is not one bounded JSON line: %q", line)
	}
	var sample map[string]json.RawMessage
	if err := json.Unmarshal(line, &sample); err != nil {
		t.Fatal(err)
	}
	var message string
	if err := json.Unmarshal(sample["msg"], &message); err != nil || message != "bot_memory" {
		t.Fatalf("message = %q, error = %v", message, err)
	}
	delete(sample, "time")
	delete(sample, "level")
	delete(sample, "msg")
	fields := []string{"HeapAlloc", "HeapLive", "HeapInuse", "HeapSys", "HeapReleased", "Sys", "NextGC", "NumGC", "TotalAlloc", "GCCPUFraction", "GCCPUSeconds", "TotalCPUSeconds", "Goroutines", "MemoryLimit"}
	if len(sample) != len(fields) {
		t.Fatalf("unexpected fields in memory sample: %s", line)
	}
	for _, field := range fields {
		var number json.Number
		if err := json.Unmarshal(sample[field], &number); err != nil || number == "" {
			t.Fatalf("field %s is not a number: %s (error %v)", field, sample[field], err)
		}
		if _, err := number.Float64(); err != nil {
			t.Fatalf("field %s is not a finite numeric runtime counter: %s", field, number)
		}
	}
	if after := memoryDiagnosticsGCSettings(); after != before {
		t.Fatalf("diagnostics changed GC settings: before %v, after %v", before, after)
	}
	select {
	case extra := <-output:
		t.Fatalf("unexpected extra output: %s", extra)
	default:
	}
}

type memoryDiagnosticsWriter struct{ output chan<- []byte }

func (w memoryDiagnosticsWriter) Write(data []byte) (int, error) {
	w.output <- bytes.Clone(data)
	return len(data), nil
}

func memoryDiagnosticsGCSettings() [2]uint64 {
	samples := []metrics.Sample{{Name: "/gc/gogc:percent"}, {Name: "/gc/gomemlimit:bytes"}}
	metrics.Read(samples)
	return [2]uint64{samples[0].Value.Uint64(), samples[1].Value.Uint64()}
}
