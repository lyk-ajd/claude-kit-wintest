# 키트 전체 윈도우 측정(win-kit-check.py)을 Windows PowerShell 5.1 과 PowerShell 7 로 돌린다.
#   powershell.exe -NoProfile -ExecutionPolicy Bypass -File test\ci.ps1 -OutDir <결과 폴더>
# 꾸러미(사이트에서 받는 것과 같은 setup-kit.tar.gz)를 임시 폴더에 Git Bash tar 로 풀고, 가짜 홈에 전역 층을 깔아
# settings 의 훅 명령을 Git Bash 로 그대로 돌리고, 훅 동작 · 자체 시험 · 묶음 스크립트를 잰다. 실패 줄이 하나라도 있으면 끝 코드 1.
param([string]$OutDir = '')
$ErrorActionPreference = 'Continue'
[Console]::OutputEncoding = New-Object System.Text.UTF8Encoding $false
$OutputEncoding = New-Object System.Text.UTF8Encoding $false
$env:PYTHONIOENCODING = 'utf-8'
if ($env:OS -ne 'Windows_NT') { Write-Output '이 시험은 윈도우에서만 돕니다.'; exit 2 }
$Here = $PSScriptRoot
$Top = Split-Path -Parent $Here
$Id8 = [guid]::NewGuid().ToString('N').Substring(0, 8)
$Base = $(if ($env:RUNNER_TEMP) { $env:RUNNER_TEMP } else { [System.IO.Path]::GetTempPath() })
$Root = Join-Path $Base ('km-ci-' + $Id8)
if (-not $OutDir) { $OutDir = Join-Path $Base ('km-out-' + $Id8) }
New-Item -ItemType Directory -Path $Root, $OutDir -Force | Out-Null
$Bash = Join-Path $env:ProgramFiles 'Git\bin\bash.exe'
if (-not (Test-Path $Bash)) { $Bash = (Get-Command bash -ErrorAction Stop).Source }
$env:BASH_EXE = $Bash
Write-Output ('셸 ' + $PSVersionTable.PSVersion + ' / bash: ' + $Bash + ' / 시험 폴더: ' + $Root)
# Git Bash 의 tar 는 D: 를 원격 호스트로 읽어서 cygpath 로 바꿔 넘긴다. Windows PowerShell 5.1 은 바깥 명령 인자 속 큰따옴표를 지우므로
# (첫 실행 47504113166 에서 5.1 만 풀기 실패) 따옴표가 든 줄은 셸 파일에 두고 경로만 인자로 넘긴다
$tgz = (Join-Path $Top 'setup-kit.tar.gz') -replace '\\', '/'
$dst = $Root -replace '\\', '/'
& $Bash (Join-Path $Here 'untar.sh') $tgz $dst
if (-not (Test-Path (Join-Path $Root 'conductor-kit\MANIFEST.sha256'))) { Write-Output '실패 | 꾸러미 풀기'; exit 1 }
$py = (Get-Command python -ErrorAction Stop).Source
& $py --version
# 업데이트 플러그인 시험은 진짜 claude CLI 의 plugin 명령을 쓴다(로그인 · 모델 없이 됨)
if (-not (Get-Command claude -ErrorAction SilentlyContinue)) { npm install -g '@anthropic-ai/claude-code' 2>&1 | Select-Object -Last 1 | ForEach-Object { Write-Output ('claude 받기: ' + $_) } }
& $py (Join-Path $Here 'win-kit-check.py') (Join-Path $Root 'conductor-kit') $OutDir
$r = Join-Path $OutDir 'result.txt'
if (-not (Test-Path $r)) { Write-Output '실패 | 결과 파일 없음'; exit 1 }
$lines = @(Get-Content -LiteralPath $r -Encoding UTF8)
$bad = @($lines | Where-Object { $_ -like '실패 |*' })
Write-Output ('---- 실패 줄 ' + $bad.Count + ' / ' + $lines[-1])
$bad | ForEach-Object { Write-Output $_ }
if ($bad.Count -gt 0) { exit 1 }
exit 0
