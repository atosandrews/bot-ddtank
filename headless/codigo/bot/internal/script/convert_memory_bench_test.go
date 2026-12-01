package script

import (
	"strconv"
	"testing"

	lua "github.com/yuin/gopher-lua"
)

var conversionBenchmarkResult lua.LValue

func conversionInventoryRows(size int) []map[string]any {
	items := make([]map[string]any, size)
	for i := range items {
		items[i] = map[string]any{
			"bag_type": int32(0), "place": int32(i), "template_id": int32(10004),
			"count": int32(5), "valid_date": int32(30), "begin_date": "2026-11-21",
			"used": false, "bound": true,
		}
	}
	return items
}

func TestConvertAllocationBudgets(t *testing.T) {
	// These are workload budgets, with room for runtime allocation changes.
	// The baseline allocated 3 KiB for an empty sequence and over 3.7 KiB per
	// inventory row, even though each row has just eight scalar fields.
	for _, test := range []struct {
		name     string
		input    any
		maxBytes int64
	}{
		{name: "empty array", input: conversionInventoryRows(0), maxBytes: 1024},
		{name: "128 eight-field rows", input: conversionInventoryRows(128), maxBytes: 128 * 2048},
	} {
		t.Run(test.name, func(t *testing.T) {
			result := testing.Benchmark(func(b *testing.B) {
				r := conversionTestRuntime(b)
				b.ReportAllocs()
				b.ResetTimer()
				for i := 0; i < b.N; i++ {
					value, err := r.convert(test.input)
					if err != nil {
						b.Fatal(err)
					}
					conversionBenchmarkResult = value
				}
			})
			if got := result.AllocedBytesPerOp(); got > test.maxBytes {
				t.Fatalf("conversion allocated %d B/op, budget is %d B/op (%d allocs/op)", got, test.maxBytes, result.AllocsPerOp())
			}
			t.Logf("%d B/op, %d allocs/op; budget %d B/op", result.AllocedBytesPerOp(), result.AllocsPerOp(), test.maxBytes)
		})
	}
}

// This isolates Lua conversion from the Go inventory snapshot and row building.
// Compare the same command before and after the capacity-hint change.
func BenchmarkConvertInventory(b *testing.B) {
	for _, size := range []int{0, 1, 8, 128} {
		b.Run(strconv.Itoa(size), func(b *testing.B) {
			r := conversionTestRuntime(b)
			items := conversionInventoryRows(size)
			b.ReportAllocs()
			b.ResetTimer()
			for i := 0; i < b.N; i++ {
				value, err := r.convert(items)
				if err != nil {
					b.Fatal(err)
				}
				conversionBenchmarkResult = value
			}
		})
	}
}
