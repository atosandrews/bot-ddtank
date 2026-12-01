package script

import (
	"os"
	"strings"
	"testing"

	lua "github.com/yuin/gopher-lua"
)

// Script do grupo da Tribo com motor e sala de mentira: PACTO e troca de dono.
func grupoTribo(t *testing.T, eu string) *lua.LState {
	t.Helper()
	fonte, err := os.ReadFile("../../../../tribo-piatan/tribo-grupo.lua")
	if err != nil {
		t.Fatal(err)
	}
	texto := strings.Replace(string(fonte), "local CONTAS = {82688, 82614, 5882, 1733}", "local CONTAS = {1, 2, 3, 4}", 1)
	texto = strings.Replace(texto, "local MAPA = 3", "local MAPA = 9", 1)
	L := lua.NewState()
	t.Cleanup(L.Close)
	err = L.DoString(`
		RELOGIO, EU, SALA, LUTA, SAIDAS, CRIADOS, STATUS, TRAVA = 100, ` + eu + `, 7, "ended", 0, 0, {phase = "home", completed_runs = 0}, nil
		session = {now = function() return RELOGIO end}
		player = {state = function() return {id = EU, inventory_revision = 1} end, inventory = function() return {} end,
			unlock_bag = function(a) SENHA_USADA = a.password end}
		room = {state = function() return {id = SALA} end, leave = function() SAIDAS = SAIDAS + 1; SALA = nil end}
		fight = {state = function() return {phase = LUTA} end}
		tribo_status = function() return STATUS end
		package.preload["instances.tribo"] = function()
			return {new = function(o) CRIADOS = CRIADOS + 1; OPCOES = o; DONO = o.party.leader_id
				return {on_tick = function() end, on_action = function() end, on_packet = function() end, on_close = function() end} end}
		end
		package.preload["correio"] = function() error("sem lista da tribo") end
		function PACOTE(n, quem) SCRIPT.on_packet({code = 67, client_id = quem or EU, direction = "ServerToClient", status = "decoded", fields = {free_boss_count = n}}) end
		function PASSOS(n) for _ = 1, n do RELOGIO = RELOGIO + 1; SCRIPT.on_tick() end end
	`)
	if err != nil {
		t.Fatal(err)
	}
	fn, err := L.LoadString(texto)
	if err != nil {
		t.Fatal(err)
	}
	L.Push(fn)
	if err := L.PCall(0, 1, nil); err != nil {
		t.Fatal(err)
	}
	L.SetGlobal("SCRIPT", L.Get(-1))
	return L
}

func conferirTribo(t *testing.T, L *lua.LState, fonte string) {
	t.Helper()
	if err := L.DoString(fonte); err != nil {
		t.Fatal(err)
	}
}

func TestTriboGrupoSemIDsNaoRoda(t *testing.T) {
	fonte, err := os.ReadFile("../../../../tribo-piatan/tribo-grupo.lua")
	if err != nil {
		t.Fatal(err)
	}
	L := lua.NewState()
	defer L.Close()
	sem := strings.Replace(string(fonte), "local CONTAS = {82688, 82614, 5882, 1733}", "local CONTAS = {}", 1)
	if sem == string(fonte) || !strings.Contains(sem, "local MAPA = 3") {
		t.Fatal("IDs ou instância diferentes do combinado")
	}
	if err := L.DoString(sem); err == nil || !strings.Contains(err.Error(), "preencher CONTAS") {
		t.Fatal(err)
	}
}

func TestTriboPactoSoComContadorEAtivo(t *testing.T) {
	conferirTribo(t, grupoTribo(t, "1"), `
		PASSOS(3)
		assert(OPCOES.attack_policy == "all" and OPCOES.map_id == 9)
		local usar = OPCOES.pact.take
		assert(usar() == false, "sem contador e desligado")
		PACOTE(2); assert(usar() == false, "desligado")
		pacto_definir(1, true); assert(usar() == true)
		assert(usar() == false, "espera o contador baixar")
		PACOTE(2); assert(usar() == false, "não baixou ainda")
		PACOTE(1); assert(usar() == true)
		PACOTE(0); assert(usar() == false, "acabou")
		PACOTE(2); assert(usar() == true, "virou o dia")`)
}

func TestTriboPactoIgnoraContadorDosOutros(t *testing.T) {
	conferirTribo(t, grupoTribo(t, "1"), `
		PASSOS(3); pacto_definir(1, true)
		PACOTE(2, 3); assert(OPCOES.pact.take() == false)`)
}

func TestTriboPactoConvidadaNuncaUsa(t *testing.T) {
	conferirTribo(t, grupoTribo(t, "2"), `
		PASSOS(3); PACOTE(2); pacto_definir(1, true)
		assert(OPCOES.pact.take() == false)`)
}

func TestTriboPactoParaSeComecarEmOutroEstagio(t *testing.T) {
	conferirTribo(t, grupoTribo(t, "1"), `
		PASSOS(3); PACOTE(2); pacto_definir(1, true)
		assert(OPCOES.pact.take()); OPCOES.pact.started(1122); PACOTE(1)
		assert(OPCOES.pact.take() == false and string.find(pacto_estado(), "quebrado=1", 1, true))`)
}

func TestTriboPactoParaSeOContadorNaoBaixar(t *testing.T) {
	conferirTribo(t, grupoTribo(t, "1"), `
		PASSOS(3); PACOTE(2); pacto_definir(1, true)
		assert(OPCOES.pact.take()); OPCOES.pact.started(1126)
		STATUS = {phase = "fighting", completed_runs = 0, pact_run = true}; PASSOS(3)
		STATUS = {phase = "home", completed_runs = 1}; PASSOS(3)
		assert(OPCOES.pact.take() == false and pacto_motivo() == "o contador não baixou depois de usar", pacto_motivo())`)
}

func TestTriboPactoContadorQueBaixaNaoQuebra(t *testing.T) {
	conferirTribo(t, grupoTribo(t, "1"), `
		PASSOS(3); PACOTE(2); pacto_definir(1, true)
		assert(OPCOES.pact.take()); OPCOES.pact.started(1126); PACOTE(1)
		STATUS = {phase = "fighting", completed_runs = 0, pact_run = true}; PASSOS(3)
		STATUS = {phase = "home", completed_runs = 1}; PASSOS(3)
		assert(OPCOES.pact.take() == true, pacto_motivo())`)
}

func TestTriboTrocaDeDonoSoEntrePartidas(t *testing.T) {
	conferirTribo(t, grupoTribo(t, "1"), `
		PASSOS(3); assert(DONO == 1)
		STATUS = {phase = "fighting", completed_runs = 0}; LUTA = "active"
		assert(pacto_definir(3, true) == "ok"); PASSOS(20)
		assert(SAIDAS == 0 and DONO == 1 and string.find(pacto_estado(), "pedido=3", 1, true), "não troca no meio da luta")
		STATUS = {phase = "home", completed_runs = 1}; LUTA = "ended"; PASSOS(5)
		assert(SAIDAS == 1 and DONO == 3 and CRIADOS == 2, SAIDAS .. " " .. tostring(DONO) .. " " .. CRIADOS)
		assert(string.find(pacto_estado(), "dono=3 pedido=nil ativo=1", 1, true), pacto_estado())
		assert(pacto_definir(55, true) ~= "ok")`)
}

func TestTriboDestravarNaoMostraSenha(t *testing.T) {
	conferirTribo(t, grupoTribo(t, "1"), `
		PASSOS(3)
		assert(pacto_destravar("segredo") == "ok" and SENHA_USADA == "segredo")
		assert(not string.find(pacto_estado(), "segredo", 1, true))`)
}
