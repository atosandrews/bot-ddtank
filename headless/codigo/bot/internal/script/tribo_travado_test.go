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
	function TURNO()
		REVISAO = REVISAO + 1; CMD = {}; JOGAR()
		local alvo = tribo_status().target_id
		if alvo == 22 then LONGE.hp = LONGE.hp - 1000 end   -- o vivo perde vida quando leva tiro
		return alvo
	end`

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
	// 1 tiro no mais perto sem a vida mudar; depois vai no outro.
	if alvos[0] != 21 || alvos[1] != 22 || alvos[2] != 22 || alvos[3] != 22 {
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
	alvos := alvosTribo(t, L, `ALVOS[1] = tribo_status().target_id
		PERTO.hp = 20000; ALVOS[2] = TURNO(); ALVOS[3] = TURNO()`)
	if alvos[0] != 21 || alvos[1] != 21 || alvos[2] != 22 {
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

// 03/12: o tiro com tridente vem com os projéteis fora de ordem; o ddbot antigo deixa pending_hp = 5526 (o último da
// lista), mas o golpe que matou deixou 0. O motor refaz a conta e não mira no morto.
const tiroForaDeOrdem = `
	MOTOR.on_packet({direction = "ServerToClient", status = "decoded", code = 91, fields = {subcommand = 2, projectiles = {
		{actions = {{type = 5, target_id = 21, hp = 0, time = 900}}},
		{actions = {{type = 5, target_id = 21, hp = 5526, time = 600}, {type = 5, target_id = 22, hp = 9000, time = 650}}},
	}, pet_targets = {}}})
	PERTO.pending_hp = 5526; LONGE.pending_hp = 9000`

func TestTriboTiroForaDeOrdemNaoMiraNoMorto(t *testing.T) {
	_, L := jogarTribo(t, travados)
	alvos := alvosTribo(t, L, tiroForaDeOrdem+`; ALVOS[1] = TURNO(); ALVOS[2] = TURNO()`)
	if alvos[0] != 22 || alvos[1] != 22 {
		t.Fatalf("alvos %v", alvos)
	}
}

// Se depois o servidor manda outra vida (pending_hp mudou), vale o que o ddbot mostra.
func TestTriboTiroForaDeOrdemVidaNovaValeOServidor(t *testing.T) {
	_, L := jogarTribo(t, travados)
	alvos := alvosTribo(t, L, tiroForaDeOrdem+`; PERTO.pending_hp = 4000; ALVOS[1] = TURNO()`)
	if alvos[0] != 21 {
		t.Fatalf("alvos %v", alvos)
	}
}

// Errou o vivo uma vez e o morto-vivo também não perde vida: empate (1 tiro sem efeito cada) vai no mais perto, e logo
// depois o morto-vivo tem mais tiros sem efeito e a conta volta no vivo; nunca fica presa no morto.
func TestTriboEstagio1ErrouOVivoNaoFicaNoMorto(t *testing.T) {
	_, L := jogarTribo(t, travados)
	alvos := alvosTribo(t, L, `ALVOS[1] = tribo_status().target_id
		REVISAO = REVISAO + 1; CMD = {}; JOGAR(); ALVOS[2] = tribo_status().target_id  -- errou o 22 (vida igual)
		ALVOS[3] = TURNO(); ALVOS[4] = TURNO()`)
	if alvos[0] != 21 || alvos[1] != 22 || alvos[2] != 21 || alvos[3] != 22 {
		t.Fatalf("alvos %v", alvos)
	}
}

// Gravador do estágio 1: guarda os pacotes de luta e devolve só os novos; fora do 1122 não grava.
func TestTriboGravadorDePacotes(t *testing.T) {
	_, L := jogarTribo(t, travados)
	if err := L.DoString(tiroForaDeOrdem + `
		MOTOR.on_packet({direction = "ServerToClient", status = "unsupported", code = 91, fields = {subcommand = 77}})
		A = tribo_pacotes(0); B = tribo_pacotes(1)
		local n = 0; for _ in A:gmatch("[^\n]+") do n = n + 1 end
		MAPA = 1123
		MOTOR.on_packet({direction = "ServerToClient", status = "decoded", code = 91, fields = {subcommand = 2, projectiles = {}}})
		C = tribo_pacotes(n)`); err != nil {
		t.Fatal(err)
	}
	a, b, c := L.GetGlobal("A").String(), L.GetGlobal("B").String(), L.GetGlobal("C").String()
	if !strings.Contains(a, "sub=2") || !strings.Contains(a, "/21/") || !strings.Contains(a, "| VISTO ") || !strings.Contains(a, " 21:") || !strings.Contains(a, "st=unsupported") ||
		strings.HasPrefix(b, "1 ") || !strings.HasPrefix(a, "1 ") || c != "" {
		t.Fatalf("A=%q\nB=%q\nC=%q", a, b, c)
	}
}

// 03/12, igual ao tiro gravado: o projétil mata o PERTO (21) e o pet deixa 3464 nele. O ddbot antigo fica com a do pet
// (aplicada por último); o motor tem de ver o morto e mirar no LONGE.
func TestTriboPetNaoRessuscitaOMorto(t *testing.T) {
	_, L := jogarTribo(t, travados)
	alvos := alvosTribo(t, L, `
	MOTOR.on_packet({direction = "ServerToClient", status = "decoded", code = 91, fields = {subcommand = 2, projectiles = {
		{actions = {{type = 5, target_id = 21, hp = -3374, time = 960}}},
	}, pet_targets = {{target_id = 21, hp = 3464, damage = 3159}}}})
	PERTO.pending_hp = 3464; ALVOS[1] = TURNO(); ALVOS[2] = TURNO()`)
	if alvos[0] != 22 || alvos[1] != 22 {
		t.Fatalf("alvos %v", alvos)
	}
}
