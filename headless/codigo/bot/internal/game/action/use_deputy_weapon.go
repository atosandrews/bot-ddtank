package action

// UseDeputyWeapon seleciona a arma secundária (tecla R, ex.: Dom de anjo) para o próximo tiro do turno.
type UseDeputyWeapon struct{}

func (UseDeputyWeapon) Name() string { return "use_deputy_weapon" }
