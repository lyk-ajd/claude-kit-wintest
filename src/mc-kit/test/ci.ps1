# 메모리 돌보기(지휘자 층 mem-care.py) 윈도우 시험: GitHub Actions(windows-latest)에서 Windows PowerShell 5.1 과 PowerShell 7 둘 다로 돈다.
#   powershell.exe -NoProfile -ExecutionPolicy Bypass -File test\ci.ps1 -OutDir <결과 폴더>
#   pwsh -NoProfile -File test\ci.ps1 -OutDir <결과 폴더>
# 줄마다 "통과 | 실패 | 못 봄" 과 까닭을 찍고, 실패가 하나라도 있으면 끝 코드 1.
# 설치(명세 6절 줄) → 한 번 돌리기(단위 시험 · --dry · --quiet) → 진짜 Orca 로 재우기 한 번 → 지우기(명세 되돌리기 줄).
# 안전: 임시 폴더 하나(<임시>\mc-ci-*) 안에서만 만들고, Orca 는 공식 설치 파일을 sha512 로 확인한 뒤 이 일회용 러너에만 깐다.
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
$Root = Join-Path $Base ('mc-ci-' + $Id8)
if (-not $OutDir) { $OutDir = Join-Path $Base ('mc-out-' + $Id8) }
New-Item -ItemType Directory -Path $Root, $OutDir -Force | Out-Null
$Cond = Join-Path $Root '지휘자 프로젝트'
$Other = Join-Path $Root '다른 프로젝트'
$Src = Join-Path $Top 'conductor\.claude\conductor'
$Dst = Join-Path $Cond '.claude\conductor'
$State = Join-Path $Root 'mc-state'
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

# 1) 설치: 명세 6절 줄과 같은 파일을 같은 자리에
Check '설치(지휘자 프로젝트 .claude\conductor 에 mem-care.py · orca-call.cjs · lib 공용 함수)' {
    New-Item -ItemType Directory -Path (Join-Path $Dst 'lib') -Force | Out-Null
    foreach ($f in 'mem-care.py', 'orca-call.cjs') { Copy-Item (Join-Path $Src $f) $Dst }
    foreach ($f in 'orca_paths.py', 'winproc.py', 'test_mem_care.py') { Copy-Item (Join-Path $Src ('lib\' + $f)) (Join-Path $Dst 'lib') }
    $miss = @('mem-care.py', 'orca-call.cjs', 'lib\orca_paths.py', 'lib\winproc.py', 'lib\test_mem_care.py') | Where-Object { -not (Test-Path (Join-Path $Dst $_)) }
    if ($miss) { Fail ('빠짐: ' + ($miss -join ', ')) } else { Pass $Dst }
}
Check '문법(py_compile)' {
    $r = Run-Py @('-I', '-m', 'py_compile', (Join-Path $Dst 'mem-care.py'), (Join-Path $Dst 'lib\test_mem_care.py'))
    if ($r.Code -eq 0) { Pass } else { Fail $r.Out }
}

# 2) 한 번 돌리기
Check '단위 시험(가짜 목록 · 하루 한 번 · 알림 판단 · 실제 측정 · 명령줄)' {
    $r = Run-Py @('-I', (Join-Path $Dst 'lib\test_mem_care.py'))
    Set-Content -Path (Join-Path $OutDir ('unit-' + $Id8 + '.txt')) -Value $r.Out -Encoding utf8
    $m = [regex]::Match($r.Out, '합계 통과 (\d+) · 실패 (\d+)')
    if ($r.Code -eq 0 -and $m.Success -and $m.Groups[2].Value -eq '0') { Pass ('통과 ' + $m.Groups[1].Value + ' · 실패 0') }
    else { Fail (($r.Out -split "`n" | Where-Object { $_ -match '^실패|합계|Error|Traceback' }) -join ' / ') }
}
Check '--dry: 실제 측정 값(사용 가능 % · 커밋 % · vmmem) 찍음, Orca 없으면 못 셈' {
    $r = Run-Py @('-I', (Join-Path $Dst 'mem-care.py'), '--dry') @{ MEMCARE_STATE = $State; ORCA_BIN = 'no-such-orca' }
    if ($r.Code -eq 0 -and $r.Out -match 'avail_pct' -and $r.Out -match 'commit_pct' -and $r.Out -match 'vmmem_gb') { Pass (($r.Out -split "`n")[0]) } else { Fail $r.Out }
}
Check '--quiet: 처음 부르면 재우기를 시도하고(Orca 없음은 기록만) 조용히 0' {
    Remove-Item -Recurse -Force $State -ErrorAction SilentlyContinue
    $r = Run-Py @('-I', (Join-Path $Dst 'mem-care.py'), '--quiet') @{ MEMCARE_STATE = $State; ORCA_BIN = 'no-such-orca' }
    $log = Get-Content (Join-Path $State 'mem-care.jsonl') -Raw -Encoding utf8 -ErrorAction SilentlyContinue
    if ($r.Code -eq 0 -and -not $r.Out.Trim() -and $log -match '"kind": "measure"') { Pass ('기록 ' + (($log -split "`n").Count - 1) + '줄') } else { Fail ("코드 $($r.Code) / $($r.Out) / $log") }
}

# 3) 진짜 Orca 로 재우기 한 번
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
    $app = Start-Process -FilePath $OrcaExe -PassThru
    Start-Sleep -Seconds 20
    $r = Run-Py @('-I', (Join-Path $Here 'orca_sleep_check.py'), $Cond, $Other) @{ ORCA_BIN = '' }
    Set-Content -Path (Join-Path $OutDir ('orca-' + $Id8 + '.txt')) -Value $r.Out -Encoding utf8
    $got = 0
    foreach ($l in ($r.Out -split "`n")) { if ($l -match '^(통과|실패|못 봄) \| ') { Add-Line $l; $got++ } }
    if ($got -eq 0) { Add-Line ('실패 | 진짜 Orca 재우기 시험이 줄을 못 냄 | ' + ($r.Out -replace '\s+', ' ')) }
    Get-Process -Name Orca -ErrorAction SilentlyContinue | Stop-Process -Force -ErrorAction SilentlyContinue
    Get-CimInstance Win32_Process | Where-Object { $_.CommandLine -match 'Start-Sleep -Seconds 911' } | ForEach-Object { Stop-Process -Id $_.ProcessId -Force -ErrorAction SilentlyContinue }
} else {
    Add-Line '못 봄 | 진짜 Orca 재우기 | Orca 를 못 깖'
}

# 4) 지우기: 명세 되돌리기 줄
Check '지우기(mem-care.py · 시험 파일 · 기록 · 빼는 목록만, 공용 함수는 남김)' {
    $sd = Join-Path $Dst 'state'
    New-Item -ItemType Directory -Path $sd -Force | Out-Null
    foreach ($f in 'mem-care.json', 'mem-care.jsonl', 'mem-care-limits.json', 'sleep-keep.txt', 'other.json') { Set-Content -Path (Join-Path $sd $f) -Value '{}' -Encoding utf8 }
    Remove-Item -Force (Join-Path $Dst 'mem-care.py'), (Join-Path $Dst 'lib\test_mem_care.py')
    Remove-Item -Force (Join-Path $sd 'mem-care.json'), (Join-Path $sd 'mem-care.jsonl'), (Join-Path $sd 'mem-care-limits.json'), (Join-Path $sd 'sleep-keep.txt')
    $left = @('mem-care.py', 'lib\test_mem_care.py', 'state\mem-care.json', 'state\mem-care.jsonl', 'state\mem-care-limits.json', 'state\sleep-keep.txt') | Where-Object { Test-Path (Join-Path $Dst $_) }
    $kept = @('orca-call.cjs', 'lib\orca_paths.py', 'lib\winproc.py', 'state\other.json') | Where-Object { -not (Test-Path (Join-Path $Dst $_)) }
    if ($left -or $kept) { Fail ('남음 ' + ($left -join ',') + ' / 지워짐 ' + ($kept -join ',')) } else { Pass }
}

$pass = @($Results | Where-Object { $_ -like '통과 |*' }).Count
$fail = @($Results | Where-Object { $_ -like '실패 |*' }).Count
$skip = @($Results | Where-Object { $_ -like '못 봄 |*' }).Count
$sum = "합계: 통과 $pass · 실패 $fail · 못 봄 $skip ($ShellName)"
Write-Output $sum
Set-Content -Path (Join-Path $OutDir ('result-' + $Id8 + '.txt')) -Value (($Results + $sum) -join "`r`n") -Encoding utf8
Remove-Item -Recurse -Force $Root -ErrorAction SilentlyContinue
if ($fail -gt 0) { exit 1 } else { exit 0 }
