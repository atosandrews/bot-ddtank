package session

import (
	"crypto/sha256"
	"strings"
	"testing"

	"google.golang.org/protobuf/proto"

	"ddbot/api/contract"
	pb "ddbot/api/gen/go/ddbot/v1"
)

func TestSerializedResultCacheRoundTripAndWireAccounting(t *testing.T) {
	hash := sha256.Sum256([]byte("request identity"))
	value, err := contract.EncodeValue(map[string]any{"nested": []any{true, float64(3), "value"}})
	if err != nil {
		t.Fatal(err)
	}
	original := &pb.ScriptResult{RequestId: "request", Value: value, ScriptGeneration: 7, ActionIds: []uint64{17, 23}}
	original.ProtoReflect().SetUnknown([]byte{0xa0, 0x06, 0x01})
	entry := newRequestResult(hash, original)
	if entry.hash != hash || entry.size != proto.Size(original) || len(entry.result) != entry.size {
		t.Fatalf("wire accounting: %v", entry)
	}
	got, ok := entry.replay()
	if !ok || !proto.Equal(got, original) {
		t.Fatalf("round trip: available=%t got=%v", ok, got)
	}
}

func TestSerializedResultCacheFailuresNeverReexecuteActions(t *testing.T) {
	for _, mode := range []string{"marshal failure", "damaged cache"} {
		t.Run(mode, func(t *testing.T) {
			s := newResultCacheSession(t)
			source := `counter=(counter or 0)+1; room.start(); return counter`
			result := resultCacheResult(t, resultCacheEval(t, s, "once", source))
			if result.Error != nil || s.state.LastActionID() != 1 {
				t.Fatalf("first request: %v", result)
			}
			entry := s.requests["once"]
			if mode == "marshal failure" {
				// Protobuf rejects invalid UTF-8. Inject an unencodable response
				// after execution to exercise the failure-safe cache factory.
				entry = newRequestResult(entry.hash, &pb.ScriptResult{RequestId: string([]byte{0xff})})
				if entry.result != nil || entry.size != 0 {
					t.Fatal("unencodable response was retained")
				}
				s.requests["once"] = entry
				s.resultBytes = 0
			} else {
				entry.result = []byte{0xff}
			}
			for i := 0; i < 2; i++ {
				retry := resultCacheResult(t, resultCacheEval(t, s, "once", source))
				if retry.Error == nil || !strings.Contains(retry.Error.Message, "result_expired") {
					t.Fatalf("retry=%v", retry)
				}
			}
			if s.state.LastActionID() != 1 {
				t.Fatalf("action was executed again: %d", s.state.LastActionID())
			}
			if s.requests["once"] != entry || entry.hash != sha256.Sum256([]byte("eval\x00"+source)) {
				t.Fatal("executed request lost its identity tombstone")
			}
			counter := resultCacheResult(t, resultCacheEval(t, s, "counter", "return counter"))
			if value, err := contract.DecodeValue(counter.Value); err != nil || value != float64(1) {
				t.Fatalf("counter=%v err=%v", value, err)
			}
		})
	}
}
