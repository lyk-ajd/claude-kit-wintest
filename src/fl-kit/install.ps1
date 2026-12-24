# 피드백 루프 윈도우 설치 · 갱신 · 해제(관리자 권한 필요 없음, 현재 사용자 계정으로 등록, 2026-12-02). 맥은 install.sh.
#   install.ps1                   설치(이미 있으면 갱신). 파일을 설치 폴더로 복사하고 작업 스케줄러에 매일 22:30 작업을 등록
#   install.ps1 -n                미리보기: 무엇을 할지만 보여 주고 아무것도 바꾸지 않음
#   install.ps1 -Uninstall        작업 스케줄러에서 작업을 뺌. 설치 폴더 · 보고서 · state 는 그대로 남김
#   install.ps1 -AgentDir <폴더>  설치 위치(기본 %USERPROFILE%\Agents\feedback-loop. 시험할 때 바꿈)
# 작업: \feedback-loop\nightly = 매일 22:30 run.ps1. 사람 계정으로 로그인해 있을 때만 돈다(헤드리스 claude 가 그 사용자 로그인을 씀).
#   PC 가 꺼져 있었으면 켜진 뒤 돈다(정오 전이면 nightly.py 가 어제 것을 봄). 겹치면 새것은 건너뜀. 4시간 넘으면 작업 스케줄러가 멈춤.
# 설치 위치에 이미 다른 내용의 파일이 있으면 덮기 전에 state\backup\<시각>\ 에 복사해 둔다.
# 세팅 키트 pc-optimizer 의 install.ps1 꼴, 공용 함수는 win\wincommon.ps1(키트 win-common 복사본). 한글이 든 파일이라 BOM 있는 UTF-8 로 저장한다.
param(
    [Alias('n')][switch]$DryRun,
    [switch]$Uninstall,
    [string]$AgentDir = ''
)
$ErrorActionPreference = 'Stop'
$Src = $PSScriptRoot
. (Join-Path (Join-Path $Src 'win') 'wincommon.ps1')
Initialize-Encoding
$TaskPath = '\feedback-loop\'
$TaskName = 'nightly'

function Say { param([string]$Text) Write-Output $Text }
function Get-Hash { param([string]$Path) (Get-FileHash -LiteralPath $Path -Algorithm SHA256).Hash }

if (-not $env:USERPROFILE) { Say '사용자 폴더(USERPROFILE)를 알 수 없어 멈춤'; exit 1 }
if (-not $AgentDir) { $AgentDir = Join-Path $env:USERPROFILE 'Agents\feedback-loop' }

# ── 해제 ────────────────────────────────────────────────────────────────
if ($Uninstall) {
    $fail = $false
    if (-not (Get-ScheduledTask -TaskPath $TaskPath -TaskName $TaskName -ErrorAction SilentlyContinue)) { Say ('작업 ' + $TaskName + ': 등록돼 있지 않음') }
    elseif ($DryRun) { Say ('작업 ' + $TaskName + ': 뺄 예정') }
    else {
        try { $null = Remove-UserTask -TaskPath $TaskPath -Name $TaskName; Say ('작업 ' + $TaskName + ': 뺌') }
        catch { Say ('!! 작업 ' + $TaskName + ' 빼기 실패: ' + $_.Exception.Message); $fail = $true }
    }
    Say ('설치 폴더 · 보고서는 남겨 둠: ' + $AgentDir + ' (지우려면 탐색기에서 휴지통으로)')
    if ($fail) { exit 1 }
    exit 0
}

# ── 복사할 파일: 실행에 필요한 것만(맥 전용 run.sh · install.sh · launchd · lib(맥 실행 파일 소스), 설계 · 리서치 · 시험은 뺌) ──
$Files = @('run.ps1', 'install.ps1', 'README.md', 'win\wincommon.ps1', 'install\checks.mjs')
foreach ($sub in @('tools', 'prompts', 'config')) {
    foreach ($f in @(Get-ChildItem -LiteralPath (Join-Path $Src $sub) -File -ErrorAction SilentlyContinue | Sort-Object Name)) {
        if (@('.py', '.md', '.mjs', '.html', '.json') -contains $f.Extension) { $Files += ($sub + '\' + $f.Name) }
    }
}
$missing = @($Files | Where-Object { -not (Test-Path -LiteralPath (Join-Path $Src $_)) })
if ($missing.Count -gt 0) { Say ('!! 설치할 파일이 없음: ' + ($missing -join ', ')); exit 1 }

Say ('설치 위치: ' + $AgentDir)
# 5.1 은 BOM 없는 UTF-8 .ps1 을 시스템 코드 페이지로 읽어 한글이 깨진다. 이 PC 에서 고치다 BOM 이 빠졌으면 복사하기 전에 멈춘다
$nobom = @(Get-NoBomFile @($Files | Where-Object { $_ -like '*.ps1' } | ForEach-Object { Join-Path $Src $_ }))
if ($nobom.Count -gt 0) { Say ('!! 맨 앞에 UTF-8 BOM 이 없음(Windows PowerShell 5.1 에서 한글이 깨짐): ' + ($nobom -join ', ') + '. BOM 을 붙여 저장한 뒤 다시 실행'); exit 1 }

# 미리 알림: 파이썬 · claude 가 없어도 작업은 등록한다(밤에 run.ps1 이 기록 · 알림을 남김)
$py = Find-Python
if ($py) { Say ('파이썬: ' + $py.Exe + ' ' + ($py.Pre -join ' ')) } else { Say '알림: 파이썬 3.9 이상이 없어요. 밤 실행 전에 설치해 주세요(winget install Python.Python.3.12)' }
$cl = Find-Claude
if ($cl) { Say ('claude: ' + $cl) } else { Say '알림: claude 가 없어요. Claude Code 를 설치하고 한 번 로그인해 주세요(공식 설치본 %USERPROFILE%\.local\bin\claude.exe)' }

$sameDir = ([System.IO.Path]::GetFullPath($Src).TrimEnd('\') -ieq [System.IO.Path]::GetFullPath($AgentDir).TrimEnd('\'))
if ($sameDir) {
    Say '원본 폴더가 설치 위치와 같아 복사는 건너뜀'
} else {
    $stamp = Get-Date -Format 'yyyyMMdd-HHmmss'
    $backedUp = 0
    $copied = 0
    foreach ($rel in $Files) {
        $from = Join-Path $Src $rel
        $to = Join-Path $AgentDir $rel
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
        $copied++
    }
    if (-not $DryRun) {
        New-Item -ItemType Directory -Path (Join-Path $AgentDir 'reports') -Force | Out-Null
        New-Item -ItemType Directory -Path (Join-Path $AgentDir 'state') -Force | Out-Null
        Say ('복사함: ' + $copied + '개(바뀐 것만)')
    }
    if ($backedUp -gt 0) { Say ('이 PC 의 옛 파일 ' + $backedUp + '개를 state\backup\' + $stamp + ' 에 남김') }
}

# 루프가 스스로 못 고치는 파일(채점 지시문 · 채점 묶음 · 기준 · 실행 코드)의 해시를 새로 적는다(install.sh 와 같음)
if (-not $DryRun) {
    if ($py) {
        $env:AGENT_HOME = $AgentDir
        $lk = Invoke-Native $py.Exe (@($py.Pre) + @('-X', 'utf8', '-I', (Join-Path $AgentDir 'tools\selfimp.py'), 'lock')) 120
        Say (([string]$lk.Out).Trim())
    } else { Say '알림: 파이썬이 없어 잠금 파일(locks.json)을 못 만듦. 파이썬 설치 뒤 install.ps1 을 다시 돌려 주세요(그 전에는 자기 지시문 고치기만 쉼)' }
}

# ── 작업 스케줄러 ───────────────────────────────────────────────────────
$script = Join-Path $AgentDir 'run.ps1'
if ($DryRun) {
    Say ('작업 ' + $TaskName + ': 매일 22:30 등록 예정 → ' + $script)
    Say '미리보기였으므로 아무것도 바꾸지 않았음'
    exit 0
}
# 밤 실행: 앞 날짜 다시 돌리기 45분 + 그날 2시간(run.ps1, 실제 시계 기준) + 알림판 보내기 몇 번(한 번에 최대 10분)이라 작업 상한은 4시간
try { $reg = Register-UserTask -TaskPath $TaskPath -Name $TaskName -Script $script -When Daily -AtHour 22.5 -LimitMinutes 240 -Description 'feedback-loop nightly' }
catch { Say ('!! 작업 ' + $TaskName + ' 등록 실패: ' + $_.Exception.Message + ' (회사 PC 면 작업 등록이 정책으로 막혔을 수 있어요)'); exit 1 }
Say ('작업 ' + $TaskName + ': 매일 22:30 등록함 (' + $reg.State + ', 로그인 방식 ' + $reg.Principal.LogonType + ')')
Say ('설치 완료: feedback-loop → ' + $AgentDir + '. 처음 한 번은 run.ps1 --dry 로 시험해 보세요(Claude 를 부르므로 비용이 듭니다).')
exit 0
