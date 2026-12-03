package script

import (
	"strings"
	"testing"

	lua "github.com/yuin/gopher-lua"
)

// 02/12: as 3 convidadas do Formigueiro e da Olimpíadas ficaram com captcha pendente. O farm, que resolve
// captcha, estava parado pelo correio, e o jogo recusou todas as cartas ("Você tem um captcha pendente.").
// Captcha falso: "certa" é a resposta aceita; resposta errada troca a imagem (revisão nova).
const captchaFalso = `
	CAP = {required = true, known = true, revision = 1}
	RESPOSTAS, LEITURAS = {}, 0
	LEITOR = function(rev) return rev == 1 and "certa" or "certa" end
	captcha = {
		state = function() return {required = CAP.required, known = CAP.known, revision = CAP.revision} end,
		solve = function()
			LEITURAS = LEITURAS + 1
			return {status = "solved", revision = CAP.revision, text = LEITOR(CAP.revision), confidence = 0.9}
		end,
		answer = function(a)
			RESPOSTAS[#RESPOSTAS + 1] = a.revision .. ":" .. a.text
			if a.text == "certa" then CAP.required = false else CAP.revision = CAP.revision + 1 end
			return 900 + #RESPOSTAS
		end,
	}
`

func rodarCorreioComCaptcha(t *testing.T, m *mochilaFalsa, extra string) *lua.LState {
	t.Helper()
	L := m.estado(t)
	if err := L.DoString(captchaFalso + extra + `
		C = require("correio").new({instancia = "pintinho"}); correio_iniciar({simular = false})`); err != nil {
		t.Fatal(err)
	}
	m.ignorarEnviosAte = -1 // com captcha pendente o jogo ignora as cartas
	for i := 0; i < 5000; i++ {
		m.relogio += 0.25
		if err := L.DoString(`C:tick()`); err != nil {
			t.Fatal(err)
		}
		if L.GetField(L.GetGlobal("CAP"), "required") == lua.LFalse {
			m.ignorarEnviosAte = 0
		}
		if f := L.GetField(L.GetGlobal("C"), "fase").String(); f == "concluido" || f == "erro" {
			break
		}
	}
	return L
}

func respostasCaptcha(t *testing.T, L *lua.LState) string {
	t.Helper()
	if err := L.DoString(`__r = table.concat(RESPOSTAS, ",")`); err != nil {
		t.Fatal(err)
	}
	return L.GetGlobal("__r").String()
}

func TestCorreioResolveCaptchaAntesDeMandar(t *testing.T) {
	m := carregarMochila(t)
	L := rodarCorreioComCaptcha(t, m, "")
	defer L.Close()
	status := statusCorreio(t, L)
	if fase := L.GetField(L.GetGlobal("C"), "fase").String(); fase != "concluido" {
		t.Fatalf("fase = %s\n%s", fase, status)
	}
	if r := respostasCaptcha(t, L); r != "1:certa" {
		t.Fatalf("respostas = %q", r)
	}
	if len(m.enviados) == 0 || m.ignorados != 0 || strings.Contains(status, "ficou na mochila") {
		t.Fatalf("enviados=%d ignorados=%d\n%s", len(m.enviados), m.ignorados, status)
	}
	if !strings.Contains(status, "captcha: 1 resposta(s), 1 resolvido(s)") {
		t.Fatal(status)
	}
}

// Resposta errada: o jogo manda imagem nova; responde uma vez por imagem, nunca repete na mesma.
func TestCorreioCaptchaErradoRespondeSoNaImagemNova(t *testing.T) {
	m := carregarMochila(t)
	L := rodarCorreioComCaptcha(t, m, `LEITOR = function(rev) return rev == 1 and "errada" or "certa" end`)
	defer L.Close()
	if fase := L.GetField(L.GetGlobal("C"), "fase").String(); fase != "concluido" {
		t.Fatalf("fase = %s\n%s", fase, statusCorreio(t, L))
	}
	if r := respostasCaptcha(t, L); r != "1:errada,2:certa" {
		t.Fatalf("respostas = %q", r)
	}
}

// Respondida e o jogo não tira o captcha nem troca a imagem: não responde de novo; erro em 5 min.
func TestCorreioCaptchaSemRespostaDoJogoParaComErro(t *testing.T) {
	m := carregarMochila(t)
	L := rodarCorreioComCaptcha(t, m, `captcha.answer = function(a) RESPOSTAS[#RESPOSTAS + 1] = a.revision .. ":" .. a.text; return 901 end`)
	defer L.Close()
	status := statusCorreio(t, L)
	if fase := L.GetField(L.GetGlobal("C"), "fase").String(); fase != "erro" || !strings.Contains(status, "captcha pendente por 5 min") {
		t.Fatalf("fase = %s\n%s", fase, status)
	}
	if r := respostasCaptcha(t, L); r != "1:certa" {
		t.Fatalf("respondeu de novo na mesma imagem: %q", r)
	}
	if len(m.enviados) != 0 {
		t.Fatalf("mandou %d cartas com captcha pendente", len(m.enviados))
	}
}

// Farm rodando (correio parado, sem pausa): o captcha é do farm; o correio não mexe.
func TestCorreioCaptchaComFarmRodandoNaoMexe(t *testing.T) {
	m := carregarMochila(t)
	L := m.estado(t)
	defer L.Close()
	if err := L.DoString(captchaFalso + `C = require("correio").new({instancia = "pintinho"})
		for _ = 1, 20 do C:tick() end`); err != nil {
		t.Fatal(err)
	}
	if r := respostasCaptcha(t, L); r != "" {
		t.Fatalf("respondeu com o farm rodando: %q", r)
	}
	// Na pausa do coordenador (antes da vez da conta), o farm está parado: aí o correio resolve.
	if err := L.DoString(`correio_pausar(600); for _ = 1, 20 do C:tick() end`); err != nil {
		t.Fatal(err)
	}
	if r := respostasCaptcha(t, L); r != "1:certa" {
		t.Fatalf("não resolveu na pausa: %q", r)
	}
}
