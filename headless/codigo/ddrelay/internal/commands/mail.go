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
