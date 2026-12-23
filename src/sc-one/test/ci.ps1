param([string]$OutDir, [string]$Part)
[Console]::OutputEncoding = [Text.Encoding]::UTF8
$d = Join-Path $PSScriptRoot '..\..\sc-kit'
Set-Location $d
1..3 | ForEach-Object { & node --test --test-reporter=spec test/unanswered.test.mjs 2>&1 | ForEach-Object { "$_" } | Select-Object -Last 60 }
exit 0
