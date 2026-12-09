# Cadastra no app ddbot-olimpiadas SO a senha da mochila da RaaTatuador01 (id 9572), lida de
# ddbot\senha_RaaTatuador01.txt (colada pelo usuario). Nao mexe no cookie. Nenhum valor aparece na tela.
$ErrorActionPreference = "Stop"
$fly = "$env:USERPROFILE\.fly\bin\flyctl.exe"
$arquivo = "$env:USERPROFILE\ddbot\senha_RaaTatuador01.txt"

$s = ""
if (Test-Path $arquivo) { $s = ((Get-Content $arquivo -Raw -Encoding UTF8) -replace [string][char]0xFEFF, "").Trim() }
if (-not $s) { Write-Host "ERRO: o arquivo senha_RaaTatuador01.txt esta vazio" -ForegroundColor Red; Read-Host "Enter para sair"; exit 1 }
if ($s -match "\s") { Write-Host "ERRO: o arquivo deve ter so a senha, numa linha, sem espacos" -ForegroundColor Red; Read-Host "Enter para sair"; exit 1 }
& $fly secrets set "SENHA_MOCHILA_9572=$s" -a ddbot-olimpiadas --stage
$s = $null
Clear-Content $arquivo
Write-Host "Senha gravada no Fly e apagada do arquivo do PC." -ForegroundColor Green

Write-Host ""
Write-Host "Segredos do app ddbot-olimpiadas (so os nomes). Tem que aparecer SENHA_MOCHILA_9572:" -ForegroundColor Green
& $fly secrets list -a ddbot-olimpiadas
Read-Host "Pronto. Enter para fechar"
