package player

type BagLock struct {
	Revision  uint64
	Operation int32
	Success   bool
	Message   string
}

// FusionPreview é a última prévia da fusão do Ferreiro (pacote 76): o que pode sair e a chance (%).
type FusionPreview struct {
	Revision uint64
	Results  []FusionResult
	Bound    bool
}

type FusionResult struct {
	TemplateID, ValidDate, Rate int32
}
