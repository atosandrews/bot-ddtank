package script

import (
	"strings"
	"testing"

	lua "github.com/yuin/gopher-lua"
)

// 03/12: no estágio 1 sobravam inimigos que não perdiam mais vida e as contas gastavam ~20 turnos neles.
const travados = `MAPA = 1122; CHEFE.hp = 0; CHEFE.alive = false; POR(EU, 250)
	PERTO = {id = 21, name = "Aruan", team = 2, hp = 3464, max_hp = 20000, alive = true}
	LONGE = {id = 22, name = "Airan", team = 2, hp = 15000, max_hp = 15000, alive = true}
	POR(PERTO, 700); POR(LONGE, 1300); ATORES[#ATORES + 1] = PERTO; ATORES[#ATORES + 1] = LONGE
	function TURNO() REVISAO = REVISAO + 1; CMD = {}; JOGAR(); return tribo_status().target_id end`

func alvosTribo(t *testing.T, L *lua.LState, codigo string) []int {
	t.Helper()
	if err := L.DoString("ALVOS = {}; " + codigo); err != nil {
		t.Fatal(err)
	}
	var out []int
	L.GetGlobal("ALVOS").(*lua.LTable).ForEach(func(_, v lua.LValue) { out = append(out, int(lua.LVAsNumber(v))) })
	return out
}

func TestTriboEstagio1PulaInimigoQueNaoPerdeVida(t *testing.T) {
	saida, L := jogarTribo(t, travados)
	if !strings.Contains(saida, "tiro") {
		t.Fatal(saida)
	}
	alvos := alvosTribo(t, L, `ALVOS[1] = tribo_status().target_id; for i = 2, 4 do ALVOS[i] = TURNO() end`)
	// 2 tiros no mais perto sem a vida mudar; depois vai no outro.
	if alvos[0] != 21 || alvos[1] != 21 || alvos[2] != 22 || alvos[3] != 22 {
		t.Fatalf("alvos %v", alvos)
	}
	if note := L.GetGlobal("tribo_status"); note == lua.LNil {
		t.Fatal("sem status")
	}
}

func TestTriboEstagio1InimigoQuePerdeVidaNaoEPulado(t *testing.T) {
	_, L := jogarTribo(t, travados)
	alvos := alvosTribo(t, L, `ALVOS[1] = tribo_status().target_id
		for i = 2, 4 do PERTO.hp = PERTO.hp - 100; ALVOS[i] = TURNO() end`)
	for _, a := range alvos {
		if a != 21 {
			t.Fatalf("alvos %v", alvos)
		}
	}
}

// Um que nasce no lugar (vida cheia, mesmo id) conta do zero.
func TestTriboEstagio1NasceuOutroContaDoZero(t *testing.T) {
	_, L := jogarTribo(t, travados)
	alvos := alvosTribo(t, L, `ALVOS[1] = tribo_status().target_id; ALVOS[2] = TURNO()
		PERTO.hp = 20000; ALVOS[3] = TURNO(); ALVOS[4] = TURNO(); ALVOS[5] = TURNO()`)
	if alvos[2] != 21 || alvos[3] != 21 || alvos[4] != 22 {
		t.Fatalf("alvos %v", alvos)
	}
}

// Sozinho, continua sendo alvo.
func TestTriboEstagio1TravadoSozinhoContinuaAlvo(t *testing.T) {
	_, L := jogarTribo(t, travados)
	alvos := alvosTribo(t, L, `LONGE.hp = 0; LONGE.alive = false; ALVOS[1] = tribo_status().target_id
		for i = 2, 4 do ALVOS[i] = TURNO() end`)
	for _, a := range alvos {
		if a != 21 {
			t.Fatalf("alvos %v", alvos)
		}
	}
}
