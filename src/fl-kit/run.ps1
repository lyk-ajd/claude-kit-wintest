# 피드백 루프 저녁 일괄 실행, 윈도우판(작업 스케줄러 매일 22:30, install.ps1 이 등록, 2026-12-02). 맥 run.sh 와 같은 일을 한다.
# 모든 판단은 tools\nightly.py 가 헤드리스 claude -p(도구 없음)로 한다. 인자는 nightly.py 에 그대로 넘긴다.
#   run.ps1                     그날 대화
#   run.ps1 --dry               상태를 갱신하지 않는 시험 실행(알림판 · 지휘자 탭에 안 보냄)
#   run.ps1 --date 2026-11-20 --max-weight 6000000
# 맥과 다른 점: 잠금은 파일을 쥐고 있는 동안만(Enter-Lock, 끊긴 실행의 잠금이 남지 않음), 2시간 상한은 프로세스 트리째 끄기,
#   파이썬은 -X utf8 로(윈도우 기본 글자표가 cp949 라 기록 · 상태 파일이 깨지지 않게), 못 보낸 알림은 BurntToast → WinRT 토스트로 화면 알림(Orca 없는 PC 는 그 밤 새 줄을 알림 하나로, 맥과 같음).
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

# 파이썬을 -X utf8 -I 로 돌리고 출력을 run.log 에 붙인다. 끝 코드(시간 초과는 맥 perl alarm 과 같은 142)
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

function Send-Board {
    param([string[]]$BArgs = @())
    # 탭 사정이면 1분 간격 3번 다시 보므로 10분
    return (Invoke-Py -PyArgs (@((Join-Path $Tools 'board-send.py')) + $BArgs) -TimeoutSec 600)
}

# 지휘자 탭에 못 보내면 안 있는 밤은 알림판 줄이 비어 있어 아무도 모르니 알림판에 위험 한 줄(run.sh ask_fail 과 같은 글)
function Send-AskFail {
    $null = Send-Board -BArgs @('--line', ('[알림판] 위험 | 피드백 루프 | ' + (Get-Date -Format 'MM-dd HH:mm') + ' 규칙 고칠 안 결정 요청을 지휘자 탭에 못 보냄(state/board-pending-지휘자.txt 에 남아 다음 밤에 다시 보냄) | 추천: 지휘자가 그 파일 줄과 state/board-send.log 보고 안 정하기 | 답 전할 곳: 지휘자'))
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
    $start = Get-Date
    $claude = Find-Claude -Override ([string]$env:FEEDBACK_LOOP_CLAUDE)
    if (-not $claude) {
        Write-Log $Log 'claude 를 못 찾음(claude.exe · claude.cmd · %USERPROFILE%\.local\bin\claude.exe) → 못 돎'
        $rc = 1
        $why = 'claude 를 못 찾음'
    } else {
        $env:FEEDBACK_LOOP_CLAUDE = $claude   # nightly.py 가 같은 claude 를 부르게(tools\common.py claude_bin)
        # 한 번 실행이 멈춰도 다음 밤이 막히지 않게 상한 2시간
        $rc = Invoke-Py -PyArgs (@((Join-Path $Tools 'nightly.py')) + $NightArgs) -TimeoutSec 7200
        $why = 'rc ' + $rc
    }
    Write-Log $Log ('끝 rc=' + $rc)

    # 알림판: 위험 줄만 차 있고 위험 없는 밤은 비어 있어 보내지 않는다. 안이 있는 밤은 [결정 요청] 줄을 탭 "지휘자" 로(run.sh 와 같은 갈래)
    $boardLine = Join-Path $St 'board-line.txt'
    $askLine = Join-Path $St 'ask-line.txt'
    if ($isTest) {
    } elseif (($rc -eq 0 -or $rc -eq 3) -and (Test-Path -LiteralPath $boardLine) -and ((Get-Item -LiteralPath $boardLine).LastWriteTime -ge $start)) {
        # rc 3 = 모델 부르기가 모두 실패(로그인 만료 등), 보고서 · 알림판 줄은 씀(run.sh 와 같음)
        $null = Send-Board
        $r2 = Send-Board -BArgs @('--tab', '지휘자', '--src', $askLine)
        # board-send 4 = Orca 없는 PC 라 파일에만 남김: 위험 아님
        if ($r2 -ne 0 -and $r2 -ne 4) { Send-AskFail }
    } elseif ($rc -ne 0) {
        $null = Send-Board -BArgs @('--line', ('[알림판] 위험 | 피드백 루프 | ' + (Get-Date -Format 'MM-dd HH:mm') + ' 저녁 일괄 실패(' + $why + '), 오늘 아침 보고 없음 | 추천: 지휘자가 state/run.log · state/nightly.log 보고 손으로 다시 돌리기 | 답 전할 곳: 지휘자'))
    } else {
        $null = Send-Board -BArgs @('--pending-only')
        $r2 = Send-Board -BArgs @('--tab', '지휘자', '--pending-only')
        if ($r2 -ne 0 -and $r2 -ne 4) { Send-AskFail }
    }
    # Orca 없는 PC: 이 밤에 파일에만 남긴 줄을 쉬운 말 화면 알림 하나로(실행 한 번에 하나). Orca 있는 PC 는 아무것도 안 함
    if (-not $isTest) { $null = Send-Board -BArgs @('--notify') }
    # 명령줄 한도 때문에 파일로 넘긴 시스템 글(tools\common.py _win_cmd)은 밤마다 지운다
    $work = Join-Path $St 'work'
    if (Test-Path -LiteralPath $work) {
        Get-ChildItem -LiteralPath $work -File -ErrorAction SilentlyContinue | Where-Object { $_.Name -like 'sys-*.txt' -or $_.Name -like 'sys-*.tmp' } |
            ForEach-Object { Remove-Item -LiteralPath $_.FullName -Force -ErrorAction SilentlyContinue }
    }
    return $rc
}

$rc = 1
try {
    $rc = Invoke-Night
} catch {
    Write-Log $Log ('실행기 오류: ' + $_.Exception.Message)
    $rc = 1
} finally {
    Exit-Lock $lock
}
exit $rc
