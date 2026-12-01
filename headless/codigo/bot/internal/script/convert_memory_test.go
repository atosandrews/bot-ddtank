package script

import (
	"fmt"
	"testing"

	lua "github.com/yuin/gopher-lua"
)

func conversionTestRuntime(t testing.TB) *Runtime {
	t.Helper()
	state := lua.NewState()
	t.Cleanup(state.Close)
	return &Runtime{state: state}
}

func TestConvertArrayLuaSequence(t *testing.T) {
	dense := make([]int32, 256)
	denseWant := make([]lua.LValue, len(dense))
	for i := range dense {
		dense[i] = int32(i + 1)
		denseWant[i] = lua.LNumber(i + 1)
	}

	for _, test := range []struct {
		name  string
		input any
		want  []lua.LValue
	}{
		{name: "nil objects", input: []map[string]any(nil)},
		{name: "empty objects", input: []map[string]any{}},
		{name: "nil int32", input: []int32(nil)},
		{name: "empty int32", input: []int32{}},
		{name: "nil int8", input: []int8(nil)},
		{name: "empty int8", input: []int8{}},
		{name: "nil strings", input: []string(nil)},
		{name: "empty strings", input: []string{}},
		{name: "nil any", input: []any(nil)},
		{name: "empty any", input: []any{}},
		{name: "int32 dense", input: dense, want: denseWant},
		{name: "int8", input: []int8{-128, 0, 127}, want: []lua.LValue{lua.LNumber(-128), lua.LNumber(0), lua.LNumber(127)}},
		{name: "strings", input: []string{"", "item"}, want: []lua.LValue{lua.LString(""), lua.LString("item")}},
		{name: "mixed values", input: []any{false, "item", int64(9007199254740993)}, want: []lua.LValue{lua.LBool(false), lua.LString("item"), lua.LString("9007199254740993")}},
		// Append has always omitted nil values. Capacity hints must retain that behavior.
		{name: "nil values remain omitted", input: []any{nil, int32(7), nil, false, nil}, want: []lua.LValue{lua.LNumber(7), lua.LBool(false)}},
	} {
		t.Run(test.name, func(t *testing.T) {
			r := conversionTestRuntime(t)
			value, err := r.convert(test.input)
			if err != nil {
				t.Fatal(err)
			}
			table, ok := value.(*lua.LTable)
			if !ok {
				t.Fatalf("converted %T into %T, want a Lua table", test.input, value)
			}
			if got := table.Len(); got != len(test.want) {
				t.Fatalf("length = %d, want %d", got, len(test.want))
			}
			for i, want := range test.want {
				if got := table.RawGetInt(i + 1); got != want {
					t.Fatalf("entry %d = %v (%s), want %v (%s)", i+1, got, got.Type(), want, want.Type())
				}
			}
			r.state.SetGlobal("converted", table)
			if err := r.state.DoString(fmt.Sprintf(`
				assert(type(converted) == "table")
				assert(#converted == %d)
				local visited = 0
				for index, value in ipairs(converted) do
					visited = visited + 1
					assert(index == visited and value ~= nil)
				end
				assert(visited == %d)
				local keys = 0
				for key in pairs(converted) do
					keys = keys + 1
					assert(type(key) == "number" and key >= 1 and key <= #converted)
				end
				assert(keys == visited)
			`, len(test.want), len(test.want))); err != nil {
				t.Fatal(err)
			}
		})
	}
}

func TestConvertObjectLuaFields(t *testing.T) {
	r := conversionTestRuntime(t)
	value, err := r.convert(map[string]any{
		"bag_type": int32(3), "place": int32(2), "template_id": int32(10004),
		"count": int32(5), "valid_date": int32(30), "begin_date": "2026-11-21",
		"used": false, "bound": true,
	})
	if err != nil {
		t.Fatal(err)
	}
	r.state.SetGlobal("item", value)
	if err := r.state.DoString(`
		assert(#item == 0)
		assert(item.bag_type == 3 and item.place == 2 and item.template_id == 10004)
		assert(item.count == 5 and item.valid_date == 30 and item.begin_date == "2026-11-21")
		assert(item.used == false and item.bound == true)
		assert(item.absent == nil and item[1] == nil)
		local fields = 0
		for key in pairs(item) do
			assert(type(key) == "string")
			fields = fields + 1
		end
		assert(fields == 8)
	`); err != nil {
		t.Fatal(err)
	}
}

func TestConvertNestedLuaValues(t *testing.T) {
	r := conversionTestRuntime(t)
	value, err := r.convert(map[string]any{
		"items": []map[string]any{
			{"count": int32(2), "details": map[string]any{"name": "first", "flags": []int8{0, 1}}},
			{"count": int32(7), "details": map[string]any{"name": "second", "tags": []string{"bound", "used"}}},
		},
		"revisions": map[string]uint64{"0": 9, "15": 1 << 60},
		"empty":     map[string]any{},
		"missing":   nil,
	})
	if err != nil {
		t.Fatal(err)
	}
	r.state.SetGlobal("converted", value)
	if err := r.state.DoString(`
		assert(#converted.items == 2)
		assert(converted.items[1].count == 2 and converted.items[2].count == 7)
		assert(converted.items[1].details.name == "first")
		assert(#converted.items[1].details.flags == 2)
		assert(converted.items[1].details.flags[1] == 0 and converted.items[1].details.flags[2] == 1)
		assert(converted.items[2].details.name == "second")
		assert(converted.items[2].details.tags[1] == "bound" and converted.items[2].details.tags[2] == "used")
		assert(converted.revisions["0"] == 9 and converted.revisions["15"] == "1152921504606846976")
		assert(type(converted.empty) == "table" and next(converted.empty) == nil)
		assert(converted.missing == nil)
	`); err != nil {
		t.Fatal(err)
	}
}

func TestConvertCallsDoNotShareMutableTables(t *testing.T) {
	r := conversionTestRuntime(t)
	row := map[string]any{
		"count": int32(5),
		"details": map[string]any{
			"name": "original", "tags": []string{"bound"},
		},
	}
	input := map[string]any{"items": []map[string]any{row}}
	for _, name := range []string{"first", "second"} {
		value, err := r.convert(input)
		if err != nil {
			t.Fatal(err)
		}
		r.state.SetGlobal(name, value)
	}
	if err := r.state.DoString(`
		assert(first ~= second and first.items ~= second.items and first.items[1] ~= second.items[1])
		first.items[1].count = 0
		first.items[1].details.name = "changed"
		first.items[1].details.tags[1] = "changed"
		table.insert(first.items, {count = 99})
		assert(#second.items == 1 and second.items[1].count == 5)
		assert(second.items[1].details.name == "original" and second.items[1].details.tags[1] == "bound")
	`); err != nil {
		t.Fatal(err)
	}
	value, err := r.convert(input)
	if err != nil {
		t.Fatal(err)
	}
	r.state.SetGlobal("third", value)
	if err := r.state.DoString(`
		assert(#third.items == 1 and third.items[1].count == 5)
		assert(third.items[1].details.name == "original" and third.items[1].details.tags[1] == "bound")
	`); err != nil {
		t.Fatal(err)
	}
	details := row["details"].(map[string]any)
	if row["count"] != int32(5) || details["name"] != "original" || details["tags"].([]string)[0] != "bound" {
		t.Fatalf("Lua mutation reached Go input: %#v", input)
	}
}
