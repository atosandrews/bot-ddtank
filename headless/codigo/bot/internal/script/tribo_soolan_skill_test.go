package script

import (
	"strings"
	"testing"

	lua "github.com/yuin/gopher-lua"
)

// Fala do Soolan na skill que espalha as contas (vídeo de 01/12) e a do golpe seguinte.
const espalha = `T.on_packet({direction = "ServerToClient", status = "decoded", code = 91,
	fields = {subcommand = 59, living_id = CHEFE.id, say_type = 0, text = "Onde poderá se esconder? Fique do meu lado!"}}); `
const furia = `T.on_packet({direction = "ServerToClient", status = "decoded", code = 91,
	fields = {subcommand = 59, living_id = CHEFE.id, say_type = 0, text = "A fúria de Piatan!"}}); `

// 03/12, regra do usuário: no estágio 4 é só bater com tudo; perto do chefe sem a skill, não anda.
func TestTriboSoolanSemSkillSoBate(t *testing.T) {
	for _, dx := range []int{-200, 0, 200} {
		saida, _ := jogarTribo(t, `POR(CHEFE, 750); POR(EU, `+itoa(750+dx)+`)`)
		if strings.Contains(saida, "anda") || !strings.Contains(saida, "tiro") {
			t.Fatalf("dx=%d: %s", dx, saida)
		}
	}
}

// Depois da fúria a janela fecha: volta a só bater.
func TestTriboSoolanFuriaFechaAJanela(t *testing.T) {
	_, L := jogarTribo(t, `POR(CHEFE, 750); POR(EU, 700); `+espalha+furia)
	if err := L.DoString(`POR(EU, 450); REVISAO = REVISAO + 1; CMD = {}; SAIDA2 = JOGAR()`); err != nil {
		t.Fatal(err)
	}
	if s := L.GetGlobal("SAIDA2").String(); strings.Contains(s, "anda") || !strings.Contains(s, "tiro") {
		t.Fatal(s)
	}
}

// Reserva: a conta atirou longe e no turno seguinte está colada no chefe sem ter andado (foi espalhada e a fala não
// chegou ou não foi reconhecida): anda.
func TestTriboSoolanEspalhadoSemFalaAnda(t *testing.T) {
	saida, L := jogarTribo(t, `POR(CHEFE, 750); POR(EU, 200)`)
	if strings.Contains(saida, "anda") || !strings.Contains(saida, "tiro") {
		t.Fatal(saida)
	}
	if err := L.DoString(`POR(EU, 760); REVISAO = REVISAO + 1; CMD = {}; SAIDA2 = JOGAR(); NOTA = tribo_status().scatter_note`); err != nil {
		t.Fatal(err)
	}
	s2 := L.GetGlobal("SAIDA2").String()
	if !strings.HasPrefix(s2, "anda") || !strings.Contains(s2, "tiro") || L.GetGlobal("NOTA").String() != "scatter by jump" {
		t.Fatalf("%s | %s", s2, L.GetGlobal("NOTA").String())
	}
	_ = lua.LNil
}

func itoa(n int) string {
	if n == 0 {
		return "0"
	}
	neg := n < 0
	if neg {
		n = -n
	}
	b := []byte{}
	for n > 0 {
		b = append([]byte{byte('0' + n%10)}, b...)
		n /= 10
	}
	if neg {
		b = append([]byte{'-'}, b...)
	}
	return string(b)
}

// Outro inimigo falando em "esconder" não abre a janela.
func TestTriboSoolanFalaDeMobNaoConta(t *testing.T) {
	saida, _ := jogarTribo(t, `POR(CHEFE, 750); POR(EU, 700); T.on_packet({direction = "ServerToClient", status = "decoded",
		code = 91, fields = {subcommand = 59, living_id = 777, say_type = 0, text = "Se eu me esconder atrás da grande máscara"}})`)
	if strings.Contains(saida, "anda") || !strings.Contains(saida, "tiro") {
		t.Fatal(saida)
	}
}
