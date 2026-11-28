package session

import (
	"context"
	"fmt"
	"testing"
	"time"

	pb "ddbot/api/gen/go/ddbot/v1"
	"ddbot/bot/internal/script"
)

func avaliar(t *testing.T, s *Session, id, fonte string) *pb.ScriptResult {
	t.Helper()
	message := &pb.RelayMessage{Payload: &pb.RelayMessage_Evaluate{Evaluate: &pb.Evaluate{RequestId: id, Source: fonte}}}
	messages, err := s.Process(context.Background(), 1, message)
	if err != nil {
		t.Fatal(err)
	}
	return messages[len(messages)-1].GetResult()
}

// 28/11: o Pintinho reiniciava a cada ~10 h (request_limit) porque o registro de IDs nunca esvaziava.
// Agora, passado o limite, o ID mais antigo é esquecido e as consultas novas continuam funcionando.
func TestRegistroDePedidosNaoEnche(t *testing.T) {
	s, err := New("bot", 1, script.Options{}, time.Second)
	if err != nil {
		t.Fatal(err)
	}
	defer s.Close()
	if _, err := s.Bind(context.Background(), 1, nil); err != nil {
		t.Fatal(err)
	}

	total := 3*maxScriptRequests + 7
	for i := 0; i < total; i++ {
		r := avaliar(t, s, fmt.Sprintf("consulta-%d", i), "return 1")
		if r.Error != nil {
			t.Fatalf("consulta %d recusada: %v", i, r.Error)
		}
	}
	if len(s.requests) > maxScriptRequests || len(s.requestLedger) > maxScriptRequests {
		t.Fatalf("registro cresceu: %d IDs, %d na ordem", len(s.requests), len(s.requestLedger))
	}

	// Reenvio recente do mesmo ID devolve o resultado guardado, sem executar de novo.
	ultimo := fmt.Sprintf("consulta-%d", total-1)
	if r := avaliar(t, s, ultimo, "return 1"); r.Error != nil {
		t.Fatalf("reenvio do último ID falhou: %v", r.Error)
	}
	// O mesmo ID com outro código continua sendo conflito.
	if r := avaliar(t, s, ultimo, "return 2"); r.Error == nil {
		t.Fatal("ID repetido com outro código devia dar conflito")
	}
	if s.resultBytes < 0 || s.resultBytes > 2<<20 {
		t.Fatalf("contagem de bytes errada: %d", s.resultBytes)
	}
}
