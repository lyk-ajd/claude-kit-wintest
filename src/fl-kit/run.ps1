# 피드백 루프 저녁 일괄 실행, 윈도우판(작업 스케줄러 매일 22:30, install.ps1 이 등록, 2026-12-02). 맥 run.sh 와 같은 일을 한다.
# 모든 판단은 tools\nightly.py 가 헤드리스 claude -p(도구 없음)로 한다. 인자는 nightly.py 에 그대로 넘긴다.
#   run.ps1                     그날 대화
#   run.ps1 --dry               상태를 갱신하지 않는 시험 실행(알림판 · 지휘자 탭에 안 보냄)
#   run.ps1 --date 2026-11-20 --max-weight 6000000
# 맥과 다른 점: 잠금은 파일을 쥐고 있는 동안만(Enter-Lock, 끊긴 실행의 잠금이 남지 않음), 실제 시계 상한은 띄운 프로세스의 트리째 끄기(Invoke-PyUntil),
#   파이썬은 -X utf8 로(윈도우 기본 글자표가 cp949 라 기록 · 상태 파일이 깨지지 않게), 못 보낸 알림은 BurntToast → WinRT 토스트로 화면 알림(Orca 없는 PC 는 그 밤 새 줄을 알림 하나로, 맥과 같음).
# 하룻밤 흐름은 run.sh 와 같다: 앞 실행이 끝까지 못 돈 날짜(state\redo.json)를 먼저 다시 돌리고(시작부터 45분 안, 한 번에 둘까지) 그다음 그날(자기 시작부터 2시간).
#   마감은 시험 · 점검용으로 FEEDBACK_LOOP_DAY_SECS · FEEDBACK_LOOP_REDO_SECS 로 바꿀 수 있다.
# 윈도우 공용 함수는 세팅 키트 win-common 의 복사본(win\wincommon.ps1, 고칠 때는 원본에서). 시험용 바꿔 끼우기: FEEDBACK_LOOP_PYTHON · FEEDBACK_LOOP_CLAUDE
# 한글이 든 파일이라 BOM 있는 UTF-8 로 저장한다(5.1 은 BOM 이 없으면 한글이 깨짐). 5.1 에 없는 문법(?: ?? && ||)은 쓰지 않는다.
$ErrorActionPreference = 'Continue'
$AgentHome = $PSScriptRoot
. (Join-Path (Join-Path $AgentHome 'win') 'wincommon.ps1')
Initialize-Encoding
$NightArgs = @($args | ForEach-Object { [string]$_ })
$env:AGENT_HOME = $AgentHome
# 이 실행의 번호: Orca 없는 PC 화면 알림은 실행 한 번에 하나(run.sh 와 같음)
$env:FEEDBACK_LOOP_RUN_ID = (Get-Date -Format 'yyyyMMdd-HHmmss') + '-' + $PID
if ($env:USERPROFILE) { $env:PATH = (Join-Path (Join-Path $env:USERPROFILE '.local') 'bin') + [System.IO.Path]::PathSeparator + $env:PATH }
Remove-Item Env:CLAUDECODE -ErrorAction SilentlyContinue   # Claude Code 안에서 손으로 돌려도 헤드리스 claude 가 안쪽 실행으로 막히지 않게
$Tools = Join-Path $AgentHome 'tools'
$St = Join-Path $AgentHome 'state'
foreach ($d in @((Join-Path $AgentHome 'reports'), $St)) { New-Item -ItemType Directory -Path $d -Force | Out-Null }
$Log = Join-Path $St 'run.log'
$script:Py = $null

# 동시에 두 번 돌지 않게(작업 스케줄러는 IgnoreNew 로도 막지만 손으로 돌린 것과 겹칠 수 있음)
try { $lock = Enter-Lock (Join-Path $St 'run.lock') } catch { Write-Log $Log ('잠금 못 만듦(' + $_.Exception.Message + ') → 건너뜀'); exit 1 }
if (-not $lock) { Write-Log $Log '이미 실행 중(잠금 파일을 다른 실행이 쥐고 있음) → 건너뜀'; exit 0 }

# 파이썬 3.9 이상(Find-Python 은 3 판까지만 봄. 맥 /usr/bin/python3 3.9 로 문법 확인한 것이 아래 끝)
function Find-Python39 {
    $p = Find-Python -Override ([string]$env:FEEDBACK_LOOP_PYTHON)
    if (-not $p) { return $null }
    $r = Invoke-Native $p.Exe (@($p.Pre) + @('-c', 'import sys;print(sys.version_info>=(3,9))')) 30
    if ($r.Code -eq 0 -and ([string]$r.Out).Trim() -eq 'True') { return $p }
    return $null
}

# 파이썬을 -X utf8 -I 로 돌리고 출력을 run.log 에 붙인다. 끝 코드(시간 초과는 142). 알림판 보내기 같은 짧은 일용: 오래 도는 nightly.py 는 Invoke-PyUntil
function Invoke-Py {
    param([string[]]$PyArgs, [int]$TimeoutSec = 900)
    $r = Invoke-Native $script:Py.Exe (@($script:Py.Pre) + @('-X', 'utf8', '-I') + $PyArgs) $TimeoutSec
    $text = ([string]$r.Out) + ([string]$r.Err)
    if ($text) {
        if (-not $text.EndsWith("`n")) { $text += "`n" }
        Add-Utf8 $Log $text
    }
    if ($r.TimedOut) { Write-Log $Log ('시간 넘어 멈춤(' + $TimeoutSec + '초): ' + [System.IO.Path]::GetFileName($PyArgs[0])); return 142 }
    if ($null -eq $r.Code) { Write-Log $Log ('파이썬 실행 못 함: ' + $r.Err); return 1 }
    return [int]$r.Code
}

# 지금 시각(epoch 초, 실제 시계). 맥 run.sh 의 date +%s 와 같다
function Get-Epoch {
    $epoch = New-Object DateTime -ArgumentList 1970, 1, 1, 0, 0, 0, ([DateTimeKind]::Utc)
    return [int64][Math]::Floor(([DateTime]::UtcNow - $epoch).TotalSeconds)
}

# nightly.py 를 실제 시계 마감(epoch 초)까지만 돌린다(맥 run.sh 의 run_until 과 같은 뜻).
# 한 번에 길게 기다리지 않고 15초마다 실제 시계를 다시 봐서, PC 가 잠든 시간도 세고 마감을 넘으면 띄운 프로세스(와 그 아래 자식)만 끈다.
# 끝 코드: 마감을 넘어 껐으면 142(맥과 같음), 못 띄웠으면 1. 출력은 run.log 에 붙인다
function Invoke-PyUntil {
    param([string[]]$PyArgs, [int64]$UntilAt)
    $so = [System.IO.Path]::GetTempFileName()
    $se = [System.IO.Path]::GetTempFileName()
    $code = 1
    try {
        $argv = @($script:Py.Pre) + @('-X', 'utf8', '-I') + $PyArgs
        $a = @($argv | Where-Object { $null -ne $_ -and $_ -ne '' })
        $sp = @{ FilePath = $script:Py.Exe; NoNewWindow = $true; PassThru = $true; RedirectStandardOutput = $so; RedirectStandardError = $se }
        if ($a.Count -gt 0) {
            $sp.ArgumentList = (($a | ForEach-Object { if ($_ -match '[\s"]') { '"' + ($_ -replace '"', '\"') + '"' } else { $_ } }) -join ' ')
        }
        $p = Start-Process @sp
        $null = $p.Handle   # Windows PowerShell 5.1 에서 끝 코드를 잃지 않게 핸들을 잡아 둔다
        $over = $false
        while (-not $p.WaitForExit(15000)) {
            if ((Get-Epoch) -ge $UntilAt) { $over = $true; break }
        }
        if ($over) {
            Write-Log $Log '실제 시계 마감을 넘어 끔'
            try { & taskkill.exe /T /F /PID $p.Id 2>&1 | Out-Null } catch { }
            try { if (-not $p.HasExited) { $p.Kill() } } catch { }
            try { $null = $p.WaitForExit(5000) } catch { }   # 끈 뒤 출력 파일을 놓을 때까지 잠깐
            $code = 142
        } else {
            $code = [int]$p.ExitCode
        }
    } catch {
        Write-Log $Log ('파이썬 실행 못 함: ' + $_.Exception.Message)
        $code = 1
    }
    $text = ''
    try { $text += (Read-Utf8 $so) } catch { }
    try { $text += (Read-Utf8 $se) } catch { }
    if ($text) {
        if (-not $text.EndsWith("`n")) { $text += "`n" }
        Add-Utf8 $Log $text
    }
    Remove-Item -LiteralPath $so -Force -ErrorAction SilentlyContinue
    Remove-Item -LiteralPath $se -Force -ErrorAction SilentlyContinue
    return [int]$code
}

function Send-Board {
    param([string[]]$BArgs = @())
    # 탭 사정이면 1분 간격 3번 다시 보므로 10분
    return (Invoke-Py -PyArgs (@((Join-Path $Tools 'board-send.py')) + $BArgs) -TimeoutSec 600)
}

# 지휘자 탭에 못 보내면 안 있는 밤은 알림판 줄이 비어 있어 아무도 모르니 알림판에 위험 한 줄(run.sh ask_fail 과 같은 글)
function Send-AskFail {
    $null = Send-Board -BArgs @('--line', ('[알림판] 위험 | 피드백 루프 | ' + (Get-Date -Format 'MM-dd HH:mm') + ' 규칙 고칠 안 결정 요청을 지휘자 탭에 못 보냄(state/board-pending-지휘자.txt 에 남아 다음 밤에 다시 보냄) | 추천: 지휘자가 그 파일 줄과 state/board-send.log 보고 안 정하기 | 답 전할 곳: 지휘자'))
}

# 밤 실행 한 번이 끝난 뒤 알림판 줄 보내기(맥 run.sh 의 night() 뒷부분과 같은 갈래). $Since 는 그 실행을 시작한 때:
# 이번 실행이 새로 쓴 줄만 보낸다(지난 줄을 다시 보내지 않게). $Risk · $Fix 는 실패 때 알림판 위험 줄에 적을 까닭 · 추천
function Send-NightLines {
    param([int]$Rc, [datetime]$Since, [bool]$IsTest, [string]$Risk, [string]$Fix)
    $boardLine = Join-Path $St 'board-line.txt'
    $askLine = Join-Path $St 'ask-line.txt'
    # 알림판: 위험 줄만 차 있고 위험 없는 밤은 비어 있어 보내지 않는다. 안이 있는 밤은 [결정 요청] 줄을 탭 "지휘자" 로(run.sh 와 같은 갈래)
    if ($IsTest) {
    } elseif (($Rc -eq 0 -or $Rc -eq 3) -and (Test-Path -LiteralPath $boardLine) -and ((Get-Item -LiteralPath $boardLine).LastWriteTime -ge $Since)) {
        # rc 3 = 끝까지 못 봄(모델 부르기 실패 · 멈춤 · 상한), 보고서 · 알림판 줄은 씀(run.sh 와 같음)
        $null = Send-Board
        $r2 = Send-Board -BArgs @('--ask', '--src', $askLine)
        # board-send 4 = Orca 없는 PC 라 파일에만 남김: 위험 아님
        if ($r2 -ne 0 -and $r2 -ne 4) { Send-AskFail }
    } elseif ($Rc -ne 0) {
        $null = Send-Board -BArgs @('--line', ('[알림판] 위험 | 피드백 루프 | ' + (Get-Date -Format 'MM-dd HH:mm') + ' ' + $Risk + ' | 추천: ' + $Fix + ' | 답 전할 곳: 지휘자'))
    } else {
        $null = Send-Board -BArgs @('--pending-only')
        $r2 = Send-Board -BArgs @('--ask', '--pending-only')
        if ($r2 -ne 0 -and $r2 -ne 4) { Send-AskFail }
    }
}

# nightly.py 한 번(그날 또는 다시 돌릴 날짜 하나)과 그 줄 보내기. $UntilAt = 실제 시계 마감(epoch 초). 끝 코드를 돌려준다
function Invoke-NightOnce {
    param([int64]$UntilAt, [string]$What, [string[]]$NArgs)
    $isTest = ($NArgs -contains '--dry') -or ($NArgs -contains '--plan')
    $since = Get-Date
    $env:FEEDBACK_LOOP_DEADLINE = [string]$UntilAt   # nightly.py 가 10분 전부터 새 모델 부르기를 멈추고 보고서를 쓴다. 끄기는 그래도 안 끝날 때의 뒤받침
    $rc = Invoke-PyUntil -PyArgs (@((Join-Path $Tools 'nightly.py')) + $NArgs) -UntilAt $UntilAt
    Write-Log $Log ('끝 rc=' + $rc)
    $how = $(if ($rc -eq 142) { '실제 시계 상한을 넘어 꺼져' } else { '중간에 멈춰' })
    $risk = '저녁 일괄 실패(rc ' + $rc + '): ' + $What + ' 실행이 ' + $how + ' 그 날짜 보고 없음'
    # 추천은 끝 코드로 짐작하지 않고 nightly --fail-rec 이 다시 돌림 목록 · 시도 수 · 그만둔 날짜를 보고 고른다(run.sh 와 같음).
    # 목록에 적기 전에 죽은 실행(가져오기 · 인자 오류 등)은 --fail-rec 도 같이 실패해 기본 문구가 된다
    $fix = '지휘자가 state/run.log · state/nightly.log 보고 손으로 다시 돌리기(이 실패는 다시 돌림 목록에 안 남음)'
    if ($rc -ne 0 -and -not $isTest) {
        $fr = Invoke-Native $script:Py.Exe (@($script:Py.Pre) + @('-X', 'utf8', '-I', (Join-Path $Tools 'nightly.py'), '--fail-rec') + $NArgs) 120
        if ($fr.Err) { Add-Utf8 $Log (([string]$fr.Err).TrimEnd() + "`n") }
        $last = @(([string]$fr.Out -split "`r?`n") | ForEach-Object { $_.Trim() } | Where-Object { $_ }) | Select-Object -Last 1
        if ($last) { $fix = [string]$last }
    }
    Send-NightLines -Rc $rc -Since $since -IsTest $isTest -Risk $risk -Fix $fix
    return $rc
}

# 명령줄 한도 때문에 파일로 넘긴 시스템 글(tools\common.py _win_cmd)을 지운다. 끝에만 지우면 도중에 꺼진 밤의 글이 다음 밤 끝까지 남아서, 시작할 때도 부른다
function Clear-SystemFiles {
    $work = Join-Path $St 'work'
    if (Test-Path -LiteralPath $work) {
        Get-ChildItem -LiteralPath $work -File -ErrorAction SilentlyContinue | Where-Object { $_.Name -like 'sys-*.txt' -or $_.Name -like 'sys-*.tmp' } |
            ForEach-Object { Remove-Item -LiteralPath $_.FullName -Force -ErrorAction SilentlyContinue }
    }
}

function Invoke-Night {
    $script:Py = Find-Python39
    if (-not $script:Py) {
        # 파이썬이 없으면 알림판 보내기(board-send.py)도 못 돌리므로 기록과 윈도우 알림만
        Write-Log $Log '파이썬 3.9 이상을 못 찾음(py -3 → python, 스토어 가짜 WindowsApps 는 뺌) → 못 돎. 설치: winget install Python.Python.3.12'
        Write-Log $Log '끝 rc=1'
        $null = Send-Notice '피드백 루프 못 돎' ('파이썬 3.9 이상이 없어요. 기록: ' + $Log) $Log
        return 1
    }
    $isTest = ($NightArgs -contains '--dry') -or ($NightArgs -contains '--plan')
    $claude = Find-Claude -Override ([string]$env:FEEDBACK_LOOP_CLAUDE)
    if (-not $claude) {
        Write-Log $Log 'claude 를 못 찾음(claude.exe · claude.cmd · %USERPROFILE%\.local\bin\claude.exe) → 못 돎'
        Write-Log $Log '끝 rc=1'
        Send-NightLines -Rc 1 -Since (Get-Date) -IsTest $isTest -Risk '저녁 일괄 실패(claude 를 못 찾음), 오늘 아침 보고 없음' -Fix '지휘자가 state/run.log · state/nightly.log 보고 손으로 다시 돌리기'
        $rc = 1
    } else {
        $env:FEEDBACK_LOOP_CLAUDE = $claude   # nightly.py 가 같은 claude 를 부르게(tools\common.py claude_bin)
        # 하룻밤: 앞 실행이 끝까지 못 돈 날짜를 먼저 다시 돌리고 그다음 그날(run.sh 와 같음). 다시 돌리기는 모두 시작부터 REDO_SECS(45분) 안에서,
        # 하나라도 끝까지 못 돌면(네트워크 · 결제가 아직이면) 나머지는 다음 실행으로. 그날 실행은 자기 시작부터 DAY_SECS(2시간).
        # 하룻밤 가중 상한(3.0M)은 nightly 가 이 실행기 한 번 전체로 나눠 쓴다(FEEDBACK_LOOP_START). 손으로 준 날짜(--date) · 시험 실행은 다시 돌리기 없음
        $nightStart = Get-Epoch
        $env:FEEDBACK_LOOP_START = [string]$nightStart
        $daySecs = 7200
        $redoSecs = 2700
        if ($env:FEEDBACK_LOOP_DAY_SECS -match '^\d+$') { $daySecs = [int]$env:FEEDBACK_LOOP_DAY_SECS }
        if ($env:FEEDBACK_LOOP_REDO_SECS -match '^\d+$') { $redoSecs = [int]$env:FEEDBACK_LOOP_REDO_SECS }
        if (-not ($isTest -or ($NightArgs -contains '--date'))) {
            $redoEnd = $nightStart + $redoSecs
            $rl = Invoke-Native $script:Py.Exe (@($script:Py.Pre) + @('-X', 'utf8', '-I', (Join-Path $Tools 'nightly.py'), '--redo-list')) 120
            if ($rl.Err) { Add-Utf8 $Log (([string]$rl.Err).TrimEnd() + "`n") }
            $days = @(([string]$rl.Out -split "`r?`n") | ForEach-Object { $_.Trim() } | Where-Object { $_ -match '^\d{4}-\d{2}-\d{2}$' })
            foreach ($d in $days) {
                $left = $redoEnd - (Get-Epoch)
                if ($left -lt 1200) {
                    Write-Log $Log ('다시 돌리기 ' + $d + ': 남은 시간 ' + $left + '초라 다음 실행으로')
                    break
                }
                Write-Log $Log ('다시 돌리기 ' + $d + ': 앞 실행이 끝까지 못 돈 날짜')
                $r = Invoke-NightOnce -UntilAt $redoEnd -What ($d + ' 다시 돌림') -NArgs @('--date', $d, '--redo')
                if ($r -ne 0) { break }
            }
        }
        $rc = Invoke-NightOnce -UntilAt ((Get-Epoch) + $daySecs) -What '그날' -NArgs $NightArgs
    }
    # 대화 인용은 30일 뒤 지운다(보고서 지움 · 밤 기록과 지적 장부의 인용 칸 비움, 맥 run.sh 와 같은 파일)
    # 끄려면 config\local.json 에 "tidy": false. 시험 실행(--dry · --plan)은 지우지 않는다
    $tidyOn = $false
    foreach ($cf in @('default.json', 'local.json')) {
        try {
            $cj = [System.IO.File]::ReadAllText((Join-Path (Join-Path $AgentHome 'config') $cf)) | ConvertFrom-Json
            if ($cj.PSObject.Properties['tidy']) { $tidyOn = (($cj.tidy -is [bool]) -and $cj.tidy) }
        } catch {}
    }
    if ($tidyOn -and -not $isTest) {
        $td = Invoke-Native $script:Py.Exe (@($script:Py.Pre) + @('-X', 'utf8', '-I', (Join-Path $Tools 'tidy.py'))) 120
        foreach ($o in @($td.Out, $td.Err)) { if ($o) { Add-Utf8 $Log (([string]$o).TrimEnd() + "`n") } }
    }
    # Orca 없는 PC: 이 밤에 파일에만 남긴 줄을 쉬운 말 화면 알림 하나로(실행 한 번에 하나). Orca 있는 PC 는 아무것도 안 함
    if (-not $isTest) { $null = Send-Board -BArgs @('--notify') }
    return $rc
}

$rc = 1
try {
    try { Clear-SystemFiles } catch { }
    $rc = Invoke-Night
} catch {
    Write-Log $Log ('실행기 오류: ' + $_.Exception.Message)
    $rc = 1
} finally {
    try { Clear-SystemFiles } catch { }
    Exit-Lock $lock
}
exit $rc
