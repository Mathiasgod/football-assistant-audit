$ErrorActionPreference = "Stop"

$ProjectDir = Split-Path -Parent $MyInvocation.MyCommand.Path
Set-Location $ProjectDir

Write-Host "Assistant football d'aide a la decision. Aucune mise automatique. SOFTWARE_APPROVED = 0."

$env:PYTHONPATH = "src"

if (-not (Get-Command python -ErrorAction SilentlyContinue)) {
    Write-Host "Python n'est pas disponible dans le PATH."
    Write-Host "Ouvrir un PowerShell ou Python est installe, puis relancer depuis le dossier projet."
    exit 1
}

python -c "import importlib.util, sys; sys.exit(0 if importlib.util.find_spec('streamlit') else 1)"
if ($LASTEXITCODE -ne 0) {
    Write-Host "Streamlit n'est pas installe dans cet environnement."
    Write-Host 'Depuis ce dossier, lancer : pip install -e ".[ui]"'
    Write-Host "Ou : pip install streamlit"
    exit 1
}

python -m streamlit run app.py
