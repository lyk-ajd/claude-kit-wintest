# Orca 알림 띄우기 · 탭 정리(지휘자 층) 윈도우 시험: GitHub Actions(windows-latest)에서 Windows PowerShell 5.1 과 PowerShell 7 둘 다로 돈다.
#   powershell.exe -NoProfile -ExecutionPolicy Bypass -File test\ci.ps1 -OutDir <결과 폴더>
#   pwsh -NoProfile -File test\ci.ps1 -OutDir <결과 폴더>
# 줄마다 "통과 | 실패 | 못 봄" 과 까닭을 찍고, 실패가 하나라도 있으면 끝 코드 1.
# 설치(명세 6절 줄) → 한 번 돌리기(단위 시험 · --dry · --quiet) → 진짜 Orca 로 벨 · 탭 정리 → 지우기(명세 되돌리기 줄).
# 안전: 임시 폴더 하나(<임시>\tt-ci-*) 안에서만 만들고, Orca 는 공식 설치 파일을 sha512 로 확인한 뒤 이 일회용 러너에만 깐다.
param([string]$OutDir = '')
$ErrorActionPreference = 'Continue'
[Console]::OutputEncoding = New-Object System.Text.UTF8Encoding $false
$OutputEncoding = New-Object System.Text.UTF8Encoding $false
$env:PYTHONIOENCODING = 'utf-8'

$Here = $PSScriptRoot
$Top = Split-Path -Parent $Here
if ($env:OS -ne 'Windows_NT') { Write-Output '이 시험은 윈도우에서만 돕니다.'; exit 2 }
$ShellName = $(if ($PSVersionTable.PSEdition -eq 'Core') { 'pwsh ' + $PSVersionTable.PSVersion } else { 'powershell ' + $PSVersionTable.PSVersion })
Write-Output ('시험 시작: ' + $ShellName)

$Results = New-Object System.Collections.ArrayList
$script:Cur = $null
function Pass { param([string]$Why = '') $script:Cur = @('통과', $Why) }
function Fail { param([string]$Why = '') $script:Cur = @('실패', $Why) }
function Skip { param([string]$Why = '') $script:Cur = @('못 봄', $Why) }
function Add-Line { param([string]$Line) Write-Output $Line; [void]$Results.Add($Line) }
function Check {
    param([string]$Name, [scriptblock]$Body)
    $script:Cur = $null
    try { & $Body | Out-Null } catch { Fail ('시험 코드 오류: ' + $_.Exception.Message + ' (' + $_.InvocationInfo.ScriptLineNumber + '줄)') }
    if (-not $script:Cur) { Fail '결과를 정하지 못함' }
    Add-Line ('{0} | {1} | {2}' -f $script:Cur[0], $Name, ($script:Cur[1] -replace '\s+', ' '))
}
function Run-Py {
    param([string[]]$PyArgs, [hashtable]$Vars = @{})
    $old = @{}
    foreach ($k in $Vars.Keys) { $old[$k] = [Environment]::GetEnvironmentVariable($k); [Environment]::SetEnvironmentVariable($k, $Vars[$k]) }
    $out = & $script:Py @PyArgs 2>&1 | ForEach-Object { "$_" }
    $code = $LASTEXITCODE
    foreach ($k in $Vars.Keys) { [Environment]::SetEnvironmentVariable($k, $old[$k]) }
    return @{ Code = $code; Out = ($out -join "`n") }
}

$Id8 = [guid]::NewGuid().ToString('N').Substring(0, 8)
$Base = $(if ($env:RUNNER_TEMP) { $env:RUNNER_TEMP } else { [System.IO.Path]::GetTempPath() })
$Root = Join-Path $Base ('tt-ci-' + $Id8)
if (-not $OutDir) { $OutDir = Join-Path $Base ('tt-out-' + $Id8) }
New-Item -ItemType Directory -Path $Root, $OutDir -Force | Out-Null
$Cond = Join-Path $Root '지휘자 프로젝트'
$Other = Join-Path $Root '다른 프로젝트'
$Src = Join-Path $Top 'conductor\.claude\conductor'
$Dst = Join-Path $Cond '.claude\conductor'
$State = Join-Path $Root 'tt-state'
$script:Py = (Get-Command python -ErrorAction SilentlyContinue).Source
Write-Output ('시험 폴더: ' + $Root + ' / 파이썬: ' + $script:Py)

Check '파이썬 있음' { if ($script:Py) { Pass (& $script:Py --version 2>&1) } else { Fail 'python 없음' } }

foreach ($p in $Cond, $Other) {
    New-Item -ItemType Directory -Path $p -Force | Out-Null
    git -C $p init -q 2>&1 | Out-Null
    Set-Content -Path (Join-Path $p 'README.md') -Value 'test' -Encoding utf8
    git -C $p add -A 2>&1 | Out-Null
    git -C $p -c user.name=t -c user.email=t@example.invalid commit -q -m init 2>&1 | Out-Null
}

# 1) 설치
Check '설치(지휘자 프로젝트 .claude\conductor 에 공용 함수)' {
    New-Item -ItemType Directory -Path (Join-Path $Dst 'lib') -Force | Out-Null
    Copy-Item (Join-Path $Src '*.*') $Dst
    Copy-Item (Join-Path $Src 'lib\*.py') (Join-Path $Dst 'lib')
    if (Test-Path (Join-Path $Dst 'lib\orca_bell.py')) { Pass $Dst } else { Fail '빠짐' }
}
$Stub = Join-Path $Root 'bin\claude.exe'
Check '가짜 claude.exe 만들기' {
    New-Item -ItemType Directory -Path (Split-Path $Stub) -Force | Out-Null
    $o = & "$env:WINDIR\Microsoft.NET\Framework64\v4.0.30319\csc.exe" /nologo /codepage:65001 "/out:$Stub" (Join-Path $Here 'stub.cs') 2>&1
    if (Test-Path $Stub) { Pass $Stub } else { Fail ($o -join ' ') }
}
foreach ($t in 'test_orca_bell', 'test_tab_tidy', 'test_mem_care', 'test_duty_watch', 'test_acct_gate') {
    Check ('단위 시험 ' + $t) {
        $r = Run-Py @('-I', '-B', (Join-Path $Src ('lib\' + $t + '.py'))) @{ ORCA_BIN = 'C:\nonexistent' }
        $last = @($r.Out -split "`n" | Where-Object { $_.Trim() })[-1]
        if ($r.Code -eq 0) { Pass $last } else { Fail (((@($r.Out -split "`n" | Where-Object { $_ -match '^(실패|틀림)' }) + @($r.Out -split "`n" | Select-Object -Last 4)) -join ' / ')) }
    }
}
Check '깔린 mem-care.py --dry 가 멈추지 않고 돎' {
    $r = Run-Py @('-I', (Join-Path $Dst 'mem-care.py'), '--dry')
    if ($r.Code -eq 0) { Pass $r.Out } else { Fail $r.Out }
}
$Real = ''
Check '진짜 Claude Code 깔기(npm 공식 꾸러미, 로그인 없이 첫 화면만)' {
    $o = npm install -g '@anthropic-ai/claude-code' 2>&1
    $c = Get-Command claude -ErrorAction SilentlyContinue
    if ($c) { $script:Real = 'claude'; Pass ((& claude --version 2>&1) -join ' ') } else { Skip (($o | Select-Object -Last 3) -join ' ') }
}

# 3) 진짜 Orca 로 벨 · 탭 정리
$OrcaExe = Join-Path $env:LOCALAPPDATA 'Programs\orca\Orca.exe'
if (-not (Test-Path $OrcaExe)) {
    Check 'Orca 공식 설치 파일 받고 sha512 확인 뒤 조용히 깔기' {
        $d = Join-Path $Base 'orca-dl'; New-Item -ItemType Directory -Path $d -Force | Out-Null
        $ProgressPreference = 'SilentlyContinue'
        Invoke-WebRequest -UseBasicParsing -Uri 'https://github.com/stablyai/orca/releases/latest/download/latest.yml' -OutFile (Join-Path $d 'latest.yml')
        Invoke-WebRequest -UseBasicParsing -Uri 'https://github.com/stablyai/orca/releases/latest/download/orca-windows-setup.exe' -OutFile (Join-Path $d 'orca-windows-setup.exe')
        $yml = Get-Content (Join-Path $d 'latest.yml') -Raw
        $want = $null; $lines = $yml -split "`n"
        for ($i = 0; $i -lt $lines.Count; $i++) { if ($lines[$i] -match 'url:\s*orca-windows-setup\.exe') { for ($j = $i; $j -lt [Math]::Min($i + 4, $lines.Count); $j++) { if ($lines[$j] -match 'sha512:\s*(\S+)') { $want = $Matches[1]; break } } } }
        if (-not $want -and $yml -match '(?m)^sha512:\s*(\S+)') { $want = $Matches[1] }
        $hex = (Get-FileHash (Join-Path $d 'orca-windows-setup.exe') -Algorithm SHA512).Hash
        $bytes = New-Object byte[] ([int]($hex.Length / 2)); for ($k = 0; $k -lt $bytes.Length; $k++) { $bytes[$k] = [Convert]::ToByte($hex.Substring($k * 2, 2), 16) }
        if ([Convert]::ToBase64String($bytes) -ne $want) { Fail 'sha512 다름: 깔지 않음'; return }
        $p = Start-Process -FilePath (Join-Path $d 'orca-windows-setup.exe') -ArgumentList '/S' -PassThru -Wait
        Start-Sleep -Seconds 5
        if (Test-Path $OrcaExe) { Pass ('끝 코드 ' + $p.ExitCode + ' · 판 ' + (Get-Item $OrcaExe).VersionInfo.ProductVersion) } else { Fail ('Orca.exe 없음, 끝 코드 ' + $p.ExitCode) }
    }
}
if (Test-Path $OrcaExe) {
    # 앞 셸 시험이 남긴 Orca 상태(설정 · 저장소 · 워크트리)와 가짜 세션 기록을 지우고 처음 켠 컴퓨터로 시작한다(일회용 러너)
    Get-Process -Name Orca, claude -ErrorAction SilentlyContinue | Stop-Process -Force -ErrorAction SilentlyContinue
    Start-Sleep -Seconds 3
    foreach ($d in (Join-Path $env:APPDATA 'orca'), (Join-Path $env:USERPROFILE 'orca'), (Join-Path $env:USERPROFILE '.claude\sessions'), (Join-Path $env:USERPROFILE '.claude\projects\tt')) {
        if (Test-Path $d) { Remove-Item -Recurse -Force $d -ErrorAction SilentlyContinue }
    }
    $app = Start-Process -FilePath $OrcaExe -PassThru
    Start-Sleep -Seconds 20
    $r = Run-Py @('-I', (Join-Path $Here 'bell_check.py'), $Cond, $Other, $Stub, $script:Real)
    Set-Content -Path (Join-Path $OutDir ('orca-' + $Id8 + '.txt')) -Value $r.Out -Encoding utf8
    $got = 0
    foreach ($l in ($r.Out -split "`n")) { if ($l -match '^(통과|실패|못 봄) \| ') { Add-Line $l; $got++ } }
    Write-Output '--- 원문'; Write-Output $r.Out; Write-Output '---'
    if ($got -eq 0) { Add-Line ('실패 | 진짜 Orca 벨 시험이 줄을 못 냄 | ' + ($r.Out -replace '\s+', ' ')) }
    $r = Run-Py @('-I', (Join-Path $Here 'tidy_check.py'), $Cond, $Other, $Stub)
    Set-Content -Path (Join-Path $OutDir ('tidy-' + $Id8 + '.txt')) -Value $r.Out -Encoding utf8
    $got = 0
    foreach ($l in ($r.Out -split "`n")) { if ($l -match '^(통과|실패|못 봄) \| ') { Add-Line $l; $got++ } }
    Write-Output '--- 원문'; Write-Output $r.Out; Write-Output '---'
    if ($r.Code -ne 0 -or $got -eq 0) { Add-Line ('실패 | 진짜 Orca 탭 정리 시험이 끝까지 못 감 | 끝 코드 ' + $r.Code + ' ' + (($r.Out -split "`n" | Select-Object -Last 6) -join ' ')) }
    Get-Process -Name Orca -ErrorAction SilentlyContinue | Stop-Process -Force -ErrorAction SilentlyContinue
    Get-Process -Name claude -ErrorAction SilentlyContinue | Stop-Process -Force -ErrorAction SilentlyContinue
} else {
    Add-Line '못 봄 | 진짜 Orca 벨 | Orca 를 못 깖'
}

$pass = @($Results | Where-Object { $_ -like '통과 |*' }).Count
$fail = @($Results | Where-Object { $_ -like '실패 |*' }).Count
$skip = @($Results | Where-Object { $_ -like '못 봄 |*' }).Count
$sum = "합계: 통과 $pass · 실패 $fail · 못 봄 $skip ($ShellName)"
Write-Output $sum
Set-Content -Path (Join-Path $OutDir ('result-' + $Id8 + '.txt')) -Value (($Results + $sum) -join "`r`n") -Encoding utf8
Remove-Item -Recurse -Force $Root -ErrorAction SilentlyContinue
if ($fail -gt 0) { exit 1 } else { exit 0 }
