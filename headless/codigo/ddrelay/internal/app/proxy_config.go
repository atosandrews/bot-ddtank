package app

import "time"

type ProxyConfig struct {
	BotAddress, APIKey, RelayID                                       string
	BotTLS                                                            bool
	MaxSessions                                                       int
	Transparent, ManageRedirect                                       bool
	Ports                                                             []uint16
	ControlPath, Listen, Upstream, ScriptPath, RecordPath, CaptureDir string
	RecordAuto                                                        bool
	Upstreams                                                         []string // canais para trocar (03/12)
	SwitchAfter                                                       int
	StableAfter                                                       time.Duration
}
