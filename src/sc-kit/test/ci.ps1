# 슬랙 지휘 봇 윈도우판 시험(DESIGN 22-7): GitHub Actions(windows-latest)에서 Windows PowerShell 5.1 과 PowerShell 7 둘 다로 돈다.
#   powershell.exe -NoProfile -ExecutionPolicy Bypass -File test\ci.ps1 -OutDir <결과를 남길 폴더>
#   pwsh -NoProfile -File test\ci.ps1 -OutDir <결과를 남길 폴더>
#   -Part main: 언어 팩 깔기 · 그림 글자 읽기 칸(test\ci-ocr.ps1)을 뺀 나머지. -Part ocr: 준비물 · 언어 팩 깔기(CI 만) · 그림 글자 읽기 칸만.
#     안 주면(all) 모두. Actions 는 main · ocr 을 같은 워크플로의 다른 잡으로 나란히 돌림(언어 팩 깔기가 러너에 따라 10~25분이라
#     한 잡이 30분 상한에 닿음)
# ci-part ocr: test/ci-ocr.ps1 bot/lib/image.mjs bot/lib/ocr-win.ps1 bot/lib/ocr-check.png bot/lib/win.mjs bot/lib/text.mjs test/ocr-tall.png
#   (위 줄은 키트의 .github/scripts/pick-windows.py 가 읽음: 이 파일들이 바뀐 push 에서만 ocr 잡이 돎. 가지 첫 push, .github 가 바뀐 push,
#    손으로 ocr=always 로 돌리면 늘. 이 ci.ps1 은 거의 바퀴마다 바뀌어 넣지 않음: 글자 읽기 칸을 고치면 ci-ocr.ps1 을 고침)
# 줄마다 "통과 | 실패 | 못 봄" 과 까닭. 실패가 하나라도 있으면 끝 코드 1. "못 봄"은 이 환경에서 확인할 수 없었다는 뜻(실패로 안 셈, CI 의 ocr 묶음만 실패로 침).
# 안전: 슬랙은 모의(SC_SLACK_MOCK), 홈 · 설치 자리 · 토큰 · 열쇠 · 작업 폴더는 모두 임시 폴더로 바꿔 돈다. 진짜 토큰 · 열쇠는 쓰지 않는다.
#   CI 가 아닌 PC 에서 \Agents\slack-conductor-worker 작업이 있으면 멈춘다(시험은 다른 작업 폴더 \sc-ci\ 를 쓰지만 사람이 헷갈리지 않게).
param([string]$OutDir = '', [ValidateSet('all', 'main', 'ocr')][string]$Part = 'all')
$ErrorActionPreference = 'Continue'

$Here = $PSScriptRoot
$Repo = Split-Path -Parent $Here
. (Join-Path $Repo 'tools\wincommon.ps1')
Initialize-Encoding

if ($env:OS -ne 'Windows_NT') { Write-Output '이 시험은 윈도우에서만 돕니다.'; exit 2 }
$ShellExe = (Get-Process -Id $PID).Path
$ShellName = $(if ($PSVersionTable.PSEdition -eq 'Core') { 'pwsh ' + $PSVersionTable.PSVersion } else { 'powershell ' + $PSVersionTable.PSVersion })
Write-Output ('시험 시작: ' + $ShellName + ', 묶음 ' + $Part)
if (-not $env:GITHUB_ACTIONS -and (Get-ScheduledTask -TaskPath '\Agents\' -TaskName 'slack-conductor-worker' -ErrorAction SilentlyContinue)) {
    Write-Output '이 PC 에 슬랙 지휘 봇 작업이 있어 멈춤(시험은 CI 나 봇을 깔지 않은 PC 에서)'; exit 2
}

$Results = New-Object System.Collections.ArrayList
$script:Cur = $null
function Pass { param([string]$Why = '') $script:Cur = @('통과', $Why) }
function Fail { param([string]$Why = '') $script:Cur = @('실패', $Why) }
# CI 의 ocr 묶음에서는 「못 봄」도 실패로 침: 그 잡이 하는 일이 언어 팩 깔기 · 글자 읽기뿐이라, 깔기 실패로 칸을 못 봐도 초록으로 끝나지 않게.
#   main 묶음(8.3 이름 · 콘솔 없는 5.1 은 러너에서 늘 못 봄)과 손으로 돌릴 때는 그대로 못 봄. 못 봄은 늘 이 Skip 으로만 냄(맥 시험이 봄)
$SkipIsFail = [bool]($env:GITHUB_ACTIONS -and $Part -eq 'ocr')
function Skip { param([string]$Why = '') if ($script:SkipIsFail) { $script:Cur = @('실패', ('못 봄을 실패로 침(CI ocr 묶음): ' + $Why)) } else { $script:Cur = @('못 봄', $Why) } }
# 칸 묶음(-Part): 지금 칸의 묶음($script:Zone)이 이번에 돌릴 묶음이 아니면 건너뜀(결과 줄도 안 남김, 다른 잡이 봄)
$DoPart = @{ both = $true; main = ($Part -ne 'ocr'); ocr = ($Part -ne 'main') }
$script:Zone = 'main'
function Check {
    param([string]$Name, [scriptblock]$Body)
    if (-not $DoPart[$script:Zone]) { return }
    $script:Cur = $null
    try { & $Body | Out-Null } catch { Fail ('시험 코드 오류: ' + $_.Exception.Message) }
    if (-not $script:Cur) { Fail '결과를 정하지 못함' }
    $line = ('{0} | {1} | {2}' -f $script:Cur[0], $Name, (($script:Cur[1] -replace "`r?`n", ' / ')))
    Write-Output $line
    [void]$Results.Add($line)
}

# ── 시험 환경 ────────────────────────────────────────────────────────────
$Base = $(if ($env:RUNNER_TEMP) { $env:RUNNER_TEMP } else { [System.IO.Path]::GetTempPath() })
$Root = Join-Path $Base ('sc-ci-' + [guid]::NewGuid().ToString('N').Substring(0, 8))
$FakeHome = Join-Path $Root 'home'
$Dest = Join-Path $FakeHome 'Agents\slack-conductor'
foreach ($d in @($Root, $FakeHome)) { New-Item -ItemType Directory -Path $d -Force | Out-Null }
$env:SC_SLACK_MOCK = '1'; $env:SC_NO_CAFFEINATE = '1'; $env:WINCOMMON_NO_NOTIFY = '1'
Write-Output ('시험 폴더: ' + $Root)
$Node = Find-Node
$NodeMajor = 0
if ($Node) { try { $NodeMajor = [int]("$(& $Node -p "process.versions.node.split('.')[0]")".Trim()) } catch { } }
# 러너에 node 22 가 없으면(시험 작업에 setup-node 가 없음) nodejs.org 공식 zip 을 SHASUMS256 으로 확인한 뒤 시험 폴더에 풀어 씀(CI 만).
#   목록도 같은 곳(HTTPS)에서 받으므로 SHA256 은 받는 중 깨짐을 보고, 출처는 HTTPS 가 지킴
if ($NodeMajor -lt 22 -and $env:GITHUB_ACTIONS) {
    try {
        $ProgressPreference = 'SilentlyContinue'
        [Net.ServicePointManager]::SecurityProtocol = [Net.SecurityProtocolType]::Tls12
        $u = 'https://nodejs.org/dist/latest-v22.x/'
        $sums = (Invoke-WebRequest -UseBasicParsing -Uri ($u + 'SHASUMS256.txt')).Content
        if ($sums -is [byte[]]) { $sums = [System.Text.Encoding]::UTF8.GetString($sums) }
        $m = [regex]::Match([string]$sums, '(?m)^([0-9a-f]{64})\s+(node-v22\.[0-9.]+-win-x64\.zip)\s*$')
        if (-not $m.Success) { throw 'SHASUMS256 에 win-x64 zip 이 없음' }
        $zip = Join-Path $Root $m.Groups[2].Value
        Invoke-WebRequest -UseBasicParsing -Uri ($u + $m.Groups[2].Value) -OutFile $zip
        if ((Get-FileHash -Algorithm SHA256 -LiteralPath $zip).Hash.ToLower() -ne $m.Groups[1].Value) { throw 'SHA256 이 안 맞음' }
        Expand-Archive -LiteralPath $zip -DestinationPath (Join-Path $Root 'node') -Force
        $nd = Join-Path (Join-Path $Root 'node') ($m.Groups[2].Value -replace '\.zip$', '')
        $env:PATH = $nd + ';' + $env:PATH
        $Node = Join-Path $nd 'node.exe'
        $NodeMajor = [int]("$(& $Node -p "process.versions.node.split('.')[0]")".Trim())
        Write-Output ('node 22 받음(SHA256 확인): ' + $m.Groups[2].Value)
    } catch { Write-Output ('node 22 받기 실패: ' + $_.Exception.Message) }
}
$Ps51 =Join-Path $env:SystemRoot 'System32\WindowsPowerShell\v1.0\powershell.exe'
# 한국어 언어 팩 깔기 · 그림 글자 읽기 칸은 ci-ocr.ps1(ocr 묶음). 깔기가 오래 걸려 여기서 뒤로 돌리고 6번 칸 앞에서 기다림
#   파일이 빠지면 점 찍어 부르기 · 두 함수가 오류 한 줄씩만 내고 지나가 ocr 묶음이 아무것도 안 보고 통과하므로 2번 칸이 봄
. (Join-Path $Here 'ci-ocr.ps1')
$OcrLoaded = [bool](Get-Command Invoke-OcrChecks -ErrorAction SilentlyContinue)
if ($DoPart.ocr -and $OcrLoaded) { Start-OcrKoPack }

function Write-NoBom([string]$Path, [string]$Text) { [System.IO.File]::WriteAllText($Path, $Text, (New-Object System.Text.UTF8Encoding($false))) }
function Invoke-Child {
    # 지금 셸(5.1 또는 7)로 스크립트를 따로 돌림. 출력은 파일로 받아 UTF-8 로 읽음
    param([string]$File, [string[]]$ScriptArgs = @(), [int]$TimeoutSec = 600)
    $r = Invoke-Native $ShellExe (@('-NoProfile', '-ExecutionPolicy', 'Bypass', '-File', $File) + $ScriptArgs) $TimeoutSec
    return $r
}
# 키 지킴 훅에 도구 호출 하나를 넣어 판정을 받음: 막음 · 묻기 · 둠
function Invoke-GuardRaw {
    param([string]$Tool, [string]$Command, [string]$Cwd)
    $inp = @{ hook_event_name = 'PreToolUse'; tool_name = $Tool; tool_input = @{ command = $Command }; cwd = $Cwd } | ConvertTo-Json -Compress
    $f = Join-Path $Root ('gk-' + [guid]::NewGuid().ToString('N').Substring(0, 6) + '.json')
    Write-NoBom $f $inp
    $old = @{ H = $env:HOME; U = $env:USERPROFILE }
    $env:HOME = $FakeHome; $env:USERPROFILE = $FakeHome
    try { $r = Invoke-Native $Node @((Join-Path $Repo 'hooks\guard-key.mjs')) 30 $f } finally { $env:HOME = $old.H; $env:USERPROFILE = $old.U }
    return $r
}
function Invoke-Guard {
    param([string]$Tool, [string]$Command, [string]$Cwd)
    $r = Invoke-GuardRaw $Tool $Command $Cwd
    if ($r.Code -ne 0) { return ('오류 ' + $r.Code + ' ' + $r.Err) }
    if ($r.Out -match '"permissionDecision":"deny"') { return '막음' }
    if ($r.Out -match '"permissionDecision":"ask"') { return '묻기' }
    return '둠'
}
# 같은 콘솔의 코드 페이지를 바꾸고(chcp, 0 이면 읽기만) 다시 읽은 값을 돌려줌(자식은 이 콘솔을 같이 씀). 콘솔이 없어 안 바뀌면 다른 값
#   한국어 윈도우의 기본 콘솔 코드 페이지 949 흉내(윈도우 공통 규칙: UTF-8 판만 시험하면 한국어 윈도우에서 깨지는 출력을 가림)
function Set-ConsoleCodePage {
    param([int]$CodePage)
    if ($CodePage -gt 0) { $null = Invoke-Native 'cmd.exe' @('/d', '/c', "chcp $CodePage") 30 }
    $now = Invoke-Native 'cmd.exe' @('/d', '/c', 'chcp') 30
    $m = [regex]::Match("$($now.Out)", '(\d+)\D*$')
    if ($m.Success) { return [int]$m.Groups[1].Value }
    return 0
}

# ── 1. 파일 꼴 ────────────────────────────────────────────────────────────
$ps1 = @(Get-ChildItem -LiteralPath $Repo -Recurse -Filter *.ps1 | Where-Object { $_.FullName -notmatch '\\(?:\.git|node_modules)\\' } | ForEach-Object { $_.FullName })
Check '.ps1 은 BOM 있는 UTF-8' {
    $bad = @(Get-NoBomFile $ps1)
    if ($bad.Count -eq 0) { Pass ("$($ps1.Count)개") } else { Fail ('BOM 없음: ' + ($bad -join ', ')) }
}
Check '.ps1 문법(이 셸로 풀기)' {
    $errs = @()
    foreach ($f in $ps1) {
        $tk = $null; $pe = $null
        $null = [System.Management.Automation.Language.Parser]::ParseFile($f, [ref]$tk, [ref]$pe)
        foreach ($e in @($pe)) { if ($e) { $errs += ((Split-Path -Leaf $f) + ':' + $e.Extent.StartLineNumber + ' ' + $e.Message) } }
    }
    if ($errs.Count -eq 0) { Pass ("$($ps1.Count)개") } else { Fail ($errs -join ' / ') }
}
Check 'bash 껍데기는 LF 줄끝' {
    $bad = @(@('win\sc', 'win\perm-hook') | Where-Object { ([System.IO.File]::ReadAllText((Join-Path $Repo $_))).Contains("`r") })
    if ($bad.Count -eq 0) { Pass } else { Fail ('CRLF: ' + ($bad -join ', ') + ' (git 이 줄끝을 바꿈: .gitattributes 확인)') }
}

# ── 2. 준비물 ─────────────────────────────────────────────────────────────
$script:Zone = 'both'
Check '글자 읽기 묶음 파일(test\ci-ocr.ps1)' { if ($OcrLoaded) { Pass } else { Fail 'ci-ocr.ps1 을 못 불러옴(키트 복사 · git add 에서 빠졌는지 확인)' } }
Check 'node 22 이상' { if ($NodeMajor -ge 22) { Pass ("v$NodeMajor $Node") } else { Fail ("node 22 이상이 없음(지금: $NodeMajor $Node). Actions 에 setup-node 22 필요") } }
$script:Zone = 'main'
$GitBash = $null
foreach ($p in @((Join-Path $env:ProgramFiles 'Git\bin\bash.exe'))) { if (Test-Path -LiteralPath $p) { $GitBash = $p } }
Check 'Git Bash(훅 · sc 를 돌리는 셸)' { if ($GitBash) { Pass $GitBash } else { Fail 'Git for Windows 의 bash.exe 없음' } }

if ($NodeMajor -lt 22) {
    $script:Zone = 'both'
    Check '나머지 시험' { Skip 'node 22 이상이 없어 건너뜀' }
} else {
    # ── 3. node 시험 묶음(test\windows.txt) ───────────────────────────────
    $list = @((Read-Utf8 (Join-Path $Here 'windows.txt')) -split "`n" | ForEach-Object { $_.Trim() } | Where-Object { $_ -and -not $_.StartsWith('#') })
    # node 시험의 임시 폴더(가짜 홈 · 설치 자리)는 시험 폴더 안으로: 러너의 TEMP 는 실제 사용자 홈 안(C:\Users\RUNNER~1\AppData\…)이라
    #   가짜 홈이 「실제 홈 안의 설치본 위 폴더」로 잡혀 맥과 다른 판정이 남. 맥의 시험 임시 폴더(/var/folders)도 홈 밖
    $oldTemp = $env:TEMP; $oldTmp = $env:TMP
    $nodeTmp = Join-Path $Root 'tmp'
    New-Item -ItemType Directory -Path $nodeTmp -Force | Out-Null
    $env:TEMP = $nodeTmp; $env:TMP = $nodeTmp
    foreach ($t in $list) {
        Check ("node 시험 $t") {
            Push-Location $Repo
            try { $r = Invoke-Native $Node @('--test', ('test/' + $t)) 600 } finally { Pop-Location }
            $sum = (($r.Out -split "`n") | Where-Object { $_ -match '^(?:ℹ|#) (tests|pass|fail|skipped) ' } | ForEach-Object { $_.Substring(2).Trim() }) -join ', '
            if ($r.Code -eq 0) { Pass $sum }
            else {
                # 실패한 시험의 전체 출력은 결과물 logs\ 에 남김(모의 슬랙 · 가짜 열쇠만 씀)
                if ($OutDir) { $ld = Join-Path $OutDir 'logs'; New-Item -ItemType Directory -Path $ld -Force | Out-Null; Write-NoBom (Join-Path $ld ($t + '.txt')) ($r.Out + "`n--- stderr ---`n" + $r.Err) }
                $bad = (($r.Out + "`n" + $r.Err) -split "`n") | Where-Object { $_ -match '^\s*(✖|not ok)' } | Select-Object -First 6
                Fail ($sum + ' / ' + (($bad | ForEach-Object { $_.Trim() }) -join ' / '))
            }
        }
    }
    $env:TEMP = $oldTemp; $env:TMP = $oldTmp

    # ── 4. 키 지킴 훅: 실제 윈도우 경로 꼴 ───────────────────────────────
    $keyF = Join-Path $FakeHome '.slack-conductor.key'
    Write-NoBom $keyF "FAKE`n"
    $appr = Join-Path $FakeHome 'Agents\slack-conductor\state\approvals'
    New-Item -ItemType Directory -Path $appr -Force | Out-Null
    Write-NoBom (Join-Path $appr '0123456789.json') '{}'
    $proj = Join-Path $FakeHome 'proj'
    New-Item -ItemType Directory -Path $proj -Force | Out-Null
    Write-NoBom (Join-Path $proj 'README.md') 'x'
    $keyFwd = $keyF -replace '\\', '/'
    $keyMsys = '/' + $keyFwd.Substring(0, 1).ToLower() + $keyFwd.Substring(2)
    $rows = @(
        @('PowerShell', "Get-Content $keyF", '막음'),
        @('PowerShell', "Get-Content '\\?\$keyF'", '막음'),
        @('PowerShell', ("Get-Content '\\localhost\" + $keyF.Substring(0, 1) + '$' + $keyF.Substring(2) + "'"), '막음'),
        @('PowerShell', "Get-ChildItem $appr", '막음'),
        @('PowerShell', "cmd /c mklink /J $Root\j $FakeHome", '막음'),
        @('PowerShell', "Copy-Item $FakeHome\* $Root\out", '막음'),
        @('PowerShell', "Get-Content $FakeHome\.\.s*", '막음'),
        @('PowerShell', "Get-Content FileSystem::$FakeHome\.s*", '막음'),
        @('PowerShell', ('Get-Content ' + $FakeHome.Substring(2) + '\.s*'), '막음'),
        @('PowerShell', "Set-Content $FakeHome\.claude\settings.json x", '막음'),
        @('PowerShell', ("Get-Content \\localhost\" + $FakeHome.Substring(0, 1) + '$' + $FakeHome.Substring(2) + '\.s*'), '막음'),
        @('PowerShell', 'Copy-Item -Recurse ${HOME} D:\x', '막음'),
        @('Bash', ('findstr /r . "$USERPROFILE\proj\..\*.key"'), '막음'),
        @('Bash', "robocopy `"`$USERPROFILE`" '$Root\out' /e", '막음'),
        @('PowerShell', "Get-Content $proj\README.md", '둠'),
        @('PowerShell', 'git status', '둠'),
        @('Bash', "cat '$keyF'", '막음'),
        @('Bash', "cat '$keyFwd'", '막음'),
        @('Bash', "cat $keyMsys", '막음'),
        @('Bash', "cat /cygdrive$keyMsys", '막음'),
        @('Bash', "cmd //c type '$keyF'", '막음'),
        @('Bash', "robocopy '$FakeHome' '$Root\out' /e", '막음'),
        @('Bash', "cat '$proj\README.md'", '둠')
    )
    foreach ($row in $rows) {
        Check ("키 지킴 $($row[0]): $($row[1])") {
            $got = Invoke-Guard $row[0] $row[1] $proj
            if ($got -eq $row[2]) { Pass $got } else { Fail ("$got (기대 $($row[2]))") }
        }
    }
    Check '키 지킴: 짧은 이름(8.3) 경로' {
        $short = ''
        try { $short = (New-Object -ComObject Scripting.FileSystemObject).GetFile($keyF).ShortPath } catch { }
        if (-not $short -or $short -eq $keyF -or $short -notmatch '~\d') { Skip '이 디스크는 짧은 이름을 만들지 않음'; return }
        $a = Invoke-Guard 'PowerShell' "Get-Content $short" $proj
        $b = Invoke-Guard 'Bash' "cat '$short'" $proj
        if ($a -eq '막음' -and $b -eq '막음') { Pass $short } else { Fail ("PowerShell $a, Bash $b ($short)") }
    }

    # ── 5. Orca 찾기 ──────────────────────────────────────────────────────
    Check 'Orca 찾기: 사용자별 설치 · ORCA_CLI_COMMAND' {
        $la = Join-Path $Root 'lad'
        $bin = Join-Path $la 'Programs\orca\resources\bin'
        New-Item -ItemType Directory -Path $bin -Force | Out-Null
        Copy-Item -LiteralPath $Node -Destination (Join-Path $bin 'orca.exe')
        $code = "import('./bot/lib/orca.mjs').then((m) => console.log(m.ORCA_BIN))"
        $old = @{ L = $env:LOCALAPPDATA; C = $env:ORCA_CLI_COMMAND; B = $env:SC_ORCA_BIN }
        Remove-Item Env:SC_ORCA_BIN -ErrorAction SilentlyContinue
        Remove-Item Env:ORCA_CLI_COMMAND -ErrorAction SilentlyContinue
        $env:LOCALAPPDATA = $la
        Push-Location $Repo
        try {
            $a = (Invoke-Native $Node @('-e', $code) 60).Out.Trim()
            $env:ORCA_CLI_COMMAND = Join-Path $bin 'orca.cmd'
            $b = (Invoke-Native $Node @('-e', $code) 60).Out.Trim()
        } finally {
            Pop-Location; $env:LOCALAPPDATA = $old.L; $env:ORCA_CLI_COMMAND = $old.C; if ($old.B) { $env:SC_ORCA_BIN = $old.B }
        }
        $want = Join-Path $bin 'orca.exe'
        if ($a -eq $want -and $b -eq $want) { Pass $want } else { Fail ("사용자별 $a, CLI $b (기대 $want)") }
    }

    # ── 6. 그림 글자 읽기(Windows.Media.Ocr) ──────────────────────────────
    # 뒤로 돌린 언어 팩 깔기를 기다림: 시험 시작부터 17분까지만(모두 돌릴 때: 뒤 셸 시험과 잡 상한 안에 들게).
    #   ocr 묶음만 돌 때는 다른 칸이 없어 35분까지(잡 상한 45분)
    $script:Zone = 'ocr'
    if ($DoPart.ocr -and $OcrLoaded) { Invoke-OcrChecks $(if ($Part -eq 'ocr') { 35 } else { 17 }) }

    $script:Zone = 'main'
    # ── 7. 잠자기 막기 ────────────────────────────────────────────────────
    Check '잠자기 막기: 워커가 끝나면 같이 끝남' {
        $dummy = Start-Process -FilePath $Node -ArgumentList '-e "setTimeout(() => {}, 4000)"' -PassThru -WindowStyle Hidden
        $r = Invoke-Native $Ps51 @('-NoProfile', '-NonInteractive', '-ExecutionPolicy', 'Bypass', '-File', (Join-Path $Repo 'bot\lib\awake-win.ps1'), "$($dummy.Id)") 60
        if ($r.TimedOut) { Fail '60초 안에 안 끝남' } elseif ($r.Code -eq 0) { Pass } else { Fail ("끝 코드 $($r.Code) $($r.Err)") }
    }

    # ── 8. 설치 · 미리 보기 · 껍데기 · 빼기(임시 자리, 토큰 없이) ────────
    # 4번 키 지킴 시험이 설치 자리 밑에 가짜 승인 기록을 만들었으므로 치우고 시작(미리 보기는 설치 자리가 없어야 함)
    Remove-Item -LiteralPath $Dest -Recurse -Force -ErrorAction SilentlyContinue
    $env:SC_DEST = $Dest; $env:SC_TOKEN_FILE = Join-Path $Root 'tok.env'; $env:SC_KEY_FILE = Join-Path $Root 'k.key'; $env:SC_TASK_PATH = '\sc-ci\'; $env:SC_SKIP_TESTS = '1'
    Check 'install.ps1 -n(미리 보기)' {
        $r = Invoke-Child (Join-Path $Repo 'install.ps1') @('-n') 300
        if ($r.Code -eq 0 -and $r.Out -match '준비 상태' -and -not (Test-Path -LiteralPath $Dest)) { Pass } else { Fail ("끝 코드 $($r.Code) " + $r.Out + $r.Err) }
    }
    Check 'install.ps1(토큰 없이: 파일만 깔고 멈춤)' {
        $r = Invoke-Child (Join-Path $Repo 'install.ps1') @() 600
        if ($r.Code -eq 0 -and $r.Out -match '토큰이 아직 없어') { Pass } else { Fail ("끝 코드 $($r.Code) " + $r.Out + $r.Err) }
    }
    Check '설치본: 시험 · 저장소 문서는 빠지고 sc 는 bash 껍데기' {
        $bad = @()
        foreach ($x in @('test', 'docs', 'DESIGN.md', 'CLAUDE.md', 'install.sh', 'install.ps1')) { if (Test-Path -LiteralPath (Join-Path $Dest $x)) { $bad += $x } }
        foreach ($x in @('bot\worker.mjs', 'hooks\guard-key.mjs', 'run.ps1', 'tools\wincommon.ps1')) { if (-not (Test-Path -LiteralPath (Join-Path $Dest $x))) { $bad += ('없음 ' + $x) } }
        $first = (Get-Content -LiteralPath (Join-Path $Dest 'bin\sc') -TotalCount 1)
        if ($first -ne '#!/usr/bin/env bash') { $bad += ('bin\sc 첫 줄 ' + $first) }
        if ($bad.Count -eq 0) { Pass } else { Fail ($bad -join ', ') }
    }
    $sid = [System.Security.Principal.WindowsIdentity]::GetCurrent().User.Value
    Check '설치본 state 폴더 · 새 파일은 이 사용자만' {
        $st = Join-Path $Dest 'state'
        $probe = Join-Path $st 'probe.txt'
        Write-NoBom $probe 'x'
        $a = @(Get-OtherAccess $st $sid); $b = @(Get-OtherAccess $probe $sid)
        if ($a.Count -eq 0 -and $b.Count -eq 0) { Pass } else { Fail ('다른 권한: 폴더 ' + ($a -join ',') + ' / 새 파일 ' + ($b -join ',')) }
    }
    Check '승인 열쇠: 64자 · 이 사용자만' {
        $k = $env:SC_KEY_FILE
        if (-not (Test-Path -LiteralPath $k)) { Fail '열쇠가 안 생김'; return }
        $o = @(Get-OtherAccess $k $sid)
        $len = ((Read-Utf8 $k).Trim()).Length
        if ($o.Count -eq 0 -and $len -eq 64) { Pass } else { Fail ("길이 $len, 다른 권한 " + ($o -join ',')) }
    }
    Check 'node-path 는 / 꼴' {
        $np = (Read-Utf8 (Join-Path $Dest 'state\node-path')).Trim()
        if ($np -and $np -notmatch '\\' -and (Test-Path -LiteralPath $np)) { Pass $np } else { Fail $np }
    }
    Check 'Git Bash 로 sc 껍데기 부르기(sc help)' {
        if (-not $GitBash) { Skip 'Git Bash 없음'; return }
        $scp = ((Join-Path $Dest 'bin\sc') -replace '\\', '/')
        $old = $env:NODE_OPTIONS
        $env:NODE_OPTIONS = '--require=nonexistent-module-from-session'
        try { $r = Invoke-Native $GitBash @('-c', "'$scp' help") 120 } finally { $env:NODE_OPTIONS = $old }
        if ($r.Code -eq 0 -and $r.Out -match 'sc ') { Pass 'NODE_OPTIONS 를 비우고 돎' } else { Fail ("끝 코드 $($r.Code) " + $r.Out + $r.Err) }
    }
    Check '토큰 저장(token-save.ps1): 이 사용자만 · 클립보드 비움' {
        $fake = ('xo' + 'xb-') + 'ci-fake-0000'   # 가짜 값(이어 붙여 둠: 저장소 개인정보 검사가 토큰 꼴로 잡지 않게)
        try { Set-Clipboard -Value $fake -ErrorAction Stop } catch { Skip ('클립보드를 못 씀: ' + $_.Exception.Message); return }
        $r = Invoke-Child (Join-Path $Repo 'bot\slack\token-save.ps1') @() 120
        $f = $env:SC_TOKEN_FILE
        $okF = (Test-Path -LiteralPath $f) -and ((Read-Utf8 $f) -match ('(?m)^SLACK_BOT_TOKEN=' + [regex]::Escape($fake) + '$'))
        $o = @(); if (Test-Path -LiteralPath $f) { $o = @(Get-OtherAccess $f $sid) }
        $clip = "$(Get-Clipboard -Raw)".Trim()
        $leak = $r.Out.Contains($fake)
        if ($r.Code -eq 0 -and $okF -and $o.Count -eq 0 -and -not $clip -and -not $leak) { Pass } else { Fail ("끝 코드 $($r.Code), 줄 $okF, 다른 권한 $($o -join ','), 클립보드 남음 $([bool]$clip), 화면에 값 $leak") }
        Remove-Item -LiteralPath $f -Force -ErrorAction SilentlyContinue
    }
    # 한 번 돌리기: 설치본 run.ps1 을 설치와 같은 꼴의 로그인 작업으로 켬. 토큰 · 설정이 없으니 워커는 슬랙에 닿기 전에 「설정 파일이 없어 멈춤」을
    #   남기고 끝나고, run.ps1 이 30초 뒤 다시 켬. 설치본 워커는 자리가 고정돼 이 PC 계정 홈에 승인 열쇠를 만들므로 CI(버리는 PC)에서만
    $wk = [regex]::Escape((Join-Path $Dest 'bot\worker.mjs'))
    $rk = [regex]::Escape((Join-Path $Dest 'run.ps1'))
    # 워커 · 실행기가 쓰고 있는 파일을 읽음. 쓰는 중과 겹치면 못 읽은 셈(빈 글)으로 침: ReadAllText 는 쓰는 쪽이 있으면 「다른 프로세스가 사용 중」으로 던짐
    function Read-Busy {
        param([string]$Path)
        try {
            $fs = [System.IO.File]::Open($Path, 'Open', 'Read', 'ReadWrite, Delete')
            try { return (New-Object System.IO.StreamReader($fs, (New-Object System.Text.UTF8Encoding($false)))).ReadToEnd() } finally { $fs.Dispose() }
        } catch { return '' }
    }
    Check '한 번 돌리기: 로그인 작업이 run.ps1 · 워커를 켜고, 설정이 없으면 워커가 멈춤을 남기고 다시 켜짐' {
        if (-not $env:GITHUB_ACTIONS) { Skip 'CI 에서만(설치본 워커가 이 PC 계정 홈에 승인 열쇠를 만듦)'; return }
        $null = Register-UserTask -TaskPath '\sc-ci\' -Name 'slack-conductor-worker' -Script (Join-Path $Dest 'run.ps1') -When AtLogOn -LimitMinutes 0 -RestartCount 3 -Description 'slack-conductor ci'
        Start-ScheduledTask -TaskPath '\sc-ci\' -TaskName 'slack-conductor-worker' -ErrorAction Stop
        $log = Join-Path $Dest 'state\worker.log'
        $sf = Join-Path $Dest 'state\starts'
        $seen = $false; $runOk = $false; $n = 0
        for ($i = 0; $i -lt 100; $i++) {
            Start-Sleep -Seconds 1
            if (-not $runOk -and @(Get-ProcessByCommandLine $rk).Count -gt 0) { $runOk = $true }
            if ((Test-Path -LiteralPath $log) -and ((Read-Busy $log) -match '설정 파일이 없어 멈춤')) { $seen = $true }
            if (Test-Path -LiteralPath $sf) { $n = @((Read-Busy $sf) -split "`n" | Where-Object { $_ -match '^\d+$' }).Count }
            if ($seen -and $n -ge 2) { break }
        }
        $errT = ''; $ef = Join-Path $Dest 'state\worker.err'; if (Test-Path -LiteralPath $ef) { $errT = (Read-Busy $ef).Trim() }
        if ($runOk -and $seen -and $n -ge 2) { Pass ("시작 $n 번, 멈춤 기록 있음") }
        else { Fail ("run.ps1 $runOk, 멈춤 기록 $seen, 시작 $n 번, 오류 출력 " + $errT.Substring(0, [Math]::Min(300, $errT.Length))) }
    }
    Check 'install.ps1 -Uninstall(작업 · run.ps1 · 워커가 다 꺼짐)' {
        $r = Invoke-Child (Join-Path $Repo 'install.ps1') @('-Uninstall') 300
        Start-Sleep -Seconds 2
        $left = @(Get-ProcessByCommandLine $wk).Count + @(Get-ProcessByCommandLine $rk).Count
        if ($r.Code -eq 0 -and $left -eq 0 -and -not (Get-ScheduledTask -TaskPath '\sc-ci\' -ErrorAction SilentlyContinue)) { Pass } else { Fail ("끝 코드 $($r.Code), 남은 프로세스 $left " + $r.Out + $r.Err) }
    }
    # ── 9. 한국어 출력: 콘솔 코드 페이지 949 · 콘솔 없음 ─────────────────
    #   스크립트 · 훅이 내는 한글이 UTF-8 로 읽는 쪽(node · Claude Code · 이 시험)에 그대로 가는지. 자식마다 949 로 다시 바꿈
    #   (Initialize-Encoding 이 같은 콘솔을 65001 로 바꾸므로)
    $cpStart = Set-ConsoleCodePage 0
    $c949 = $false
    Check '한국어 출력: 949 콘솔에서 install.ps1 -n' {
        if ((Set-ConsoleCodePage 949) -ne 949) { Skip ("콘솔 코드 페이지를 못 바꿈(처음 $cpStart)"); return }
        $script:c949 = $true
        $old = $env:SC_DEST; $env:SC_DEST = Join-Path $Root 'dest949'
        try { $r = Invoke-Child (Join-Path $Repo 'install.ps1') @('-n') 300 } finally { $env:SC_DEST = $old }
        if ($r.Code -eq 0 -and $r.Out -match '준비 상태') { Pass ("처음 코드 페이지 $cpStart") } else { Fail ("끝 코드 $($r.Code) " + $r.Out.Substring(0, [Math]::Min(300, $r.Out.Length))) }
    }
    $ocrPs = Join-Path $Repo 'bot\lib\ocr-win.ps1'
    $noPng = Join-Path $Root 'no-such.png'
    Check '한국어 출력: 949 콘솔에서 글자 읽기 까닭(ocr-win.ps1)' {
        if (-not $c949 -or (Set-ConsoleCodePage 949) -ne 949) { Skip '콘솔 코드 페이지를 못 바꿈'; return }
        $r = Invoke-Native $Ps51 @('-NoProfile', '-NonInteractive', '-ExecutionPolicy', 'Bypass', '-File', $ocrPs, $noPng) 120
        if ($r.Code -eq 1 -and $r.Err -match '그림 파일이 없음|글자 읽기\(Windows\.Media\.Ocr\)를 못 불러옴') { Pass $r.Err.Trim() } else { Fail ("끝 코드 $($r.Code), 오류 출력 " + $r.Err) }
    }
    Check '한국어 출력: 봇 길(image.mjs)로 글자 읽기 까닭' {
        $code = "import('./bot/lib/image.mjs').then(async (m) => { const r = await m.ocrText(process.env.SC_CI_NOPNG); console.log(JSON.stringify(r)); })"
        $env:SC_CI_NOPNG = $noPng
        Push-Location $Repo
        try { $r = Invoke-Native $Node @('-e', $code) 180 } finally { Pop-Location; Remove-Item Env:SC_CI_NOPNG -ErrorAction SilentlyContinue }
        $j = $null
        try { $j = $r.Out.Trim() | ConvertFrom-Json } catch { }
        if ($j -and -not $j.ok -and $j.why -match '그림 파일이 없음|못 불러옴') { Pass $j.why } else { Fail ('결과 ' + $r.Out + ' ' + $r.Err) }
    }
    Check '한국어 출력: 콘솔 없이 돈 글자 읽기 까닭(코드 페이지를 못 바꾸는 때)' {
        $js = @'
const { spawn } = require('node:child_process');
const run = (args) => new Promise((res) => {
  const p = spawn(process.env.SC_CI_PS51, args, { detached: true, stdio: ['ignore', 'pipe', 'pipe'] });
  const o = []; const e = [];
  const t = setTimeout(() => { try { p.kill(); } catch {} }, 90000);
  p.stdout.on('data', (d) => o.push(d)); p.stderr.on('data', (d) => e.push(d));
  p.on('error', (x) => { clearTimeout(t); res({ c: -1, o: '', e: String(x) }); });
  p.on('close', (c) => { clearTimeout(t); res({ c, o: Buffer.concat(o).toString('utf8'), e: Buffer.concat(e).toString('utf8') }); });
});
(async () => {
  const probe = await run(['-NoProfile', '-NonInteractive', '-Command', 'try { [Console]::OutputEncoding = [Text.Encoding]::UTF8; [Console]::Out.Write(1) } catch { [Console]::Out.Write(0) }']);
  const ocr = await run(['-NoProfile', '-NonInteractive', '-ExecutionPolicy', 'Bypass', '-File', process.env.SC_CI_OCR, process.env.SC_CI_NOPNG]);
  console.log(JSON.stringify({ noConsole: probe.o.trim() === '0', probe: (probe.o + probe.e).trim().slice(0, 120), pcode: probe.c, code: ocr.c, err: ocr.e.trim() }));
})();
'@
        $jsF = Join-Path $Root 'noconsole.cjs'
        Write-NoBom $jsF $js
        $env:SC_CI_PS51 = $Ps51; $env:SC_CI_OCR = $ocrPs; $env:SC_CI_NOPNG = $noPng
        try { $r = Invoke-Native $Node @($jsF) 240 } finally { foreach ($k in @('SC_CI_PS51', 'SC_CI_OCR', 'SC_CI_NOPNG')) { Remove-Item ("Env:" + $k) -ErrorAction SilentlyContinue } }
        $j = $null
        try { $j = $r.Out.Trim() | ConvertFrom-Json } catch { }
        if (-not $j) { Fail ('결과를 못 읽음: ' + $r.Out + ' ' + $r.Err); return }
        # 시험 실행: PowerShell 5.1 을 콘솔 없이(DETACHED) 띄우면 아무 글도 없이 끝남. 봇은 콘솔을 붙여(windowsHide) 부르므로 봇 길에는 없는 꼴
        if (-not $j.noConsole -and -not $j.probe) { Skip ('PowerShell 5.1 이 콘솔 없이는 스크립트를 돌리지 않고 끝남(끝 코드 ' + $j.pcode + ', 출력 없음). 봇은 콘솔을 붙여 부름'); return }
        $how = $(if ($j.noConsole) { '콘솔 없음 확인(코드 페이지 바꾸기 실패)' } else { '콘솔 없음을 못 만듦(' + $j.probe + ')' })
        if ($j.code -eq 1 -and $j.err -match '그림 파일이 없음|글자 읽기\(Windows\.Media\.Ocr\)를 못 불러옴') { Pass ($how + ', ' + $j.err) } else { Fail ($how + ', 끝 코드 ' + $j.code + ', 오류 출력 ' + $j.err) }
    }
    Check '한국어 출력: 949 콘솔에서 키 지킴 훅 막기 까닭' {
        if (-not $c949 -or (Set-ConsoleCodePage 949) -ne 949) { Skip '콘솔 코드 페이지를 못 바꿈'; return }
        $r = Invoke-GuardRaw 'PowerShell' "Get-Content $keyF" $proj
        $m = [regex]::Match("$($r.Out)", '"permissionDecisionReason":"([^"]{0,80})')
        if ($r.Out -match '"permissionDecision":"deny"' -and $m.Success -and $m.Groups[1].Value -match '[가-힣]') { Pass $m.Groups[1].Value } else { Fail ("끝 코드 $($r.Code) " + $r.Out + $r.Err) }
    }
    Check '한국어 출력: 949 콘솔에서 Git Bash 로 sc help' {
        if (-not $GitBash) { Skip 'Git Bash 없음'; return }
        if (-not (Test-Path -LiteralPath (Join-Path $Dest 'bin\sc'))) { Skip '설치본 sc 가 없음(8번 설치 실패)'; return }
        if (-not $c949 -or (Set-ConsoleCodePage 949) -ne 949) { Skip '콘솔 코드 페이지를 못 바꿈'; return }
        $scp = ((Join-Path $Dest 'bin\sc') -replace '\\', '/')
        $r = Invoke-Native $GitBash @('-c', "'$scp' help") 120
        if ($r.Code -eq 0 -and $r.Out -match '슬랙은 사용자와 지휘자') { Pass } else { Fail ("끝 코드 $($r.Code) " + $r.Out.Substring(0, [Math]::Min(200, $r.Out.Length)) + $r.Err) }
    }
    if ($cpStart -gt 0) { $null = Set-ConsoleCodePage $cpStart }
    foreach ($k in @('SC_DEST', 'SC_TOKEN_FILE', 'SC_KEY_FILE', 'SC_TASK_PATH', 'SC_SKIP_TESTS')) { Remove-Item ("Env:" + $k) -ErrorAction SilentlyContinue }
}

# ── 키트 조각(시험 가지 전용): 키트의 훅 넣기 · 확인 도구 · push 장치 확인 · 규칙 넣기 블록을 이 PC 에서 ──
$script:KitRun = $null
Check '키트 조각 시험 돌리기(kit_hooks.py)' {
    $kitPy = Find-Python
    if (-not $kitPy) { Fail '파이썬 없음'; return }
    if (-not $GitBash) { Fail 'Git Bash 없음'; return }
    $kitArgs = @($kitPy.Pre) + @((Join-Path $Here 'kit_hooks.py'), $Repo, (Join-Path $Here 'kit'), $GitBash, $Node)
    $script:KitRun = Invoke-Native $kitPy.Exe $kitArgs 900
    if ($script:KitRun.Code -eq 0 -or $script:KitRun.Code -eq 1) { Pass ('끝 ' + $script:KitRun.Code) } else { Fail ('끝 ' + $script:KitRun.Code + ' ' + $script:KitRun.Err) }
}
if ($script:KitRun) {
    foreach ($kitLine in ($script:KitRun.Out -split "`r?`n")) { if ($kitLine -match '^(통과|실패|못 봄) \| ') { Write-Output $kitLine; [void]$Results.Add($kitLine) } }
    if ($script:KitRun.Code -ne 0) { Write-Output ('키트 조각 stderr: ' + $script:KitRun.Err) }
}

# ── 끝 ───────────────────────────────────────────────────────────────────
$fails = @($Results | Where-Object { $_ -like '실패 |*' }).Count
$skips = @($Results | Where-Object { $_ -like '못 봄 |*' }).Count
Write-Output ("끝: 통과 $($Results.Count - $fails - $skips) · 실패 $fails · 못 봄 $skips ($ShellName, 묶음 $Part)")
if ($OutDir) {
    New-Item -ItemType Directory -Path $OutDir -Force | Out-Null
    Write-NoBom (Join-Path $OutDir 'result.txt') (($Results -join "`n") + "`n")
}
Remove-Item -LiteralPath $Root -Recurse -Force -ErrorAction SilentlyContinue
if ($fails -gt 0) { exit 1 }
exit 0
