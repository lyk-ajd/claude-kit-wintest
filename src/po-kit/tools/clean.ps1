# pc-optimizer 가 쓸 수 있는 "유일한" 정리 도구.
# Claude 는 파일을 직접 지우거나 옮길 수 없고(명령 도구를 받지 않음), run.ps1 이 Claude 의 정리 결정 블록에서
# 아래 정해진 항목 이름과 -Keep 만 골라 이 스크립트를 부른다.
#
#   clean.ps1 <항목> [-n] [-Keep 이름,이름]
#     -n      옮기지 않고 무엇이 정리될지만 보여 줌(미리보기). -DryRun 도 같은 뜻
#     -Keep   downloads 항목에서 이 이름은 건드리지 않음. 대상을 줄이기만 하고 늘릴 수는 없다
#   clean.ps1 -Protected   아래 보호 이름을 한 줄씩 보여 줌(run.ps1 이 Claude 에게 줄 금지 목록을 만들 때 읽는다)
#
# 항목 (다시 만들어지거나 다시 받을 수 있는 것, 또는 사용자가 정한 기간이 지난 것만):
#   temp       %TEMP% 에서 만든 지도 고친 지도 7일 넘은 파일 → 휴지통. 쓰는 중인 파일은 건너뜀.
#              이름이 claude 로 시작하는 폴더는 Claude Code 세션 작업 폴더일 수 있어 건드리지 않고 크기만 보고
#   npm        npm 캐시 검증 · 정리 (npm cache verify)
#   pnpm       pnpm 저장소에서 어떤 프로젝트도 참조하지 않는 패키지만 정리 (공식 pnpm store prune)
#   docker     Docker 에서 30일 넘은 안 쓰는 이미지 · 빌드 캐시 (미리보기에서 1GB 이상일 때만 부르도록 지시문에 적음)
#   downloads  (기본 꺼짐: 아래 $EnableDownloads) 다운로드 폴더에서 만든 지도 고친 지도 30일 넘은 항목 → 휴지통
#   safe       temp npm + (남은 공간 20% 미만일 때만) pnpm  (매주 기본 정리)
#   selftest   에이전트 state 폴더에 시험 파일 하나를 만들어 휴지통으로 옮기고 휴지통 항목 수가 늘었는지 확인
#
# 안전장치:
#   - 파일 · 폴더는 휴지통으로만 옮긴다(영구 삭제 명령은 이 파일에 없다). 휴지통으로 못 옮기면 그대로 두고 실패로 보고한다.
#     휴지통을 거치지 않고 바로 지우는 설정이 켜져 있으면 아무것도 옮기지 않는다.
#   - 바로가기(재분석 지점) 폴더는 따라가지 않는다. 한 번에 파일 5000개, 한 파일 5GB 까지만.
#   - 설치 · 빌드 중인 항목(npm · pnpm · docker)은 건너뛴다. 메모리 · 프로세스는 건드리지 않는다.
#   - 휴지통으로 옮긴 것은 휴지통을 비우기 전에는 공간이 돌아오지 않는다(저장소 센스가 정해진 날 뒤 비움).
param(
    [Parameter(Position = 0)][string]$Item,
    [Alias('n')][switch]$DryRun,
    [string[]]$Keep = @(),
    [switch]$Protected
)
$ErrorActionPreference = 'Continue'
. (Join-Path $PSScriptRoot 'lib.ps1')
Initialize-Encoding

$AgentDir = Split-Path -Parent $PSScriptRoot

# ── 이 PC 에 맞게 고치는 곳 ──────────────────────────────────────────────
# 보호 이름: 사용자 폴더 바로 아래의 토큰 · 비밀 파일 이름(예: '.slack-bot.env', '.my-token'). 키트 기본은 비어 있다.
#   여기 적은 이름은 어느 항목에서도 옮기지 않고, run.ps1 이 Claude 에게 열지도 옮기지도 추천하지도 말라고 알린다.
#   설치할 때 사용자 폴더 바로 아래에서 .env · token · secret · credential 이 든 이름을 찾아 더한다(파일은 열지 않고 이름만).
$Protect = @()
# 다운로드 정리는 사용자 파일을 옮기므로 기본 꺼짐. 사람이 설치 때 켜기로 한 경우만 $true 로 바꾸고 install.ps1 을 다시 실행한다.
$EnableDownloads = $false
$TempDays = 7          # temp: 만든 지 · 고친 지 이 날수가 넘은 파일만
$DownloadDays = 30     # downloads: 같은 기준
$MaxFiles = 5000       # 한 번에 옮길 최대 파일 수(휴지통 이동은 한 개씩이라 시간이 걸림)
$MaxItemBytes = 5e9    # 이보다 큰 항목은 휴지통에 못 들어가고 바로 지워질 수 있어 건너뜀
# ────────────────────────────────────────────────────────────────────────

if ($Protected) { foreach ($p in $Protect) { Write-Output $p }; exit 0 }

$script:MovedCount = 0
$script:MovedBytes = [double]0

function Say { param([string]$Name, [string]$Text) Write-Output ('[' + $Name + '] ' + $Text) }
function Act { param([string]$Verb) if ($DryRun) { return ($Verb + ' 예정') } else { return ($Verb + '함') } }
function Test-Protected { param([string]$Name) return [bool]($Protect -contains $Name) }
function Test-Under { param([string]$Path, [string]$Dir) return $Path.StartsWith($Dir.TrimEnd('\') + '\', [System.StringComparison]::OrdinalIgnoreCase) }

function Get-DownloadsDir {
    if ($env:PCOPT_DOWNLOADS_DIR) { return $env:PCOPT_DOWNLOADS_DIR }   # 시험용
    try {
        $v = (Get-ItemProperty 'HKCU:\Software\Microsoft\Windows\CurrentVersion\Explorer\User Shell Folders' -ErrorAction Stop).'{374DE290-123F-4565-9164-39C4925E467B}'
        if ($v) { return [Environment]::ExpandEnvironmentVariables($v) }
    } catch { }
    return (Join-Path $env:USERPROFILE 'Downloads')
}

# ── temp ────────────────────────────────────────────────────────────────
function Invoke-Temp {
    $root = $env:TEMP
    if (-not $root -or -not (Test-Path -LiteralPath $root)) { Say temp '임시 폴더를 찾지 못함 → 건너뜀'; return }
    if (-not $DryRun -and (Test-RecycleBypass)) { Say temp '휴지통을 거치지 않고 바로 지우는 설정이 켜져 있어 안전을 위해 옮기지 않음 → 건너뜀'; return }
    $cut = (Get-Date).AddDays(-$TempDays)
    # 만든 지도 고친 지도 오래된 것만: 설치 프로그램이 풀어 놓은 파일은 고친 시각이 옛날이어도 방금 만든 것일 수 있다
    $targets = @(Get-TreeFiles -Root $root -LimitSec 120 -SkipTop 'claude*' | Where-Object {
            $_.LastWriteTime -lt $cut -and $_.CreationTime -lt $cut -and -not (Test-Protected $_.Name) -and -not (Test-Under $_.FullName $AgentDir)
        })
    $complete = $script:TreeComplete
    $total = [double]0
    foreach ($f in $targets) { $total += $f.Length }
    $note = ''
    if (-not $complete) { $note = ' (시간 안에 다 못 훑음, 나머지는 다음에)' }

    # claude 로 시작하는 폴더는 크기만 보고한다
    $cl = @(Get-ChildItem -LiteralPath $root -Directory -Force -ErrorAction SilentlyContinue | Where-Object { $_.Name -like 'claude*' -and -not ($_.Attributes -band [System.IO.FileAttributes]::ReparsePoint) })
    if ($cl.Count -gt 0) {
        $sum = [double]0
        foreach ($d in $cl) { $sum += (Get-TreeSize -Root $d.FullName -LimitSec 30).Bytes }
        Say temp ('claude 로 시작하는 폴더 ' + $cl.Count + '개 ' + (Format-Bytes $sum) + ' 는 Claude Code 세션 작업 폴더일 수 있어 건드리지 않음(크기만 보고)')
    }

    if ($DryRun) {
        Say temp ([string]$TempDays + '일 넘게 만들지도 고치지도 않은 파일 ' + $targets.Count + '개 ' + (Format-Bytes $total) + ' 휴지통으로 옮길 예정' + $note)
        return
    }
    $moved = 0; $bytes = [double]0; $fail = 0; $locked = 0; $big = 0; $consec = 0; $more = $false; $abort = $false; $firstErr = ''
    foreach ($f in $targets) {
        if (($moved + $fail) -ge $MaxFiles) { $more = $true; break }
        if ($f.Length -gt $MaxItemBytes) { $big++; continue }
        if (Test-FileLocked $f.FullName) { $locked++; continue }
        $len = [double]$f.Length
        if (Move-ToRecycleBin $f.FullName) { $moved++; $bytes += $len; $consec = 0 }
        else {
            $fail++; $consec++
            if (-not $firstErr) { $firstErr = $script:LastRecycleError }
            if ($consec -ge 10 -and $moved -eq 0) { $abort = $true; break }
        }
    }
    $script:MovedCount += $moved; $script:MovedBytes += $bytes
    $extra = ''
    if ($locked) { $extra += ', 쓰는 중이라 건너뜀 ' + $locked + '개' }
    if ($big) { $extra += ', 너무 커서 건너뜀 ' + $big + '개' }
    if ($more) { $extra += ', 한 번에 옮기는 한도(' + $MaxFiles + '개)라 나머지는 다음에' }
    if ($fail) { $extra += ', 옮기지 못함 ' + $fail + '개 (' + $firstErr + ')' }
    if ($abort) { $extra += ' → 휴지통 이동이 계속 안 돼서 멈춤' }
    Say temp ('파일 ' + $moved + '개 ' + (Format-Bytes $bytes) + ' 휴지통으로 옮김' + $extra + $note)
}

# ── npm ─────────────────────────────────────────────────────────────────
function Invoke-Npm {
    if (-not (Get-Command npm -ErrorAction SilentlyContinue)) { Say npm 'npm 없음'; return }
    if (Test-Busy 'npm(-cli\.js)?"?\s+(install|i|ci|update|cache)(\s|$)') { Say npm '설치 작업 실행 중 → 건너뜀'; return }
    $cache = Join-Path $env:LOCALAPPDATA 'npm-cache'
    if ($DryRun) {
        $sz = '없음'
        if (Test-Path -LiteralPath $cache) { $sz = Format-Bytes (Get-TreeSize -Root $cache -LimitSec 30).Bytes }
        Say npm ('캐시 ' + $sz + ', 검증 · 정리 예정')
        return
    }
    $null = & npm cache verify 2>&1
    if ($LASTEXITCODE -eq 0) { Say npm '캐시 정리함' } else { Say npm ('캐시 정리 실패 (종료 코드 ' + $LASTEXITCODE + ')') }
}

# ── pnpm ────────────────────────────────────────────────────────────────
function Invoke-Pnpm {
    if (-not (Get-Command pnpm -ErrorAction SilentlyContinue)) { Say pnpm 'pnpm 없음'; return }
    if (Test-Busy 'pnpm(\.cjs|\.exe)?"?\s+(install|i|add|update|up|remove|rm|dlx|fetch|import)(\s|$)') { Say pnpm '설치 작업 실행 중 → 건너뜀'; return }
    if ($DryRun) {
        $path = ((& pnpm store path 2>$null) | Select-Object -First 1)
        $sz = '크기 못 잼'
        if ($path -and (Test-Path -LiteralPath $path)) { $sz = Format-Bytes (Get-TreeSize -Root $path -LimitSec 60).Bytes }
        Say pnpm ('저장소 ' + $sz + ': 참조 없는 패키지 정리 예정')
        return
    }
    $null = & pnpm store prune 2>&1
    if ($LASTEXITCODE -eq 0) { Say pnpm '참조 없는 패키지 정리함' } else { Say pnpm ('정리 실패 (종료 코드 ' + $LASTEXITCODE + ')') }
}

# ── docker ──────────────────────────────────────────────────────────────
function Get-DockerBytes {
    param([string]$Text)
    # docker system df --format 의 Reclaimable 칸("1.2GB (45%)")을 바이트로
    $m = [regex]::Match($Text, '^\s*([0-9.]+)\s*([kKMGT]?B)')
    if (-not $m.Success) { return [double]0 }
    $v = [double]::Parse($m.Groups[1].Value, $script:Inv)
    switch ($m.Groups[2].Value.ToUpperInvariant()) { 'TB' { return $v * 1e12 } 'GB' { return $v * 1e9 } 'MB' { return $v * 1e6 } 'KB' { return $v * 1e3 } default { return $v } }
}

function Invoke-Docker {
    $dk = Get-Command docker -ErrorAction SilentlyContinue
    if (-not $dk) { Say docker 'docker 없음 → 건너뜀'; return }
    $info = Invoke-Native -File $dk.Source -Arguments @('info', '--format', '{{.ServerVersion}}') -TimeoutSec 25
    if ($info.TimedOut -or $info.Code -ne 0) { Say docker 'Docker 꺼져 있음 → 건너뜀'; return }
    if (Test-Busy 'docker(-buildx)?(\.exe)?"?\s+(build|buildx|compose)(\s|$)') { Say docker '빌드 실행 중 → 건너뜀'; return }
    if ($DryRun) {
        $df = Invoke-Native -File $dk.Source -Arguments @('system', 'df', '--format', '{{.Type}}|{{.Reclaimable}}') -TimeoutSec 60
        if ($df.TimedOut -or $df.Code -ne 0) { Say docker '30일 넘은 것 기준 크기를 못 구함 → 1GB 판단에 쓰지 말 것'; return }
        $sum = [double]0
        foreach ($l in ($df.Out -split "`r?`n")) {
            $c = $l.Split('|')
            if ($c.Count -ge 2 -and ($c[0] -eq 'Images' -or $c[0] -eq 'Build Cache')) { $sum += Get-DockerBytes $c[1] }
        }
        # 30일 기준 크기는 윈도우판에서 따로 재지 않는다. 아래 값은 30일 안 된 것까지 센 위쪽 한계라, 실제로 줄어드는 양은 이보다 작다
        Say docker ('30일 넘은 안 쓰는 이미지 · 빌드 캐시 정리 예정. 30일 기준 크기는 못 구함, 위쪽 한계(30일 안 된 것과 이름 붙은 이미지까지 센 전체 회수 가능) ' + (Format-Bytes $sum))
        return
    }
    $null = & docker image prune -f --filter 'until=720h' 2>&1
    $c1 = $LASTEXITCODE
    $null = & docker builder prune -f --filter 'until=720h' 2>&1
    $c2 = $LASTEXITCODE
    if ($c1 -eq 0 -and $c2 -eq 0) { Say docker '30일 넘은 안 쓰는 이미지 · 빌드 캐시 정리함' } else { Say docker ('정리 일부 실패 (종료 코드 ' + $c1 + ', ' + $c2 + ')') }
}

# ── downloads ───────────────────────────────────────────────────────────
function Invoke-Downloads {
    if (-not $EnableDownloads -and $env:PCOPT_ENABLE_DOWNLOADS -ne '1') {
        Say downloads '꺼짐(기본) → 건너뜀 (켜려면 clean.ps1 맨 위 $EnableDownloads 를 $true 로 바꾸고 install.ps1 다시 실행)'
        return
    }
    $dir = Get-DownloadsDir
    if (-not (Test-Path -LiteralPath $dir)) { Say downloads '다운로드 폴더를 찾지 못함 → 건너뜀'; return }
    if (-not $DryRun -and (Test-RecycleBypass)) { Say downloads '휴지통을 거치지 않고 바로 지우는 설정이 켜져 있어 안전을 위해 옮기지 않음 → 건너뜀'; return }
    $cut = (Get-Date).AddDays(-$DownloadDays)
    $cnt = 0; $kept = 0; $bytesAll = [double]0
    foreach ($e in @(Get-ChildItem -LiteralPath $dir -Force -ErrorAction SilentlyContinue)) {
        $name = $e.Name
        if ($name -ieq 'desktop.ini') { continue }
        if ($e.Attributes -band ([System.IO.FileAttributes]::Hidden -bor [System.IO.FileAttributes]::System)) { continue }   # 앱 · 보안 프로그램이 쓰는 숨김 항목
        if ($e.Attributes -band [System.IO.FileAttributes]::ReparsePoint) { continue }
        if (Test-Protected $name) { continue }
        if ($e.CreationTime -ge $cut -or $e.LastWriteTime -ge $cut) { continue }
        $size = [double]0
        if ($e.PSIsContainer) {
            if (Test-Path -LiteralPath (Join-Path $e.FullName '.git')) { Say downloads ('건너뜀(git 저장소): ' + $name); continue }
            $newest = [datetime]::MinValue; $lockedInside = $false; $n = 0
            foreach ($f in (Get-TreeFiles -Root $e.FullName -LimitSec 20)) {
                $size += $f.Length
                if ($f.LastWriteTime -gt $newest) { $newest = $f.LastWriteTime }
                if ($n -lt 300) { $n++; if (Test-FileLocked $f.FullName) { $lockedInside = $true } }
            }
            if (-not $script:TreeComplete) { Say downloads ('건너뜀(너무 커서 다 못 훑음): ' + $name); continue }
            if ($newest -ge $cut) { continue }
            if ($lockedInside) { Say downloads ('건너뜀(열려 있음): ' + $name); continue }
        } else {
            $size = [double]$e.Length
            if (Test-FileLocked $e.FullName) { Say downloads ('건너뜀(열려 있음): ' + $name); continue }
        }
        if ($Keep -contains $name) { Say downloads ('보관(-Keep): ' + $name); $kept++; continue }
        if ($size -gt $MaxItemBytes) { Say downloads ('건너뜀(너무 커서 휴지통에 못 들어갈 수 있음): ' + $name); continue }
        $made = $e.CreationTime.ToString('yyyy-MM-dd')
        if ($DryRun) {
            Say downloads ((Format-Bytes $size) + '  만든 날 ' + $made + '  ' + $name + ' → 휴지통 이동 예정')
            $cnt++; $bytesAll += $size
        } elseif (Move-ToRecycleBin $e.FullName) {
            Say downloads ((Format-Bytes $size) + '  만든 날 ' + $made + '  ' + $name + ' → 휴지통 이동함')
            $cnt++; $bytesAll += $size; $script:MovedCount++; $script:MovedBytes += $size
        } else {
            Say downloads ('이동 실패: ' + $name + ' (' + $script:LastRecycleError + ')')
        }
    }
    $tail = ''
    if ($kept) { $tail = ', 보관 ' + $kept + '개' }
    Say downloads ('대상 ' + $cnt + '개 ' + (Format-Bytes $bytesAll) + ' ' + (Act '휴지통으로 이동') + $tail)
}

# ── selftest ────────────────────────────────────────────────────────────
function Invoke-Selftest {
    # 출력의 맨 앞 단어(OK · FAIL · SKIP)는 시험 스크립트가 읽는다
    if (Test-RecycleBypass) { Say selftest 'SKIP 휴지통을 거치지 않고 바로 지우는 설정이 켜져 있어 시험하지 않음'; return }
    $st = Join-Path $AgentDir 'state'
    $file = Join-Path $st ('selftest-' + [guid]::NewGuid().ToString('N') + '.txt')
    Write-Utf8 $file ('pc-optimizer 휴지통 시험 파일입니다. 휴지통에서 지워도 됩니다. ' + (Get-Date -Format 'yyyy-MM-dd HH:mm:ss'))
    $before = Get-RecycleCount
    $ok = Move-ToRecycleBin $file
    $after = Get-RecycleCount
    if (-not $ok) {
        Say selftest ('FAIL 휴지통으로 옮기지 못함: ' + $script:LastRecycleError + ' (시험 파일은 그대로 남아 있음: ' + $file + ')')
        return
    }
    if ($null -eq $before -or $null -eq $after) { Say selftest 'SKIP 파일은 사라졌지만 휴지통 항목 수를 읽지 못해 확인 못 함'; return }
    if ($after -gt $before) { Say selftest ('OK 휴지통 항목 ' + $before + ' → ' + $after) }
    else { Say selftest ('FAIL 파일은 사라졌는데 휴지통 항목 수가 안 늘어남 (' + $before + ' → ' + $after + ')') }
}

# ── 실행 ────────────────────────────────────────────────────────────────
if (-not $Item) {
    Get-Content -LiteralPath $PSCommandPath -Encoding UTF8 -TotalCount 24 | ForEach-Object { Write-Output $_ }
    exit 1
}

$freeBefore = (Get-DiskInfo).FreeBytes
switch ($Item.ToLowerInvariant()) {
    'temp'      { Invoke-Temp }
    'npm'       { Invoke-Npm }
    'pnpm'      { Invoke-Pnpm }
    'docker'    { Invoke-Docker }
    'downloads' { Invoke-Downloads }
    'selftest'  { Invoke-Selftest }
    'safe' {
        Invoke-Temp
        Invoke-Npm
        $d = Get-DiskInfo
        $pct = [math]::Floor($d.FreeBytes * 100 / $d.SizeBytes)
        if ($pct -lt 20) { Invoke-Pnpm }
        else { Say pnpm ('남은 공간 ' + $pct + '% → 건너뜀 (20% 미만일 때만 정리. 비우면 다음 설치가 다시 내려받아 느려짐)') }
    }
    default { Write-Output ('알 수 없는 항목: ' + $Item); exit 1 }
}
if (-not $DryRun -and $Item.ToLowerInvariant() -ne 'selftest') {
    $freeAfter = (Get-DiskInfo).FreeBytes
    $diff = [math]::Max(0, $freeAfter - $freeBefore)
    Write-Output ('[결과] 휴지통으로 옮긴 것 ' + $script:MovedCount + '개 ' + (Format-Bytes $script:MovedBytes) + ' (휴지통을 비우기 전에는 공간이 안 돌아옴), 지금까지 늘어난 남은 공간 ' + (Format-Bytes $diff) + ', 남은 공간 ' + (Format-Bytes $freeAfter))
}
exit 0
