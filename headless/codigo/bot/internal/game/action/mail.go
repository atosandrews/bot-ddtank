package action

// SellItem vende um item da mochila (botão Vender do jogo).
type SellItem struct {
	BagType, Place, Count int32
}

func (SellItem) Name() string { return "sell_item" }

// SendMail envia uma carta sem cobrança com um único anexo.
type SendMail struct {
	Nickname, Title, Content string
	BagType, Place           int32
}

func (SendMail) Name() string { return "send_mail" }

// GetMailAttachment recebe os anexos de uma carta.
type GetMailAttachment struct {
	MailID, Kind int32
}

func (GetMailAttachment) Name() string { return "get_mail_attachment" }

// CauldronWithdraw retira ingredientes do Caldeirão para a mochila.
type CauldronWithdraw struct {
	TemplateID, Count int32
}

func (CauldronWithdraw) Name() string { return "cauldron_withdraw" }

// MoveGoods move um item entre bolsas (fusão do Ferreiro: mochila <-> bolsa 12).
type MoveGoods struct {
	FromBag, FromPlace, ToBag, ToPlace, Count int32
	Flag                                      bool
}

func (MoveGoods) Name() string { return "move_goods" }

// ItemFusion pede a prévia (0) ou faz a fusão (1) com os itens já postos no Ferreiro.
type ItemFusion struct {
	Operation int32
}

func (ItemFusion) Name() string { return "item_fusion" }
