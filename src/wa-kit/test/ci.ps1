# 업무 비서 윈도우 시험: GitHub Actions(windows-latest)에서 Windows PowerShell 5.1 과 PowerShell 7 둘 다로 돈다(세팅 키트 wintest).
#   powershell.exe -NoProfile -ExecutionPolicy Bypass -File test\ci.ps1 -OutDir <결과 폴더>
#   pwsh -NoProfile -File test\ci.ps1 -OutDir <결과 폴더>
#   -Part main: 설치 · 한 번 돌리기(작은 모델) · 화면 · 연결 · 지우기. -Part model: 진짜 받아쓰기 모델을 받아 끝까지 한 번 + 속도 재기. 안 주면(all) 모두.
# ci-part model: win/setup.ps1 win/winacl.ps1 win/requirements.txt win/requirements-runtime.txt win/pycheck.py tools/va/core.py tools/va/asr.py test/speed.py test/pipe_check.py test/sample
# 줄마다 "통과 | 이름 | 까닭", "실패 | …", "못 봄 | …"(이 환경에서 확인 못 함). 실패가 하나라도 있으면 끝 코드 1. model 묶음은 못 봄도 실패로 센다.
# 안전: 설치 폴더 · 기록 저장소 · 드라이브(rclone alias 폴더) · claude(test\fake_claude.py) 모두 시험용이라 로그인 · 실제 기록을 쓰지 않는다.
#   녹음은 맥 합성 목소리로 만든 본보기(test\sample) 하나뿐. 작업 이름은 실제와 같은 \voice-archive\ 라 CI 가 아닌 PC 에 그 작업이 있으면 멈춘다.
#   예약 작업에 시험 값을 주려고 사용자 환경 변수 몇 개를 넣었다가 끝에 지운다.
# 한글이 든 파일이라 BOM 있는 UTF-8 로 저장한다. 5.1 에 없는 문법(?: ?? && ||)은 쓰지 않는다.
param([string]$OutDir = '', [ValidateSet('all', 'main', 'model')][string]$Part = 'all')
$ErrorActionPreference = 'Continue'
$ProgressPreference = 'SilentlyContinue'

$Here = $PSScriptRoot
$Src = Split-Path -Parent $Here
. (Join-Path (Join-Path $Src 'win') 'wincommon.ps1')
. (Join-Path (Join-Path $Src 'win') 'winacl.ps1')
Initialize-Encoding
if ($env:OS -ne 'Windows_NT') { Write-Output '이 시험은 윈도우에서만 돕니다.'; exit 2 }
$TaskPath = '\voice-archive\'
$TaskNames = @('process', 'nightly', 'morning', 'weekly', 'app')
if (@(Get-ScheduledTask -TaskPath $TaskPath -ErrorAction SilentlyContinue).Count -gt 0) {
    Write-Output '이 PC 에 이미 \voice-archive\ 작업이 있어 멈춤(시험이 그 작업을 덮어쓰고 끝에 지움). 먼저 install.ps1 -Uninstall'; exit 2
}
$ShellExe = (Get-Process -Id $PID).Path
$ShellName = $(if ($PSVersionTable.PSEdition -eq 'Core') { 'pwsh ' + $PSVersionTable.PSVersion } else { 'powershell ' + $PSVersionTable.PSVersion })
$DoMain = ($Part -ne 'model'); $DoModel = ($Part -ne 'main')
Write-Output ('시험 시작: ' + $ShellName + ', 묶음 ' + $Part + ', ' + (Get-CimInstance Win32_Processor | Select-Object -First 1).Name + ', 코어 ' + $env:NUMBER_OF_PROCESSORS)

$Results = New-Object System.Collections.ArrayList
$script:Cur = $null
function Pass { param([string]$Why = '') $script:Cur = @('통과', $Why) }
function Fail { param([string]$Why = '') $script:Cur = @('실패', $Why) }
function Skip { param([string]$Why = '') $script:Cur = @('못 봄', $Why) }
function Add-Line { param([string]$Line) Write-Output $Line; [void]$Results.Add($Line) }
function Check {
    param([string]$Name, [scriptblock]$Body)
    $script:Cur = $null
    $sw = [System.Diagnostics.Stopwatch]::StartNew()
    try { & $Body | Out-Null } catch { Fail ('시험 코드 오류: ' + $_.Exception.Message + ' (' + $_.InvocationInfo.ScriptLineNumber + '줄)') }
    if (-not $script:Cur) { Fail '결과를 정하지 못함' }
    $why = ($script:Cur[1] -replace '\s+', ' ').Trim()
    if ($sw.Elapsed.TotalSeconds -ge 10) { $why += ' [' + [int]$sw.Elapsed.TotalSeconds + '초]' }
    Add-Line ('{0} | {1} | {2}' -f $script:Cur[0], $Name, $why)
}

# ── 시험 환경 ────────────────────────────────────────────────────────────
$Id8 = [guid]::NewGuid().ToString('N').Substring(0, 8)
# main 은 한글 · 빈칸이 든 경로(한글 사용자 이름 PC 자리), model 은 보통 경로
$Root = Join-Path ($env:SystemDrive + '\va-ci') ($(if ($Part -eq 'model') { 'm-' } else { '시험 홈-' }) + $Id8)
$AgentDir = Join-Path $Root 'Agents\voice-archive'
$KbDir = Join-Path $Root '기록 저장소'
$Drive = Join-Path $Root 'drive'
$Fake = Join-Path $Root 'fake'
$St = Join-Path $AgentDir 'state'
$RunLog = Join-Path $St 'run.log'
$VPy = Join-Path $AgentDir 'venv\Scripts\python.exe'
$Main = Join-Path $AgentDir 'tools\va_win.py'
$Cache = Join-Path $(if ($env:RUNNER_TEMP) { $env:RUNNER_TEMP } else { [System.IO.Path]::GetTempPath() }) 'va-ci-cache'
$SampleName = '회의 협력사 261105_160000.m4a'
$Sample = Join-Path (Join-Path $Here 'sample') 'meeting.m4a'
if (-not (Test-Path -LiteralPath $Sample)) { Write-Output '본보기 녹음(test\sample\meeting.m4a)이 없음. 키트에는 넣지 않으니 이 시험은 받은 PC 에서 돌지 않는다'; exit 2 }
$FakePyFile = Join-Path $Here 'fake_claude.py'
$AppDataFake = Join-Path $Root 'appdata'
# 드라이브 맨 위 폴더는 「인증된 사용자: 수정」을 물려줘 설치가 거절한다(그 칸은 아래 $Open 으로 본다). 시험 자리는 먼저 좁혀 둔다
New-Item -ItemType Directory -Path ($env:SystemDrive + '\va-ci') -Force | Out-Null
$null = & icacls.exe ($env:SystemDrive + '\va-ci') /inheritance:r /grant:r ('*' + $MySid + ':(OI)(CI)F') '*S-1-5-18:(OI)(CI)F' '*S-1-5-32-544:(OI)(CI)F' 2>&1
$Open = $env:SystemDrive + '\va-open-' + $Id8
foreach ($d in @($Root, $KbDir, (Join-Path $Drive 'voice-inbox\memo'), $Fake, $Cache, $AppDataFake)) { New-Item -ItemType Directory -Path $d -Force | Out-Null }
Write-Output ('시험 폴더: ' + $Root)
$ConfFile = Join-Path $Root 'rclone.conf'
Write-Utf8 $ConfFile ("[gdrive]`ntype = alias`nremote = " + ($Drive -replace '\\', '/') + "`n")
$UserEnv = @('RCLONE_CONFIG', 'VA_CLAUDE', 'VA_FAKE_DIR', 'VA_QUIET')     # 예약 작업이 물려받게 사용자 환경 변수로도 넣는 것
$EnvNames = $UserEnv + @('APPDATA', 'PYTHONUTF8', 'PYTHONIOENCODING', 'VA_FAKE_PY', 'VA_KB', 'VA_STATE', 'VA_HOME', 'VA_TEST_ROOT', 'CLAUDECODE')
$Saved = @{}
foreach ($n in $EnvNames) { $Saved[$n] = [Environment]::GetEnvironmentVariable($n) }
function Set-Env {
    param([string]$Name, [string]$Value)
    if ($Value) { Set-Item -LiteralPath ('Env:' + $Name) -Value $Value } else { Remove-Item -LiteralPath ('Env:' + $Name) -ErrorAction SilentlyContinue }
}
foreach ($n in @('VA_KB', 'VA_STATE', 'VA_HOME', 'CLAUDECODE', 'PYTHONUTF8', 'PYTHONIOENCODING')) { Set-Env $n '' }
$RealProfile = $env:USERPROFILE
$env:VA_QUIET = '1'

function Quote { param([string]$s) if ($s -match '[\s"]') { return '"' + $s + '"' } return $s }
function Invoke-Child {
    param([string]$File, [string[]]$ScriptArgs = @(), [int]$TimeoutSec = 300)
    $a = @('-NoProfile', '-ExecutionPolicy', 'Bypass', '-File', (Quote $File)) + @($ScriptArgs | ForEach-Object { Quote $_ })
    $so = Join-Path $Root ('child-' + [guid]::NewGuid().ToString('N').Substring(0, 6) + '.out')
    $se = $so + '.err'
    $p = Start-Process -FilePath $ShellExe -ArgumentList ($a -join ' ') -NoNewWindow -PassThru -RedirectStandardOutput $so -RedirectStandardError $se
    $null = $p.Handle
    $done = $p.WaitForExit($TimeoutSec * 1000)
    if (-not $done) { $null = Stop-ProcessTree $p.Id }
    $code = $null; if ($done) { $code = $p.ExitCode }
    [pscustomobject]@{ Code = $code; TimedOut = (-not $done); Out = (Read-Utf8 $so); Err = (Read-Utf8 $se) }
}
function Invoke-Va { param([string[]]$A, [int]$Sec = 600, [switch]$NoUtf8) if ($NoUtf8) { $pre = @('-I') } else { $pre = @('-X', 'utf8', '-I') }; Invoke-Native $VPy ($pre + @($Main) + $A) $Sec }
function Invoke-Test { param([string[]]$A, [int]$Sec = 300) Invoke-Native $VPy (@('-X', 'utf8', '-I') + $A) $Sec }
function Read-Text { param([string]$Path) if (Test-Path -LiteralPath $Path) { try { return (Read-Utf8 $Path) } catch { return '' } } return '' }
function Get-Tail {
    param([string]$Text, [int]$N = 4)
    $l = @($Text -split "`r?`n" | Where-Object { $_.Trim() })
    if ($l.Count -eq 0) { return '(비어 있음)' }
    $t = ($l[([Math]::Max(0, $l.Count - $N))..($l.Count - 1)] -join ' / ')
    if ($t.Length -gt 500) { $t = $t.Substring($t.Length - 500) }
    return $t
}
# 줄 꼴(통과 | …)로 찍는 파이썬 시험을 돌려 그 줄을 결과에 더한다
function Add-PyLines {
    param([string]$Name, $R)
    $n = 0
    foreach ($l in @(([string]$R.Out) -split "`r?`n")) { if ($l -match '^(통과|실패|못 봄) \| ') { Add-Line (($l -replace '\s+', ' ').Trim()); $n++ } }
    if ($n -eq 0 -or ($R.Code -ne 0 -and -not (([string]$R.Out) -match '(?m)^실패 \| '))) {
        Add-Line ('실패 | ' + $Name + ' | 끝 코드 ' + $R.Code + ' ' + (Get-Tail ($R.Out + $R.Err)))
    }
}
# 본보기 녹음(45초)을 가짜 드라이브의 폰 폴더에 오래된 파일처럼 둔다
function Put-Sample {
    param([string]$Name = $SampleName)
    $to = Join-Path (Join-Path $Drive 'voice-inbox\memo') $Name
    New-Item -ItemType Directory -Path (Split-Path -Parent $to) -Force | Out-Null
    Copy-Item -LiteralPath $Sample -Destination $to -Force
    (Get-Item -LiteralPath $to).LastWriteTime = (Get-Date).AddMinutes(-10)
}
function Set-KbSettings { param([string]$Json) Write-Utf8 (Join-Path $KbDir 'settings.json') $Json }
function Count-Records { @(Get-ChildItem -LiteralPath (Join-Path $KbDir '.va\records') -Filter '*.json' -ErrorAction SilentlyContinue).Count }
function Get-TaskOrNull { param([string]$n) Get-ScheduledTask -TaskPath $TaskPath -TaskName $n -ErrorAction SilentlyContinue }

try {
    # ── 소스 ────────────────────────────────────────────────────────────
    if ($DoMain) {
        Check '소스: .ps1 은 BOM 있는 UTF-8, 이 셸에서 문법 오류 없음' {
            $ps = @(Get-ChildItem -LiteralPath $Src -Recurse -Filter '*.ps1' | ForEach-Object { $_.FullName })
            $bad = @(Get-NoBomFile $ps)
            foreach ($f in $ps) { $e = $null; $t = $null; $null = [System.Management.Automation.Language.Parser]::ParseFile($f, [ref]$t, [ref]$e); if ($e.Count) { $bad += ($f + ' ' + $e[0].Message) } }
            if ($bad.Count -eq 0) { Pass ($ps.Count.ToString() + '개') } else { Fail ($bad -join ' ; ') }
        }
        Check '소스: 공용 틀이 키트 win-common 과 같은 함수를 가짐' {
            $need = @('Initialize-Encoding', 'Invoke-Native', 'Enter-Lock', 'Remove-UserTask', 'Find-Claude', 'Get-NoBomFile')
            $miss = @($need | Where-Object { -not (Get-Command $_ -CommandType Function -ErrorAction SilentlyContinue) })
            if ($miss.Count) { Fail ($miss -join ', ') } else { Pass }
        }
    }

    # ── 준비(setup) ─────────────────────────────────────────────────────
    $wh = $(if ($DoModel) { 'turbo,q8,q5' } else { 'tiny' })
    if ($Part -eq 'all') { $wh = 'turbo,q8,q5,tiny' }
    $setupArgs = @('-AgentDir', $AgentDir, '-Whisper', $wh, '-Cache', $Cache)
    # 러너의 파이썬은 C:\hostedtoolcache 에 있어(누구나 바꿀 수 있는 자리) 그냥은 거절된다 → 그 자리를 직접 준다
    $pyArgs = @()
    foreach ($v in @('-3.13', '-3.14', '-3.12')) {
        $r = Invoke-Native 'py' @($v, '-I', '-X', 'utf8', (Join-Path $Src 'win\pycheck.py')) 60
        if ($r.Code -eq 0) {
            $exe = ([string]$r.Out).Trim(); $o = Find-OpenProgram $exe
            Write-Output ('  파이썬 ' + $exe + $(if ($o) { ', 남이 바꿀 수 있는 자리: ' + $o } else { '' }))
            if ($o) { $pyArgs = @('-Python', $exe); $setupArgs += $pyArgs }
            break
        }
    }
    if ($DoMain) {
        Check '준비 미리보기(-n): 아무것도 바꾸지 않음' {
            $r = Invoke-Child (Join-Path $Src 'win\setup.ps1') ($setupArgs + @('-n')) 120
            if ($r.Code -ne 0) { Fail ('끝 코드 ' + $r.Code + ' ' + (Get-Tail ($r.Out + $r.Err))) }
            elseif (Test-Path -LiteralPath $AgentDir) { Fail '설치 폴더가 생김' }
            elseif ($r.Out -notmatch '미리보기였으므로' -or $r.Out -notmatch 'whisper-bin') { Fail (Get-Tail $r.Out) }
            else { Pass (Get-Tail $r.Out 1) }
        }
        if ($pyArgs.Count -gt 0) {
            Check '권한: 남이 바꿀 수 있는 파이썬뿐이면 까는 법을 안내하고 멈춤' {
                $r = Invoke-Child (Join-Path $Src 'win\setup.ps1') @('-AgentDir', $AgentDir, '-Whisper', 'tiny', '-Cache', $Cache, '-n') 120
                if ($r.Code -eq 1 -and $r.Out -match '바꿀 수 있는 자리에 있어 쓰지 않음' -and $r.Out -match 'scope user' -and -not (Test-Path -LiteralPath $AgentDir)) { Pass } else { Fail ('끝 코드 ' + $r.Code + ' ' + (Get-Tail ($r.Out + $r.Err))) }
            }
        }
        Check '권한: 남이 바꿀 수 있는 폴더 아래면 준비 · 설치를 하지 않음' {
            $null = New-Item -ItemType Directory -Path (Join-Path $Open 'sub') -Force
            $null = & icacls.exe $Open /grant '*S-1-5-11:(OI)(CI)M' 2>&1
            $bad = Join-Path $Open 'sub\voice-archive'
            $r = Invoke-Child (Join-Path $Src 'win\setup.ps1') @('-AgentDir', $bad, '-Whisper', 'tiny', '-Cache', $Cache) 120
            $i = Invoke-Child (Join-Path $Src 'install.ps1') @('-AgentDir', $bad) 120
            if ($r.Code -eq 1 -and $r.Out -match '다른 사용자가 바꿀 수 있는 폴더' -and $i.Code -eq 1 -and $i.Out -match '다른 사용자가 바꿀 수 있는 폴더' -and -not (Test-Path -LiteralPath (Join-Path $bad 'venv'))) { Pass } else { Fail ('준비 ' + $r.Code + ' 설치 ' + $i.Code + ' ' + (Get-Tail ($r.Out + $r.Err + $i.Out + $i.Err))) }
        }
        Check '권한: 남이 볼 수 있는 폴더는 본인 · SYSTEM · 관리자만 남김(안에 있던 파일까지)' {
            $was = @(Get-Strangers $Open).Count
            $f = Join-Path $Open 'sub\기록.txt'; Write-Utf8 $f 'x'
            $null = & icacls.exe $f /grant '*S-1-1-0:R' 2>&1
            $did = Protect-Folder $Open; $again = Protect-Folder $Open
            $left = @(Get-Strangers $Open) + @(Get-Strangers (Join-Path $Open 'sub')) + @(Get-Strangers $f)
            if ($was -ge 1 -and $did -and -not $again -and $left.Count -eq 0 -and (Read-Utf8 $f) -eq 'x') { Pass ('좁히기 전 ' + $was + '곳') } else { Fail ('전 ' + $was + ' 함 ' + $did + ' 다시 ' + $again + ' 남음 ' + ($left -join ',')) }
        }
        Check '권한: 안쪽에 남이 만든 것이 있으면 멈추고, 다시 실행해도 멈춤' {
            $f = Join-Path $Open 'sub\기록.txt'
            $null = & icacls.exe $f /setowner '*S-1-5-20' 2>&1
            $got = @()
            foreach ($i in @(1, 2)) { try { $null = Protect-Folder $Open; $got += '통과' } catch { $got += $(if ($_.Exception.Message -match '다른 사용자가 만든 것') { '멈춤' } else { $_.Exception.Message }) } }
            $null = & icacls.exe $f /setowner ('*' + $MySid) 2>&1
            $ok = Protect-Folder $Open
            if (($got -join ',') -eq '멈춤,멈춤' -and -not $ok) { Pass } else { Fail (($got -join ',') + ' 되돌린 뒤 ' + $ok) }
        }
        Check '권한: 남이 바꿀 수 있는 자리의 파이썬을 알아봄' {
            $d = Join-Path $Open 'py'; $null = New-Item -ItemType Directory -Path (Join-Path $d 'Lib') -Force
            $exe = Join-Path $d 'python.exe'; Write-Utf8 $exe 'x'
            $a = Find-OpenProgram $exe
            $null = & icacls.exe (Join-Path $d 'Lib') /grant '*S-1-5-11:(OI)(CI)M' 2>&1
            $b = Find-OpenProgram $exe
            if (-not $a -and $b -match 'Lib') { Pass } else { Fail ($a + ' / ' + $b) }
        }
        Check '설치를 준비 없이 하면 안내하고 멈춤' {
            $r = Invoke-Child (Join-Path $Src 'install.ps1') @('-AgentDir', $AgentDir, '-Kb', $KbDir) 120
            if ($r.Code -eq 1 -and $r.Out -match 'win\\setup\.ps1' -and -not (Get-TaskOrNull 'process')) { Pass } else { Fail ('끝 코드 ' + $r.Code + ' ' + (Get-Tail ($r.Out + $r.Err))) }
        }
    }
    Check '준비: 파이썬 · 실행 파일 · 모델 받기' {
        $r = Invoke-Child (Join-Path $Src 'win\setup.ps1') $setupArgs 2400
        if ($r.Code -eq 0 -and $r.Out -match '\[setup\] 완료') { Pass (Get-Tail $r.Out 3) } else { Fail ('끝 코드 ' + $r.Code + ' ' + (Get-Tail ($r.Out + $r.Err) 6)) }
    }
    if (-not (Test-Path -LiteralPath $VPy)) { throw '준비가 안 돼 나머지를 볼 수 없음' }
    if ($DoMain) {
        Check '준비를 다시 하면 있는 것은 건너뜀' {
            $sw = [System.Diagnostics.Stopwatch]::StartNew()
            $r = Invoke-Child (Join-Path $Src 'win\setup.ps1') $setupArgs 600
            if ($r.Code -eq 0 -and $r.Out -notmatch '받음|받는 중' -and $r.Out -match 'whisper: 있음') { Pass ([int]$sw.Elapsed.TotalSeconds).ToString() + '초' } else { Fail (Get-Tail ($r.Out + $r.Err) 6) }
        }
        Check '준비: SHA-256 이 다른 파일은 쓰지 않고 멈춤' {
            $bin2 = Join-Path $Root 'setup2'; $c2 = Join-Path $Root 'cache2'
            New-Item -ItemType Directory -Path $c2 -Force | Out-Null
            # 받아 둔 조각(.part)이 엉뚱한 내용이면: 이어 받기가 되더라도 SHA 가 달라 멈춰야 한다
            $t = (Read-Utf8 (Join-Path $Src 'win\setup.ps1')) -replace '6ba69e3482d7826214f90a6a9c84ca07782aec1e1d0c6a7c30c994fd5d816ccb', ('0' * 64)
            $wd = Join-Path $Root 'win-bad'; Copy-Item -LiteralPath (Join-Path $Src 'win') -Destination $wd -Recurse
            [System.IO.File]::WriteAllText((Join-Path $wd 'setup.ps1'), $t, (New-Object System.Text.UTF8Encoding($true)))
            $r = Invoke-Child (Join-Path $wd 'setup.ps1') (@('-AgentDir', $bin2, '-Whisper', 'tiny', '-Cache', $c2) + $pyArgs) 600
            $bad = Test-Path -LiteralPath (Join-Path $c2 'whisper-bin-x64.zip.bad')
            if ($r.Code -eq 1 -and $r.Out -match 'SHA-256 이 달라서' -and $bad -and -not (Test-Path -LiteralPath (Join-Path $bin2 'bin\whisper-cli.exe'))) { Pass } else { Fail ('끝 코드 ' + $r.Code + ' ' + (Get-Tail ($r.Out + $r.Err))) }
            Remove-Item -LiteralPath $bin2 -Recurse -Force -ErrorAction SilentlyContinue
        }
        Check '받아쓰기 실행 파일이 옆에 둔 C++ 런타임을 씀(새 윈도우에는 없을 수 있음)' {
            $wav = Join-Path $Root 'rt.wav'
            $null = Invoke-Native (Join-Path $AgentDir 'bin\ffmpeg.exe') @('-nostdin', '-y', '-v', 'error', '-i', $Sample, '-ar', '16000', '-ac', '1', $wav) 60
            $model = Join-Path $AgentDir 'models\ggml-tiny.bin'
            # 한글 · 빈칸 경로를 바로 준 것(이 러너의 글자표는 영문)과 8.3 짧은 이름으로 준 것
            $d = Invoke-Native (Join-Path $AgentDir 'bin\whisper-cli.exe') @('-m', $model, '-f', $wav, '-l', 'ko', '-d', '1000') 60
            $direct = '한글 경로 바로 주기 끝 코드 ' + $d.Code
            $fso = New-Object -ComObject Scripting.FileSystemObject
            $so = Join-Path $Root 'rt.out'
            $p = Start-Process -FilePath (Join-Path $AgentDir 'bin\whisper-cli.exe') -ArgumentList ('-m "' + $fso.GetFile($model).ShortPath + '" -f "' + $fso.GetFile($wav).ShortPath + '" -l ko') -NoNewWindow -PassThru -RedirectStandardOutput $so -RedirectStandardError ($so + '.err')
            $null = $p.Handle
            $mods = @()
            for ($i = 0; $i -lt 40 -and -not $p.HasExited; $i++) {
                Start-Sleep -Milliseconds 100
                try { $p.Refresh(); $mods = @($p.Modules | Where-Object { $_.ModuleName -match '^(msvcp140|vcomp140|vcruntime140|ggml-cpu-.*)\.dll$' } | ForEach-Object { $_.FileName }); if ($mods.Count -ge 4) { break } } catch { }
            }
            $null = $p.WaitForExit(180000)
            $out = @($mods | Where-Object { $_ -notlike '*\voice-archive\bin\*' })
            if ($mods.Count -ge 4 -and $out.Count -eq 0 -and $p.ExitCode -eq 0) { Pass ($direct + ', ' + (@($mods | ForEach-Object { Split-Path -Leaf $_ }) -join ' ')) } else { Fail ($direct + ', 불러온 것: ' + ($mods -join ' ') + ' ' + (Get-Tail (Read-Text ($so + '.err')) 2)) }
        }
    }

    # ── 설치 ────────────────────────────────────────────────────────────
    if ($DoMain) {
        $env:APPDATA = $AppDataFake        # 데스크톱 설정 · 바로가기 시험이 러너의 진짜 설정을 건드리지 않게(설정 파일만, 시작 메뉴는 진짜 자리)
        $DeskCfg = Join-Path $AppDataFake 'Claude\claude_desktop_config.json'
        New-Item -ItemType Directory -Path (Split-Path -Parent $DeskCfg) -Force | Out-Null
        Write-Utf8 $DeskCfg '{"mcpServers": {"other": {"command": "x", "args": ["비밀 값"]}}, "globalShortcut": ""}'
        Check '설치 미리보기(-n): 아무것도 바꾸지 않음' {
            $r = Invoke-Child (Join-Path $Src 'install.ps1') @('-n', '-Desktop', '-AgentDir', $AgentDir, '-Kb', $KbDir) 120
            $same = (Read-Utf8 $DeskCfg) -notmatch 'work-assistant'
            if ($r.Code -eq 0 -and $same -and -not (Test-Path -LiteralPath $Main) -and -not (Get-TaskOrNull 'process') -and $r.Out -match '복사 예정: tools\\va_win\.py') { Pass } else { Fail ('끝 코드 ' + $r.Code + ' ' + (Get-Tail ($r.Out + $r.Err))) }
        }
    }
    Check '설치: 파일 · 작업 5개 · 바로가기 · 설정' {
        $a = @('-AgentDir', $AgentDir, '-Kb', $KbDir); if ($DoMain) { $a += '-Desktop' }
        $r = Invoke-Child (Join-Path $Src 'install.ps1') $a 300
        $why = @()
        if ($r.Code -ne 0) { $why += ('끝 코드 ' + $r.Code) }
        foreach ($n in $TaskNames) {
            $t = Get-TaskOrNull $n
            if (-not $t) { $why += ('작업 없음 ' + $n); continue }
            $act = @($t.Actions)[0]
            if ($act.Execute -notlike '*\venv\Scripts\pythonw.exe' -or $act.Arguments -notlike ('*va_win.py" ' + $n)) { $why += ($n + ' ' + $act.Execute + ' ' + $act.Arguments) }
            if ($t.Principal.RunLevel -ne 'Limited') { $why += ($n + ' 권한 ' + $t.Principal.RunLevel) }
        }
        $rep = (Get-TaskOrNull 'process').Triggers[0].Repetition
        if ($rep.Interval -ne 'PT1M' -or $rep.Duration) { $why += ('1분 되풀이 ' + $rep.Interval + ' / ' + $rep.Duration) }
        foreach ($f in @('tools\va\web.html', 'prompts', 'kb-template', 'win\notify.ps1', 'win.json', 'win\README.md')) { if (-not (Test-Path -LiteralPath (Join-Path $AgentDir $f))) { $why += ('없음 ' + $f) } }
        foreach ($f in @('CLAUDE.md', '.claude', 'install.sh', 'run.sh', 'test', 'launchd', 'app')) { if (Test-Path -LiteralPath (Join-Path $AgentDir $f)) { $why += ('있으면 안 됨 ' + $f) } }
        $lnk = Join-Path ([Environment]::GetFolderPath('Programs')) '업무 비서.lnk'
        if (-not (Test-Path -LiteralPath $lnk)) { $why += '바로가기 없음' }
        elseif (-not [System.Text.Encoding]::Unicode.GetString([System.IO.File]::ReadAllBytes($lnk)).Contains('voice-archive') -and -not [System.Text.Encoding]::Unicode.GetString([System.IO.File]::ReadAllBytes($lnk), 1, [System.IO.File]::ReadAllBytes($lnk).Length - 1).Contains('voice-archive')) { $why += '바로가기가 설치 폴더를 가리키지 않음' }
        if (-not (Test-Path -LiteralPath (Join-Path $KbDir 'settings.json'))) { $why += 'settings.json 없음' }
        if ((Read-Text (Join-Path $AgentDir 'win.json')) -notmatch '기록 저장소') { $why += 'win.json 저장소 값' }
        foreach ($d in @($AgentDir, $St, $KbDir)) { $x = @(Get-Strangers $d); if ($x.Count) { $why += ('남의 권한 ' + $d + ' ' + ($x -join ',')) } }
        if ($why.Count) { Fail (($why -join ' ; ') + ' | ' + (Get-Tail ($r.Out + $r.Err))) } else { Pass (Get-Tail $r.Out 2) }
    }
    if ($DoMain) {
        Check 'Claude 데스크톱 연결: 다른 연결은 그대로, 사본을 남김' {
            $d = (Read-Utf8 $DeskCfg) | ConvertFrom-Json
            $w = $d.mcpServers.'work-assistant'
            if ($w.command -like '*\venv\Scripts\python.exe' -and $w.args[3] -like '*mcp_server.py' -and $d.mcpServers.other.args[0] -eq '비밀 값' -and (Test-Path -LiteralPath ($DeskCfg + '.bak'))) { Pass } else { Fail (Read-Utf8 $DeskCfg) }
        }
        Check '화면(app 작업)이 떠 있음' {
            $info = Join-Path $St 'app.json'; $got = $null
            for ($i = 0; $i -lt 60 -and -not $got; $i++) {
                Start-Sleep -Milliseconds 500
                if (Test-Path -LiteralPath $info) { try { $j = Read-Utf8 $info | ConvertFrom-Json; $got = (Invoke-WebRequest -Uri ('http://' + $j.host + ':' + $j.port + '/') -UseBasicParsing -TimeoutSec 5).StatusCode } catch { } }
            }
            $state = (Get-TaskOrNull 'app').State
            $own = @(Get-NetTCPConnection -LocalPort $j.port -State Listen -ErrorAction SilentlyContinue | ForEach-Object { $_.LocalAddress } | Select-Object -Unique)
            if ($got -eq 200 -and [string]$state -eq 'Running' -and ($own -join ',') -eq $j.host -and $j.host -match '^127\.') { Pass ('이 PC 에서만(' + ($own -join ',') + ':' + $j.port + ')') } else { Fail ('응답 ' + $got + ' 작업 ' + $state + ' 주소 ' + ($own -join ',') + ' ' + (Get-Tail (Read-Text (Join-Path $St 'app.log')))) }
        }
        Check '화면: 토큰 없이는 값을 주지 않음' {
            $j = Read-Utf8 (Join-Path $St 'app.json') | ConvertFrom-Json
            $code = 0
            try { $code = (Invoke-WebRequest -Uri ('http://' + $j.host + ':' + $j.port + '/api/state') -UseBasicParsing -TimeoutSec 5).StatusCode } catch { $code = [int]$_.Exception.Response.StatusCode }
            if ($code -eq 401 -or $code -eq 403) { Pass ([string]$code) } else { Fail ([string]$code) }
        }
        Check '예약 작업: 드라이브 로그인 전에는 하루 한 줄만 남기고 쉼' {
            $null = Start-UserTaskAndWait -TaskPath $TaskPath -Name 'process' -TimeoutSec 120
            $r = Start-UserTaskAndWait -TaskPath $TaskPath -Name 'process' -TimeoutSec 120
            $n = @((Read-Text $RunLog) -split "`r?`n" | Where-Object { $_ -match "원격 'gdrive' 없음" }).Count
            if ($r.Done -and $r.Result -eq 0 -and $n -eq 1) { Pass ('걸린 시간 ' + $r.Sec + '초') } else { Fail ('끝남 ' + $r.Done + ' 결과 ' + $r.Result + ' 줄 ' + $n + ' ' + (Get-Tail (Read-Text $RunLog))) }
        }
    }

    # ── 한 번 돌리기 ────────────────────────────────────────────────────
    $env:RCLONE_CONFIG = $ConfFile; $env:VA_CLAUDE = $FakePyFile; $env:VA_FAKE_DIR = $Fake
    if ($DoMain) {
        foreach ($n in $UserEnv) { [Environment]::SetEnvironmentVariable($n, [Environment]::GetEnvironmentVariable($n), 'User') }
        Set-KbSettings '{"long_engine": "whisper", "whisper_model": "ggml-tiny.bin", "minutes_min_sec": 30, "flow_emb": false, "history": []}'
        Put-Sample
        Check '한 번 돌리기: 예약 작업(process)이 녹음 하나를 받아 정리까지' {
            $r = Start-UserTaskAndWait -TaskPath $TaskPath -Name 'process' -TimeoutSec 900
            for ($i = 0; $i -lt 300 -and (Count-Records) -eq 0; $i++) { Start-Sleep -Seconds 1; if ((Read-Text $RunLog) -match '연속 멈춤|실행 실패') { break } }
            for ($i = 0; $i -lt 120 -and (Test-Path -LiteralPath (Join-Path $St 'running.json')); $i++) { Start-Sleep -Seconds 1 }
            if ((Count-Records) -eq 1) { Pass ('작업 결과 ' + $r.Result + ', ' + (Get-Tail (Read-Text $RunLog) 3)) } else { Fail ('작업 결과 ' + $r.Result + ', ' + (Get-Tail (Read-Text $RunLog) 8)) }
        }
        $null = Disable-ScheduledTask -TaskPath $TaskPath -TaskName 'process' -ErrorAction SilentlyContinue     # 아래부터는 손으로 돌리므로 1분 작업이 끼어들지 않게
        for ($i = 0; $i -lt 60 -and [string](Get-TaskOrNull 'process').State -eq 'Running'; $i++) { Start-Sleep -Seconds 1 }
        Add-PyLines '처리 결과' (Invoke-Test @((Join-Path $Here 'pipe_check.py'), $KbDir, $St, $Fake, $Drive, '한 번 돌리기'))

        Check '같은 녹음을 다시 올리면 새 기록을 만들지 않음' {
            Put-Sample
            $r = Invoke-Va @('process')
            $dup = @(Get-ChildItem -LiteralPath (Join-Path $KbDir 'inbox\duplicates') -ErrorAction SilentlyContinue).Count
            if ($r.Code -eq 0 -and (Count-Records) -eq 1 -and $dup -eq 1) { Pass } else { Fail ('끝 코드 ' + $r.Code + ' 기록 ' + (Count-Records) + ' 중복 ' + $dup + ' ' + (Get-Tail (Read-Text $RunLog))) }
        }
        Check '처리 중이면: 겹쳐 돌지 않고, 설치도 멈춤' {
            $h = Enter-Lock (Join-Path $St 'run.lock') 5
            try {
                Put-Sample '회의 협력사 261106_100000.m4a'
                $r = Invoke-Va @('process') 60
                $i2 = Invoke-Child (Join-Path $Src 'install.ps1') @('-AgentDir', $AgentDir) 120
                $still = Test-Path -LiteralPath (Join-Path $Drive 'voice-inbox\memo\회의 협력사 261106_100000.m4a')
                if ($r.Code -eq 0 -and $still -and $i2.Code -eq 1 -and $i2.Out -match '녹음 처리 중') { Pass } else { Fail ('처리 ' + $r.Code + ' 남음 ' + $still + ' 설치 ' + $i2.Code + ' ' + (Get-Tail ($i2.Out + $i2.Err))) }
            } finally { Exit-Lock $h }
        }
        Check '글자표가 다른 PC(PYTHONUTF8=0, cp949)와 npm claude.cmd 로도 정리됨' {
            $env:PYTHONUTF8 = '0'; $env:PYTHONIOENCODING = 'cp949'; $env:VA_FAKE_PY = $VPy; $env:VA_CLAUDE = (Join-Path $Here 'fake-claude.cmd')
            try { $r = Invoke-Va @('process') 900 -NoUtf8 }
            finally { Set-Env 'PYTHONUTF8' ''; Set-Env 'PYTHONIOENCODING' ''; $env:VA_CLAUDE = $FakePyFile }
            $md = @(Get-ChildItem -LiteralPath (Join-Path $KbDir 'records') -Recurse -Filter '2026-11-06*.md' -ErrorAction SilentlyContinue)
            $ok = ($md.Count -eq 1 -and (Read-Utf8 $md[0].FullName) -match '연동은 API 방식')
            if ($r.Code -eq 0 -and (Count-Records) -eq 2 -and $ok) { Pass } else { Fail ('끝 코드 ' + $r.Code + ' 기록 ' + (Count-Records) + ' ' + (Get-Tail ((Read-Text $RunLog) + $r.Out + $r.Err) 6)) }
        }
        Check 'claude 가 없으면: 녹음은 잃지 않고 실패로 기록' {
            Put-Sample '회의 협력사 261107_100000.m4a'
            $env:VA_CLAUDE = Join-Path $Root 'no\claude.exe'
            try { $r = Invoke-Va @('process') 900 } finally { $env:VA_CLAUDE = $FakePyFile }
            $hit = @(Get-ChildItem -LiteralPath $KbDir -Recurse -Force -Filter '회의 협력사 261107_100000.m4a' -ErrorAction SilentlyContinue)
            if ($hit.Count -ge 1 -and (Count-Records) -eq 2) { Pass ($hit[0].DirectoryName.Substring($KbDir.Length) + ' ' + (Get-Tail (Read-Text $RunLog) 1)) } else { Fail ('남은 파일 ' + $hit.Count + ' 기록 ' + (Count-Records) + ' ' + (Get-Tail (Read-Text $RunLog) 6)) }
        }
        Check '스테레오 통화(채널로 화자 구분, 합성 목소리 없는 PC)도 정리됨' {
            $call = Join-Path $Drive 'voice-inbox\call\통화 녹음 홍길동_261108_110005.m4a'
            New-Item -ItemType Directory -Path (Split-Path -Parent $call) -Force | Out-Null
            $ff = Invoke-Native (Join-Path $AgentDir 'bin\ffmpeg.exe') @('-nostdin', '-y', '-v', 'error', '-i', $Sample, '-filter_complex', '[0:a]asplit[a][b];[a]volume=0:enable=gte(t\,22)[l];[b]volume=0:enable=lt(t\,22)[r];[l][r]join=inputs=2:channel_layout=stereo[o]', '-map', '[o]', $call) 60
            (Get-Item -LiteralPath $call).LastWriteTime = (Get-Date).AddMinutes(-10)
            $at = (Read-Text $RunLog).Length
            $r = Invoke-Va @('process') 900
            $new = (Read-Text $RunLog).Substring($at)
            $rec = @(Get-ChildItem -LiteralPath (Join-Path $KbDir '.va\records') -Filter '2026-11-08*.json' -ErrorAction SilentlyContinue)
            $j = $null; if ($rec.Count) { $j = (Read-Utf8 $rec[0].FullName) | ConvertFrom-Json }
            if ($r.Code -eq 0 -and $rec.Count -eq 1 -and $j.diar -eq 'channel' -and $new -notmatch 'Traceback|실패') { Pass ($j.diar + ', ' + (Get-Tail $new 2)) } else { Fail ('ffmpeg ' + $ff.Code + ' ' + (Get-Tail $ff.Err 1) + ' 끝 코드 ' + $r.Code + ' 기록 ' + $rec.Count + ' ' + $j.diar + ' ' + (Get-Tail ($new + $r.Out + $r.Err) 8)) }
        }
        foreach ($n in @('nightly', 'morning', 'weekly')) {
            Check ('예약 작업: ' + $n) {
                $before = (Read-Text $RunLog).Length
                $r = Start-UserTaskAndWait -TaskPath $TaskPath -Name $n -TimeoutSec 600
                $new = (Read-Text $RunLog); if ($new.Length -ge $before) { $new = $new.Substring($before) }
                $made = ($n -ne 'weekly') -or (@(Get-ChildItem -LiteralPath (Join-Path $AgentDir 'reports') -Filter '*.md' -ErrorAction SilentlyContinue).Count -ge 1)     # 주간 점검은 기록 줄 없이 보고서 파일만 남긴다
                if ($r.Done -and $r.Result -eq 0 -and $new -notmatch 'Traceback|실행 실패' -and $made -and ($n -eq 'weekly' -or $new.Trim())) { Pass (Get-Tail $new 1) } else { Fail ('끝남 ' + $r.Done + ' 결과 ' + $r.Result + ' ' + (Get-Tail $new 8)) }
            }
        }
        Check '아침 할 일 리포트가 나옴' {
            $f = @(Get-ChildItem -LiteralPath (Join-Path $KbDir 'todo\리포트') -Filter '*.md' -ErrorAction SilentlyContinue)
            if ($f.Count -ge 1 -and (Read-Utf8 $f[0].FullName) -match '연동 문서 초안 보내기') { Pass $f[0].Name } else { Fail (Get-Tail (Read-Text $RunLog) 4) }
        }
        Check 'run.ps1 로 손으로 다시 정리(reprocess)' {
            $id = @(Get-ChildItem -LiteralPath (Join-Path $KbDir '.va\records') -Filter '2026-11-06*.json')[0].BaseName
            $r = Invoke-Child (Join-Path $AgentDir 'run.ps1') @('reprocess', $id) 900
            if ($r.Code -eq 0 -and (Count-Records) -ge 2 -and (Test-Path -LiteralPath (Join-Path $KbDir ('.va\records\' + $id + '.json')))) { Pass $id } else { Fail ('끝 코드 ' + $r.Code + ' ' + (Get-Tail ($r.Out + $r.Err + (Read-Text $RunLog)) 6)) }
        }
        Check '회의록 공유 파일(share)' {
            $id = @(Get-ChildItem -LiteralPath (Join-Path $KbDir '.va\records') -Filter '2026-11-05*.json')[0].BaseName
            $r = Invoke-Child (Join-Path $AgentDir 'run.ps1') @('share', $id) 300
            $h = @(Get-ChildItem -LiteralPath (Join-Path $KbDir 'share') -Filter '*.html' -ErrorAction SilentlyContinue)
            if ($r.Code -eq 0 -and $h.Count -ge 1 -and (Read-Utf8 $h[0].FullName) -match 'vd-doc') { Pass $h[0].Name } else { Fail ('끝 코드 ' + $r.Code + ' ' + (Get-Tail ($r.Out + $r.Err))) }
        }
        Check '알림(토스트) 띄우기' {
            $env:VA_NOTE_TITLE = '업무 비서 "시험"'; $env:VA_NOTE_TEXT = '-새 기록 1건: 협력사 <연동> 회의'
            $r = Invoke-Native 'powershell.exe' @('-NoProfile', '-NonInteractive', '-ExecutionPolicy', 'Bypass', '-File', (Join-Path $AgentDir 'win\notify.ps1')) 60
            Set-Env 'VA_NOTE_TITLE' ''; Set-Env 'VA_NOTE_TEXT' ''
            if ($r.Code -eq 0) { Pass '띄움(실제로 보이는지는 사람이 확인)' } else { Skip ('이 러너에서 못 띄움: ' + (Get-Tail $r.Err 1)) }
        }

        # ── 맥 앱이 하던 일(화면) ───────────────────────────────────────
        $null = Stop-ScheduledTask -TaskPath $TaskPath -TaskName 'app' -ErrorAction SilentlyContinue
        $null = Invoke-Va @('stop-app') 60
        $env:VA_TEST_ROOT = $AgentDir; $env:VA_HOME = $AgentDir; $env:VA_KB = $KbDir; $env:VA_STATE = $St
        Add-PyLines '화면' (Invoke-Test @((Join-Path $Here 'web_check.py')) 600)
        foreach ($n in @('VA_TEST_ROOT', 'VA_HOME', 'VA_KB', 'VA_STATE')) { Set-Env $n '' }

        # ── 실행기 · 할 일 읽기 ─────────────────────────────────────────
        $env:VA_TEST_ROOT = $AgentDir; $env:VA_HOME = $AgentDir
        Add-PyLines '실행기' (Invoke-Test @((Join-Path $Here 'job_check.py'), (Join-Path $Root '실행기 시험')) 300)
        foreach ($n in @('VA_TEST_ROOT', 'VA_HOME')) { Set-Env $n '' }

        # ── Claude 데스크톱 연결 ────────────────────────────────────────
        foreach ($mode in @('보통', 'cp949')) {
            Check ('Claude 데스크톱 연결로 묻기(' + $mode + ')') {
                $in = Join-Path $Root 'mcp.in'
                Write-Utf8 $in ('{"jsonrpc":"2.0","id":1,"method":"initialize","params":{"protocolVersion":"2025-06-18","capabilities":{},"clientInfo":{"name":"t","version":"1"}}}' + "`n" + '{"jsonrpc":"2.0","method":"notifications/initialized"}' + "`n" + '{"jsonrpc":"2.0","id":2,"method":"tools/list"}' + "`n" + '{"jsonrpc":"2.0","id":3,"method":"tools/call","params":{"name":"search","arguments":{"query":"협력사"}}}' + "`n")
                if ($mode -eq 'cp949') { $env:PYTHONUTF8 = '0'; $env:PYTHONIOENCODING = 'cp949'; $pre = @('-I') } else { $pre = @('-X', 'utf8', '-I') }
                try { $r = Invoke-Native $VPy ($pre + @((Join-Path $AgentDir 'tools\mcp_server.py'))) 60 -StdinFile $in } finally { Set-Env 'PYTHONUTF8' ''; Set-Env 'PYTHONIOENCODING' '' }
                $ls = @(([string]$r.Out) -split "`r?`n" | Where-Object { $_.Trim() })
                $names = ''; $found = ''
                foreach ($l in $ls) { $o = $l | ConvertFrom-Json; if ($o.id -eq 2) { $names = (@($o.result.tools | ForEach-Object { $_.name }) -join ',') }; if ($o.id -eq 3) { $found = [string]$o.result.content[0].text } }
                if ($names -and $found -match '협력사 연동 회의') { Pass $names } else { Fail ('도구 ' + $names + ' 답 ' + (Get-Tail $found 2) + ' ' + (Get-Tail $r.Err 2)) }
            }
        }

        # ── 갱신 · 지우기 ───────────────────────────────────────────────
        Check '다시 설치(갱신): 바뀐 파일만 덮고 옛 파일은 남겨 둠, 저장소 · 설정은 그대로' {
            $p = Join-Path $AgentDir 'prompts'; $one = @(Get-ChildItem -LiteralPath $p -File)[0].FullName
            Add-Utf8 $one "`n# 시험"
            $cfg = Read-Text (Join-Path $KbDir 'settings.json')
            $r = Invoke-Child (Join-Path $Src 'install.ps1') @('-AgentDir', $AgentDir) 300
            $bk = @(Get-ChildItem -LiteralPath (Join-Path $St 'backup') -Recurse -File -ErrorAction SilentlyContinue)
            $kb2 = (Read-Text (Join-Path $AgentDir 'win.json')) -match '기록 저장소'
            if ($r.Code -eq 0 -and $bk.Count -eq 1 -and $kb2 -and (Read-Text (Join-Path $KbDir 'settings.json')) -eq $cfg -and (Read-Text $one) -notmatch '# 시험') { Pass (Get-Tail $r.Out 1) } else { Fail ('끝 코드 ' + $r.Code + ' 사본 ' + $bk.Count + ' 저장소 ' + $kb2 + ' ' + (Get-Tail ($r.Out + $r.Err))) }
        }
        Check '화면을 쓰지 않기(state\no-app): app 작업 · 바로가기가 빠짐' {
            Write-Utf8 (Join-Path $St 'no-app') ''
            $r = Invoke-Child (Join-Path $Src 'install.ps1') @('-AgentDir', $AgentDir) 300
            $gone = -not (Get-TaskOrNull 'app') -and -not (Test-Path -LiteralPath (Join-Path ([Environment]::GetFolderPath('Programs')) '업무 비서.lnk'))
            Remove-Item -LiteralPath (Join-Path $St 'no-app') -Force
            $r2 = Invoke-Child (Join-Path $Src 'install.ps1') @('-AgentDir', $AgentDir) 300
            if ($r.Code -eq 0 -and $gone -and $r2.Code -eq 0 -and (Get-TaskOrNull 'app')) { Pass } else { Fail ('빠짐 ' + $gone + ' 끝 코드 ' + $r.Code + ' ' + $r2.Code + ' ' + (Get-Tail ($r.Out + $r2.Out + $r2.Err))) }
        }
        Check '지우기: 작업 · 바로가기 · 연결 · 화면이 빠지고 저장소는 남음' {
            $n0 = Count-Records
            $null = Disable-ScheduledTask -TaskPath $TaskPath -TaskName 'process' -ErrorAction SilentlyContinue
            $r = Invoke-Child (Join-Path $Src 'install.ps1') @('-Uninstall', '-AgentDir', $AgentDir) 180
            $left = @(Get-ScheduledTask -TaskPath $TaskPath -ErrorAction SilentlyContinue).Count
            Start-Sleep -Seconds 1
            $proc = @(Get-ProcessByCommandLine ([regex]::Escape('va_win.py') + '"? app')).Count
            $lnk = Test-Path -LiteralPath (Join-Path ([Environment]::GetFolderPath('Programs')) '업무 비서.lnk')
            $cfg = (Read-Utf8 $DeskCfg) | ConvertFrom-Json
            $deskOk = (-not $cfg.mcpServers.'work-assistant') -and $cfg.mcpServers.other.args[0] -eq '비밀 값'
            if ($r.Code -eq 0 -and $left -eq 0 -and $proc -eq 0 -and -not $lnk -and $deskOk -and (Count-Records) -eq $n0 -and (Test-Path -LiteralPath $Main)) { Pass } else { Fail ('끝 코드 ' + $r.Code + ' 작업 ' + $left + ' 프로세스 ' + $proc + ' 바로가기 ' + $lnk + ' 연결 ' + $deskOk + ' ' + (Get-Tail ($r.Out + $r.Err))) }
        }
        Check '지우기를 다시 해도 탈 없음' {
            $r = Invoke-Child (Join-Path $Src 'install.ps1') @('-Uninstall', '-AgentDir', $AgentDir) 180
            if ($r.Code -eq 0 -and $r.Out -match '등록돼 있지 않음') { Pass } else { Fail ('끝 코드 ' + $r.Code + ' ' + (Get-Tail ($r.Out + $r.Err))) }
        }
    }

    # ── 진짜 모델(model 묶음) ───────────────────────────────────────────
    if ($DoModel) {
        if (-not $DoMain) { foreach ($n in $TaskNames) { $null = Disable-ScheduledTask -TaskPath $TaskPath -TaskName $n -ErrorAction SilentlyContinue } }
        $null = Invoke-Va @('stop-app') 60
        if ($DoMain) { Remove-Item -LiteralPath $KbDir -Recurse -Force; New-Item -ItemType Directory -Path $KbDir -Force | Out-Null; Get-ChildItem -LiteralPath $Fake | Remove-Item -Force }
        Set-KbSettings '{"long_engine": "whisper", "minutes_min_sec": 30, "flow_emb": false, "history": []}'
        $speedFile = Join-Path $Cache 'speed.txt'
        if (Test-Path -LiteralPath $speedFile) {
            Check '속도' { Pass ('앞 셸에서 잰 값: ' + (Get-Tail (Read-Utf8 $speedFile) 8)) }
        } else {
            $env:VA_HOME = $AgentDir; $env:VA_KB = $KbDir; $env:VA_TEST_ROOT = $AgentDir
            $core = [string]$env:NUMBER_OF_PROCESSORS
            $script:Speed = ''
            Check '속도: 본보기 45초(모델별 30초 묶음 하나에 걸린 시간, 1시간으로 환산)' {
                $r = Invoke-Test @((Join-Path $Here 'speed.py'), (Join-Path $Root 'speed'), $Sample, '0.75', ('ggml-large-v3-turbo.bin@' + $core), ('ggml-large-v3-turbo-q8_0.bin@' + $core), ('ggml-large-v3-turbo-q5_0.bin@' + $core)) 1800
                $l = @(([string]$r.Out) -split "`r?`n" | Where-Object { $_ -match '^\{' })
                if ($r.Code -eq 0 -and $l.Count -ge 4) { Write-Utf8 $speedFile ($l -join "`n"); $script:Speed = $l; Pass (($l -join ' ') -replace '"', '') } else { Fail ('끝 코드 ' + $r.Code + ' ' + (Get-Tail ($r.Out + $r.Err) 6)) }
            }
            foreach ($l in @($script:Speed)) { Write-Output ('  속도 ' + $l) }
            foreach ($n in @('VA_HOME', 'VA_KB', 'VA_TEST_ROOT')) { Set-Env $n '' }
        }
        Put-Sample
        Check '진짜 모델로 한 번 돌리기(받아쓰기 · 화자 구분 · 회의록)' {
            $sw = [System.Diagnostics.Stopwatch]::StartNew()
            $r = Invoke-Va @('process') 1800
            if ($r.Code -eq 0 -and (Count-Records) -eq 1) { Pass ('45초 녹음 ' + [int]$sw.Elapsed.TotalSeconds + '초, ' + (Get-Tail (Read-Text $RunLog) 2)) } else { Fail ('끝 코드 ' + $r.Code + ' ' + (Get-Tail ((Read-Text $RunLog) + $r.Out + $r.Err) 8)) }
        }
        Add-PyLines '진짜 모델 결과' (Invoke-Test @((Join-Path $Here 'pipe_check.py'), $KbDir, $St, $Fake, $Drive, '진짜 모델', '40'))
        Check '지우기(model)' {
            $r = Invoke-Child (Join-Path $Src 'install.ps1') @('-Uninstall', '-AgentDir', $AgentDir) 180
            if ($r.Code -eq 0 -and @(Get-ScheduledTask -TaskPath $TaskPath -ErrorAction SilentlyContinue).Count -eq 0) { Pass } else { Fail (Get-Tail ($r.Out + $r.Err)) }
        }
    }
} catch {
    Add-Line ('실패 | 시험이 중간에 멈춤 | ' + $_.Exception.Message + ' (' + $_.InvocationInfo.ScriptLineNumber + '줄)')
} finally {
    foreach ($n in $TaskNames) { try { Stop-ScheduledTask -TaskPath $TaskPath -TaskName $n -ErrorAction SilentlyContinue; Unregister-ScheduledTask -TaskPath $TaskPath -TaskName $n -Confirm:$false -ErrorAction SilentlyContinue } catch { } }
    foreach ($p in @(Get-ProcessByCommandLine ([regex]::Escape('va_win.py')))) { $null = Stop-ProcessTree $p.ProcessId }
    foreach ($n in $UserEnv) { [Environment]::SetEnvironmentVariable($n, $null, 'User') }
    foreach ($n in $EnvNames) { Set-Env $n $Saved[$n] }
    try { Remove-Item -LiteralPath (Join-Path ([Environment]::GetFolderPath('Programs')) '업무 비서.lnk') -Force -ErrorAction SilentlyContinue } catch { }
    if ($OutDir) {
        New-Item -ItemType Directory -Path $OutDir -Force | Out-Null
        [System.IO.File]::WriteAllText((Join-Path $OutDir ('result-' + $Part + '.txt')), (($Results -join "`r`n") + "`r`n"), (New-Object System.Text.UTF8Encoding($true)))
        foreach ($f in @('run.log', 'app.log', 'timing.csv')) { if (Test-Path -LiteralPath (Join-Path $St $f)) { Copy-Item -LiteralPath (Join-Path $St $f) -Destination (Join-Path $OutDir $f) -Force } }
    }
    try { Set-Location -LiteralPath $env:SystemDrive\; Remove-Item -LiteralPath $Root -Recurse -Force -ErrorAction SilentlyContinue; Remove-Item -LiteralPath $Open -Recurse -Force -ErrorAction SilentlyContinue } catch { }
}

$p = @($Results | Where-Object { $_ -like '통과 |*' }).Count
$f = @($Results | Where-Object { $_ -like '실패 |*' }).Count
$s = @($Results | Where-Object { $_ -like '못 봄 |*' }).Count
Write-Output ('합계: 통과 ' + $p + ' · 실패 ' + $f + ' · 못 봄 ' + $s + ' (' + $ShellName + ')')
if ($f -gt 0 -or ($Part -eq 'model' -and $s -gt 0)) { exit 1 }
exit 0
