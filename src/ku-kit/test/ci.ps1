# 업데이트 도구(kit-update.py)와 기다리는 일 감시(waits.py) 윈도우 시험: windows-latest 에서 Windows PowerShell 5.1 과 PowerShell 7 둘 다로 돈다.
#   powershell.exe -NoProfile -ExecutionPolicy Bypass -File test\ci.ps1 -OutDir <결과 폴더>
#   pwsh -NoProfile -File test\ci.ps1 -OutDir <결과 폴더>
# 꾸러미(사이트에서 받는 것과 같은 setup-kit.tar.gz)를 임시 폴더에 풀고
#   ① 업데이트 시험: 가짜 설치에 사람이 고친 것을 넣고 kit-update.py 를 돌려, 겹친 항목에서만 묻고 안 겹친 것은 그냥 넣는지(맥과 같은 시험 파일)
#   ② 기다리는 일 감시: 설치(명세 줄과 같은 자리) → 한 번 돌리기(단위 시험 · 빈 목록 poll · 진짜 gh 읽기) → 지우기
# 줄마다 "통과 | 실패 | 못 봄" 과 까닭을 찍고, 실패가 하나라도 있으면 끝 코드 1. 임시 폴더(<임시>\ku-ci-*) 안에서만 쓴다.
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
$Root = Join-Path $Base ('ku-ci-' + $Id8)
if (-not $OutDir) { $OutDir = Join-Path $Base ('ku-out-' + $Id8) }
New-Item -ItemType Directory -Path $Root, $OutDir -Force | Out-Null
$Kit = Join-Path $Root 'conductor-kit'
$Cond = Join-Path $Root '지휘자 프로젝트'
$Dst = Join-Path $Cond '.claude\conductor'
$State = Join-Path $Root 'waits-state'
$script:Py = (Get-Command python -ErrorAction SilentlyContinue).Source
Write-Output ('시험 폴더: ' + $Root + ' / 파이썬: ' + $script:Py)

Check '파이썬 · git 있음' {
    $g = (Get-Command git -ErrorAction SilentlyContinue).Source
    if ($script:Py -and $g) { Pass ((& $script:Py --version 2>&1) + ' / ' + (git --version 2>&1)) } else { Fail ('python ' + $script:Py + ' / git ' + $g) }
}

Check '꾸러미 풀기(사이트에서 받는 것과 같은 파일)' {
    tar -xzf (Join-Path $Top 'setup-kit.tar.gz') -C $Root 2>&1 | Out-Null
    $need = @('global\kit-update.py', 'global\kit-put.py', 'update-map.json', 'kit-history.tsv', 'conductor\.claude\conductor\waits.py', 'conductor\.claude\conductor\lib\test_waits.py')
    $miss = $need | Where-Object { -not (Test-Path (Join-Path $Kit $_)) }
    if ($miss) { Fail ('빠짐: ' + ($miss -join ', ')) } else { Pass $Kit }
}
Check '꾸러미 MANIFEST(파일마다 SHA-256)' {
    $code = @'
import hashlib, os, sys
sys.stdout.reconfigure(encoding='utf-8', errors='replace')   # -I 는 PYTHONIOENCODING 을 안 봐서 윈도우 기본 글자표(cp1252)로 한글이 깨짐
k = sys.argv[1]; bad = []; n = 0
for line in open(os.path.join(k, 'MANIFEST.sha256'), encoding='utf-8'):
    h, p = line.rstrip('\n').split('  ', 1)
    n += 1
    with open(os.path.join(k, p), 'rb') as f:
        if hashlib.sha256(f.read()).hexdigest() != h:
            bad.append(p)
print('파일 %d개 · 다름 %d' % (n, len(bad)), bad[:3])
sys.exit(1 if bad or n == 0 else 0)
'@
    $f = Join-Path $Root 'manifest-check.py'
    Set-Content -Path $f -Value $code -Encoding utf8
    $r = Run-Py @('-I', $f, $Kit)
    if ($r.Code -eq 0) { Pass $r.Out } else { Fail $r.Out }
}

# ① 업데이트: 맥과 같은 시험 파일을 이 꾸러미로
Check '업데이트 시험(가짜 설치에 커스텀 · 겹친 것만 물음 · 안 겹친 것은 그냥 넣음 · 설치 기록 · CRLF)' {
    $r = Run-Py @('-B', '-I', (Join-Path $Here 'kit-update-test.py'), $Kit)
    Set-Content -Path (Join-Path $OutDir ('kit-update-test-' + $Id8 + '.txt')) -Value $r.Out -Encoding utf8
    $m = [regex]::Match($r.Out, '합계 통과 (\d+) · 실패 (\d+)')
    $asks = ($r.Out -split "`n" | Where-Object { $_ -match '물을 것|물음' } | Select-Object -First 3) -join ' / '
    if ($r.Code -eq 0 -and $m.Success -and $m.Groups[2].Value -eq '0') { Pass ($m.Value + ' | ' + $asks) }
    else { Fail ((($r.Out -split "`n") | Where-Object { $_ -like '실패 *' -or $_ -like '합계*' -or $_ -like '*Error*' } | Select-Object -First 6) -join ' / ') }
}

# ② 기다리는 일 감시: 설치(명세 줄과 같은 자리)
Check '설치(지휘자 프로젝트 .claude\conductor 에 waits.py · lib\test_waits.py)' {
    New-Item -ItemType Directory -Path (Join-Path $Dst 'lib') -Force | Out-Null
    Copy-Item (Join-Path $Kit 'conductor\.claude\conductor\waits.py') $Dst
    Copy-Item (Join-Path $Kit 'conductor\.claude\conductor\lib\test_waits.py') (Join-Path $Dst 'lib')
    $miss = @('waits.py', 'lib\test_waits.py') | Where-Object { -not (Test-Path (Join-Path $Dst $_)) }
    if ($miss) { Fail ('빠짐: ' + ($miss -join ', ')) } else { Pass $Dst }
}
Check '문법(py_compile)' {
    $r = Run-Py @('-B', '-I', '-m', 'py_compile', (Join-Path $Dst 'waits.py'), (Join-Path $Dst 'lib\test_waits.py'))
    if ($r.Code -eq 0) { Pass } else { Fail $r.Out }
}
Check '단위 시험(넣기 막기 · 알림 한 번 · 연속 실패 · 기한 · 콘솔 창 없이 · 한글 출력)' {
    $r = Run-Py @('-B', '-I', (Join-Path $Dst 'lib\test_waits.py'))
    $m = [regex]::Match($r.Out, '합계 통과 (\d+) · 실패 (\d+)')
    if ($r.Code -eq 0 -and $m.Success -and $m.Groups[2].Value -eq '0') { Pass $m.Value } else { Fail ((($r.Out -split "`n") | Where-Object { $_ -like '실패*' -or $_ -like '합계*' } | Select-Object -First 5) -join ' / ') }
}
Check 'poll: 빈 목록이면 조용히 끝 코드 0' {
    $r = Run-Py @('-B', '-I', (Join-Path $Dst 'waits.py'), 'poll') @{ WAITS_STATE = $State }
    if ($r.Code -eq 0 -and -not $r.Out.Trim()) { Pass } else { Fail ('끝 코드 ' + $r.Code + ' ' + $r.Out) }
}
Check 'add: gh 쓰기 명령(pr merge)은 안 받음' {
    $r = Run-Py @('-B', '-I', (Join-Path $Dst 'waits.py'), 'add', '--id', 'w', '--what', '시험', '--until', '2099-01-01T00:00', '--done', 'merged', '--', 'gh', 'pr', 'merge', '1') @{ WAITS_STATE = $State }
    if ($r.Code -ne 0 -and $r.Out -match 'gh 읽기') { Pass } else { Fail ('끝 코드 ' + $r.Code + ' ' + $r.Out) }
}
Check '진짜 gh 읽기: add → check 값 → poll 알림 한 줄(끝 코드 2) → 다시 poll 조용함 → rm' {
    if (-not $env:GITHUB_REPOSITORY -or -not $env:GH_TOKEN -or -not (Get-Command gh -ErrorAction SilentlyContinue)) { Skip 'Actions 밖이거나 gh · 토큰 없음'; return }
    $repo = $env:GITHUB_REPOSITORY
    $want = $repo.Split('/')[1]
    $v = @{ WAITS_STATE = $State }
    $a = Run-Py @('-B', '-I', (Join-Path $Dst 'waits.py'), 'add', '--id', 'gh1', '--what', '저장소 이름 읽기', '--until', '2099-01-01T00:00', '--done', $want, '--', 'gh', 'api', ('repos/' + $repo), '--jq', '.name') $v
    $c = Run-Py @('-B', '-I', (Join-Path $Dst 'waits.py'), 'check') $v
    $p1 = Run-Py @('-B', '-I', (Join-Path $Dst 'waits.py'), 'poll') $v
    $p2 = Run-Py @('-B', '-I', (Join-Path $Dst 'waits.py'), 'poll') $v
    $rm = Run-Py @('-B', '-I', (Join-Path $Dst 'waits.py'), 'rm', 'gh1') $v
    $ok = $a.Code -eq 0 -and $c.Out -match ('gh1 값 ' + [regex]::Escape($want)) -and $p1.Code -eq 2 -and $p1.Out -match '^\[기다리던 일\] gh1' -and $p1.Out -match ('끝남: ' + [regex]::Escape($want)) -and $p2.Code -eq 0 -and $rm.Code -eq 0
    $why = 'check: ' + $c.Out.Trim() + ' / poll: ' + $p1.Code + ' ' + ($p1.Out.Trim() -split "`n")[0] + ' / 다시: ' + $p2.Code
    if ($ok) { Pass $why } else { Fail ($why + ' / add: ' + $a.Out.Trim()) }
}

# 지우기: 명세 되돌리기 줄(waits.py · 시험 파일 · 목록 기록)
Check '지우기(waits.py · lib\test_waits.py · 목록 기록)' {
    New-Item -ItemType Directory -Path $State -Force | Out-Null
    Remove-Item -Force (Join-Path $Dst 'waits.py'), (Join-Path $Dst 'lib\test_waits.py')
    Remove-Item -Recurse -Force $State
    $left = @((Join-Path $Dst 'waits.py'), (Join-Path $Dst 'lib\test_waits.py'), $State) | Where-Object { Test-Path $_ }
    if ($left) { Fail ('남음 ' + ($left -join ',')) } else { Pass }
}

$pass = @($Results | Where-Object { $_ -like '통과 |*' }).Count
$fail = @($Results | Where-Object { $_ -like '실패 |*' }).Count
$skip = @($Results | Where-Object { $_ -like '못 봄 |*' }).Count
$sum = "합계: 통과 $pass · 실패 $fail · 못 봄 $skip ($ShellName)"
Write-Output $sum
Set-Content -Path (Join-Path $OutDir ('result-' + $Id8 + '.txt')) -Value (($Results + $sum) -join "`r`n") -Encoding utf8
Remove-Item -Recurse -Force $Root -ErrorAction SilentlyContinue
if ($fail -gt 0) { exit 1 } else { exit 0 }
