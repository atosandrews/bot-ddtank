package script

import (
	"strings"
	"testing"

	lua "github.com/yuin/gopher-lua"
)

// Sala e pacotes de mentira: a conta 117364 no lugar 2 da sala 4.
const salaDeMentira = `
	room = {state = function() return {id = 4, started = false, players = {{id = 80728, place = 0}, {id = 117364, place = 2}}} end}
	local recibo = actions.get
	actions.get = function(id) assert(id == 1 or id == 2 or id == 9, "recibo sem o id do comando"); return recibo(id) end
`

func rodarComPacotes(t *testing.T, m *mochilaFalsa, pacotes string) *lua.LState {
	t.Helper()
	L := m.estado(t)
	if err := L.DoString(salaDeMentira + `
		C = require("correio").new({instancia = "pintinho"}); correio_iniciar({simular = false})
		C:observar({direction = "ServerToClient", code = 94, status = "decoded", fields = {subcommand = 15, player_states = {2, 1, 1, 0, 0, 0, 0, 0}}})
		C:observar({direction = "ServerToClient", code = 38, fields = {gold = 12345}})
	`); err != nil {
		t.Fatal(err)
	}
	for i := 0; i < 5000; i++ {
		m.relogio += 0.25
		if err := L.DoString(`C:tick() ` + pacotes); err != nil {
			t.Fatal(err)
		}
		if f := L.GetField(L.GetGlobal("C"), "fase").String(); f == "concluido" || f == "erro" {
			break
		}
	}
	return L
}

func linhasDiag(status string) (r []string) {
	for _, l := range strings.Split(status, "\n") {
		if strings.HasPrefix(l, "diag: ") {
			r = append(r, l)
		}
	}
	return
}

const recusaDoJogo = `
	if C.pendente and C.pendente.tipo == "mandar" and not C.pendente.avisado then
		C.pendente.avisado = true
		C:observar({direction = "ServerToClient", code = 3, fields = {kind = 1, message = "Saia da sala para mandar"}})
		C:observar({direction = "ServerToClient", code = 117})
		C:observar({direction = "ClientToServer", code = 116, fields = {}})
	end
`

// Carta ignorada: o relatório mostra o recibo, a mensagem do servidor, os pacotes e a situação na sala.
func TestCorreioDiagnosticoCartaIgnorada(t *testing.T) {
	m := carregarMochila(t)
	m.ignorarEnviosAte = -1
	L := rodarComPacotes(t, m, recusaDoJogo)
	defer L.Close()
	linhas := linhasDiag(statusCorreio(t, L))
	if len(linhas) == 0 {
		t.Fatalf("sem registro:\n%s", statusCorreio(t, L))
	}
	for _, trecho := range []string{"SEM CONFIRMAÇÃO mandar", "recibo=sent", "mensagens=1:Saia da sala para mandar",
		"pacotes=117x1,3x1", "sala 4 lugar 2 pronto", "ouro=12345"} {
		if !strings.Contains(linhas[0], trecho) {
			t.Fatalf("falta %q em %s", trecho, linhas[0])
		}
	}
	if strings.Contains(linhas[0], "116x") {
		t.Fatalf("contou pacote do cliente: %s", linhas[0])
	}
	t.Log(linhas[0])
}

// Carta aceita: só uma linha "ok" por execução, para comparar; a execução seguinte começa do zero.
func TestCorreioDiagnosticoSoPrimeiraAceita(t *testing.T) {
	m := carregarMochila(t)
	L := rodarComPacotes(t, m, "")
	defer L.Close()
	linhas := linhasDiag(statusCorreio(t, L))
	if len(linhas) != 1 || !strings.Contains(linhas[0], "diag: ok mandar") {
		t.Fatalf("linhas = %v", linhas)
	}
	if err := L.DoString(`correio_iniciar({simular = false})`); err != nil {
		t.Fatal(err)
	}
	if l := linhasDiag(statusCorreio(t, L)); len(l) != 0 {
		t.Fatalf("a execução nova guardou o registro da anterior: %v", l)
	}
}

// O registro não muda o trabalho: com e sem pacotes, as mesmas vendas e as mesmas cartas, no mesmo instante.
func TestCorreioDiagnosticoNaoMudaOTrabalho(t *testing.T) {
	a, b := carregarMochila(t), carregarMochila(t)
	a.ignorarEnviosAte, b.ignorarEnviosAte = 150, 150
	la := rodarComPacotes(t, a, recusaDoJogo)
	defer la.Close()
	lb := rodarCorreio(t, b, `correio_iniciar({simular = false})`) // sem room: o registro não pode depender dele
	defer lb.Close()
	if strings.Join(a.vendidos, ",") != strings.Join(b.vendidos, ",") || strings.Join(a.cartas, ",") != strings.Join(b.cartas, ",") ||
		a.relogio != b.relogio || a.ignorados != b.ignorados {
		t.Fatalf("mudou: %d/%d vendas, %d/%d cartas, %v/%v s", len(a.vendidos), len(b.vendidos), len(a.cartas), len(b.cartas), a.relogio, b.relogio)
	}
}

// Pacotes estranhos e API ausente não podem dar erro nem parar o correio; o registro tem limite.
func TestCorreioDiagnosticoResisteAErros(t *testing.T) {
	m := carregarMochila(t)
	m.ignorarEnviosAte = -1
	L := rodarComPacotes(t, m, `
		actions = nil
		room = {state = function() error("sem sala") end}
		C:observar({}); C:observar({direction = "ServerToClient"})
		C:observar({direction = "ServerToClient", code = 94, fields = {subcommand = 15}})
		for i = 1, 20 do C:observar({direction = "ServerToClient", code = 3, fields = {kind = 1, message = string.rep("x", 500)}}) end
	`)
	defer L.Close()
	linhas := linhasDiag(statusCorreio(t, L))
	if len(linhas) == 0 || len(linhas) > 40 || len(linhas[0]) > 1000 || !strings.Contains(linhas[0], "recibo=?") {
		t.Fatalf("linhas=%d %v", len(linhas), linhas)
	}
}
