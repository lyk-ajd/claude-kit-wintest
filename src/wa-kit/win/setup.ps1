# 업무 비서(속 이름 voice-archive) 윈도우 실행 환경 준비. 맥 tools/setup.sh 자리. 여러 번 실행해도 안전(이미 있는 것은 건너뜀).
#   setup.ps1                     파이썬 venv · 실행 파일(whisper.cpp · ffmpeg · rclone) · 모델을 설치 폴더 아래에 받음(관리자 권한 필요 없음, 모두 약 2.5GB)
#   setup.ps1 -n                  무엇을 받을지 보여 주기만
#   setup.ps1 -AgentDir <폴더>    설치 폴더(기본 %USERPROFILE%\Agents\voice-archive). venv · bin · models 가 그 아래에 생김
#   setup.ps1 -Whisper <이름>     받아쓰기 모델: turbo(기본) · q8 · q5 · tiny. 쉼표로 여럿(시험용)
#   setup.ps1 -Cache <폴더>       받은 파일을 이 폴더에 남겨 다음에 다시 씀(시험용)
#   setup.ps1 -Python <실행 파일>  쓸 파이썬을 직접 줌
# 왜 이 조합인가(win\README.md 「엔진」): 맥의 VibeVoice 는 애플 칩 전용이라 못 쓰고, whisper.cpp 공식 윈도우 실행 파일과 sherpa-onnx 는 맥과 같은 코드로 돈다.
# 안전: 받는 파일은 모두 공식 주소에서 판을 고정해 받고 SHA-256 이 아래 값과 같을 때만 쓴다. 다르면 옆으로 옮겨(.bad) 멈춘다.
#   파이썬 패키지는 판을 고정해 바퀴 파일로만 깐다. C++ 런타임 DLL 은 마이크로소프트 서명을 확인한 뒤에만 쓴다.
# 한글이 든 파일이라 BOM 있는 UTF-8 로 저장한다. 5.1 에 없는 문법(?: ?? && ||)은 쓰지 않는다.
param(
    [Alias('n')][switch]$DryRun,
    [string]$AgentDir = '',
    [string]$Whisper = 'turbo',
    [string]$Cache = '',
    [string]$Python = ''
)
$ErrorActionPreference = 'Stop'
$ProgressPreference = 'SilentlyContinue'
$Here = $PSScriptRoot
. (Join-Path $Here 'wincommon.ps1')
. (Join-Path $Here 'winacl.ps1')
Initialize-Encoding
Add-Type -AssemblyName System.IO.Compression.FileSystem

function Say { param([string]$Text) Write-Output ('[setup] ' + $Text) }
function Stop-Setup { param([string]$Text) Write-Output ('[setup] !! ' + $Text); exit 1 }

if (-not $env:USERPROFILE) { Stop-Setup '사용자 폴더(USERPROFILE)를 알 수 없어 멈춤' }
if (-not $AgentDir) { $AgentDir = Join-Path $env:USERPROFILE 'Agents\voice-archive' }
$AgentDir = [System.IO.Path]::GetFullPath($AgentDir).TrimEnd('\')
$Venv = Join-Path $AgentDir 'venv'
$VPy = Join-Path $Venv 'Scripts\python.exe'
$Bin = Join-Path $AgentDir 'bin'
$Models = Join-Path $AgentDir 'models'
$Down = $(if ($Cache) { [System.IO.Path]::GetFullPath($Cache) } else { Join-Path $AgentDir 'state\download' })
$Arm = ($env:PROCESSOR_ARCHITECTURE -eq 'ARM64' -or $env:PROCESSOR_ARCHITEW6432 -eq 'ARM64')

# ── 판 고정 ─────────────────────────────────────────────────────────────
# 파일 해시는 requirements.txt · requirements-runtime.txt. 판을 바꾸면 그 두 파일도 다시 만든다(PyPI JSON 의 sha256)
$PipPins = @('sherpa-onnx==2.0.1', 'sherpa-onnx-core==2.0.1', 'numpy==2.5.4')
$RuntimePin = 'msvc-runtime==14.51.36231'      # whisper.cpp 윈도우 실행 파일이 쓰는 C++ 런타임. 새 윈도우에는 없을 수 있고 공식 설치기는 관리자 권한이 든다
$RuntimeDlls = @('msvcp140.dll', 'vcruntime140.dll', 'vcruntime140_1.dll', 'vcomp140.dll')
$HF = 'https://huggingface.co'
$GH = 'https://github.com/k2-fsa/sherpa-onnx/releases/download'
$RevWhisper = '5359861c739e955e79d9a303bcbc70fb988958b1'   # ggerganov/whisper.cpp
$RevVad = '9ffd54a1e1ee413ddf265af9913beaf518d1639b'       # ggml-org/whisper-vad
$WhisperZip = @{ Name = 'whisper-bin-x64.zip'; Sha = '6ba69e3482d7826214f90a6a9c84ca07782aec1e1d0c6a7c30c994fd5d816ccb'; Url = 'https://github.com/ggml-org/whisper.cpp/releases/download/b5454/whisper-bin-x64.zip' }
if ($Arm) { $WhisperZip = @{ Name = 'whisper-bin-win-cpu-arm64.zip'; Sha = '28c37e7b598c3d9bbfef94f3bd67f2ee6f12b7c86f3da5edcf5e4308d615ff6d'; Url = 'https://github.com/ggml-org/whisper.cpp/releases/download/b5454/whisper-bin-win-cpu-arm64.zip' } }
$FfmpegZip = @{ Name = 'ffmpeg-9.1-essentials_build.zip'; Sha = 'b9bbbb3acece000cbeec994f856649354e52c773807841e78908374b24d658fd'; Url = 'https://github.com/GyanD/codexffmpeg/releases/download/9.1/ffmpeg-9.1-essentials_build.zip' }
$RcloneZip = @{ Name = 'rclone-v1.76.0-windows-amd64.zip'; Sha = '8b4fd2737ade4e70c057ef4a49deb7cffe94b0fb9d7587c189d149823f21a1dc'; Url = 'https://github.com/rclone/rclone/releases/download/v1.76.0/rclone-v1.76.0-windows-amd64.zip' }
$WhisperModels = @{
    turbo = @{ Name = 'ggml-large-v3-turbo.bin'; Sha = '1fc70f774d38eb169993ac391eea357ef47c88757ef72ee5943879b7e8e2bc69'; Mb = 1550 }
    q8    = @{ Name = 'ggml-large-v3-turbo-q8_0.bin'; Sha = '317eb69c11673c9de1e1f0d459b253999804ec71ac4c23c17ecf5fbe24e259a1'; Mb = 834 }
    q5    = @{ Name = 'ggml-large-v3-turbo-q5_0.bin'; Sha = '394221709cd5ad1f40c46e6031ca61bce88931e6e088c188294c6d5a55ffa7e2'; Mb = 548 }
    tiny  = @{ Name = 'ggml-tiny.bin'; Sha = 'be07e048e1e599ad46341c8d2a135645097a538221678b7acdd1b1919c6e1b21'; Mb = 74 }
}
$ModelList = @()
foreach ($w in @($Whisper -split ',' | ForEach-Object { $_.Trim() } | Where-Object { $_ })) {
    if (-not $WhisperModels.ContainsKey($w)) { Stop-Setup ('모르는 받아쓰기 모델: ' + $w + ' (turbo · q8 · q5 · tiny)') }
    $m = $WhisperModels[$w]
    $ModelList += @{ Name = $m.Name; Sha = $m.Sha; Mb = $m.Mb; Url = ($HF + '/ggerganov/whisper.cpp/resolve/' + $RevWhisper + '/' + $m.Name) }
}
$ModelList += @{ Name = 'ggml-silero-v5.1.2.bin'; Sha = '29940d98d42b91fbd05ce489f3ecf7c72f0a42f027e4875919a28fb4c04ea2cf'; Mb = 1; Url = ($HF + '/ggml-org/whisper-vad/resolve/' + $RevVad + '/ggml-silero-v5.1.2.bin') }
$ModelList += @{ Name = 'seg-pyannote-3-0.tar.bz2'; Sha = '24615ee884c897d9d2ba09bb4d30da6bb1b15e685065962db5b02e76e4996488'; Mb = 7; Url = ($GH + '/speaker-segmentation-models/sherpa-onnx-pyannote-segmentation-3-0.tar.bz2') }
$ModelList += @{ Name = 'emb-titanet-small.onnx'; Sha = 'ad4a1802485d8b34c722d2a9d04249662f2ece5d28a7a039063ca22f515a789e'; Mb = 38; Url = ($GH + '/speaker-recongition-models/nemo_en_titanet_small.onnx') }

if (-not $DryRun) {
    try { if (Protect-Folder $AgentDir) { Say ('다른 사용자가 못 보게 권한을 좁힘: ' + $AgentDir) } } catch { Stop-Setup $_.Exception.Message }
}

# ── 받기 ────────────────────────────────────────────────────────────────
function Get-Sha { param([string]$Path) (Get-FileHash -LiteralPath $Path -Algorithm SHA256).Hash.ToLower() }

# 주소에서 받아 SHA-256 을 확인한 파일 자리를 돌려준다. 이미 맞는 것이 있으면 그것. 끊기면 .part 에서 이어 받는다
function Get-Pinned {
    param($Item, [string]$Dest)
    if ((Test-Path -LiteralPath $Dest) -and ((Get-Sha $Dest) -eq $Item.Sha)) { return }
    New-Item -ItemType Directory -Path (Split-Path -Parent $Dest) -Force | Out-Null
    $part = $Dest + '.part'
    $curl = Join-Path $env:SystemRoot 'System32\curl.exe'
    $ok = $false
    foreach ($try in @(1, 2, 3)) {
        if (Test-Path -LiteralPath $curl) {
            $a = @('-fL', '-sS', '--retry', '5', '--retry-delay', '3', '--connect-timeout', '30', '-C', '-', '-o', $part, $Item.Url)
            if ($try -eq 3) { $a = @('--ssl-revoke-best-effort') + $a }     # 회사 망에서 인증서 폐기 목록에 못 닿을 때(받은 파일은 SHA-256 으로 다시 확인)
            $r = Invoke-Native $curl $a 5400
            $ok = ($r.Code -eq 0)
            if (-not $ok) {
                Say ('받기 다시(' + $try + '): ' + $Item.Name + ' ' + (($r.Err -replace '\s+', ' ').Trim()))
                if ($try -eq 2) { Remove-Item -LiteralPath $part -Force -ErrorAction SilentlyContinue }     # 이어 받기가 안 되는 조각이면 처음부터
            }
        } else {
            try { Invoke-WebRequest -Uri $Item.Url -OutFile $part -UseBasicParsing; $ok = $true } catch { Say ('받기 다시(' + $try + '): ' + $Item.Name + ' ' + $_.Exception.Message) }
        }
        if ($ok) { break }
    }
    if (-not $ok) { Stop-Setup ('받지 못함: ' + $Item.Url + ' (인터넷 · 회사 보안 프로그램이 막았는지 보고 다시 실행하면 이어서 받아요)') }
    $got = Get-Sha $part
    if ($got -ne $Item.Sha) {
        Move-Item -LiteralPath $part -Destination ($Dest + '.bad') -Force
        Stop-Setup ('SHA-256 이 달라서 쓰지 않음: ' + $Item.Name + ' → ' + $Dest + '.bad (받은 값 ' + $got + ')')
    }
    Move-Item -LiteralPath $part -Destination $Dest -Force
}

# zip 안에서 이름이 무늬에 맞는 파일만 폴더에 푼다(경로는 버리고 이름만, 그래서 폴더 밖으로 나갈 수 없음)
function Expand-Names {
    param([string]$Zip, [string[]]$Patterns, [string]$To)
    New-Item -ItemType Directory -Path $To -Force | Out-Null
    $n = 0
    $z = [System.IO.Compression.ZipFile]::OpenRead($Zip)
    try {
        foreach ($e in $z.Entries) {
            if (-not $e.Name) { continue }
            foreach ($p in $Patterns) {
                if ($e.Name -like $p) { [System.IO.Compression.ZipFileExtensions]::ExtractToFile($e, (Join-Path $To $e.Name), $true); $n++; break }
            }
        }
    } finally { $z.Dispose() }
    return $n
}

# 도구 하나: zip 을 받아 필요한 실행 파일만 bin 에. 어느 판을 풀었는지 bin\<이름>.sha 에 남겨 다음에는 건너뜀
function Install-Tool {
    param([string]$Name, $Item, [string[]]$Patterns, [string]$Must)
    $mark = Join-Path $Bin ($Name + '.sha')
    $exe = Join-Path $Bin $Must
    if ((Test-Path -LiteralPath $exe) -and (Test-Path -LiteralPath $mark) -and ((Read-Utf8 $mark).Trim() -eq $Item.Sha)) { Say ($Name + ': 있음'); return }
    if ($DryRun) { Say ('(미리보기) ' + $Name + ' 받기: ' + $Item.Url); return }
    $zip = Join-Path $Down $Item.Name
    Get-Pinned $Item $zip
    $n = Expand-Names $zip $Patterns $Bin
    if (-not (Test-Path -LiteralPath $exe)) { Stop-Setup ($Name + ': 꾸러미 안에 ' + $Must + ' 가 없음') }
    Write-Utf8 $mark $Item.Sha
    if (-not $Cache) { Remove-Item -LiteralPath $zip -Force -ErrorAction SilentlyContinue }
    Say ($Name + ': 받음(' + $n + '개 파일)')
}

# ── 1) 파이썬 3.12 이상(64비트) ─────────────────────────────────────────
$script:OpenPython = ''
function Find-Python312 {
    $tries = @()
    if ($Python) { $tries += , @($Python, @()) }
    else {
        $py = Find-Command 'py'
        if ($py) { foreach ($v in @('-3.13', '-3.14', '-3.12', '-3.15', '-3')) { $tries += , @($py, @($v)) } }
        foreach ($d in @('Python313', 'Python314', 'Python312')) {
            foreach ($base in @((Join-Path $env:USERPROFILE 'AppData\Local\Programs\Python'), $env:ProgramFiles)) {
                if ($base) { $e = Join-Path (Join-Path $base $d) 'python.exe'; if (Test-Path -LiteralPath $e) { $tries += , @($e, @()) } }
            }
        }
        foreach ($n in @('python', 'python3')) {
            foreach ($c in @(Get-Command $n -CommandType Application -All -ErrorAction SilentlyContinue | Where-Object { $_.Source -match '\.exe$' -and $_.Source -notmatch '\\WindowsApps\\' })) { $tries += , @($c.Source, @()) }
        }
    }
    foreach ($t in $tries) {
        $r = Invoke-Native $t[0] (@($t[1]) + @('-I', '-X', 'utf8', (Join-Path $Here 'pycheck.py'))) 60
        if ($r.Code -ne 0) { continue }
        $x = ([string]$r.Out).Trim()
        if (-not $x -or -not (Test-Path -LiteralPath $x)) { continue }
        $open = Find-OpenProgram $x
        if (-not $open) { return $x }
        if ($Python) { Write-Host ('[setup] 알림: 다른 사용자가 바꿀 수 있는 자리의 파이썬이에요: ' + $open); return $x }
        $script:OpenPython = $open      # 직접 정해 준 것이 아니면 쓰지 않고 다음 것을 본다
    }
    return ''
}

if (Test-Path -LiteralPath $VPy) { Say ('venv: 있음 ' + $Venv) }
else {
    $base = Find-Python312
    if (-not $base -and $script:OpenPython) { Stop-Setup ('찾은 파이썬이 다른 사용자가 바꿀 수 있는 자리에 있어 쓰지 않음: ' + $script:OpenPython + '. 아래 한 줄로 사용자 폴더에 깔고 다시 실행하세요: winget install --id Python.Python.3.13 -e --scope user') }
    if (-not $base) { Stop-Setup '파이썬 3.12 이상(64비트)이 없어요. 아래 한 줄로 깔고 다시 실행하세요: winget install --id Python.Python.3.13 -e --scope user' }
    Say ('파이썬: ' + $base)
    if ($DryRun) { Say ('(미리보기) venv 만들기: ' + $Venv) }
    else {
        New-Item -ItemType Directory -Path $AgentDir -Force | Out-Null
        $r = Invoke-Native $base @('-X', 'utf8', '-I', '-m', 'venv', $Venv) 600
        if ($r.Code -ne 0 -or -not (Test-Path -LiteralPath $VPy)) { Stop-Setup ('venv 만들기 실패: ' + $r.Out + $r.Err) }
    }
}
if (-not $DryRun) {
    $have = Invoke-Native $VPy (@('-X', 'utf8', '-I', (Join-Path $Here 'pycheck.py'), 'pins') + $PipPins) 120
    if ($have.Code -ne 0) {
        $r = Invoke-Native $VPy (@('-X', 'utf8', '-I', '-m', 'pip', 'install', '-q', '--disable-pip-version-check', '--only-binary', ':all:', '--no-deps', '--require-hashes', '-r', (Join-Path $Here 'requirements.txt'))) 1800
        if ($r.Code -ne 0) { Stop-Setup ('파이썬 패키지 설치 실패: ' + $r.Out + $r.Err) }
    }
    $r = Invoke-Native $VPy @('-X', 'utf8', '-I', (Join-Path $Here 'pycheck.py'), 'import') 120
    if ($r.Code -ne 0) { Stop-Setup ('파이썬 패키지를 불러오지 못함: ' + $r.Err) }
    Say ('venv: ' + ([string]$r.Out).Trim())
} else { Say ('(미리보기) 파이썬 패키지: ' + ($PipPins -join ' ')) }

# ── 2) 실행 파일 ────────────────────────────────────────────────────────
if (-not $DryRun) { New-Item -ItemType Directory -Path $Bin -Force | Out-Null; New-Item -ItemType Directory -Path $Models -Force | Out-Null }
Install-Tool 'whisper' $WhisperZip @('whisper-cli.exe', 'whisper-vad-speech-segments.exe', 'whisper.dll', 'ggml*.dll', 'libomp140*.dll') 'whisper-cli.exe'
Install-Tool 'ffmpeg' $FfmpegZip @('ffmpeg.exe', 'ffprobe.exe') 'ffmpeg.exe'
Install-Tool 'rclone' $RcloneZip @('rclone.exe') 'rclone.exe'

# C++ 런타임: 실행 파일 옆에 두면(app-local) 관리자 없이 되고 이 프로그램에만 쓰인다. 마이크로소프트 서명이 맞는 DLL 만 옮긴다
$rmark = Join-Path $Bin 'runtime.sha'
$rhave = @($RuntimeDlls | Where-Object { Test-Path -LiteralPath (Join-Path $Bin $_) })
$need = $(if ($Arm) { @($RuntimeDlls | Where-Object { $_ -ne 'vcomp140.dll' }) } else { $RuntimeDlls })
if ($rhave.Count -ge $need.Count -and (Test-Path -LiteralPath $rmark) -and (Read-Utf8 $rmark).Trim() -eq $RuntimePin) { Say 'C++ 런타임: 있음' }
elseif ($DryRun) { Say ('(미리보기) C++ 런타임 받기: ' + $RuntimePin) }
else {
    $tmp = Join-Path $AgentDir ('state\runtime-' + [guid]::NewGuid().ToString('N').Substring(0, 8))
    New-Item -ItemType Directory -Path $tmp -Force | Out-Null
    try {
        $r = Invoke-Native $VPy @('-X', 'utf8', '-I', '-m', 'pip', 'download', '-q', '--disable-pip-version-check', '--no-deps', '--only-binary', ':all:', '--require-hashes', '-d', $tmp, '-r', (Join-Path $Here 'requirements-runtime.txt')) 600
        $whl = @(Get-ChildItem -LiteralPath $tmp -Filter '*.whl' -ErrorAction SilentlyContinue)
        if ($r.Code -ne 0 -or $whl.Count -ne 1) { Stop-Setup ('C++ 런타임 받기 실패: ' + $r.Out + $r.Err) }
        $null = Expand-Names $whl[0].FullName $RuntimeDlls (Join-Path $tmp 'dll')
        foreach ($d in $need) {
            $f = Join-Path (Join-Path $tmp 'dll') $d
            if (-not (Test-Path -LiteralPath $f)) { Stop-Setup ('C++ 런타임 꾸러미에 ' + $d + ' 가 없음') }
            $sig = Get-AuthenticodeSignature -LiteralPath $f
            if ($sig.Status -ne 'Valid' -or $sig.SignerCertificate.Subject -notmatch 'O=Microsoft Corporation') { Stop-Setup ('마이크로소프트 서명이 아니라서 쓰지 않음: ' + $d + ' (' + $sig.Status + ')') }
            Copy-Item -LiteralPath $f -Destination (Join-Path $Bin $d) -Force
        }
        Write-Utf8 $rmark $RuntimePin
        Say ('C++ 런타임: 받음(' + ($need -join ' ') + ', 마이크로소프트 서명 확인)')
    } finally { Remove-Item -LiteralPath $tmp -Recurse -Force -ErrorAction SilentlyContinue }
}

# ── 3) 모델 ─────────────────────────────────────────────────────────────
foreach ($m in $ModelList) {
    $isTar = $m.Name -like '*.tar.bz2'
    $dest = Join-Path $Models ($m.Name -replace '\.tar\.bz2$', '')
    if (Test-Path -LiteralPath $dest) { Say ('모델 ' + $m.Name + ': 있음'); continue }
    if ($DryRun) { Say ('(미리보기) 모델 ' + $m.Name + ' 받기(' + $m.Mb + 'MB): ' + $m.Url); continue }
    Say ('모델 ' + $m.Name + ' 받는 중(' + $m.Mb + 'MB)')
    $file = $(if ($Cache -or $isTar) { Join-Path $Down $m.Name } else { $dest })
    Get-Pinned $m $file
    if ($isTar) {
        $r = Invoke-Native $VPy @('-X', 'utf8', '-I', (Join-Path $Here 'pycheck.py'), 'untar', $file, $dest) 300
        if ($r.Code -ne 0) { Stop-Setup ($m.Name + ' 풀기 실패: ' + $r.Out + $r.Err) }
        if (-not $Cache) { Remove-Item -LiteralPath $file -Force -ErrorAction SilentlyContinue }
    } elseif ($file -ne $dest) { Copy-Item -LiteralPath $file -Destination $dest -Force }
}

# ── 4) 확인 ─────────────────────────────────────────────────────────────
if ($DryRun) { Say '미리보기였으므로 아무것도 바꾸지 않았음'; exit 0 }
foreach ($c in @(@('whisper-cli.exe', '--help'), @('whisper-vad-speech-segments.exe', '--help'), @('ffmpeg.exe', '-version'), @('ffprobe.exe', '-version'), @('rclone.exe', 'version'))) {
    $r = Invoke-Native (Join-Path $Bin $c[0]) @($c[1]) 60
    if ($r.Code -ne 0) { Stop-Setup ($c[0] + ' 가 돌지 않음(끝 코드 ' + $r.Code + '): ' + (($r.Out + $r.Err) -replace '\s+', ' ')) }
}
Say '실행 파일 확인: whisper-cli · whisper-vad-speech-segments · ffmpeg · ffprobe · rclone'
Say '완료'
exit 0
