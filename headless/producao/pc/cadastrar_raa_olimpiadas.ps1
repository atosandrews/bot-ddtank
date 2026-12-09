# Cadastra no app ddbot-olimpiadas o login (cookie) e, se der, a senha da mochila da RaaTatuador01 (conta CAMILACANHAO).
# Cookie: do arquivo ddbot\cookie_RaaTatuador01.txt (colado pelo usuario); vazio = usa a copia de 30/11
# (ddbot\olimpiadas2\sessao_lider.json). Nenhum valor aparece na tela. Rodar uma vez; depois avisar o Claude.
$ErrorActionPreference = "Stop"
# O PowerShell 5.1 manda um BOM pelo pipe; por isso o valor vai como argumento do 'secrets set'.
$OutputEncoding = New-Object System.Text.UTF8Encoding $false
$fly = "$env:USERPROFILE\.fly\bin\flyctl.exe"
$colado = "$env:USERPROFILE\ddbot\cookie_RaaTatuador01.txt"
$sessao = "$env:USERPROFILE\ddbot\olimpiadas2\sessao_lider.json"
$senha = "$env:USERPROFILE\ddbot\senha_mochila_CAMILACANHAO.txt"

function Limpar($t) { if ($t) { (($t -replace "\s", "") -replace [string][char]0xFEFF, "") } else { "" } }

$cookie = ""
if (Test-Path $colado) { $cookie = Limpar (Get-Content $colado -Raw -Encoding UTF8) }
if ($cookie) { Write-Host "Cookie: do arquivo colado (cookie_RaaTatuador01.txt)" }
else { $cookie = (Get-Content $sessao -Raw | ConvertFrom-Json).cookie; Write-Host "Cookie: da copia de 30/11 (sessao_lider.json)" }
if (-not $cookie) { Write-Host "ERRO: nenhum cookie encontrado" -ForegroundColor Red; Read-Host "Enter para sair"; exit 1 }
& $fly secrets set "COOKIE_CAMILACANHAO=$cookie" -a ddbot-olimpiadas --stage
$cookie = $null

$s = ""
if (Test-Path $senha) { $s = (Get-Content $senha -Raw -Encoding UTF8) -replace [string][char]0xFEFF, ""; $s = $s.Trim() }
if ($s -and $s -notmatch "\s") {
    & $fly secrets set "SENHA_MOCHILA_9572=$s" -a ddbot-olimpiadas --stage
    Write-Host "Senha da mochila gravada."
} else {
    Write-Host "AVISO: senha da mochila NAO gravada (o arquivo precisa ter so a senha). O farm funciona; so o correio da RaaTatuador01 fica sem abrir a mochila." -ForegroundColor Yellow
}
$s = $null

Write-Host ""
Write-Host "Segredos do app ddbot-olimpiadas (so os nomes). O codigo do COOKIE_CAMILACANHAO deve ser diferente de 6136df25d1d87947:" -ForegroundColor Green
& $fly secrets list -a ddbot-olimpiadas
Read-Host "Pronto. Enter para fechar"
