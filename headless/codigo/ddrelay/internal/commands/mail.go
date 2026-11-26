package commands

// SellItem: pacote 127 (REClAIM_GOODS), igual a SellGoodsFrame.ok do cliente.
type SellItem struct {
	BagType, Place, Count int32
}

func (SellItem) Name() string { return "sell_item" }

// SendMail: pacote 116 (SEND_MAIL), igual a WritingView.__send do cliente sem cobrança:
// apelido, título, conteúdo, pago=false, horas=0, dinheiro=0 e 4 anexos (só o primeiro usado).
type SendMail struct {
	Nickname, Title, Content string
	BagType, Place           int32
}

func (SendMail) Name() string { return "send_mail" }

// GetMailAttachment: pacote 113 (GET_MAIL_ATTACHMENT), igual a MailManager.getAnnexToBag.
type GetMailAttachment struct {
	MailID, Kind int32
}

func (GetMailAttachment) Name() string { return "get_mail_attachment" }

// MailAttachmentSlots é MailManager.NUM_OF_WRITING_DIAMONDS no cliente.
const MailAttachmentSlots = 4

// CauldronWithdraw: pacote 410 (CAULDRON), igual a GameSocketOut.sendCauldronWithdraw: byte 6, template, quantidade.
type CauldronWithdraw struct {
	TemplateID, Count int32
}

func (CauldronWithdraw) Name() string { return "cauldron_withdraw" }

// MoveGoods: pacote 49 (CHANGE_PLACE_GOODS), igual a GameSocketOut.sendMoveGoods: byte bolsa, int posição,
// byte bolsa destino, int posição destino (-1 = primeira livre), int quantidade, bool.
type MoveGoods struct {
	FromBag, FromPlace, ToBag, ToPlace, Count int32
	Flag                                      bool
}

func (MoveGoods) Name() string { return "move_goods" }

// ItemFusion: pacote 78 (ITEM_FUSION), igual a GameSocketOut.sendItemFusion: 0 = prévia, 1 = fundir.
type ItemFusion struct {
	Operation int32
}

func (ItemFusion) Name() string { return "item_fusion" }
