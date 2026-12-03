package app

import (
	"io"
	"os"
	"path/filepath"
	"testing"
)

func TestControlModesUploadSourceOnly(t *testing.T) {
	path := filepath.Join(t.TempDir(), "script.lua")
	if err := os.WriteFile(path, []byte(`return fight.state()`), 0600); err != nil {
		t.Fatal(err)
	}

	for _, test := range []struct {
		name              string
		args              []string
		operation, source string
		valid             bool
	}{
		{"evaluate", []string{"-session", "2", "-eval", "return 1"}, "eval", "return 1", true},
		{"file", []string{"-session", "2", "-eval-file", path}, "eval", `return fight.state()`, true},
		{"load", []string{"-session", "2", "-load-script", path}, "load", `return fight.state()`, true},
		{"stop", []string{"-session", "2", "-stop-script"}, "stop", "", true},
		{"sessions", []string{"-sessions"}, "sessions", "", true},
		{"mixed", []string{"-session", "2", "-eval", "return 1", "-stop-script"}, "", "", false},
		{"missing session", []string{"-eval-file", path}, "", "", false},
	} {
		t.Run(test.name, func(t *testing.T) {
			c, err := parseControlConfig(test.args, io.Discard)
			if (err == nil) != test.valid {
				t.Fatalf("config %v", err)
			}

			if test.valid && (c.Operation != test.operation || c.Code != test.source) {
				t.Fatalf("operation=%s source=%s", c.Operation, c.Code)
			}
		})
	}
}

// 03/12: lista de canais; o "upstream" é o primeiro e os repetidos saem.
func TestConfigCanais(t *testing.T) {
	t.Setenv("DDBOT_API_KEY", "0123456789abcdef0123")
	path := filepath.Join(t.TempDir(), "relay.yaml")
	bot := "bot:\n  address: 127.0.0.1:7443\n  tls: false\n"
	yaml := bot + "relay:\n  listen: 127.0.0.1:11401\n  upstream: 52.223.30.208:1503\n" +
		"  upstreams: [52.223.30.208:1505, 52.223.30.208:1503, 52.223.30.208:1407, 52.223.30.208:1401]\n"
	if err := os.WriteFile(path, []byte(yaml), 0600); err != nil {
		t.Fatal(err)
	}
	c, err := loadConfig(path)
	if err != nil {
		t.Fatal(err)
	}
	want := []string{"52.223.30.208:1503", "52.223.30.208:1505", "52.223.30.208:1407", "52.223.30.208:1401"}
	if len(c.Upstreams) != len(want) || c.SwitchAfter != 3 || c.StableAfter.Seconds() != 60 {
		t.Fatalf("%v %d %v", c.Upstreams, c.SwitchAfter, c.StableAfter)
	}
	for i := range want {
		if c.Upstreams[i] != want[i] {
			t.Fatalf("%v", c.Upstreams)
		}
	}
	// Sem a lista: como antes (um canal só, sem troca).
	if err := os.WriteFile(path, []byte(bot + "relay:\n  listen: 127.0.0.1:11401\n  upstream: 52.223.30.208:1503\n"), 0600); err != nil {
		t.Fatal(err)
	}
	if c, err = loadConfig(path); err != nil || len(c.Upstreams) != 0 {
		t.Fatalf("%v %v", c.Upstreams, err)
	}
}
