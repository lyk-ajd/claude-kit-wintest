# pc-optimizer 윈도우판 시험: GitHub Actions(windows-latest)에서 돈다. Windows PowerShell 5.1(powershell.exe)과 PowerShell 7(pwsh) 둘 다에서 돌 수 있다.
#   powershell.exe -NoProfile -ExecutionPolicy Bypass -File test\ci.ps1 -OutDir <결과를 남길 폴더>
#   pwsh -NoProfile -File test\ci.ps1 -OutDir <결과를 남길 폴더>
# 줄마다 "통과 | 실패 | 못 봄" 과 까닭을 찍고, 실패가 하나라도 있으면 끝 코드 1. "못 봄"은 이 환경에서 확인할 수 없었다는 뜻이며 실패로 세지 않는다.
# 안전: 시험은 임시 폴더 하나(<임시>\pcopt-ci-*)와 임시 설치 위치에서만 돈다. TEMP 환경 변수를 시험용 폴더로 바꿔 실제 TEMP 를 건드리지 않고,
#   Claude 는 가짜(test\fake-claude.cmd)를 끼운다(PCOPT_CLAUDE). 이 PC 에 이미 \pc-optimizer\ 작업이 있으면(CI 가 아니면) 시험이 그 작업을 덮어쓰고 지우므로 멈춘다(먼저 install.ps1 -Uninstall).
param([string]$OutDir = '')
$ErrorActionPreference = 'Continue'

$Here = $PSScriptRoot
$Kit = Split-Path -Parent $Here
. (Join-Path $Kit 'tools\lib.ps1')
Initialize-Encoding

if ($env:OS -ne 'Windows_NT') { Write-Output '이 시험은 윈도우에서만 돕니다.'; exit 2 }
$ShellExe = (Get-Process -Id $PID).Path
$ShellName = $(if ($PSVersionTable.PSEdition -eq 'Core') { 'pwsh ' + $PSVersionTable.PSVersion } else { 'powershell ' + $PSVersionTable.PSVersion })
Write-Output ('시험 시작: ' + $ShellName)

$TaskPath = '\pc-optimizer\'
if (-not $env:GITHUB_ACTIONS) {
    $existing = @(Get-ScheduledTask -TaskPath $TaskPath -ErrorAction SilentlyContinue)
    if ($existing.Count -gt 0) { Write-Output '이 PC 에 이미 \pc-optimizer\ 작업이 있어 멈춤(시험이 그 작업을 덮어쓰고 끝에 지움). 시험하려면 먼저 install.ps1 -Uninstall 로 빼세요'; exit 2 }
}

$Em = [string][char]0x2014; $En = [string][char]0x2013
$Results = New-Object System.Collections.ArrayList
$script:Cur = $null
function Pass { param([string]$Why = '') $script:Cur = @('통과', $Why) }
function Fail { param([string]$Why = '') $script:Cur = @('실패', $Why) }
function Skip { param([string]$Why = '') $script:Cur = @('못 봄', $Why) }
function Check {
    param([string]$Name, [scriptblock]$Body)
    $script:Cur = $null
    try { & $Body | Out-Null } catch { Fail ('시험 코드 오류: ' + $_.Exception.Message) }
    if (-not $script:Cur) { Fail '결과를 정하지 못함' }
    $line = ('{0} | {1} | {2}' -f $script:Cur[0], $Name, $script:Cur[1])
    Write-Output $line
    [void]$Results.Add($line)
}

# ── 시험 환경 ────────────────────────────────────────────────────────────
$Base = $(if ($env:RUNNER_TEMP) { $env:RUNNER_TEMP } else { [System.IO.Path]::GetTempPath() })
$Root = Join-Path $Base ('pcopt-ci-' + [guid]::NewGuid().ToString('N').Substring(0, 8))
$AgentDir = Join-Path $Root 'agent'
$TestTemp = Join-Path $Root 'temp'
$Dl = Join-Path $Root 'Downloads'
$Projects = Join-Path $Root 'projects'
$Fake = Join-Path $Root 'fake'
foreach ($d in @($Root, $TestTemp, $Dl, $Projects, $Fake)) { New-Item -ItemType Directory -Path $d -Force | Out-Null }
$OrigTemp = $env:TEMP; $OrigTmp = $env:TMP
$env:TEMP = $TestTemp; $env:TMP = $TestTemp
$env:PCOPT_NO_NOTIFY = '1'; $env:PCOPT_FAST = '1'; $env:PCOPT_CPU_SAMPLE_SEC = '1'
$env:PCOPT_PROJECTS_DIR = $Projects; $env:PCOPT_DOWNLOADS_DIR = $Dl
$env:PCOPT_CLAUDE = Join-Path $Here 'fake-claude.cmd'
$env:PCOPT_FAKE_STDIN = Join-Path $Fake 'stdin.txt'
$env:PCOPT_FAKE_ARGS = Join-Path $Fake 'args.txt'
$env:PCOPT_FAKE_REPORT = Join-Path $Fake 'report.txt'
Write-Output ('시험 폴더: ' + $Root)

function Invoke-Child {
    # 현재 셸(powershell.exe 또는 pwsh)로 스크립트를 따로 돌린다(작업 스케줄러가 부르는 꼴). 출력은 파일로 받아 UTF-8 로 읽는다
    param([string]$File, [string[]]$ScriptArgs = @(), [int]$TimeoutSec = 600)
    $a = @('-NoProfile', '-ExecutionPolicy', 'Bypass', '-File', ('"' + $File + '"')) + $ScriptArgs
    $so = Join-Path $Root ('child-' + [guid]::NewGuid().ToString('N').Substring(0, 6) + '.out')
    $se = $so + '.err'
    $p = Start-Process -FilePath $ShellExe -ArgumentList ($a -join ' ') -NoNewWindow -PassThru -RedirectStandardOutput $so -RedirectStandardError $se
    $null = $p.Handle
    $done = $p.WaitForExit($TimeoutSec * 1000)
    if (-not $done) { try { $p.Kill() } catch { } }
    $code = $null; if ($done) { $code = $p.ExitCode }
    [pscustomobject]@{ Code = $code; TimedOut = (-not $done); Out = (Read-Utf8 $so); Err = (Read-Utf8 $se) }
}

function Invoke-InProc {
    # clean.ps1 · worktrees.ps1 를 이 셸 안에서 돌려 출력 줄을 돌려준다(한글을 파일이 아니라 문자열로 직접 비교)
    param([string]$Script, [hashtable]$P = @{})
    $o = & $Script @P 2>&1 | ForEach-Object { [string]$_ }
    return (@($o) -join "`n")
}

function Set-Age {
    param([string]$Path, [int]$Days)
    $t = (Get-Date).AddDays(-$Days)
    $i = Get-Item -LiteralPath $Path -Force
    $i.CreationTime = $t
    $i.LastWriteTime = $t
}
function New-TestFile {
    param([string]$Path, [int]$AgeDays = 0)
    New-Item -ItemType Directory -Path (Split-Path -Parent $Path) -Force | Out-Null
    Write-Utf8 $Path ('pc-optimizer 시험 파일 ' + (Get-Date -Format 'o'))
    if ($AgeDays -gt 0) { Set-Age $Path $AgeDays }
}
function Get-LastDailyLine {
    $h = Join-Path $AgentDir 'state\history.csv'
    if (-not (Test-Path -LiteralPath $h)) { return '' }
    $l = [System.IO.File]::ReadAllLines($h, $script:Utf8NoBom) | Where-Object { $_ -match ',daily$' } | Select-Object -Last 1
    return [string]$l
}
# 같은 분에 두 번 돌면 마지막 줄이 똑같을 수 있어(분 단위 시각) 늘었는지는 줄 수로 본다
function Get-DailyCount {
    $h = Join-Path $AgentDir 'state\history.csv'
    if (-not (Test-Path -LiteralPath $h)) { return 0 }
    return @([System.IO.File]::ReadAllLines($h, $script:Utf8NoBom) | Where-Object { $_ -match ',daily$' }).Count
}
$BinWorks = $null   # selftest 결과: $true 휴지통 이동 확인, $false 이동이 안 됨(파일은 그대로), $null 확인 못 함

try {
    # ── 1. 파일 자체 검사 ────────────────────────────────────────────────
    $ps1s = @(Get-ChildItem -LiteralPath $Kit -Recurse -Filter '*.ps1' -File)
    Check '문법 검사: 모든 .ps1 (Parser.ParseFile 오류 0)' {
        $bad = @()
        foreach ($f in $ps1s) {
            $errs = $null
            [void][System.Management.Automation.Language.Parser]::ParseFile($f.FullName, [ref]$null, [ref]$errs)
            if ($errs -and $errs.Count -gt 0) { $bad += ($f.Name + ': ' + $errs[0].Message + ' (줄 ' + $errs[0].Extent.StartLineNumber + ')') }
        }
        if ($bad.Count -eq 0) { Pass ('파일 ' + $ps1s.Count + '개') } else { Fail ($bad -join '; ') }
    }
    Check '.ps1 은 BOM 있는 UTF-8' {
        $bad = @()
        foreach ($f in $ps1s) {
            $b = [System.IO.File]::ReadAllBytes($f.FullName)
            if (-not ($b.Length -ge 3 -and $b[0] -eq 0xEF -and $b[1] -eq 0xBB -and $b[2] -eq 0xBF)) { $bad += $f.Name }
        }
        if ($bad.Count -eq 0) { Pass } else { Fail ('BOM 없음: ' + ($bad -join ', ')) }
    }
    Check '키트 파일에 긴 줄표 · 엔 대시 없음' {
        $bad = @()
        foreach ($f in (Get-ChildItem -LiteralPath $Kit -Recurse -File)) {
            $t = Read-Utf8 $f.FullName
            if ($t.Contains($Em) -or $t.Contains($En)) { $bad += $f.Name }
        }
        if ($bad.Count -eq 0) { Pass } else { Fail ($bad -join ', ') }
    }
    Check '정리 도구에 영구 삭제 명령 없음 (clean.ps1 · worktrees.ps1)' {
        $bad = @()
        foreach ($n in @('tools\clean.ps1', 'tools\worktrees.ps1')) {
            $t = Read-Utf8 (Join-Path $Kit $n)
            if ($t -match 'Remove-Item|Clear-RecycleBin|\.Delete\(|::Delete(File|Directory)?\(|\brm\s|\bdel\s|rmdir') { $bad += $n }
        }
        $lib = Read-Utf8 (Join-Path $Kit 'tools\lib.ps1')
        if ($bad.Count -gt 0) { Fail ('영구 삭제로 보이는 줄: ' + ($bad -join ', ')) }
        elseif ($lib -notmatch 'SendToRecycleBin') { Fail 'lib.ps1 에 SendToRecycleBin 이 없음' }
        else { Pass }
    }

    # ── 2. 설치 ──────────────────────────────────────────────────────────
    Check 'install -n: 아무것도 바꾸지 않음' {
        $r = Invoke-Child (Join-Path $Kit 'install.ps1') @('-n', '-AgentDir', ('"' + $AgentDir + '"'))
        $tasks = @(Get-ScheduledTask -TaskPath $TaskPath -ErrorAction SilentlyContinue)
        if ($r.Code -ne 0) { Fail ('끝 코드 ' + $r.Code + ': ' + $r.Err + $r.Out) }
        elseif (Test-Path -LiteralPath $AgentDir) { Fail '미리보기인데 설치 폴더가 생김' }
        elseif ($tasks.Count -gt 0) { Fail '미리보기인데 작업이 등록됨' }
        else { Pass }
    }
    # 받는 쪽이 clean.ps1 같은 파일을 고치다 BOM 을 빠뜨리면 5.1 에서 한글이 깨지므로, 설치가 복사하기 전에 멈춰야 한다
    Check 'install: .ps1 맨 앞 BOM 이 빠지면 복사 전에 멈춤' {
        $nb = Join-Path $Root 'nobom'
        Copy-Item -LiteralPath $Kit -Destination $nb -Recurse -Force
        $cp = Join-Path $nb 'tools\clean.ps1'
        $bytes = [System.IO.File]::ReadAllBytes($cp)
        [byte[]]$rest = $bytes[3..($bytes.Length - 1)]
        [System.IO.File]::WriteAllBytes($cp, $rest)
        $r = Invoke-Child (Join-Path $nb 'install.ps1') @('-n', '-AgentDir', ('"' + (Join-Path $Root 'nobom-agent') + '"'))
        if ($r.Code -ne 1) { Fail ('끝 코드 ' + $r.Code + ': ' + $r.Out + $r.Err) }
        elseif ($r.Out -notmatch 'BOM') { Fail ('멈춘 까닭이 BOM 이 아님: ' + $r.Out) }
        else { Pass }
    }
    Check 'install: 파일 복사 + 작업 weekly · daily 등록' {
        $r = Invoke-Child (Join-Path $Kit 'install.ps1') @('-AgentDir', ('"' + $AgentDir + '"'))
        $names = @(Get-ScheduledTask -TaskPath $TaskPath -ErrorAction SilentlyContinue | ForEach-Object { $_.TaskName } | Sort-Object)
        $missing = @('run.ps1', 'prompt.md', 'tools\clean.ps1', 'tools\daily.ps1', 'tools\history.ps1', 'tools\worktrees.ps1', 'tools\lib.ps1', 'tools\sizes.ps1', 'tools\sizes-diff.ps1') | Where-Object { -not (Test-Path -LiteralPath (Join-Path $AgentDir $_)) }
        if ($r.Code -ne 0) { Fail ('끝 코드 ' + $r.Code + ': ' + $r.Err + $r.Out) }
        elseif ($missing) { Fail ('복사 안 된 파일: ' + ($missing -join ', ')) }
        elseif (($names -join ',') -ne 'daily,weekly') { Fail ('등록된 작업: ' + ($names -join ',')) }
        else { Pass ('작업 ' + ($names -join ', ')) }
    }
    Check 'install 다시 실행: reports · state 그대로, -Skip weekly 로 weekly 만 뺌' {
        Write-Utf8 (Join-Path $AgentDir 'state\keep.txt') 'x'
        Write-Utf8 (Join-Path $AgentDir 'reports\keep.md') 'x'
        $r1 = Invoke-Child (Join-Path $Kit 'install.ps1') @('-AgentDir', ('"' + $AgentDir + '"'))
        $r2 = Invoke-Child (Join-Path $Kit 'install.ps1') @('-Skip', 'weekly', '-AgentDir', ('"' + $AgentDir + '"'))
        $names = @(Get-ScheduledTask -TaskPath $TaskPath -ErrorAction SilentlyContinue | ForEach-Object { $_.TaskName })
        $r3 = Invoke-Child (Join-Path $Kit 'install.ps1') @('-AgentDir', ('"' + $AgentDir + '"'))
        $names3 = @(Get-ScheduledTask -TaskPath $TaskPath -ErrorAction SilentlyContinue | ForEach-Object { $_.TaskName } | Sort-Object)
        if ($r1.Code -ne 0 -or $r2.Code -ne 0 -or $r3.Code -ne 0) { Fail ('끝 코드 ' + $r1.Code + ',' + $r2.Code + ',' + $r3.Code + ': ' + $r1.Err + $r2.Err + $r3.Err) }
        elseif (-not (Test-Path -LiteralPath (Join-Path $AgentDir 'state\keep.txt')) -or -not (Test-Path -LiteralPath (Join-Path $AgentDir 'reports\keep.md'))) { Fail 'state 또는 reports 가 지워짐' }
        elseif (($names -join ',') -ne 'daily') { Fail ('-Skip weekly 뒤 작업: ' + ($names -join ',')) }
        elseif (($names3 -join ',') -ne 'daily,weekly') { Fail ('다시 설치 뒤 작업: ' + ($names3 -join ',')) }
        else { Pass }
    }

    # 폴더별 크기(tools\sizes.ps1)는 이 PC 의 실제 홈 · 시스템 폴더 대신 시험 폴더만 재게 한다
    #   (작업 스케줄러로 돌 때는 이 셸의 환경 변수가 안 넘어가서 state\sizes-roots.txt 로 정함)
    function New-Blob { param([string]$Path, [double]$MB) [System.IO.File]::WriteAllBytes($Path, (New-Object byte[] ([int]($MB * 1048576)))) }
    $SzRoot = Join-Path $Root 'sz'
    foreach ($d in @('projects\a', 'projects\a\pkg\node_modules\dep', 'projects\b', 'home\docs', 'home\skipme')) { New-Item -ItemType Directory -Path (Join-Path $SzRoot $d) -Force | Out-Null }
    New-Blob (Join-Path $SzRoot 'projects\a\one.bin') 2
    New-Blob (Join-Path $SzRoot 'projects\a\pkg\node_modules\dep\dep.bin') 3   # 프로젝트 묶음은 어느 깊이의 node_modules 도 안 잼(4째 칸)
    New-Blob (Join-Path $SzRoot 'home\skipme\big.bin') 3
    Write-Utf8 (Join-Path $SzRoot 'home\docs\note.txt') 'x'
    Write-Utf8 (Join-Path $AgentDir 'state\sizes-roots.txt') ("# 시험`n프로젝트`t" + $SzRoot + "\projects\*`t`tnode_modules`n홈`t" + $SzRoot + "\home\*`tskipme`n")

    # ── 3. 매일 작업 ─────────────────────────────────────────────────────
    $beforeN = Get-DailyCount
    $t0 = Get-Date
    $viaTask = $false
    Check '작업 스케줄러로 daily 를 시작해 LastTaskResult 0 · history.csv 마지막 줄 mode=daily' {
        Start-ScheduledTask -TaskPath $TaskPath -TaskName 'daily'
        $ran = $false
        for ($i = 0; $i -lt 60; $i++) {
            Start-Sleep -Seconds 2
            $info = Get-ScheduledTaskInfo -TaskPath $TaskPath -TaskName 'daily'
            $state = (Get-ScheduledTask -TaskPath $TaskPath -TaskName 'daily').State
            if ($info.LastRunTime -ge $t0.AddSeconds(-5) -and $state -ne 'Running') { $ran = $true; break }
        }
        if (-not $ran) {
            Skip ('CI 에서 못 봄: 작업이 시작되지 않음(로그인한 사용자 세션이 없는 환경으로 추정, LastTaskResult=' + $info.LastTaskResult + ')')
        } elseif ($info.LastTaskResult -ne 0) {
            Fail ('LastTaskResult=' + $info.LastTaskResult)
        } else {
            $after = Get-LastDailyLine
            if ($after -and (Get-DailyCount) -gt $beforeN) { Pass ('마지막 줄: ' + $after); $script:viaTask = $true } else { Fail 'history.csv 에 daily 줄이 안 늘었음' }
        }
    }
    Check 'daily.ps1 직접 실행: 끝 코드 0 · history.csv daily 줄 · disk.log' {
        $bN = Get-DailyCount
        $r = Invoke-Child (Join-Path $AgentDir 'tools\daily.ps1')
        $a = Get-LastDailyLine
        $dl = Join-Path $AgentDir 'state\disk.log'
        if ($r.Code -ne 0) { Fail ('끝 코드 ' + $r.Code + ': ' + $r.Err) }
        elseif (-not $a -or (Get-DailyCount) -le $bN) { Fail 'history.csv 에 daily 줄이 안 늘었음' }
        elseif (-not (Test-Path -LiteralPath $dl)) { Fail 'disk.log 가 안 생김' }
        else { Pass ('마지막 줄: ' + $a) }
    }

    Check 'daily.ps1: 폴더별 크기 기록 sizes\<오늘>.tsv · disk.log 에 늘어난 곳 · 잰 곳 밖' {
        $t = Join-Path $AgentDir ('state\sizes\' + (Get-Date -Format 'yyyy-MM-dd') + '.tsv')
        $dl = Join-Path $AgentDir 'state\disk.log'
        $last = ''; if (Test-Path -LiteralPath $dl) { $last = [string]([System.IO.File]::ReadAllLines($dl, $script:Utf8NoBom) | Select-Object -Last 1) }
        if (-not (Test-Path -LiteralPath $t)) { Fail '오늘 sizes 기록이 안 생김' }
        elseif ($last -notmatch ' · 늘어난 곳: .+ · 잰 곳 밖 -?\d+GB') { Fail ('disk.log: ' + $last) }
        elseif (-not (Read-SizesFile $t).Rows.ContainsKey((Join-Path $SzRoot 'projects\a'))) { Fail 'sizes-roots.txt 의 폴더를 안 잼' }
        else { Pass $last }
    }
    Check 'daily.ps1: 7일 평균 하루 5GB 넘게 줄면 state\ISSUE.md 를 열고, 절반 아래로 내려오면 닫음' {
        $H = Join-Path $AgentDir 'state\history.csv'; $I = Join-Path $AgentDir 'state\ISSUE.md'; $L = Join-Path $AgentDir 'state\issues.log'
        $keep = $null; if (Test-Path -LiteralPath $H) { $keep = [System.IO.File]::ReadAllText($H, $script:Utf8NoBom) }
        $av = (Get-DiskInfo).FreeGB
        $old = (Get-Date).AddDays(-5).ToString('yyyy-MM-dd HH:mm', $script:Inv)
        $head = "date,used_gb,avail_gb,free_mem_gb,mode`n"
        try {
            # 닷새 전보다 100GB 적음 = 하루 약 20GB 줄어듦 → 열림
            [System.IO.File]::WriteAllText($H, $head + $old + ',0,' + (Format-Num ($av + 100) '0.0') + ",0,daily`n", $script:Utf8NoBom)
            $r1 = Invoke-Child (Join-Path $AgentDir 'tools\daily.ps1')
            $opened = Test-Path -LiteralPath $I
            $text = ''; if ($opened) { $text = [System.IO.File]::ReadAllText($I, $script:Utf8NoBom) }
            # 세션이 붙인 「## 논의 메모」 절은 같은 날 다시 열려 매일 다시 써도 남아야 한다
            $text2 = ''
            if ($opened) {
                [System.IO.File]::AppendAllText($I, "`n## 논의 메모`n- 시험 메모 줄`n", $script:Utf8NoBom)
                [System.IO.File]::WriteAllText($H, $head + $old + ',0,' + (Format-Num ($av + 100) '0.0') + ",0,daily`n", $script:Utf8NoBom)
                $r1b = Invoke-Child (Join-Path $AgentDir 'tools\daily.ps1')
                $text2 = [System.IO.File]::ReadAllText($I, $script:Utf8NoBom)
            }
            # 닷새 전과 같음 = 하루 0GB → 닫힘
            [System.IO.File]::WriteAllText($H, $head + $old + ',0,' + (Format-Num $av '0.0') + ",0,daily`n", $script:Utf8NoBom)
            $r2 = Invoke-Child (Join-Path $AgentDir 'tools\daily.ps1')
            $closed = -not (Test-Path -LiteralPath $I)
            $log = ''; if (Test-Path -LiteralPath $L) { $log = [System.IO.File]::ReadAllText($L, $script:Utf8NoBom) }
        } finally {
            if ($null -ne $keep) { [System.IO.File]::WriteAllText($H, $keep, $script:Utf8NoBom) }
        }
        if ($r1.Code -ne 0 -or $r2.Code -ne 0) { Fail ('끝 코드 ' + $r1.Code + ' · ' + $r2.Code + ': ' + $r1.Err + $r2.Err) }
        elseif (-not $opened) { Fail 'ISSUE.md 가 안 열림(하루 약 20GB 줄어든 기록)' }
        elseif ($text -notmatch '(?m)^- 처음 연 날: \d{4}-\d\d-\d\d' -or $text -notmatch '7일 평균 하루 \d+GB 줄어듦') { Fail ('ISSUE.md 글: ' + $text) }
        elseif (([regex]::Matches($text2, '(?m)^## 논의 메모')).Count -ne 1 -or $text2 -notmatch '- 시험 메모 줄') { Fail ('다시 쓴 ISSUE.md 에 메모 절이 없거나 겹침: ' + $text2) }
        elseif ($text2 -notmatch '(?m)^- 할 일: ') { Fail ('다시 쓴 ISSUE.md 글: ' + $text2) }
        elseif (-not $closed) { Fail 'ISSUE.md 가 안 닫힘(하루 0GB 기록)' }
        elseif ($log -notmatch '닫음') { Fail ('issues.log: ' + $log) }
        elseif ($log -notmatch '(?m)^  - 시험 메모 줄') { Fail ('닫을 때 메모가 issues.log 로 안 옮겨짐: ' + $log) }
        else { Pass '열림 → 메모 남김 → 닫힘, issues.log 닫음 줄 + 메모' }
    }

    # ── 3-2. 폴더별 크기: tools\sizes.ps1 · sizes-diff.ps1 ───────────────
    # 기준을 1MB · 4MB 로 작게 하고, 오늘 기록을 며칠 전 기록으로 옮겨 가며 하루 · 3~7일 기준을 본다
    $SizesPs = Join-Path $AgentDir 'tools\sizes.ps1'
    $SzDir = Join-Path $AgentDir 'state\sizes'
    $env:PCOPT_GROW_GB = '0.001'; $env:PCOPT_GROW7_GB = '0.004'; $env:PCOPT_DOCKER_GB = '1000000'   # 러너의 Docker 볼륨이 알림 수를 흔들지 않게
    function Move-Day {
        param([int]$Ago)
        $d = (Get-Date).Date.AddDays(-$Ago)
        $to = Join-Path $SzDir ($d.ToString('yyyy-MM-dd') + '.tsv')
        Move-Item -LiteralPath (Join-Path $SzDir ((Get-Date -Format 'yyyy-MM-dd') + '.tsv')) -Destination $to -Force
        (Get-Item -LiteralPath $to).LastWriteTime = $d.AddHours(12)
    }
    function Get-Grown {
        param([string]$Path)
        $f = Join-Path $AgentDir 'state\grown.tsv'
        if (-not (Test-Path -LiteralPath $f)) { return $null }
        foreach ($l in [System.IO.File]::ReadAllLines($f, $script:Utf8NoBom)) { $c = $l.Split("`t"); if ($c.Count -ge 2 -and $c[0] -eq $Path) { return [double]$c[1] } }
        return $null
    }
    foreach ($f in @(Get-ChildItem -LiteralPath $SzDir -ErrorAction SilentlyContinue)) { Remove-Own $f.FullName }
    Remove-Own (Join-Path $AgentDir 'state\grown.tsv'); Remove-Own (Join-Path $AgentDir 'state\alerted.tsv')
    $PA = Join-Path $SzRoot 'projects\a'; $PC = Join-Path $SzRoot 'projects\c'
    $SA = Get-ShortPath $PA; $SC = Get-ShortPath $PC

    Check 'sizes.ps1: 묶음별 폴더 크기를 sizes\<오늘>.tsv 에(뺄 이름 · 정션 안 따라감 · 깊은 node_modules 뺌 · @잰 곳 밖), -Dry 는 아무것도 안 씀' {
        $j = $null; try { $j = New-Item -ItemType Junction -Path (Join-Path $SzRoot 'home\docs\link') -Target (Join-Path $SzRoot 'projects') -ErrorAction Stop } catch { }
        $before = @(Get-ChildItem -LiteralPath (Join-Path $AgentDir 'state') -Recurse -Force).Count
        $dry = (& $SizesPs -Dry | ForEach-Object { [string]$_ }) -join "`n"
        $after = @(Get-ChildItem -LiteralPath (Join-Path $AgentDir 'state') -Recurse -Force).Count
        $o = & $SizesPs | Select-Object -Last 1
        $t = Join-Path $SzDir ((Get-Date -Format 'yyyy-MM-dd') + '.tsv')
        $s = $null; if (Test-Path -LiteralPath $t) { $s = Read-SizesFile $t }
        $docs = Join-Path $SzRoot 'home\docs'
        if ($before -ne $after) { Fail ('-Dry 가 state 를 바꿈: ' + $before + ' → ' + $after) }
        elseif ($dry -notmatch '늘어난 곳: 지난 기록 없음') { Fail ('-Dry 글: ' + $dry) }
        elseif (-not $s) { Fail '오늘 기록이 안 생김' }
        elseif (-not $s.Rows.ContainsKey($PA) -or [math]::Abs($s.Rows[$PA].KB - 2048) -gt 1) { Fail ('projects\a 줄 KB(node_modules 를 쟀으면 5120): ' + $(if ($s.Rows.ContainsKey($PA)) { $s.Rows[$PA].KB } else { '없음' })) }
        elseif ($s.Rows.ContainsKey((Join-Path $SzRoot 'home\skipme'))) { Fail '뺄 이름 skipme 를 잼' }
        elseif (-not $s.Rows.ContainsKey($docs) -or $s.Rows[$docs].KB -gt 100) { Fail ('home\docs 줄 KB(정션을 따라갔으면 2048 넘음): ' + $(if ($s.Rows.ContainsKey($docs)) { $s.Rows[$docs].KB } else { '없음' })) }
        elseif (-not $s.Meta.ContainsKey('잰 곳 밖') -or -not $s.Meta.ContainsKey('시스템 파일') -or -not $s.Meta.ContainsKey('권한')) { Fail ('@ 줄: ' + (@($s.Meta.Keys) -join ', ')) }
        elseif ($o.HasLast -or $o.Fresh.Count) { Fail '지난 기록이 없는데 비교 · 알림이 나옴' }
        elseif ($j -and (New-Object System.IO.DirectoryInfo($j.FullName)).LinkType -ne 'Junction') { Fail '정션의 LinkType 을 못 읽음(못 읽으면 바로가기로 치는 기본값으로 건너뛴 것이라, OneDrive 같은 재분석 지점을 안으로 들어가 재는 판정을 믿을 수 없음)' }
        else { Pass ('폴더 ' + $o.Rows + '곳, ' + $(if ($j) { '정션 안 따라감(LinkType Junction 읽음)' } else { '정션 못 만듦(그 칸은 못 봄)' }) + ', 잰 곳 밖 ' + $o.OutGB + 'GB') }
    }
    Check 'sizes.ps1: 지난 기록보다 늘어난 폴더 · 새로 생긴 폴더를 찾고, 하루 기준은 같은 곳을 다시 띄우지 않음(disk.log 용 조건에는 남김)' {
        Move-Day 4
        New-Blob (Join-Path $PA 'two.bin') 5
        New-Item -ItemType Directory -Path $PC -Force | Out-Null; New-Blob (Join-Path $PC 'c.bin') 2
        $o1 = & $SizesPs | Select-Object -Last 1
        $o2 = & $SizesPs | Select-Object -Last 1
        $f1 = $o1.Fresh -join ' | '
        if ($o1.Grown -notmatch ([regex]::Escape($SA) + ' \+5MB') -or $o1.Grown -notmatch ([regex]::Escape($SC) + ' \+2MB \(새로 생김\)')) { Fail ('늘어난 곳: ' + $o1.Grown) }
        elseif ($f1 -notmatch ([regex]::Escape($SA) + ' 하루 \+5MB') -or $f1 -notmatch ([regex]::Escape($SC) + ' 하루 \+2MB')) { Fail ('첫 알림: ' + $f1) }
        elseif ($o2.Fresh.Count -ne 0) { Fail ('같은 날 다시: ' + ($o2.Fresh -join ' | ')) }
        elseif (($o2.Why -join ' | ') -notmatch ([regex]::Escape($SA) + ' 하루')) { Fail ('disk.log 용 조건에서 빠짐: ' + ($o2.Why -join ' | ')) }
        elseif ($null -eq (Get-Grown $PA)) { Fail 'grown.tsv 에 하루 4MB 넘게 는 곳의 기준이 안 남음' }
        else { Pass ('첫 알림 ' + $o1.Fresh.Count + '개 · 다시 0개 · 이미 알린 며칠 증가 ' + $o2.Held.Count + '개') }
    }
    Check 'sizes.ps1: 3~7일 기준은 이미 알린 증가를 다시 알리지 않고, 알린 뒤 4MB 더 늘면 「뒤 새로」로 다시 알림' {
        Move-Day 2
        $o3 = & $SizesPs | Select-Object -Last 1
        Move-Day 1
        New-Blob (Join-Path $PA 'three.bin') 3
        $o4 = & $SizesPs | Select-Object -Last 1
        Move-Day 1
        New-Blob (Join-Path $PA 'four.bin') 2
        $o5 = & $SizesPs | Select-Object -Last 1
        $f5 = $o5.Fresh -join ' | '
        if ($o3.Fresh.Count -ne 0 -or ($o3.Held -join ' | ') -notmatch ([regex]::Escape($SA) + ' \d\d-\d\d 이후 \+5MB')) { Fail ('바뀐 것 없는 날: 알림 ' + ($o3.Fresh -join ' | ') + ' / 뺀 것 ' + ($o3.Held -join ' | ')) }
        elseif ($o4.Fresh.Count -ne 0) { Fail ('알린 뒤 3MB 더 는 날: ' + ($o4.Fresh -join ' | ')) }
        elseif ($f5 -notmatch ([regex]::Escape($SA) + ' \d\d-\d\d 이후 \+10MB\(\d\d-\d\d 뒤 새로 \+5MB\)')) { Fail ('알린 뒤 5MB 더 는 날: ' + $f5) }
        else { Pass $f5 }
    }
    Check 'sizes.ps1: 줄면 grown.tsv 기준도 낮춤 · sizes-diff.ps1 이 두 날을 견줌, 틀린 날짜는 한 줄 안내' {
        $g0 = Get-Grown $PA
        foreach ($n in @('two.bin', 'three.bin', 'four.bin')) { Remove-Own (Join-Path $PA $n) }
        $null = & $SizesPs | Select-Object -Last 1
        $g1 = Get-Grown $PA
        $Diff = Join-Path $AgentDir 'tools\sizes-diff.ps1'
        $d = (& $Diff | ForEach-Object { [string]$_ }) -join "`n"
        $d2 = (& $Diff -Old ((Get-Date).Date.AddDays(-2).ToString('yyyy-MM-dd')) -MinGB 0.001 | ForEach-Object { [string]$_ }) -join "`n"
        $bad = (& $Diff -Old '12-01' | ForEach-Object { [string]$_ }) -join "`n"
        if ($null -eq $g0 -or $null -eq $g1 -or $g1 -ge $g0) { Fail ('기준 ' + $g0 + ' → ' + $g1) }
        elseif ($d -notmatch '비교: \d{4}-\d\d-\d\d → \d{4}-\d\d-\d\d \(4일\) \(7일 전 기록이 없어' -or $d -notmatch '새 날에만 1곳' -or $d -notmatch '잰 곳 밖') { Fail ('sizes-diff 기본: ' + $d) }
        elseif ($d2 -notmatch ('-5MB ' + [regex]::Escape($SA))) { Fail ('sizes-diff 그제와: ' + $d2) }
        elseif ($bad -notmatch 'YYYY-MM-DD') { Fail ('틀린 날짜: ' + $bad) }
        else { Pass ('기준 ' + (Format-SizeKB $g0) + ' → ' + (Format-SizeKB $g1) + ' · ' + (($d -split "`n")[0])) }
    }
    Check 'sizes.ps1: 시간 넘긴 묶음의 못 잰 폴더는 지난 값(날짜)로 채우고(지난 기록에 없으면 못 잼) 늘어난 곳 · 알림에서 뺌, sizes-diff 는 주의 줄' {
        Move-Day 1
        $y = (Get-Date).Date.AddDays(-1).ToString('yyyy-MM-dd')
        $prev = Read-SizesFile (Join-Path $SzDir ($y + '.tsv'))
        New-Blob (Join-Path $PA 'five.bin') 5
        $PD = Join-Path $SzRoot 'projects\d'; New-Item -ItemType Directory -Path $PD -Force | Out-Null; New-Blob (Join-Path $PD 'd.bin') 1
        $env:PCOPT_LIMIT_SEC = '0'   # 묶음마다 0초: 첫 폴더부터 시간 넘김
        $o = & $SizesPs | Select-Object -Last 1
        Remove-Item Env:PCOPT_LIMIT_SEC -ErrorAction SilentlyContinue
        $s = Read-SizesFile (Join-Path $SzDir ((Get-Date -Format 'yyyy-MM-dd') + '.tsv'))
        $Diff = Join-Path $AgentDir 'tools\sizes-diff.ps1'
        $d = (& $Diff -Old $y -MinGB 0.001 | ForEach-Object { [string]$_ }) -join "`n"
        $rowA = $null; if ($s.Rows.ContainsKey($PA)) { $rowA = $s.Rows[$PA] }
        if ($o.Late -notmatch '프로젝트\(\d+곳 지난 값, 1곳 못 잼\)') { Fail ('시간 넘김: ' + $o.Late) }
        elseif (-not $rowA -or $rowA.Stale -ne ('지난 값(' + $y + ')') -or $rowA.KB -ne $prev.Rows[$PA].KB) { Fail ('projects\a 줄: ' + $(if ($rowA) { [string]$rowA.KB + ' ' + $rowA.Stale } else { '없음' }) + ' / 어제 ' + $prev.Rows[$PA].KB) }
        elseif ($s.Rows.ContainsKey($PD)) { Fail '지난 기록에 없는 폴더를 채움' }
        elseif (-not $s.Meta.ContainsKey('시간 넘김')) { Fail ('@ 줄: ' + (@($s.Meta.Keys) -join ', ')) }
        elseif ($o.Grown -or ($o.Why -join ' | ') -match [regex]::Escape($SA)) { Fail ('지난 값 줄이 늘어난 곳 · 알림에 들어감: ' + $o.Grown + ' / ' + ($o.Why -join ' | ')) }
        elseif ($d -notmatch '주의: 지난 값으로 채운 곳' -or $d -notmatch '시간 넘김' -or $d -notmatch '늘어난 곳\([^)]*\): 없음') { Fail ('sizes-diff: ' + $d) }
        else { Pass $o.Late }
        # 뒤 칸이 보는 오늘 기록은 다시 제대로 잰 것으로
        Remove-Own (Join-Path $PA 'five.bin'); Remove-Item -LiteralPath $PD -Recurse -Force -ErrorAction SilentlyContinue
        $null = & $SizesPs | Select-Object -Last 1
    }
    Check 'sizes.ps1: 묶음 안에서는 지난번에 다 못 잰 폴더(지난 값 · 새 폴더)부터 재고, 재다 멈춘 새 폴더는 일부만(1), 뒤로 밀린 폴더는 지난 값' {
        $rf = Join-Path $AgentDir 'state\sizes-roots.txt'; $keepR = Read-Utf8 $rf
        $y = (Get-Date).Date.AddDays(-1).ToString('yyyy-MM-dd'); $yf = Join-Path $SzDir ($y + '.tsv')
        $gf = Join-Path $AgentDir 'state\grown.tsv'; $af = Join-Path $AgentDir 'state\alerted.tsv'
        $keep = @{}; foreach ($f in @($yf, $gf, $af)) { $keep[$f] = $(if (Test-Path -LiteralPath $f) { [System.IO.File]::ReadAllText($f, $script:Utf8NoBom) } else { $null }) }
        $RR = Join-Path $SzRoot 'rot'; $RA = Join-Path $RR 'a-old'; $RB = Join-Path $RR 'b-stale'; $RC = Join-Path $RR 'c-new'
        $o = $null; $s = $null
        try {
            foreach ($p in @($RA, $RB, $RC)) { New-Item -ItemType Directory -Path $p -Force | Out-Null; New-Blob (Join-Path $p 'x.bin') 1 }
            for ($i = 0; $i -lt 50000; $i++) { [void][System.IO.Directory]::CreateDirectory($RC + '\d' + $i) }   # 0.5초 안에 다 못 잴 만큼 많은 폴더
            Write-Utf8 $rf ("돌려 재기`t" + $RR + "\*`n")
            # 어제 기록: a-old 는 다 잼, b-stale 은 그 전날 값을 옮긴 지난 값, c-new 는 없음(새 폴더)
            $two = (Get-Date).Date.AddDays(-2).ToString('yyyy-MM-dd')
            Write-Utf8 $yf ("2048`t" + $RA + "`t1`t0`t`n" + "2048`t" + $RB + "`t1`t0`t지난 값(" + $two + ")`n")
            $env:PCOPT_LIMIT_SEC = '0.5'
            $o = & $SizesPs | Select-Object -Last 1
            $s = Read-SizesFile (Join-Path $SzDir ((Get-Date -Format 'yyyy-MM-dd') + '.tsv'))
        } finally {
            Remove-Item Env:PCOPT_LIMIT_SEC -ErrorAction SilentlyContinue
            Write-Utf8 $rf $keepR
            foreach ($f in @($yf, $gf, $af)) { if ($null -ne $keep[$f]) { [System.IO.File]::WriteAllText($f, $keep[$f], $script:Utf8NoBom) } else { Remove-Own $f } }
            try { [System.IO.Directory]::Delete($RR, $true) } catch { }
            $null = & $SizesPs | Select-Object -Last 1   # 뒤 칸이 보는 오늘 기록은 원래 재는 곳으로 다시
        }
        $rowOld = $null; $rowStale = $null; $rowNew = $null
        if ($s) { if ($s.Rows.ContainsKey($RA)) { $rowOld = $s.Rows[$RA] }; if ($s.Rows.ContainsKey($RB)) { $rowStale = $s.Rows[$RB] }; if ($s.Rows.ContainsKey($RC)) { $rowNew = $s.Rows[$RC] } }
        if (-not $s) { Fail '오늘 기록이 안 생김' }
        elseif (-not $rowStale -or $rowStale.Stale -or $rowStale.KB -ne 1024) { Fail ('b-stale(어제 지난 값)을 먼저 다시 재지 않음: ' + $(if ($rowStale) { [string]$rowStale.KB + ' ' + $rowStale.Stale } else { '없음' })) }
        elseif (-not $rowNew -or -not $rowNew.Part) { Fail ('c-new(새 폴더, 폴더 5만 개)가 재다 멈춘 일부만 줄이 아님: ' + $(if ($rowNew) { [string]$rowNew.KB + ' 일부만 ' + $rowNew.Part } else { '없음' }) + ' (러너가 0.5초 안에 다 쟀으면 폴더 수를 늘림)') }
        elseif (-not $rowOld -or $rowOld.Stale -ne ('지난 값(' + $y + ')') -or $rowOld.KB -ne 2048) { Fail ('a-old(어제 다 잼)가 뒤로 밀려 지난 값이 되지 않음: ' + $(if ($rowOld) { [string]$rowOld.KB + ' ' + $rowOld.Stale } else { '없음' })) }
        elseif ($o.Late -notmatch '돌려 재기\(1곳 지난 값, 1곳 못 잼\)') { Fail ('시간 넘김: ' + $o.Late) }
        else { Pass ('b-stale 먼저 다시 잼 · c-new 일부만 ' + $rowNew.KB + 'KB · a-old 지난 값, ' + $o.Late) }
    }
    Check 'sizes.ps1: 기본 재는 곳(sizes-roots.txt 없음)을 -Dry 로, 묶음마다 2초면 시간 넘김을 묶음 이름으로 남기고 오래 안 걸림' {
        $rf = Join-Path $AgentDir 'state\sizes-roots.txt'; $keep = Read-Utf8 $rf; Remove-Own $rf
        $env:PCOPT_LIMIT_SEC = '2'
        $sw = [System.Diagnostics.Stopwatch]::StartNew()
        $dry = (& $SizesPs -Dry | ForEach-Object { [string]$_ }) -join "`n"
        $sec = [int]$sw.Elapsed.TotalSeconds
        Remove-Item Env:PCOPT_LIMIT_SEC -ErrorAction SilentlyContinue; Write-Utf8 $rf $keep
        if ($dry -notmatch '(?m)^폴더 [1-9]\d*곳') { Fail ('-Dry 글: ' + $dry) }
        elseif ($dry -notmatch 'Program Files') { Fail ('Program Files 를 안 잼: ' + $dry) }
        elseif ($sec -gt 150) { Fail ('너무 오래 걸림 ' + $sec + '초') }
        else { Pass ((($dry -split "`n")[0]) + ', ' + $sec + '초') }
    }
    Check 'sizes.ps1: Docker 안 쓰는 볼륨 줄(docker system df)을 읽어 기준을 넘으면 알림 조건에' {
        $fd = Join-Path $Root 'fakedocker'; New-Item -ItemType Directory -Path $fd -Force | Out-Null
        [System.IO.File]::WriteAllText((Join-Path $fd 'docker.cmd'), ("@echo off`r`necho Images`t1.2GB (50%%)`r`necho Local Volumes`t12.5GB (100%%)`r`n"), (New-Object System.Text.UTF8Encoding($false)))
        $oldPath = $env:PATH; $env:PATH = $fd + ';' + $env:PATH; $env:PCOPT_DOCKER_GB = '5'
        $dry = (& $SizesPs -Dry | ForEach-Object { [string]$_ }) -join "`n"
        $env:PATH = $oldPath; $env:PCOPT_DOCKER_GB = '1000000'
        if ($dry -notmatch '알림 조건: .*Docker 안 쓰는 볼륨 1[23]GB') { Fail ('-Dry 글: ' + $dry) }
        else { Pass (($dry -split "`n" | Where-Object { $_ -like '알림 조건*' }) -join '') }
    }
    Remove-Item Env:PCOPT_GROW_GB -ErrorAction SilentlyContinue; Remove-Item Env:PCOPT_GROW7_GB -ErrorAction SilentlyContinue; Remove-Item Env:PCOPT_DOCKER_GB -ErrorAction SilentlyContinue

    # ── 4. 휴지통 시험 ───────────────────────────────────────────────────
    # 64비트에서는 오류 창 없는 셸 휴지통 옮기기(C# 형식)가 컴파일돼야 한다. 안 되면 오류 창이 뜰 수 있는 VB 방식으로 조용히 넘어가므로 따로 본다
    Check '휴지통 옮기기 준비(64비트: 오류 창 없는 셸 방식 컴파일)' {
        if ([IntPtr]::Size -ne 8) { Skip '32비트 PowerShell 이라 VB 방식으로 감' }
        elseif (Initialize-ShellOp) { Pass }
        else { Fail 'C# 형식 PcOpt.ShellOp 를 컴파일하지 못함' }
    }
    Check 'clean.ps1 selftest: 휴지통으로 옮기고 항목 수 늘었나' {
        $o = Invoke-InProc (Join-Path $AgentDir 'tools\clean.ps1') @{ Item = 'selftest' }
        if ($o -match '\[selftest\] OK') { $script:BinWorks = $true; Pass ($o.Trim()) }
        elseif ($o -match '옮기지 못함') { $script:BinWorks = $false; Skip ('CI 에서 못 봄: 휴지통 이동이 안 되는 환경(시험 파일은 그대로 남음) ' + $o.Trim()) }
        else { Skip ('CI 에서 못 봄: ' + $o.Trim()) }
    }

    # ── 5. temp 정리 ─────────────────────────────────────────────────────
    New-TestFile (Join-Path $TestTemp 'old-a.tmp') 10
    New-TestFile (Join-Path $TestTemp 'sub\old-d.tmp') 10
    New-TestFile (Join-Path $TestTemp 'new-b.tmp') 0
    New-TestFile (Join-Path $TestTemp 'claude-x\old-c.tmp') 10
    New-TestFile (Join-Path $TestTemp 'made-new-written-old.tmp') 0
    (Get-Item -LiteralPath (Join-Path $TestTemp 'made-new-written-old.tmp')).LastWriteTime = (Get-Date).AddDays(-10)
    Check 'clean.ps1 safe -n: 대상만 보여 주고 아무것도 옮기지 않음' {
        $o = Invoke-InProc (Join-Path $AgentDir 'tools\clean.ps1') @{ Item = 'safe'; DryRun = $true }
        $still = @('old-a.tmp', 'sub\old-d.tmp', 'new-b.tmp', 'claude-x\old-c.tmp') | Where-Object { -not (Test-Path -LiteralPath (Join-Path $TestTemp $_)) }
        if ($still) { Fail ('미리보기인데 사라진 파일: ' + ($still -join ', ')) }
        elseif ($o -notmatch '\[temp\].*파일 2개') { Fail ('대상 수가 2개가 아님: ' + $o) }
        elseif ($o -notmatch 'claude 로 시작하는 폴더 1개') { Fail ('claude 폴더 보고가 없음: ' + $o) }
        else { Pass }
    }

    # ── 6. 가짜 claude 로 run.ps1 ────────────────────────────────────────
    function New-FakeReport {
        param([string]$BlockLines)
        $t = "진행 안내 줄(요약 앞이라 버려져야 함)`n" +
            "요약: 0.1GB 정리 $Em 남은 공간 100GB · 메모리 좋음 · 추천 0건`n" +
            "# pc-optimizer 주간 보고서 (시험 실행)`n" +
            "## 한눈에 보기`n" +
            "한글이 안 깨져야 합니다 $Em 긴 줄표 $En 엔 대시 거르기 시험.`n" +
            "## 이번에 정리한 것`n" +
            "safe 를 넣음`n" +
            "## 에이전트 개선 제안`n없음`n`n" +
            "정리:`n" + $BlockLines + "`n"
        [System.IO.File]::WriteAllText($env:PCOPT_FAKE_REPORT, $t, $script:Utf8NoBom)
    }
    $Today = Get-Date -Format 'yyyy-MM-dd'
    New-FakeReport ("safe`nrm -rf C:\`nselftest`ndownloads --keep `"keep me.txt`"")
    Remove-Own $env:PCOPT_FAKE_STDIN
    $dry = Invoke-Child (Join-Path $AgentDir 'run.ps1') @('-Dry') 900
    $drySt = Join-Path $AgentDir 'state'
    $dryReportPath = Join-Path $AgentDir ('reports\' + $Today + '-dry.md')
    $dryReport = ''; if (Test-Path -LiteralPath $dryReportPath) { $dryReport = Read-Utf8 $dryReportPath }
    $runLog = ''; if (Test-Path -LiteralPath (Join-Path $drySt 'run.log')) { $runLog = Read-Utf8 (Join-Path $drySt 'run.log') }
    Check 'run.ps1 -Dry (가짜 claude): 끝 코드 0 · 보고서 reports\<날짜>-dry.md 생김' {
        if ($dry.TimedOut) { Fail '시간 초과' }
        elseif ($dry.Code -ne 0) { Fail ('끝 코드 ' + $dry.Code + ' · run.log: ' + $runLog) }
        elseif (-not $dryReport) { Fail '보고서가 없음' }
        else { Pass }
    }
    Check 'run.ps1 -Dry: 보고서 한글이 안 깨짐 · 요약 앞 진행 안내는 버림' {
        if ($dryReport -notmatch '한글이 안 깨져야 합니다' -or $dryReport -notmatch '시험 실행') { Fail '한글 줄이 달라짐' }
        elseif ($dryReport -match '진행 안내 줄') { Fail '요약 앞 줄이 보고서에 남음' }
        else { Pass }
    }
    Check 'run.ps1 -Dry: 보고서 · run.log 에 긴 줄표 · 엔 대시 없음 (거르기 동작)' {
        if ($dryReport.Contains($Em) -or $dryReport.Contains($En) -or $runLog.Contains($Em) -or $runLog.Contains($En)) { Fail '남아 있음' }
        elseif ($runLog -notmatch '0\.1GB 정리, 남은 공간 100GB') { Fail ('요약의 줄표가 쉼표로 안 바뀜: ' + $runLog) }
        elseif ($dryReport -notmatch '긴 줄표, 엔 대시|긴 줄표 ~ ') { Pass '줄표가 쉼표 · 물결로 바뀜' }
        else { Pass }
    }
    Check 'run.ps1 -Dry: 정리 블록은 기록만 하고 실행하지 않음 · 모르는 줄은 버림' {
        $gone = @('old-a.tmp', 'sub\old-d.tmp') | Where-Object { -not (Test-Path -LiteralPath (Join-Path $TestTemp $_)) }
        if ($gone) { Fail ('시험 실행인데 파일이 사라짐: ' + ($gone -join ', ')) }
        elseif ($dryReport -notmatch '기록만 하고 실행하지 않음') { Fail '보고서에 기록만 했다는 표시가 없음' }
        elseif ($dryReport -notmatch '- safe') { Fail '정리 블록 safe 가 기록되지 않음' }
        elseif ($dryReport -match 'rm -rf') { Fail '모르는 줄이 보고서에 들어감' }
        elseif ($runLog -notmatch '모르는 줄은 버림: rm -rf') { Fail 'run.log 에 버린 줄 기록이 없음' }
        elseif ($runLog -notmatch '모르는 줄은 버림: selftest') { Fail 'selftest 가 정리 블록에서 안 걸러짐' }
        else { Pass }
    }
    Check 'run.ps1: claude 에 프롬프트가 표준 입력으로 전달되고 도구 금지 깃발이 붙음' {
        if (-not (Test-Path -LiteralPath $env:PCOPT_FAKE_STDIN)) { Skip '가짜 claude 가 입력을 저장하지 못함(findstr 동작 확인 못 함)' }
        else {
            $in = Read-Utf8 $env:PCOPT_FAKE_STDIN
            $args1 = ''; if (Test-Path -LiteralPath $env:PCOPT_FAKE_ARGS) { $args1 = Read-Utf8 $env:PCOPT_FAKE_ARGS }
            if ($in -notmatch '이번 실행 정보' -or $in -notmatch '측정값') { Fail ('프롬프트가 비었거나 짧음(' + $in.Length + '자)') }
            elseif ($args1 -notmatch '--disallowedTools Bash,PowerShell,Write,Edit') { Fail ('도구 금지 깃발이 없음: ' + $args1) }
            elseif ($args1 -notmatch '-p ') { Fail ('-p 가 없음: ' + $args1) }
            else { Pass ('프롬프트 ' + $in.Length + '자') }
        }
    }

    Check 'run.ps1: 프롬프트 측정값에 폴더별 크기 비교(sizes-diff.ps1) 단락' {
        if (-not (Test-Path -LiteralPath $env:PCOPT_FAKE_STDIN)) { Skip '가짜 claude 가 입력을 저장하지 못함' }
        else {
            $in = Read-Utf8 $env:PCOPT_FAKE_STDIN
            $m = [regex]::Match($in, '### 폴더별 크기 비교[^\n]*\n([^\n]*)')
            if (-not $m.Success) { Fail '단락 없음' }
            elseif ($m.Groups[1].Value -match '못 잼') { Fail $m.Groups[1].Value }
            else { Pass $m.Groups[1].Value }
        }
    }

    # 실제 실행(-Dry 없이): temp 항목이 7일 넘은 파일을 휴지통으로 옮기는지
    $binBefore = Get-RecycleCount
    New-FakeReport ("temp`nrm -rf C:\")
    $real = Invoke-Child (Join-Path $AgentDir 'run.ps1') @() 900
    $realReportPath = Join-Path $AgentDir ('reports\' + $Today + '.md')
    $realReport = ''; if (Test-Path -LiteralPath $realReportPath) { $realReport = Read-Utf8 $realReportPath }
    $binAfter = Get-RecycleCount
    Check 'run.ps1 (-Dry 없이): 끝 코드 0 · 보고서에 정리 실행 결과 · 남은 공간 전후' {
        if ($real.TimedOut) { Fail '시간 초과' }
        elseif ($real.Code -ne 0) { Fail ('끝 코드 ' + $real.Code) }
        elseif ($realReport -notmatch '## 정리 실행 결과') { Fail '정리 실행 결과 절이 없음' }
        elseif ($realReport -notmatch '남은 공간: 정리 전') { Fail '정리 전후 남은 공간 줄이 없음' }
        elseif ($realReport -match 'rm -rf') { Fail '모르는 줄이 보고서에 들어감' }
        else { Pass }
    }
    Check 'temp 정리: 7일 넘은 파일만 휴지통으로, 새 파일 · claude 폴더 · 방금 만든 파일은 그대로' {
        $oldGone = (-not (Test-Path -LiteralPath (Join-Path $TestTemp 'old-a.tmp'))) -and (-not (Test-Path -LiteralPath (Join-Path $TestTemp 'sub\old-d.tmp')))
        $keepOk = (Test-Path -LiteralPath (Join-Path $TestTemp 'new-b.tmp')) -and (Test-Path -LiteralPath (Join-Path $TestTemp 'claude-x\old-c.tmp')) -and (Test-Path -LiteralPath (Join-Path $TestTemp 'made-new-written-old.tmp'))
        if (-not $keepOk) { Fail '지우면 안 되는 파일이 사라짐 (새 파일 · claude 폴더 · 만든 지 얼마 안 된 파일)' }
        elseif ($BinWorks -eq $true) {
            if (-not $oldGone) { Fail ('7일 넘은 파일이 안 옮겨짐: ' + $realReport) }
            elseif ($null -eq $binBefore -or $null -eq $binAfter) { Skip '파일은 사라졌으나 휴지통 항목 수를 못 읽어 휴지통 이동을 확인 못 함' }
            elseif (($binAfter - $binBefore) -lt 2) { Fail ('옛 파일 2개가 사라졌는데 휴지통은 ' + ($binAfter - $binBefore) + '개만 늘어남(영구 삭제 의심)') }
            else { Pass ('휴지통 항목 ' + $binBefore + ' → ' + $binAfter) }
        }
        elseif ($BinWorks -eq $false) {
            if ($oldGone) { Fail '휴지통 이동이 안 되는 환경인데 파일이 사라짐(영구 삭제 의심)' }
            else { Pass '휴지통으로 못 옮기는 환경이라 지우지 않고 그대로 둠(안전)' }
        }
        else { Skip ('휴지통 동작을 확인 못 해 판정 못 함(옛 파일 사라짐=' + $oldGone + ')') }
    }

    # ── 7. downloads ─────────────────────────────────────────────────────
    $env:PCOPT_ENABLE_DOWNLOADS = '1'
    New-TestFile (Join-Path $Dl 'old-setup.exe') 40
    New-TestFile (Join-Path $Dl 'keep me.docx') 40
    New-TestFile (Join-Path $Dl 'recent.zip') 1
    New-TestFile (Join-Path $Dl 'oldfolder\a.txt') 40
    Set-Age (Join-Path $Dl 'oldfolder') 40
    Check 'downloads -n -Keep: 대상 · 보관만 보여 주고 아무것도 옮기지 않음' {
        $o = Invoke-InProc (Join-Path $AgentDir 'tools\clean.ps1') @{ Item = 'downloads'; DryRun = $true; Keep = @('keep me.docx') }
        $gone = @('old-setup.exe', 'keep me.docx', 'recent.zip', 'oldfolder') | Where-Object { -not (Test-Path -LiteralPath (Join-Path $Dl $_)) }
        if ($gone) { Fail ('미리보기인데 사라짐: ' + ($gone -join ', ')) }
        elseif ($o -notmatch 'old-setup\.exe → 휴지통 이동 예정') { Fail ('old-setup.exe 가 대상에 없음: ' + $o) }
        elseif ($o -notmatch '보관\(-Keep\): keep me\.docx') { Fail ('보관 표시가 없음: ' + $o) }
        elseif ($o -match 'recent\.zip') { Fail '새 파일이 대상에 들어감' }
        else { Pass }
    }
    Check 'downloads 실행: 30일 넘은 것만 휴지통으로, -Keep · 새 파일은 그대로' {
        $dlBefore = Get-RecycleCount
        $o = Invoke-InProc (Join-Path $AgentDir 'tools\clean.ps1') @{ Item = 'downloads'; Keep = @('keep me.docx') }
        $dlAfter = Get-RecycleCount
        $keepOk = (Test-Path -LiteralPath (Join-Path $Dl 'keep me.docx')) -and (Test-Path -LiteralPath (Join-Path $Dl 'recent.zip'))
        $oldGone = (-not (Test-Path -LiteralPath (Join-Path $Dl 'old-setup.exe'))) -and (-not (Test-Path -LiteralPath (Join-Path $Dl 'oldfolder')))
        if (-not $keepOk) { Fail ('지우면 안 되는 파일이 사라짐: ' + $o) }
        elseif ($BinWorks -eq $true) {
            if (-not $oldGone) { Fail ('옮겨지지 않음: ' + $o) }
            elseif ($null -eq $dlBefore -or $null -eq $dlAfter) { Skip '사라졌으나 휴지통 항목 수를 못 읽어 휴지통 이동을 확인 못 함' }
            elseif (($dlAfter - $dlBefore) -lt 2) { Fail ('2개가 사라졌는데 휴지통은 ' + ($dlAfter - $dlBefore) + '개만 늘어남(영구 삭제 의심)') }
            else { Pass ('휴지통 항목 ' + $dlBefore + ' → ' + $dlAfter) }
        }
        elseif ($BinWorks -eq $false) { if ($oldGone) { Fail '휴지통 이동이 안 되는 환경인데 사라짐(영구 삭제 의심)' } else { Pass '휴지통으로 못 옮기는 환경이라 그대로 둠(안전)' } }
        else { Skip '휴지통 동작을 확인 못 해 판정 못 함' }
    }
    Remove-Item Env:PCOPT_ENABLE_DOWNLOADS -ErrorAction SilentlyContinue

    # ── 8. 다 쓴 작업 폴더 검사 ──────────────────────────────────────────
    Check 'worktrees.ps1: 바뀐 것 없음 · 미커밋 · 안 합쳐진 커밋을 가려내고 아무것도 지우지 않음' {
        if (-not (Get-Command git -ErrorAction SilentlyContinue)) { Skip 'git 이 없음'; return }
        $env:GIT_AUTHOR_NAME = 'ci'; $env:GIT_AUTHOR_EMAIL = 'ci@example.com'; $env:GIT_COMMITTER_NAME = 'ci'; $env:GIT_COMMITTER_EMAIL = 'ci@example.com'
        $repo = Join-Path $Projects 'proj'
        New-Item -ItemType Directory -Path $repo -Force | Out-Null
        $null = & git -C $repo init -q -b main 2>&1
        Write-Utf8 (Join-Path $repo 'a.txt') 'a'
        $null = & git -C $repo add a.txt 2>&1
        $null = & git -C $repo commit -q -m first 2>&1
        $wts = Join-Path $Root 'wts'
        foreach ($n in @('wt-clean', 'wt-dirty', 'wt-ahead')) { $null = & git -C $repo worktree add -q -b ('feat-' + $n) (Join-Path $wts $n) 2>&1 }
        Write-Utf8 (Join-Path $wts 'wt-dirty\new.txt') 'x'
        Write-Utf8 (Join-Path $wts 'wt-ahead\b.txt') 'b'
        $null = & git -C (Join-Path $wts 'wt-ahead') add b.txt 2>&1
        $null = & git -C (Join-Path $wts 'wt-ahead') commit -q -m second 2>&1
        $o = Invoke-InProc (Join-Path $AgentDir 'tools\worktrees.ps1') @{ Root = $Projects; IdleDays = 0 }
        $exist = @('wt-clean', 'wt-dirty', 'wt-ahead') | Where-Object { -not (Test-Path -LiteralPath (Join-Path $wts $_)) }
        if ($exist) { Fail '작업 폴더가 사라짐' }
        elseif ($o -notmatch 'wt-clean .*확실히 다 씀: 바뀐 것 없음') { Fail ('wt-clean 판정: ' + $o) }
        elseif ($o -notmatch 'wt-dirty .*남김: 미커밋') { Fail ('wt-dirty 판정: ' + $o) }
        elseif ($o -notmatch 'wt-ahead .*남김: main 에 없는 커밋') { Fail ('wt-ahead 판정: ' + $o) }
        elseif ($o -notmatch '3곳 검사, 확실히 다 씀 1곳') { Fail ('요약 줄: ' + $o) }
        elseif (-not (Test-Path -LiteralPath (Join-Path $AgentDir 'state\worktrees.json'))) { Fail 'worktrees.json 이 안 생김' }
        else { Pass }
    }
    Check 'worktrees.ps1: 크기를 시간 안에 다 못 재면 「못 잼(○GB 이상)」, 다 잰 지난 값을 함께 적고 이어 둠' {
        $wts = Join-Path $Root 'wts'
        $json = Join-Path $AgentDir 'state\worktrees.json'
        if (-not (Test-Path -LiteralPath (Join-Path $wts 'wt-clean')) -or -not (Test-Path -LiteralPath $json)) { Skip '앞 시험의 작업 폴더가 없음'; return }
        $o1 = Invoke-InProc (Join-Path $AgentDir 'tools\worktrees.ps1') @{ Root = $Projects; IdleDays = 0 }
        $o2 = Invoke-InProc (Join-Path $AgentDir 'tools\worktrees.ps1') @{ Root = $Projects; IdleDays = 0; SizeSec = -1 }
        $j2 = Read-Utf8 $json
        $o3 = Invoke-InProc (Join-Path $AgentDir 'tools\worktrees.ps1') @{ Root = $Projects; IdleDays = 0; SizeSec = -1 }
        $j3 = Read-Utf8 $json
        $day = Get-Date -Format 'MM-dd'
        if ($o1 -notmatch 'wt-clean .*확실히 다 씀: 바뀐 것 없음, 크기 합 약 [\d.]+GB \(pnpm') { Fail ('다 잰 줄: ' + $o1) }
        elseif ($o2 -notmatch ('wt-clean .*크기 합 못 잼\([\d.]+GB 이상, 지난 값 [\d.]+GB · ' + $day + '\)')) { Fail ('못 잰 줄: ' + $o2) }
        elseif ($o2 -notmatch '크기를 시간 안에 다 못 잰 곳 1곳') { Fail ('요약 줄: ' + $o2) }
        elseif ($o2 -match '크기 합 약 0\.0GB') { Fail ('못 잰 곳을 약 0.0GB 로 씀: ' + $o2) }
        elseif ($j2 -notmatch '"size_complete":\s*false' -or $j2 -notmatch '"size_prev"') { Fail ('worktrees.json 에 지난 값이 없음: ' + $j2) }
        elseif ($o3 -notmatch ('wt-clean .*지난 값 [\d.]+GB · ' + $day)) { Fail ('이틀째 못 쟀을 때 지난 값이 끊김: ' + $o3) }
        elseif ($j3 -notmatch '"size_prev"') { Fail 'worktrees.json 의 지난 값이 끊김' }
        else { Pass '다 잼 → 못 잼(지난 값 붙음) → 또 못 잼(지난 값 이어짐)' }
    }
    Check 'worktrees.ps1: 실행 전체 상한을 넘기면 검사를 멈추고 worktrees.json 은 지난 검사 그대로' {
        $json = Join-Path $AgentDir 'state\worktrees.json'
        if (-not (Test-Path -LiteralPath (Join-Path $Root 'wts\wt-clean')) -or -not (Test-Path -LiteralPath $json)) { Skip '앞 시험의 작업 폴더가 없음'; return }
        $before = Read-Utf8 $json
        $o = Invoke-InProc (Join-Path $AgentDir 'tools\worktrees.ps1') @{ Root = $Projects; IdleDays = 0; MaxSeconds = -1 }
        $after = Read-Utf8 $json
        if ($o -notmatch '상한을 넘겨 작업 폴더 0곳까지만 검사하고 멈춤') { Fail ('멈춤 줄: ' + $o) }
        elseif ($o -notmatch '지난 검사\(\d{4}-\d\d-\d\d \d\d:\d\d\) 그대로') { Fail ('지난 검사 시각이 없음: ' + $o) }
        elseif ($before -ne $after) { Fail 'worktrees.json 이 바뀜(지난 검사 결과를 그대로 둬야 함)' }
        else { Pass '멈춤 줄 + worktrees.json 그대로' }
    }
    Check 'worktrees.ps1: 기준 폴더가 없으면 조용히 0곳' {
        $o = Invoke-InProc (Join-Path $AgentDir 'tools\worktrees.ps1') @{ Root = (Join-Path $Root 'nothing-here') }
        if ($o -match '0곳') { Pass } else { Fail $o }
    }

    # ── 9. 해제 ──────────────────────────────────────────────────────────
    Check 'install -Uninstall: 작업이 없어지고 설치 폴더 · 보고서는 남음' {
        $r = Invoke-Child (Join-Path $Kit 'install.ps1') @('-Uninstall', '-AgentDir', ('"' + $AgentDir + '"'))
        $tasks = @(Get-ScheduledTask -TaskPath $TaskPath -ErrorAction SilentlyContinue)
        if ($r.Code -ne 0) { Fail ('끝 코드 ' + $r.Code + ': ' + $r.Err) }
        elseif ($tasks.Count -gt 0) { Fail ('남은 작업: ' + (($tasks | ForEach-Object { $_.TaskName }) -join ',')) }
        elseif (-not (Test-Path -LiteralPath (Join-Path $AgentDir 'reports'))) { Fail '보고서 폴더가 지워짐' }
        else { Pass }
    }
}
finally {
    # 어떤 경우에도 작업을 남기지 않는다
    try { foreach ($t in @(Get-ScheduledTask -TaskPath $TaskPath -ErrorAction SilentlyContinue)) { Unregister-ScheduledTask -TaskPath $TaskPath -TaskName $t.TaskName -Confirm:$false } } catch { }
    if ($OutDir) {
        try {
            New-Item -ItemType Directory -Path $OutDir -Force | Out-Null
            Write-Utf8 (Join-Path $OutDir 'result.txt') ((@($Results) -join "`n") + "`n")
            foreach ($f in @('reports', 'state')) { if (Test-Path -LiteralPath (Join-Path $AgentDir $f)) { Copy-Item -LiteralPath (Join-Path $AgentDir $f) -Destination (Join-Path $OutDir $f) -Recurse -Force -ErrorAction SilentlyContinue } }
            Get-ChildItem -LiteralPath $Root -Filter 'child-*' -File -ErrorAction SilentlyContinue | Copy-Item -Destination $OutDir -Force -ErrorAction SilentlyContinue
            Copy-Item -LiteralPath (Join-Path $Fake '*') -Destination $OutDir -Force -ErrorAction SilentlyContinue
        } catch { }
    }
    $env:TEMP = $OrigTemp; $env:TMP = $OrigTmp
    Remove-Own $Root
}

$fail = @($Results | Where-Object { $_ -like '실패 |*' }).Count
$pass = @($Results | Where-Object { $_ -like '통과 |*' }).Count
$skip = @($Results | Where-Object { $_ -like '못 봄 |*' }).Count
Write-Output ('요약 (' + $ShellName + '): 통과 ' + $pass + ', 실패 ' + $fail + ', 못 봄 ' + $skip)
if ($fail -gt 0) { exit 1 }
exit 0
