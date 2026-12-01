package session

import (
	"context"
	"fmt"
	"strings"
	"testing"
	"time"

	"google.golang.org/protobuf/proto"

	"ddbot/api/contract"
	pb "ddbot/api/gen/go/ddbot/v1"
	"ddbot/bot/internal/script"
)

func newResultCacheSession(t *testing.T) *Session {
	t.Helper()
	s, err := New("cache-test", 1, script.Options{}, time.Second)
	if err != nil {
		t.Fatal(err)
	}
	t.Cleanup(s.Close)
	if _, err := s.Bind(context.Background(), 1, nil); err != nil {
		t.Fatal(err)
	}
	fields, err := contract.EncodeFields(map[string]any{"status": int32(0)})
	if err != nil {
		t.Fatal(err)
	}
	_, err = s.Process(context.Background(), 1, &pb.RelayMessage{Payload: &pb.RelayMessage_Packet{Packet: &pb.PacketEvent{
		Sequence: 1, Direction: pb.PacketDirection_PACKET_DIRECTION_SERVER_TO_CLIENT,
		Origin: pb.PacketOrigin_PACKET_ORIGIN_NETWORK, Compression: pb.Compression_COMPRESSION_NONE,
		Header: &pb.Header{Code: 1, ClientId: 123}, Status: pb.DecodeStatus_DECODE_STATUS_DECODED, Fields: fields,
	}}})
	if err != nil {
		t.Fatal(err)
	}
	return s
}

func resultCacheEval(t *testing.T, s *Session, id, source string) []*pb.BotMessage {
	t.Helper()
	messages, err := s.Process(context.Background(), 1, &pb.RelayMessage{Payload: &pb.RelayMessage_Evaluate{
		Evaluate: &pb.Evaluate{RequestId: id, Source: source},
	}})
	if err != nil {
		t.Fatal(err)
	}
	return messages
}

func resultCacheResult(t *testing.T, messages []*pb.BotMessage) *pb.ScriptResult {
	t.Helper()
	for _, message := range messages {
		if result := message.GetResult(); result != nil {
			return result
		}
	}
	t.Fatal("missing script result")
	return nil
}

func TestScriptResultCacheDoesNotAliasReturnedResponses(t *testing.T) {
	s := newResultCacheSession(t)
	source := `counter=(counter or 0)+1; room.start(); return {counter=counter,nested={"original",{enabled=true}}}`
	firstMessages := resultCacheEval(t, s, "action", source)
	first := resultCacheResult(t, firstMessages)
	if first.Error != nil || len(first.ActionIds) != 1 || len(firstMessages) != 2 {
		t.Fatalf("first result=%v", first)
	}
	want := proto.Clone(first).(*pb.ScriptResult)
	first.RequestId = "tampered"
	first.ActionIds[0] = 999
	first.ScriptGeneration = 999
	first.Value.GetObjectValue().Fields["nested"].GetListValue().Values[0].Kind = &pb.Value_StringValue{StringValue: "tampered"}
	againMessages := resultCacheEval(t, s, "action", source)
	again := resultCacheResult(t, againMessages)
	if len(againMessages) != 1 || !proto.Equal(again, want) {
		t.Fatalf("replayed result changed after outbound mutation: got=%v want=%v", again, want)
	}
	// A replay also owns its returned tree, so a consumer cannot corrupt the
	// result retained for a later retry with the same request ID.
	again.Value.GetObjectValue().Fields["nested"].GetListValue().Values[0].Kind = &pb.Value_StringValue{StringValue: "second mutation"}
	if got := resultCacheResult(t, resultCacheEval(t, s, "action", source)); !proto.Equal(got, want) {
		t.Fatalf("replay aliased cache: %v", got)
	}
	if s.state.LastActionID() != 1 {
		t.Fatalf("action executed twice: %d", s.state.LastActionID())
	}
	counter := resultCacheResult(t, resultCacheEval(t, s, "counter", "return counter"))
	if value, err := contract.DecodeValue(counter.Value); err != nil || value != float64(1) {
		t.Fatalf("counter=%v err=%v", value, err)
	}
}

func TestScriptResultCacheRetainsFailuresAndRejectsConflicts(t *testing.T) {
	s := newResultCacheSession(t)
	source := `counter=(counter or 0)+1; error("expected failure")`
	first := resultCacheResult(t, resultCacheEval(t, s, "failure", source))
	if first.Error == nil {
		t.Fatal("expected a script failure")
	}
	want := proto.Clone(first).(*pb.ScriptResult)
	first.Error.Message = "tampered"
	if got := resultCacheResult(t, resultCacheEval(t, s, "failure", source)); !proto.Equal(got, want) {
		t.Fatalf("failure replay differs: %v", got)
	}
	conflict := resultCacheResult(t, resultCacheEval(t, s, "failure", "counter=counter+1;return counter"))
	if conflict.Error == nil || !strings.Contains(conflict.Error.Message, "request_conflict") {
		t.Fatalf("conflict=%v", conflict)
	}
	counter := resultCacheResult(t, resultCacheEval(t, s, "counter", "return counter"))
	if value, err := contract.DecodeValue(counter.Value); err != nil || value != float64(1) {
		t.Fatalf("counter=%v err=%v", value, err)
	}
}

func TestScriptResultCacheWireBudgetPreservesExpiredTombstones(t *testing.T) {
	s := newResultCacheSession(t)
	source := `counter=(counter or 0)+1; return {counter=counter,blob=string.rep("x",180000)}`
	for i := 0; i < 16; i++ {
		result := resultCacheResult(t, resultCacheEval(t, s, fmt.Sprintf("large-%d", i), source))
		if result.Error != nil {
			t.Fatalf("request %d: %v", i, result.Error)
		}
	}
	if s.resultBytes > 2<<20 {
		t.Fatalf("wire budget exceeded: %d", s.resultBytes)
	}
	if len(s.requests) != 16 || s.requests["large-0"].result != nil {
		t.Fatal("expected an evicted result with its ID retained")
	}
	before := s.resultBytes
	expired := resultCacheResult(t, resultCacheEval(t, s, "large-0", source))
	if expired.Error == nil || !strings.Contains(expired.Error.Message, "result_expired") {
		t.Fatalf("expired=%v", expired)
	}
	conflict := resultCacheResult(t, resultCacheEval(t, s, "large-0", "counter=counter+1;return counter"))
	if conflict.Error == nil || !strings.Contains(conflict.Error.Message, "request_conflict") {
		t.Fatalf("expired-ID conflict=%v", conflict)
	}
	if s.resultBytes != before || len(s.requests) != 16 {
		t.Fatal("retry changed the retained ledger")
	}
	latest := resultCacheResult(t, resultCacheEval(t, s, "large-15", source))
	if latest.Error != nil || latest.RequestId != "large-15" {
		t.Fatalf("latest replay=%v", latest)
	}
	counter := resultCacheResult(t, resultCacheEval(t, s, "counter", "return counter"))
	if value, err := contract.DecodeValue(counter.Value); err != nil || value != float64(16) {
		t.Fatalf("counter=%v err=%v", value, err)
	}
}
