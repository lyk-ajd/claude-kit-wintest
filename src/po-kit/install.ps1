# pc-optimizer 설치 · 갱신 · 해제 (관리자 권한 필요 없음, 현재 사용자 계정으로 등록)
#   install.ps1                 설치(이미 있으면 갱신). 파일을 설치 폴더로 복사하고 작업 스케줄러에 작업 둘을 등록
#   install.ps1 -n              미리보기: 무엇을 할지만 보여 주고 아무것도 바꾸지 않음
#   install.ps1 -Skip weekly    주간 Claude 점검 작업을 등록하지 않음(이미 있으면 뺌). 매일 작업을 빼려면 -Skip daily, 둘 다는 -Skip weekly,daily
#   install.ps1 -Uninstall      작업 스케줄러에서 작업을 뺌. 설치 폴더 · 보고서 · state 는 그대로 남김
#   install.ps1 -AgentDir <폴더>  설치 위치(기본 %USERPROFILE%\Agents\pc-optimizer. 시험할 때 바꿈)
# 작업(\pc-optimizer\ 아래): weekly = 매주 월 10:00 run.ps1 · daily = 매일 12:30 tools\daily.ps1
#   사람 계정으로 로그인해 있을 때만 돈다(휴지통 이동이 서비스 계정에서는 지원되지 않음). PC 가 꺼져 있었으면 켜진 뒤 돈다.
# 설치 위치에 이미 다른 내용의 파일이 있으면(이 PC 에서 고친 줄) 덮기 전에 state\backup\<시각>\ 에 복사해 둔다.
#   clean.ps1 맨 위 $Protect · $EnableDownloads, prompt.md 환경 두 줄은 이 PC 에서 고치는 곳이니, 갱신한 뒤 백업을 보고 다시 얹는다.
param(
    [Alias('n')][switch]$DryRun,
    [ValidateSet('weekly', 'daily')][string[]]$Skip = @(),
    [switch]$Uninstall,
    [string]$AgentDir = (Join-Path $env:USERPROFILE 'Agents\pc-optimizer')
)
$ErrorActionPreference = 'Stop'
# 한국어 윈도우의 Windows PowerShell 5.1 은 출력을 시스템 코드 페이지로 내보내 Git Bash 쪽에서 한글이 깨지므로 UTF-8 로 맞춘다
try { [Console]::OutputEncoding = New-Object System.Text.UTF8Encoding($false) } catch { }
$Src = $PSScriptRoot
$TaskPath = '\pc-optimizer\'
$Files = @('run.ps1', 'prompt.md', 'README.md', 'install.ps1', 'tools\lib.ps1', 'tools\clean.ps1', 'tools\history.ps1', 'tools\daily.ps1', 'tools\worktrees.ps1', 'tools\sizes.ps1', 'tools\sizes-diff.ps1')

function Say { param([string]$Text) Write-Output $Text }
function Get-Hash { param([string]$Path) (Get-FileHash -LiteralPath $Path -Algorithm SHA256).Hash }

if (-not $env:USERPROFILE) { Say '사용자 폴더(USERPROFILE)를 알 수 없어 멈춤'; exit 1 }

# ── 해제 ────────────────────────────────────────────────────────────────
function Remove-Tasks {
    param([string[]]$Names)
    foreach ($t in $Names) {
        $has = Get-ScheduledTask -TaskPath $TaskPath -TaskName $t -ErrorAction SilentlyContinue
        if (-not $has) { Say ('작업 ' + $t + ': 등록돼 있지 않음'); continue }
        if ($DryRun) { Say ('작업 ' + $t + ': 뺄 예정'); continue }
        try { Unregister-ScheduledTask -TaskPath $TaskPath -TaskName $t -Confirm:$false -ErrorAction Stop }
        catch { Say ('!! 작업 ' + $t + ' 빼기 실패: ' + $_.Exception.Message); $script:TaskFail = $true; continue }
        if (Get-ScheduledTask -TaskPath $TaskPath -TaskName $t -ErrorAction SilentlyContinue) { Say ('!! 작업 ' + $t + ': 뺐는데 아직 남아 있음'); $script:TaskFail = $true; continue }
        Say ('작업 ' + $t + ': 뺌')
    }
}

if ($Uninstall) {
    Remove-Tasks @('weekly', 'daily')
    Say ('설치 폴더 · 보고서는 남겨 둠: ' + $AgentDir + ' (지우려면 탐색기에서 휴지통으로)')
    if ($script:TaskFail) { exit 1 }
    exit 0
}

# ── 복사 ────────────────────────────────────────────────────────────────
Say ('설치 위치: ' + $AgentDir)
# 5.1 은 BOM 없는 UTF-8 .ps1 을 시스템 코드 페이지로 읽어 한글이 깨진다. 이 PC 에서 고치다 BOM 이 빠졌으면 복사하기 전에 멈춘다
foreach ($rel in ($Files | Where-Object { $_ -like '*.ps1' })) {
    $p = Join-Path $Src $rel
    if (-not (Test-Path -LiteralPath $p)) { continue }
    $b = [System.IO.File]::ReadAllBytes($p)
    if ($b.Length -lt 3 -or $b[0] -ne 0xEF -or $b[1] -ne 0xBB -or $b[2] -ne 0xBF) { Say ('!! ' + $rel + ' 맨 앞에 UTF-8 BOM 이 없음(Windows PowerShell 5.1 에서 한글이 깨짐). BOM 을 붙여 저장한 뒤 다시 실행'); exit 1 }
}
$sameDir = ([System.IO.Path]::GetFullPath($Src).TrimEnd('\') -ieq [System.IO.Path]::GetFullPath($AgentDir).TrimEnd('\'))
if ($sameDir) {
    Say '키트 폴더가 설치 위치와 같아 복사는 건너뜀'
} else {
    $stamp = Get-Date -Format 'yyyyMMdd-HHmmss'
    $backedUp = 0
    foreach ($rel in $Files) {
        $from = Join-Path $Src $rel
        $to = Join-Path $AgentDir $rel
        if (-not (Test-Path -LiteralPath $from)) { Say ('!! 키트에 없는 파일: ' + $rel); exit 1 }
        $changed = (-not (Test-Path -LiteralPath $to)) -or ((Get-Hash $from) -ne (Get-Hash $to))
        if (-not $changed) { continue }
        if ($DryRun) { Say ('복사 예정: ' + $rel); continue }
        if (Test-Path -LiteralPath $to) {
            $bk = Join-Path (Join-Path $AgentDir ('state\backup\' + $stamp)) $rel
            New-Item -ItemType Directory -Path (Split-Path -Parent $bk) -Force | Out-Null
            Copy-Item -LiteralPath $to -Destination $bk -Force
            $backedUp++
        }
        New-Item -ItemType Directory -Path (Split-Path -Parent $to) -Force | Out-Null
        Copy-Item -LiteralPath $from -Destination $to -Force
        try { Unblock-File -LiteralPath $to -ErrorAction SilentlyContinue } catch { }
        Say ('복사함: ' + $rel)
    }
    if (-not $DryRun) {
        New-Item -ItemType Directory -Path (Join-Path $AgentDir 'reports') -Force | Out-Null
        New-Item -ItemType Directory -Path (Join-Path $AgentDir 'state') -Force | Out-Null
    }
    if ($backedUp -gt 0) { Say ('이 PC 의 옛 파일 ' + $backedUp + '개를 state\backup\' + $stamp + ' 에 남김. 거기서 고친 줄이 있으면 새 파일에 다시 얹을 것') }
}

# ── 작업 스케줄러 ───────────────────────────────────────────────────────
$plan = @()
if ($Skip -notcontains 'weekly') { $plan += 'weekly' }
if ($Skip -notcontains 'daily') { $plan += 'daily' }
Remove-Tasks $Skip   # -Skip 으로 뺀 작업이 옛 설치에 남아 있으면 같이 뺌

$arg = '-NoProfile -ExecutionPolicy Bypass -WindowStyle Hidden -File "{0}"'
# 주간은 Claude 판단(최대 50분) · 측정 · 하나씩 휴지통 옮기기까지 해서 3시간, 매일은 1시간
$setWeekly = New-ScheduledTaskSettingsSet -StartWhenAvailable -ExecutionTimeLimit (New-TimeSpan -Hours 3) -AllowStartIfOnBatteries -DontStopIfGoingOnBatteries -MultipleInstances IgnoreNew
$setDaily = New-ScheduledTaskSettingsSet -StartWhenAvailable -ExecutionTimeLimit (New-TimeSpan -Hours 1) -AllowStartIfOnBatteries -DontStopIfGoingOnBatteries -MultipleInstances IgnoreNew
foreach ($t in $plan) {
    if ($t -eq 'weekly') {
        $script = Join-Path $AgentDir 'run.ps1'
        $desc = 'pc-optimizer weekly'
        # 시각은 글자('10am')가 아니라 값으로 준다(한국어 윈도우에서는 am/pm 글자를 못 읽을 수 있음)
        $trigger = New-ScheduledTaskTrigger -Weekly -DaysOfWeek Monday -At ([datetime]::Today.AddHours(10))
        $when = '매주 월 10:00'
        $set = $setWeekly
    } else {
        $script = Join-Path $AgentDir 'tools\daily.ps1'
        $desc = 'pc-optimizer daily trend'
        $trigger = New-ScheduledTaskTrigger -Daily -At ([datetime]::Today.AddHours(12.5))
        $when = '매일 12:30'
        $set = $setDaily
    }
    if ($DryRun) { Say ('작업 ' + $t + ': ' + $when + ' 등록 예정 → ' + $script); continue }
    $action = New-ScheduledTaskAction -Execute 'powershell.exe' -Argument ($arg -f $script)
    # 작업 스케줄러 명령은 모듈 함수라 스크립트의 오류 설정이 안 닿는다. 하나씩 -ErrorAction Stop 을 주고, 등록된 것을 다시 읽어 확인한다
    try { $null = Register-ScheduledTask -TaskPath $TaskPath -TaskName $t -Description $desc -Settings $set -Action $action -Trigger $trigger -Force -ErrorAction Stop }
    catch { Say ('!! 작업 ' + $t + ' 등록 실패: ' + $_.Exception.Message); $script:TaskFail = $true; continue }
    $reg = Get-ScheduledTask -TaskPath $TaskPath -TaskName $t -ErrorAction SilentlyContinue
    if (-not $reg) { Say ('!! 작업 ' + $t + ': 등록했다는데 작업 스케줄러에 없음'); $script:TaskFail = $true; continue }
    Say ('작업 ' + $t + ': ' + $when + ' 등록함 (' + $reg.State + ', 로그인 방식 ' + $reg.Principal.LogonType + ')')
}

if ($script:TaskFail) { Say '!! 작업 스케줄러 등록 · 빼기 중 실패가 있어 설치를 마치지 못했어요(위 !! 줄). 회사 PC 면 작업 등록이 정책으로 막혔을 수 있어요'; exit 1 }
if ($DryRun) { Say '미리보기였으므로 아무것도 바꾸지 않았음' }
else {
    Say '다음: 작업 스케줄러 \pc-optimizer\ 에 작업이 보이는지 확인하고, 처음 한 번은 run.ps1 -Dry 로 시험해 보세요(Claude 를 한 번 부르므로 비용이 듭니다).'
}
exit 0
