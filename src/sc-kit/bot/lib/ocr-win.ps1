# 이미지 속 글자 읽기(윈도우 내장 Windows.Media.Ocr, 이 PC 안에서만 읽고 네트워크를 쓰지 않음). 맥 ocr.js 의 윈도우 짝(DESIGN 22-5).
#   powershell.exe(Windows PowerShell 5.1) -NoProfile -NonInteractive -ExecutionPolicy Bypass -File ocr-win.ps1 <그림 파일>
#   PowerShell 7 은 WinRT 형식을 못 불러 5.1 로만 돈다(bot/lib/image.mjs 가 System32 의 powershell.exe 를 절대 경로로 부름).
#   맥과 같이 그림 전체 한 번 + 조각(가로 2400px 반씩 겹침 · 세로 1000px 200px 겹침)마다 한 번 읽는다(긴 캡처의 작은 글자를 놓치지 않게).
#   언어는 한국어(꼭) + 영어(있으면). 한국어 글자 읽기가 없으면 오류로 끝난다(그러면 이미지를 올리지 않음): 영어 엔진만으로는
#   한국어 캡처 속 작은 번호를 잘못 읽어(윈도우 시험: 「010-2345-6789」를 「010-ÆLICF」로) 개인정보를 놓침. 맥 Vision 은 한국어를 늘 읽음.
#   줄마다 Windows 가 낱말 사이에 넣은 빈칸을 뺀 줄도 같이 내보낸다(숫자 사이 빈칸 때문에 번호 꼴을 놓치지 않게).
param([Parameter(Mandatory = $true)][string]$Path)
$ErrorActionPreference = 'Stop'
# 표준 출력 · 오류는 UTF-8 바이트로 바로 씀: 콘솔 코드 페이지(한국어 윈도우 949)나 콘솔이 없어 코드 페이지를 못 바꾸는 때에도
#   node(image.mjs, encoding utf8)가 한글 글자 · 까닭을 그대로 읽게(윈도우 공통 규칙)
$Utf8 = New-Object System.Text.UTF8Encoding($false)
try { [Console]::OutputEncoding = $Utf8 } catch { }
function Out-Utf8([string]$Text, [switch]$Err) {
    $st = $(if ($Err) { [Console]::OpenStandardError() } else { [Console]::OpenStandardOutput() })
    $b = $Utf8.GetBytes($Text)
    $st.Write($b, 0, $b.Length)
    $st.Flush()
}
function Fail([string]$m) { Out-Utf8 ($m + "`n") -Err; exit 1 }

try {
    Add-Type -AssemblyName System.Runtime.WindowsRuntime
    $null = [Windows.Storage.StorageFile, Windows.Storage, ContentType = WindowsRuntime]
    $null = [Windows.Storage.FileAccessMode, Windows.Storage, ContentType = WindowsRuntime]
    $null = [Windows.Storage.Streams.IRandomAccessStream, Windows.Storage.Streams, ContentType = WindowsRuntime]
    $null = [Windows.Graphics.Imaging.BitmapDecoder, Windows.Graphics, ContentType = WindowsRuntime]
    $null = [Windows.Graphics.Imaging.SoftwareBitmap, Windows.Graphics, ContentType = WindowsRuntime]
    $null = [Windows.Media.Ocr.OcrEngine, Windows.Foundation, ContentType = WindowsRuntime]
    $null = [Windows.Media.Ocr.OcrResult, Windows.Foundation, ContentType = WindowsRuntime]
    $null = [Windows.Globalization.Language, Windows.Foundation, ContentType = WindowsRuntime]
} catch { Fail ('윈도우 글자 읽기(Windows.Media.Ocr)를 못 불러옴: ' + $_.Exception.Message) }

# WinRT 비동기 결과를 기다림(AsTask 를 형식에 맞춰 부름). 60초 넘으면 실패
$asTask = [System.WindowsRuntimeSystemExtensions].GetMethods() | Where-Object {
    $_.Name -eq 'AsTask' -and $_.GetParameters().Count -eq 1 -and $_.GetParameters()[0].ParameterType.Name -eq 'IAsyncOperation`1'
} | Select-Object -First 1
function Await($op, [Type]$type) {
    $task = $asTask.MakeGenericMethod($type).Invoke($null, @($op))
    if (-not $task.Wait(60000)) { throw '시간 넘음' }
    $task.Result
}

$full = [System.IO.Path]::GetFullPath($Path)
if (-not (Test-Path -LiteralPath $full -PathType Leaf)) { Fail '그림 파일이 없음' }

$engines = @()
$hasKo = $false
$avail = @()
try { $avail = @([Windows.Media.Ocr.OcrEngine]::AvailableRecognizerLanguages) } catch { }
foreach ($want in @('ko', 'en')) {
    try {
        $lang = $avail | Where-Object { $_.LanguageTag -match ('^' + $want + '(?:-|$)') } | Select-Object -First 1
        if ($lang) {
            $e = [Windows.Media.Ocr.OcrEngine]::TryCreateFromLanguage($lang)
            if ($e) { $engines += $e; if ($want -eq 'ko') { $hasKo = $true } }
        }
    } catch { }
}
if (-not $hasKo) { Fail '이 PC 에 한국어 글자 읽기 언어 팩이 없음(한국어 캡처 속 번호를 놓칠 수 있어 그림을 막아요. 설정 > 시간 및 언어 > 언어 및 지역에서 한국어를 추가해 주세요)' }

try {
    $file = Await ([Windows.Storage.StorageFile]::GetFileFromPathAsync($full)) ([Windows.Storage.StorageFile])
    $stream = Await ($file.OpenAsync([Windows.Storage.FileAccessMode]::Read)) ([Windows.Storage.Streams.IRandomAccessStream])
    $dec = Await ([Windows.Graphics.Imaging.BitmapDecoder]::CreateAsync($stream)) ([Windows.Graphics.Imaging.BitmapDecoder])
} catch { Fail ('그림을 열지 못함: ' + $_.Exception.Message) }
$W = [int]$dec.PixelWidth; $H = [int]$dec.PixelHeight
if (-not ($W -gt 0 -and $H -gt 0)) { Fail '그림 크기를 모름' }

# 조각: [x, y, w, h] 픽셀. 첫 칸은 그림 전체(엔진 최대 크기를 넘으면 조각만)
$tiles = New-Object System.Collections.ArrayList
$max = [int][Windows.Media.Ocr.OcrEngine]::MaxImageDimension
if ($W -le $max -and $H -le $max) { $null = $tiles.Add(@(0, 0, $W, $H)) }
$tw = [Math]::Min($W, 2400); $sx = $(if ($W -gt $tw) { [int]($tw / 2) } else { $tw })
$th = [Math]::Min($H, 1000); $sy = $(if ($H -gt $th) { $th - 200 } else { $th })
# 조각 크기는 cw · ch 변수(PowerShell 변수는 대소문자를 안 가려 소문자 w · h 로 쓰면 그림 크기 W · H 를 덮어써 첫 조각만 읽음)
if ($W -gt 1200 -or $H -gt 1000 -or $tiles.Count -eq 0) {
    for ($y = 0; ; $y += $sy) {
        $ch = [Math]::Min($th, $H - $y)
        for ($x = 0; ; $x += $sx) {
            $cw = [Math]::Min($tw, $W - $x)
            $null = $tiles.Add(@($x, $y, $cw, $ch))
            if ($x + $cw -ge $W) { break }
        }
        if ($y + $ch -ge $H) { break }
    }
}
if ($tiles.Count -gt 150) { Fail '그림이 너무 커서 다 읽지 못함' }

$out = New-Object System.Collections.Generic.List[string]
foreach ($t in $tiles) {
    try {
        $tr = New-Object Windows.Graphics.Imaging.BitmapTransform
        $b = New-Object Windows.Graphics.Imaging.BitmapBounds
        $b.X = [uint32]$t[0]; $b.Y = [uint32]$t[1]; $b.Width = [uint32]$t[2]; $b.Height = [uint32]$t[3]
        $tr.Bounds = $b
        $bmp = Await ($dec.GetSoftwareBitmapAsync([Windows.Graphics.Imaging.BitmapPixelFormat]::Bgra8, [Windows.Graphics.Imaging.BitmapAlphaMode]::Premultiplied, $tr,
                [Windows.Graphics.Imaging.ExifOrientationMode]::IgnoreExifOrientation, [Windows.Graphics.Imaging.ColorManagementMode]::DoNotColorManage)) ([Windows.Graphics.Imaging.SoftwareBitmap])
    } catch { Fail ('그림 조각을 못 만듦: ' + $_.Exception.Message) }
    foreach ($e in $engines) {
        try { $r = Await ($e.RecognizeAsync($bmp)) ([Windows.Media.Ocr.OcrResult]) } catch { Fail ('글자 읽기 실패: ' + $_.Exception.Message) }
        foreach ($l in $r.Lines) {
            $out.Add([string]$l.Text)
            $out.Add((($l.Words | ForEach-Object { $_.Text }) -join ''))
        }
    }
    $bmp.Dispose()
}
Out-Utf8 ($out -join "`n")
exit 0
