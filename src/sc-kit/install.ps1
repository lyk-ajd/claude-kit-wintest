# 슬랙 지휘 봇 설치 · 갱신(윈도우): install.sh 의 짝(DESIGN 22장). 이 폴더를 %USERPROFILE%\Agents\slack-conductor 로 복사하고 워커를 (다시) 켠다.
#   powershell -NoProfile -ExecutionPolicy Bypass -File install.ps1              설치 또는 갱신(state · config.json · 토큰 · 열쇠는 그대로)
#   powershell -NoProfile -ExecutionPolicy Bypass -File install.ps1 -n           미리 보기(바뀔 파일 · 준비 상태만, 아무것도 안 바꿈)
#   powershell -NoProfile -ExecutionPolicy Bypass -File install.ps1 -Uninstall   워커 끄기(폴더 · 기록 · 토큰은 남김)
# 저장소에서 돌릴 때는 main 체크아웃에서만. 토큰이 아직 없으면 파일만 깔고 멈춘다(README 「윈도우」).
# 필요한 것: Git for Windows(Git Bash: 훅 · sc 를 돌림), node 22 이상, Orca. 관리자 권한은 쓰지 않는다.
# 시험 자리 바꾸기(실제 홈을 건드리지 않게): SC_DEST · SC_TOKEN_FILE · SC_KEY_FILE · SC_TASK_PATH · SC_SKIP_TESTS(시험 묶음이 따로 돌린 뒤만)
param([switch]$n, [switch]$Uninstall)
$ErrorActionPreference = 'Stop'
. (Join-Path $PSScriptRoot 'tools\wincommon.ps1')
Initialize-Encoding

$SRC = $PSScriptRoot
$NAME = 'slack-conductor'
$HOMEDIR = [Environment]::GetFolderPath('UserProfile')
$DEST = $(if ($env:SC_DEST) { $env:SC_DEST } else { Join-Path $HOMEDIR "Agents\$NAME" })
$TASK_PATH = $(if ($env:SC_TASK_PATH) { $env:SC_TASK_PATH } else { '\Agents\' })
$TASK = "$NAME-worker"
$TOKENS = $(if ($env:SC_TOKEN_FILE) { $env:SC_TOKEN_FILE } else { Join-Path $HOMEDIR ".$NAME.env" })
$KEY = $(if ($env:SC_KEY_FILE) { $env:SC_KEY_FILE } else { Join-Path $HOMEDIR ".$NAME.key" })
# install.sh 의 rsync 빼기 목록과 같음(+ 맥 전용 install.sh · 이 파일)
$XD = @('.git', '.claude', 'docs', 'test', 'state', 'reports', 'patches', 'win')
$XF = @('.gitignore', '.gitattributes', 'CLAUDE.md', 'DESIGN.md', 'install.sh', 'install.ps1', 'config.json')
function Say([string]$m) { [Console]::Out.WriteLine($m) }

# 한글이 든 .ps1 은 BOM 이 있어야 5.1 이 안 깨뜨림: 빠졌으면 멈춤
$noBom = @(Get-NoBomFile @(Get-ChildItem -LiteralPath $SRC -Recurse -Filter *.ps1 | Where-Object { $_.FullName -notmatch '\\(?:\.git|node_modules)\\' } | ForEach-Object { $_.FullName }))
if ($noBom.Count -gt 0) { Say ('BOM 이 빠진 .ps1 이 있어 멈췄어요: ' + ($noBom -join ', ')); exit 1 }

$git = Find-Command 'git'
if ($git -and (Test-Path -LiteralPath (Join-Path $SRC '.git'))) {
    $b = (& $git -C $SRC rev-parse --abbrev-ref HEAD).Trim()
    if ($b -ne 'main') { Say "main 체크아웃에서만 설치해요(지금: $b)."; exit 1 }
}

# Git Bash: Claude Code 가 훅 명령 · Bash 도구를 돌리는 셸. 없으면 훅이 PowerShell 로 돌아 sc · 훅 껍데기(bash)가 안 됨
function Find-GitBash {
    if ($env:CLAUDE_CODE_GIT_BASH_PATH -and (Test-Path -LiteralPath $env:CLAUDE_CODE_GIT_BASH_PATH)) { return $env:CLAUDE_CODE_GIT_BASH_PATH }
    $c = @()
    if ($git) { $c += (Join-Path (Split-Path -Parent (Split-Path -Parent $git)) 'bin\bash.exe') }
    foreach ($pf in @($env:ProgramFiles, ${env:ProgramFiles(x86)}, (Join-Path $env:LOCALAPPDATA 'Programs'))) { if ($pf) { $c += (Join-Path $pf 'Git\bin\bash.exe') } }
    foreach ($p in $c) { if (Test-Path -LiteralPath $p) { return $p } }
    return $null
}
function Get-NodeMajor([string]$p) {
    try { $o = & $p -p "process.versions.node.split('.')[0]" 2>$null; return [int]("$o".Trim()) } catch { return 0 }
}
function Get-Worker { @(Get-ProcessByCommandLine ([regex]::Escape((Join-Path $DEST 'bot\worker.mjs')))) }

function Show-Ready {
    Say '준비 상태:'
    $nd = Find-Node
    if ($nd) { Say ("  node v" + (Get-NodeMajor $nd) + " ($nd)") } else { Say '  node 없음(winget install OpenJS.NodeJS.LTS)' }
    if (Find-GitBash) { Say '  Git Bash 있음' } else { Say '  Git Bash 없음(winget install Git.Git): 훅 · sc 가 돌지 않음' }
    if (Test-Path -LiteralPath $TOKENS) { Say '  토큰 파일 있음(값은 안 봄)' } else { Say '  토큰 파일 없음: README 「윈도우」 2~3단계' }
    if (Test-Path -LiteralPath (Join-Path $DEST 'config.json')) { Say '  설정 있음(config.json)' } else { Say '  설정 없음: 토큰 뒤 설치하면 채널 · 주인을 찾아 씀' }
    if (Test-Path -LiteralPath $KEY) { Say '  승인 열쇠 있음' } else { Say '  승인 열쇠 없음(설치가 만듦)' }
    $set = Join-Path $HOMEDIR '.claude\settings.json'
    $st = ''
    if (Test-Path -LiteralPath $set) { $st = Read-Utf8 $set }
    if ($st -match 'slack-conductor(?:\\\\|/)+bin(?:\\\\|/)+perm-hook') { Say '  허용 창 · 질문 창 훅이 전역 설정에 있음' } else { Say '  허용 창 · 질문 창 훅이 전역 설정에 없음(DESIGN.md 11장 줄을 지휘자가 넣음)' }
    if ($st -match 'slack-conductor(?:\\\\|/)+hooks(?:\\\\|/)+guard-key\.mjs') { Say '  키 지킴 훅이 전역 설정에 있음' } else { Say '  키 지킴 훅이 전역 설정에 없음(README 「키 지킴 훅」 윈도우 줄을 지휘자가 넣음)' }
    if (Get-ScheduledTask -TaskPath $TASK_PATH -TaskName $TASK -ErrorAction SilentlyContinue) { Say '  작업 스케줄러에 워커 있음' } else { Say '  작업 스케줄러에 워커 없음' }
    if ((Get-Worker).Count -gt 0) { Say '  워커 켜져 있음' } else { Say '  워커 꺼져 있음' }
}

if ($n) {
    Say "미리 보기: $SRC → $DEST"
    # /L: 목록만(복사 안 함). 파일 이름이 모두 영문이라 콘솔 글자 판이 달라도 안 깨짐
    $ch = @(& robocopy.exe $SRC $DEST /E /L /NJH /NJS /NP /NDL /XD @XD /XF @XF | Where-Object { "$_".Trim() })
    if ($ch.Count -gt 0) { $ch | ForEach-Object { Say ('  ' + $_.Trim()) } } else { Say '(바뀔 파일 없음)' }
    Show-Ready
    exit 0
}

function Stop-Worker {
    try { $null = Remove-UserTask $TASK_PATH $TASK } catch { Say ('작업 빼기 실패: ' + $_.Exception.Message) }
    # 실행기(run.ps1)와 그 아래 node 를 끔
    foreach ($p in @(Get-ProcessByCommandLine ([regex]::Escape((Join-Path $DEST 'run.ps1'))))) { $null = Stop-ProcessTree $p.ProcessId }
    foreach ($p in @(Get-Worker)) { $null = Stop-ProcessTree $p.ProcessId }
}

if ($Uninstall) {
    Stop-Worker
    Say "$NAME 워커를 껐어요(폴더 $DEST · 토큰 · 열쇠는 남김)."
    exit 0
}

$bash = Find-GitBash
if (-not $bash) { Say 'Git for Windows(Git Bash)를 못 찾아 설치를 멈췄어요. winget install Git.Git 뒤 다시(훅 · sc 를 Git Bash 로 돌림).'; exit 1 }
$NODE = Find-Node
if (-not $NODE -or (Get-NodeMajor $NODE) -lt 22) { Say "node 22 이상을 못 찾아 설치를 멈췄어요(지금: $(if ($NODE) { $NODE } else { '없음' })). winget install OpenJS.NodeJS.LTS 뒤 다시."; exit 1 }
Say "node: $NODE (v$(Get-NodeMajor $NODE))"

# 시험: 윈도우에서 도는 묶음(test\windows.txt). 실패하면 멈춤(워커는 그대로)
if (-not $env:SC_SKIP_TESTS) {
    Say '봇 시험:'
    $list = @((Read-Utf8 (Join-Path $SRC 'test\windows.txt')) -split "`n" | ForEach-Object { $_.Trim() } | Where-Object { $_ -and -not $_.StartsWith('#') } | ForEach-Object { 'test/' + $_ })
    $old = @{ M = $env:SC_SLACK_MOCK; C = $env:SC_NO_CAFFEINATE }
    $env:SC_SLACK_MOCK = '1'; $env:SC_NO_CAFFEINATE = '1'
    Push-Location $SRC
    try { $r = Invoke-Native $NODE (@('--test') + $list) 900 } finally { Pop-Location; $env:SC_SLACK_MOCK = $old.M; $env:SC_NO_CAFFEINATE = $old.C }
    if ($r.Code -ne 0) {
        ($r.Out + "`n" + $r.Err) -split "`n" | Where-Object { $_ -match '^not ok|✖' } | Select-Object -First 20 | ForEach-Object { Say $_ }
        Say '시험이 실패해 설치를 멈췄어요(워커는 그대로).'; exit 1
    }
    ($r.Out -split "`n") | Where-Object { $_ -match '^ℹ (tests|pass|fail) ' } | ForEach-Object { Say ('  ' + $_) }
}

# 복사: state 폴더를 먼저 만들고 이 사용자만 쓰게(안에 새로 생기는 파일도 이어받음, 맥 chmod 700 자리)
$STATE = Join-Path $DEST 'state'
if (-not (Test-Path -LiteralPath $STATE)) { New-Item -ItemType Directory -Path $STATE -Force | Out-Null }
$sid = [System.Security.Principal.WindowsIdentity]::GetCurrent().User.Value
function Protect-UserDir([string]$Path) {
    # 5.1 은 오류 설정이 Stop 이면 바깥 프로그램이 stderr 에 한 줄만 써도 멈춰서, 이 함수 안에서만 Continue(끝 코드 · 다시 읽기로 확인)
    $ErrorActionPreference = 'Continue'
    $o = & icacls.exe $Path /inheritance:r /grant:r ('*' + $sid + ':(OI)(CI)F') 2>&1
    if ($LASTEXITCODE -ne 0) { throw ('icacls 실패: ' + (@($o) -join ' ')) }
    foreach ($x in @(Get-OtherAccess $Path $sid)) { $null = & icacls.exe $Path /remove:g ('*' + $x) 2>&1 }
    $null = & icacls.exe (Join-Path $Path '*') /reset /T /C /Q 2>&1
    $left = @(Get-OtherAccess $Path $sid)
    if ($left.Count -gt 0) { throw ('state 폴더에 지금 사용자 말고도 권한이 남음: ' + ($left -join ', ')) }
}
Protect-UserDir $STATE
$null = & robocopy.exe $SRC $DEST /E /NJH /NJS /NP /NFL /NDL /XD @XD /XF @XF
if ($LASTEXITCODE -ge 8) { Say "복사 실패(robocopy $LASTEXITCODE)"; exit 1 }
# sc · perm-hook 은 bash 껍데기로(설치본 bin 의 zsh 껍데기 자리)
Copy-Item -LiteralPath (Join-Path $SRC 'win\sc') -Destination (Join-Path $DEST 'bin\sc') -Force
Copy-Item -LiteralPath (Join-Path $SRC 'win\perm-hook') -Destination (Join-Path $DEST 'bin\perm-hook') -Force
# 작업 스케줄러는 셸 PATH 를 안 받을 수 있어 지금 node · Orca 경로를 적어 둠(run.ps1 · 껍데기가 먼저 씀). / 꼴은 Git Bash · node 둘 다 읽음
Write-Utf8 (Join-Path $STATE 'node-path') (($NODE -replace '\\', '/') + "`n")
Push-Location $DEST
try { $o = Invoke-Native $NODE @('-e', "import('./bot/lib/orca.mjs').then((m) => console.log(m.ORCA_BIN))") 60 } finally { Pop-Location }
$orcaPath = "$($o.Out)".Trim()
if ($orcaPath -and (Test-Path -LiteralPath $orcaPath -PathType Leaf)) { Write-Utf8 (Join-Path $STATE 'orca-path') ($orcaPath + "`n") }
Write-Utf8 (Join-Path $STATE 'beat') ("$([DateTimeOffset]::UtcNow.ToUnixTimeMilliseconds())" + "`n")

# 승인 열쇠: 32바이트 무작위(맥 openssl rand -hex 32 와 같은 꼴). 빈 파일을 만들어 이 사용자만으로 막은 뒤 값을 씀
if (-not (Test-Path -LiteralPath $KEY)) {
    $bytes = New-Object byte[] 32
    $rng = [System.Security.Cryptography.RandomNumberGenerator]::Create()
    try { $rng.GetBytes($bytes) } finally { $rng.Dispose() }
    $hex = -join ($bytes | ForEach-Object { $_.ToString('x2') })
    [System.IO.File]::WriteAllText($KEY, '', $script:WcUtf8)
    Protect-UserFile $KEY
    [System.IO.File]::WriteAllText($KEY, $hex + "`n", (New-Object System.Text.UTF8Encoding($false)))
    $hex = $null; $bytes = $null
    Say "승인 열쇠를 만들었어요: $KEY (이 사용자만, 열어 보지 않음)"
}
if (Test-Path -LiteralPath $TOKENS) { Protect-UserFile $TOKENS }

if (-not (Test-Path -LiteralPath $TOKENS)) {
    Say '파일은 깔았어요. 토큰이 아직 없어 워커는 켜지 않았어요: README 「윈도우」 2~3단계 뒤 다시 install.ps1'
    exit 0
}
$env:SC_HOME = $DEST
$env:SC_TOKEN_FILE = $TOKENS
$env:SC_KEY_FILE = $KEY
$runArgs = @('-NoProfile', '-ExecutionPolicy', 'Bypass', '-File', (Join-Path $DEST 'run.ps1'))
$ps = Join-Path $env:SystemRoot 'System32\WindowsPowerShell\v1.0\powershell.exe'
function Invoke-Run([string[]]$a) {
    $r = Invoke-Native $ps ($runArgs + $a) 300
    (($r.Out + "`n" + $r.Err) -split "`n") | Where-Object { $_.Trim() } | ForEach-Object { Say ('  ' + $_) }
    return $r.Code
}
if (-not (Test-Path -LiteralPath (Join-Path $DEST 'config.json'))) {
    Say '채널 · 주인 찾기:'
    if ((Invoke-Run @('--setup')) -ne 0) { Say '설정을 못 써서 워커는 켜지 않았어요(위 안내대로 채널을 고친 뒤 다시).'; exit 1 }
}
if ($env:SC_CONDUCTOR_TITLE) { $null = Invoke-Run @('--title', $env:SC_CONDUCTOR_TITLE) }
Say '점검:'
if ((Invoke-Run @('--check')) -ne 0) { Say '점검이 실패해 워커는 켜지 않았어요.'; exit 1 }

Stop-Worker
$log = Join-Path $STATE 'worker.log'
$mark = 0
if (Test-Path -LiteralPath $log) { $mark = @(Get-Content -LiteralPath $log -Encoding UTF8).Count }
$null = Register-UserTask -TaskPath $TASK_PATH -Name $TASK -Script (Join-Path $DEST 'run.ps1') -When AtLogOn -LimitMinutes 0 -RestartCount 3 -Description '슬랙 지휘 봇 워커(run.ps1 이 꺼지면 다시 켬)'
Start-ScheduledTask -TaskPath $TASK_PATH -TaskName $TASK -ErrorAction Stop
Say "등록: $TASK_PATH$TASK"
for ($i = 0; $i -lt 30; $i++) {
    Start-Sleep -Seconds 2
    if (Test-Path -LiteralPath $log) {
        $new = @(Get-Content -LiteralPath $log -Encoding UTF8 | Select-Object -Skip $mark)
        if ($new -match '연결됨') { Say '설치 완료: 슬랙에 붙었어요.'; Show-Ready; exit 0 }
    }
}
Say "60초 안에 「연결됨」을 못 봄: $STATE\worker.err · worker.log 확인"
exit 3
