package session

import (
	"google.golang.org/protobuf/proto"

	pb "ddbot/api/gen/go/ddbot/v1"
)

type requestResult struct {
	hash   [32]byte
	result []byte
	size   int
}

// The budget is measured in wire bytes. Retaining the encoded response avoids
// keeping the much larger tree of protobuf values alive for each cached read.
func newRequestResult(hash [32]byte, result *pb.ScriptResult) *requestResult {
	entry := &requestResult{hash: hash}
	encoded, err := proto.Marshal(result)
	if err != nil {
		// The request has already run. Keep its ID/hash tombstone even if its
		// response cannot be retained, so a retry never runs its actions again.
		return entry
	}
	entry.result = encoded
	entry.size = len(encoded)
	return entry
}

func (r *requestResult) replay() (*pb.ScriptResult, bool) {
	if r.result == nil {
		return nil, false
	}
	result := &pb.ScriptResult{}
	if err := proto.Unmarshal(r.result, result); err != nil {
		// A damaged response is unavailable, but its ledger tombstone remains.
		return nil, false
	}
	return result, true
}
