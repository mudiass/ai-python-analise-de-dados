param(
    [ValidateSet("regex", "ia", "comparar")]
    [string]$ModoLaudos = "comparar"
)

$ErrorActionPreference = "Stop"
$ProjectRoot = Split-Path -Parent $PSScriptRoot
Set-Location $ProjectRoot

Write-Host "[$(Get-Date -Format s)] Iniciando rotina Bari em $ProjectRoot"
py src/main.py
if ($LASTEXITCODE -ne 0) {
    throw "A análise do funil falhou (código $LASTEXITCODE). Consulte o log exibido pelo programa."
}

py src/extracao_laudos.py --modo $ModoLaudos
if ($LASTEXITCODE -ne 0) {
    throw "A extração dos laudos falhou (código $LASTEXITCODE). Confira servidor/modelo de IA ou use -ModoLaudos regex."
}

$LaudosJson = Join-Path $ProjectRoot "output\laudos_extraidos.json"
if (-not (Test-Path $LaudosJson)) {
    $LaudosJson = Join-Path $env:TEMP "desafio_bari_output\laudos_extraidos.json"
}
py src/auditoria_laudos.py --json $LaudosJson
if ($LASTEXITCODE -ne 0) {
    throw "A auditoria dos campos de área/ano falhou (código $LASTEXITCODE)."
}

py -m unittest discover -s tests -v
if ($LASTEXITCODE -ne 0) {
    throw "Os testes falharam (código $LASTEXITCODE); não considere a saída validada."
}

Write-Host "[$(Get-Date -Format s)] Rotina concluída. Confira os caminhos de saída impressos acima."
