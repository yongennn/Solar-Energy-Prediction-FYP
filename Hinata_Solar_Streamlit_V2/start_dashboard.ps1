$ErrorActionPreference = 'Stop'
Set-Location -LiteralPath $PSScriptRoot
python -B -m streamlit run (Join-Path $PSScriptRoot 'app.py') --server.address 127.0.0.1 --server.port 8505
