# 폴더별 크기 기록 (매일, Claude 없이): tools\daily.ps1 이 부른다. 폴더별 크기를 state\sizes\<날짜>.tsv 에 남기고,
# 지난 기록보다 많이 늘어난 곳 · Docker 안 쓰는 볼륨을 찾아 daily.ps1 에 돌려준다(disk.log 한 줄 · 알림은 daily.ps1 이 남은 공간 기준과 함께).
# 왜(맥 판 disk-watch.sh 를 옮김, 작성자 맥 2026-11-14): 닷새 동안 남은 공간이 하루 15~25GB씩 줄었는데 폴더별 기록이 없어 무엇이 늘었는지 바로 못 짚었다.
#   남은 공간 합계만 보면 늦다: 새로 생긴 데이터가 여러 곳(프로젝트 자료 · 작업 폴더 · Docker 볼륨)에 나뉘어 있었다. 그래서 폴더 하나 · Docker 를 따로 본다.
#   sizes.ps1        재고 기록 · 판단하고 결과를 돌려줌
#   sizes.ps1 -Dry   재고 판단만 하고 아무 파일도 쓰지 않음, 결과를 글로(손 확인 · 시험용)
# 기준: 폴더 하나가 하루 $GrowGB 또는 3~7일 전 기록보다 $Grow7GB 넘게 늘 때, Docker 안 쓰는 볼륨이 $DockerGB 넘을 때.
#   하루 기준 · Docker 는 같은 곳을 $QuietDays 일에 한 번만 알린다(state\alerted.tsv: 알린 날<탭>이름).
#   3~7일 기준은 처음 넘을 때 한 번, 그 뒤로는 마지막으로 알린 때보다 $Grow7GB 더 늘었을 때만 다시 알린다
#   (state\grown.tsv: 경로<탭>기준 KB<탭>기준 날. 그 뒤 줄면 기준도 낮춤). 맥 판에서 비교 기준일이 며칠 그대로라
#   같은 증가가 닷새 동안 매일 다시 걸렸던 것을 막는 장치다. 하루에 $Grow7GB 넘게 늘어 알린 곳도 그때 크기를 기준으로 남긴다.
# 크기: 파일 크기 합(lib.ps1 Measure-Dir: 바로가기(정션 · 심볼릭 링크)는 따라가지 않고, OneDrive 폴더는 이 PC 에 내려받은 파일만 셈).
#   Windows PowerShell 5.1 은 260자 넘는 경로를 못 읽어 @권한 의 못 읽은 폴더로 센다.
#   하드링크는 이름마다 센다. 그래서 작업 폴더 · 프로젝트 묶음은 node_modules 를 어느 깊이에서든 빼고 잰다: pnpm 이 저장소와 같은 데이터를
#   하드링크로 깔아 실제보다 몇십 배 크게 잡히고(새 워크트리에 pnpm install 만 해도 "하루 +N GB" 알림), 파일이 많아 시간도 넘긴다
#   (맥 판 12-07 측정: 폴더마다 파일 80만~220만 개, 겉보기 30~70GB 인데 실제 0.7~3.8GB). node_modules 는 잰 곳 밖으로 간다.
# sizes\<날짜>.tsv 칸: KB<탭>경로<탭>파일 수<탭>일부만(시간 넘겨 덜 잰 폴더면 1)<탭>설명
#   폴더 줄의 설명이 「지난 값(날짜)」면 그날 시간 안에 못 재서 앞 기록 값을 옮긴 줄이다. 잰 곳 합에는 넣고, 늘어난 곳 · 알림 판단에서는 뺀다.
#   경로가 @ 로 시작하는 줄은 폴더가 아닌 기록이다: @잰 곳 밖(쓰는 공간 - 잰 곳 합 - 시스템 파일), @시스템 파일(페이지 · 스왑 · 최대 절전 파일),
#   @권한(못 읽은 폴더 수), @시간 넘김(다 못 잰 묶음과 몇 곳). 늘어난 곳 비교에서 뺀다.
# 재는 곳: 아래 $Default. state\sizes-roots.txt 가 있으면 그것으로 바꾼다. 한 줄에
#   `묶음 이름<탭>경로<탭>뺄 이름(쉼표, 맨 위 단계만)<탭>어느 깊이에서든 들어가지 않을 폴더 이름(쉼표)`,
#   경로 끝 \* 는 그 아래 폴더 하나하나, \*\* 는 두 단계 아래. %USERPROFILE% 같은 환경 변수를 쓴다. # 으로 시작하는 줄은 주석.
#   모두 합쳐 약 $TotalSec 초 안에 잰다(매일 작업이 길어지면 그사이 PC 를 끌 때 남은 공간 경보까지 빠지므로). 묶음마다 남은 시간을 남은 묶음 수로 나눠 받고
#   (최대 $LimitSec 초), 앞 묶음이 시간을 다 써도 $MinSec 초는 받는다: 합계 한도만 두면 뒤쪽 묶음(시스템 쪽)이 날마다 한 번도 못 잴 수 있다.
#   묶음 안에서는 지난번에 다 못 잰 폴더(지난 값 · 일부만 · 지난 기록에 없음)를 먼저 잰다. 같은 폴더가 날마다 시간 넘김으로 처음 지난 값만 이어받지 않고 돌아가며 잰다.
#   넘기면 그 묶음의 남은 폴더(재다 멈춘 폴더 포함)는 지난 기록 값을 「지난 값(날짜)」로 옮기고, 지난 기록에도 없으면 못 잰 곳으로 둔다(잰 곳 밖으로 감).
#   @시간 넘김에 묶음 이름과 몇 곳인지 남긴다. 시스템 쪽은 묶음을 나눠 Program Files 가 시간을 다 써도 다른 곳은 잰다.
param([switch]$Dry)
$ErrorActionPreference = 'Continue'
. (Join-Path $PSScriptRoot 'lib.ps1')

$AgentDir = Split-Path -Parent $PSScriptRoot
$St = Join-Path $AgentDir 'state'
$Sz = Join-Path $St 'sizes'
$GrowGB = 3; $Grow7GB = 5; $DockerGB = 5; $QuietDays = 7; $KeepDays = 35; $LimitSec = 180; $TotalSec = 600; $MinSec = 30
# 시험용으로 기준을 작게 바꾸는 환경 변수(GB, 소수 가능. PCOPT_LIMIT_SEC 은 묶음마다 최대 초, $MinSec 보다 작아도 이 값을 넘지 않음)
if ($env:PCOPT_LIMIT_SEC) { $LimitSec = [double]::Parse($env:PCOPT_LIMIT_SEC, $script:Inv) }
if ($env:PCOPT_GROW_GB) { $GrowGB = [double]::Parse($env:PCOPT_GROW_GB, $script:Inv) }
if ($env:PCOPT_GROW7_GB) { $Grow7GB = [double]::Parse($env:PCOPT_GROW7_GB, $script:Inv) }
if ($env:PCOPT_DOCKER_GB) { $DockerGB = [double]::Parse($env:PCOPT_DOCKER_GB, $script:Inv) }
$Default = @(
    "작업 폴더`t%USERPROFILE%\orca\workspaces\*\*`t`tnode_modules",
    "프로젝트`t%USERPROFILE%\orca\projects\*`t`tnode_modules",
    "에이전트`t%USERPROFILE%\Agents\*",
    "홈`t%USERPROFILE%\*`tAppData,orca,Agents",
    "AppData Local`t%LOCALAPPDATA%\*",
    "AppData Roaming`t%APPDATA%\*",
    "Program Files`t%ProgramFiles%\*",
    "Program Files`t%ProgramFiles(x86)%\*",
    "ProgramData`t%ProgramData%\*",
    "윈도우 임시 · 업데이트`t%SystemRoot%\Temp",
    "윈도우 임시 · 업데이트`t%SystemRoot%\SoftwareDistribution"
)
$KB1 = 1e9 / 1024   # 1GB 를 KB 로
$GrowKB = $GrowGB * $KB1; $Grow7KB = $Grow7GB * $KB1
$ListKB = [math]::Min($KB1, $GrowKB)   # "늘어난 곳" 목록에 올리는 최소 증가(기본 1GB)
$Today = Get-Date -Format 'yyyy-MM-dd'
$TodayD = (Get-Date).Date
$OutPath = Join-Path $Sz ($Today + '.tsv')

# 경로 꼴(끝 \* 만큼 아래 단계)을 폴더 목록으로. 바로가기 폴더 · 클라우드에만 있는 폴더는 건너뛰고, $Skip 은 맨 위 단계에서만 뺀다
function Expand-Root {
    param([string]$Pattern, [string[]]$Skip)
    $p = [Environment]::ExpandEnvironmentVariables($Pattern)
    $depth = 0
    while ($p.EndsWith('\*')) { $p = $p.Substring(0, $p.Length - 2); $depth++ }
    if ($p.Contains('%') -or $p.Contains('*') -or -not (Test-Path -LiteralPath $p -PathType Container)) { return }
    $level = @((New-Object System.IO.DirectoryInfo($p)))
    for ($i = 0; $i -lt $depth; $i++) {
        $next = New-Object System.Collections.ArrayList
        foreach ($d in $level) {
            try { $kids = $d.GetDirectories() } catch { continue }
            foreach ($k in $kids) {
                if ([int]$k.Attributes -band (0x1000 -bor 0x40000 -bor 0x400000)) { continue }
                if (Test-LinkDir $k) { continue }
                if ($i -eq 0 -and $Skip -contains $k.Name) { continue }
                [void]$next.Add($k)
            }
        }
        $level = @($next)
    }
    $level
}

# 지난 기록(못 잰 폴더 채우기 · 비교에 씀)
$all = @(Get-ChildItem -LiteralPath $Sz -Filter '*.tsv' -ErrorAction SilentlyContinue | Where-Object { $_.BaseName -match '^\d{4}-\d\d-\d\d$' } | Sort-Object Name)
$lastFile = $all | Where-Object { $_.BaseName -ne $Today } | Select-Object -Last 1
$last = $null; if ($lastFile) { $last = Read-SizesFile $lastFile.FullName }

# 1) 폴더별 크기
$lines = $Default
$rootsFile = Join-Path $St 'sizes-roots.txt'
if (Test-Path -LiteralPath $rootsFile) { $lines = [System.IO.File]::ReadAllLines($rootsFile, $script:Utf8NoBom) }
$groups = New-Object System.Collections.ArrayList; $gmap = @{}
foreach ($l in $lines) {
    if (-not $l.Trim() -or $l.TrimStart().StartsWith('#')) { continue }
    $c = $l.Split("`t")
    if ($c.Count -lt 2) { continue }
    $name = $c[0].Trim()
    if (-not $gmap.ContainsKey($name)) { $gmap[$name] = New-Object System.Collections.ArrayList; [void]$groups.Add($name) }
    $skip = @(); if ($c.Count -ge 3 -and $c[2].Trim()) { $skip = @($c[2].Split(',') | ForEach-Object { $_.Trim() } | Where-Object { $_ }) }
    $nm = @(); if ($c.Count -ge 4 -and $c[3].Trim()) { $nm = @($c[3].Split(',') | ForEach-Object { $_.Trim() } | Where-Object { $_ }) }
    [void]$gmap[$name].Add(@($c[1].Trim(), $skip, $nm))
}
$rows = New-Object System.Collections.ArrayList
$seen = @{}; $late = @(); $denied = 0; $filled = 0; $missed = 0
$total = [System.Diagnostics.Stopwatch]::StartNew(); $left = $groups.Count
foreach ($g in $groups) {
    # 이 묶음에 줄 시간: 남은 합계 시간 ÷ 남은 묶음 수(최대 $LimitSec 초, 앞 묶음이 다 써도 $MinSec 초)
    $budget = [math]::Min($LimitSec, [math]::Max($MinSec, ($TotalSec - $total.Elapsed.TotalSeconds) / $left)); $left--
    # 폴더 차례: 지난번에 다 못 잰 폴더를 앞에, 지난번에 다 잰 폴더를 뒤에(각각 원래 차례)
    $first = New-Object System.Collections.ArrayList; $then = New-Object System.Collections.ArrayList
    foreach ($ent in $gmap[$g]) {
        foreach ($d in (Expand-Root $ent[0] $ent[1])) {
            if ($seen.ContainsKey($d.FullName)) { continue }   # 두 묶음에 겹치는 폴더는 한 번만
            $seen[$d.FullName] = 1
            $o = $null; if ($last -and $last.Rows.ContainsKey($d.FullName)) { $o = $last.Rows[$d.FullName] }
            $it = [pscustomobject]@{ Dir = $d; Nm = $ent[2] }
            if ($o -and -not $o.Part -and -not $o.Stale) { [void]$then.Add($it) } else { [void]$first.Add($it) }
        }
    }
    $clock = [System.Diagnostics.Stopwatch]::StartNew(); $over = $false; $n = 0; $u = 0
    foreach ($it in @($first) + @($then)) {
        $d = $it.Dir
        if (-not $over -and $clock.Elapsed.TotalSeconds -gt $budget) { $over = $true }
        $part = $null
        if (-not $over) {
            $m = Measure-Dir -Root $d.FullName -Clock $clock -LimitSec $budget -SkipNames $it.Nm
            $denied += $m.Denied
            $row = [pscustomobject]@{ KB = [math]::Round($m.Bytes / 1024); Path = $d.FullName; Count = $m.Count; Part = (-not $m.Complete); Stale = '' }
            if ($m.Complete) { [void]$rows.Add($row); continue }
            $over = $true; $part = $row
        }
        # 시간 넘겨 못 잰 폴더: 지난 기록 값을 옮긴다(이미 옮긴 값이면 처음 날짜 그대로). 지난 기록에도 없으면 재다 멈춘 값(일부만)만 남긴다
        $o = $null; if ($last -and $last.Rows.ContainsKey($d.FullName)) { $o = $last.Rows[$d.FullName] }
        if ($o -and -not $o.Part) {
            [void]$rows.Add([pscustomobject]@{ KB = $o.KB; Path = $d.FullName; Count = $o.Count; Part = $false; Stale = $(if ($o.Stale) { $o.Stale } else { '지난 값(' + $lastFile.BaseName + ')' }) })
            $n++
        } else {
            if ($part) { [void]$rows.Add($part) }
            $u++
        }
    }
    if ($over) {
        $parts = @(); if ($n) { $parts += ([string]$n + '곳 지난 값') }; if ($u) { $parts += ([string]$u + '곳 못 잼') }
        $late += ($g + '(' + ($parts -join ', ') + ')')
        $filled += $n; $missed += $u
    }
}
$cur = @{}; foreach ($r in $rows) { $cur[$r.Path] = $r }

# 2) 폴더가 아닌 기록(읽기만)
$disk = Get-DiskInfo
$usedKB = ($disk.SizeBytes - $disk.FreeBytes) / 1024
$sysKB = 0; $sysNames = @()
try {
    foreach ($f in (New-Object System.IO.DirectoryInfo(($env:SystemDrive + '\'))).GetFiles()) {
        if (@('pagefile.sys', 'swapfile.sys', 'hiberfil.sys') -contains $f.Name.ToLowerInvariant()) { $sysKB += $f.Length / 1024; $sysNames += $f.Name }
    }
} catch { }
$inKB = 0; foreach ($r in $rows) { $inKB += $r.KB }
$outKB = $usedKB - $inKB - $sysKB
$outD = ''
if ($last -and $last.Meta.ContainsKey('잰 곳 밖') -and -not $last.Meta.ContainsKey('시간 넘김') -and $late.Count -eq 0) {
    $outD = (Format-Num (($outKB - $last.Meta['잰 곳 밖'].KB) * 1024 / 1e9) '+0;-0;0')
}
$meta = New-Object System.Collections.ArrayList
[void]$meta.Add(@($sysKB, '시스템 파일', $(if ($sysNames.Count) { ($sysNames -join ' · ') + ' ' + (Format-SizeKB $sysKB) + '(잰 곳 밖 계산에서 뺌, 메모리 상황에 따라 크기가 바뀜)' } else { '없음 또는 못 읽음' })))
[void]$meta.Add(@(0, '권한', $(if ($denied) { '못 읽은 폴더 ' + $denied + '곳(관리자 전용 등, 그 안은 잰 곳 밖으로 셈)' } else { '다 읽음' })))
if ($late.Count) { [void]$meta.Add(@(0, '시간 넘김', (($late -join ' · ') + ': 시간 안에 다 못 잼(모두 약 ' + $TotalSec + '초를 묶음마다 나눠 씀, 묶음마다 최대 ' + $LimitSec + '초). 지난 값은 앞 기록을 옮긴 것, 못 잰 곳은 잰 곳 밖으로 셈'))) }
[void]$meta.Add(@($outKB, '잰 곳 밖', ((Format-SizeKB $outKB) + ' = 쓰는 공간 ' + (Format-SizeKB $usedKB) + ' - 잰 곳 합 ' + (Format-SizeKB $inKB) + ' - 시스템 파일 ' + (Format-SizeKB $sysKB) +
    $(if ($outD) { ', 전날 ' + $outD + 'GB' } else { '' }) + $(if ($missed) { ', 시간 넘겨 ' + $missed + '곳 못 잰 날이라 부풀려짐' } else { '' }) + $(if ($filled) { ', ' + $filled + '곳은 지난 값' } else { '' }))))

# 3) 지난 기록보다 늘어난 곳: 늘어난 KB 큰 순서. 일부만 잰 줄 · 지난 값으로 채운 줄은 뺀다.
#   지난 기록에 없던 폴더는 그 기록 뒤에 생긴 것만 전체 크기로 센다(재는 곳을 넓히면 처음 잰 오래된 폴더가 전부 "새로 생김"이 되므로)
function Get-Delta {
    param($Old, [datetime]$Since)
    $out = New-Object System.Collections.ArrayList
    foreach ($r in $rows) {
        if ($r.Part -or $r.Stale) { continue }
        if ($Old.Rows.ContainsKey($r.Path)) {
            $o = $Old.Rows[$r.Path]
            if ($o.Part -or $o.Stale) { continue }
            [void]$out.Add([pscustomobject]@{ KB = $r.KB - $o.KB; Path = $r.Path; Tag = ''; Now = $r.KB })
        } else {
            $born = $null
            try { $born = (Get-Item -LiteralPath $r.Path -Force -ErrorAction Stop).CreationTime } catch { continue }
            if ($born -le $Since) { continue }
            [void]$out.Add([pscustomobject]@{ KB = $r.KB; Path = $r.Path; Tag = ' (새로 생김)'; Now = $r.KB })
        }
    }
    @($out | Sort-Object KB -Descending)
}
$grown = ''; $items = New-Object System.Collections.ArrayList; $held = @()
$lvl = @{}; $lday = @{}
$lv = Join-Path $St 'grown.tsv'
if (Test-Path -LiteralPath $lv) {
    foreach ($l in [System.IO.File]::ReadAllLines($lv, $script:Utf8NoBom)) {
        $c = $l.Split("`t"); if ($c.Count -lt 3) { continue }
        if (Test-Path -LiteralPath $c[0]) { $lvl[$c[0]] = [double]::Parse($c[1], $script:Inv); $lday[$c[0]] = $c[2] }
    }
}
foreach ($p in @($lvl.Keys)) {   # 지금 크기가 기준보다 작으면 기준을 낮춘다(정리한 뒤 다시 늘면 새 증가)
    if ($cur.ContainsKey($p) -and -not $cur[$p].Part -and -not $cur[$p].Stale -and $cur[$p].KB -lt $lvl[$p]) { $lvl[$p] = $cur[$p].KB; $lday[$p] = $Today }
}
if ($last) {
    $dl = Get-Delta $last $lastFile.LastWriteTime
    $grown = (@($dl | Where-Object { $_.KB -ge $ListKB } | Select-Object -First 5 | ForEach-Object { (Get-ShortPath $_.Path) + ' +' + (Format-SizeKB $_.KB) + $_.Tag }) -join ', ')
    # 3-2) 원인별 기준: 하루
    foreach ($x in @($dl | Where-Object { $_.KB -ge $GrowKB } | Select-Object -First 3)) {
        $s = Get-ShortPath $x.Path
        [void]$items.Add([pscustomobject]@{ Key = $s; Text = ($s + ' 하루 +' + (Format-SizeKB $x.KB) + $x.Tag); IsNew = $false })
        if ($x.KB -ge $Grow7KB) { $lvl[$x.Path] = $x.Now; $lday[$x.Path] = $Today }
    }
}
# 3-3) 원인별 기준: 3~7일 전 기록 가운데 가장 오래된 것과 견줌
$wkFile = $all | Where-Object { $_.BaseName -ne $Today } | Where-Object {
    $d = [datetime]::ParseExact($_.BaseName, 'yyyy-MM-dd', $script:Inv); $d -ge $TodayD.AddDays(-7) -and $d -le $TodayD.AddDays(-3)
} | Select-Object -First 1
$newCount = 0
if ($wkFile) {
    $wsince = $wkFile.BaseName.Substring(5)
    foreach ($x in @(Get-Delta (Read-SizesFile $wkFile.FullName) $wkFile.LastWriteTime | Where-Object { $_.KB -ge $Grow7KB })) {
        $s = Get-ShortPath $x.Path
        if ($lvl.ContainsKey($x.Path) -and ($x.Now - $lvl[$x.Path]) -lt $Grow7KB) {
            $held += ($s + ' ' + $wsince + ' 이후 +' + (Format-SizeKB $x.KB) + '(' + $lday[$x.Path] + ' 뒤 ' + $Grow7GB + 'GB 더 늘지 않음)'); continue
        }
        if ($newCount -ge 3) { continue }
        $after = ''
        if ($lvl.ContainsKey($x.Path)) { $after = '(' + $lday[$x.Path].Substring(5) + ' 뒤 새로 +' + (Format-SizeKB ($x.Now - $lvl[$x.Path])) + ')' }
        [void]$items.Insert($newCount, [pscustomobject]@{ Key = $s; Text = ($s + ' ' + $wsince + ' 이후 +' + (Format-SizeKB $x.KB) + $x.Tag + $after); IsNew = $true })
        $newCount++
        $lvl[$x.Path] = $x.Now; $lday[$x.Path] = $Today
    }
}
# Docker 안 쓰는 볼륨(지워도 되는지는 사람이 판단)
$dvol = 0
$dk = Get-Command docker -ErrorAction SilentlyContinue
if ($dk) {
    $r = Invoke-Native -File $dk.Source -Arguments @('system', 'df', '--format', '{{.Type}}\t{{.Reclaimable}}') -TimeoutSec 30
    if ($r.Code -eq 0) {
        foreach ($l in ($r.Out -split "`r?`n")) {
            $m = [regex]::Match($l, '^Local Volumes\s+([\d.]+)\s*(GB|MB|kB|B)\b')
            if ($m.Success) {
                $v = [double]::Parse($m.Groups[1].Value, $script:Inv)
                $dvol = $(switch ($m.Groups[2].Value) { 'GB' { $v } 'MB' { $v / 1000 } default { 0 } })
            }
        }
    }
}
if ($dvol -ge $DockerGB) { [void]$items.Add([pscustomobject]@{ Key = 'Docker 안 쓰는 볼륨'; Text = ('Docker 안 쓰는 볼륨 ' + (Format-Num $dvol '0') + 'GB'); IsNew = $false }) }

# 알릴 것: 며칠 기준의 새 증가는 바로, 하루 기준 · Docker 는 같은 곳을 $QuietDays 일 안에 알린 적이 없을 때만. 같은 곳이 둘 다 걸리면 하나만
$al = Join-Path $St 'alerted.tsv'
$alerted = @{}; $keep = @()
if (Test-Path -LiteralPath $al) {
    $from = $TodayD.AddDays(-$QuietDays).ToString('yyyy-MM-dd')
    foreach ($l in [System.IO.File]::ReadAllLines($al, $script:Utf8NoBom)) {
        $c = $l.Split("`t"); if ($c.Count -lt 2) { continue }
        if ($c[0] -ge $from) { $alerted[$c[1]] = 1; $keep += $l }
    }
}
$fresh = @(); $done = @{}
foreach ($it in $items) {
    if ($done.ContainsKey($it.Key)) { continue }
    $done[$it.Key] = 1
    if (-not $it.IsNew -and $alerted.ContainsKey($it.Key)) { continue }
    $fresh += $it.Text; $keep += ($Today + "`t" + $it.Key)
}
$why = @($items | ForEach-Object { $_.Text })
$big = @($rows | Sort-Object KB -Descending | Select-Object -First 6 | ForEach-Object { '  ' + (Format-SizeKB $_.KB) + ' ' + (Get-ShortPath $_.Path) + $(if ($_.Part) { ' (일부만)' } elseif ($_.Stale) { ' (' + $_.Stale + ')' } else { '' }) })
$res = [pscustomobject]@{
    HasLast = [bool]$last; Grown = $grown; Why = $why; Fresh = $fresh; Held = $held
    OutGB = (Format-Num ($outKB * 1024 / 1e9) '0'); OutDelta = $outD; Late = ($late -join ' · '); DockerGB = $dvol; Big = $big
    Rows = $rows.Count; File = $OutPath
}

if ($Dry) {
    '폴더 ' + $rows.Count + '곳 · 잰 곳 밖 ' + $res.OutGB + 'GB' + $(if ($outD) { '(전날 ' + $outD + 'GB)' } else { '' }) + $(if ($late.Count) { ' · 시간 넘김: ' + $res.Late } else { '' })
    '늘어난 곳: ' + $(if ($grown) { $grown } elseif ($last) { '없음' } else { '지난 기록 없음' })
    '알림 조건: ' + $(if ($why.Count) { $why -join ', ' } else { '없음' })
    if ($fresh.Count) { '알림 띄울 것: ' + ($fresh -join ', ') }
    if ($held.Count) { '며칠 기준에 걸렸지만 이미 알린 증가라 뺀 것: ' + ($held -join ', ') }
    '크기 큰 곳:'
    $big
    foreach ($m in $meta) { $m[1] + ': ' + $m[2] }
    exit 0
}

# 4) 기록
$sb = New-Object System.Text.StringBuilder
foreach ($r in @($rows | Sort-Object KB -Descending)) { [void]$sb.Append(((Format-Num $r.KB '0') + "`t" + $r.Path + "`t" + $r.Count + "`t" + $(if ($r.Part) { '1' } else { '' }) + "`t" + $r.Stale + "`n")) }
foreach ($m in $meta) { [void]$sb.Append(((Format-Num $m[0] '0') + "`t@" + $m[1] + "`t`t`t" + $m[2] + "`n")) }
Write-Utf8 $OutPath $sb.ToString()
Write-Utf8 $lv ((@($lvl.Keys | Sort-Object | ForEach-Object { $_ + "`t" + (Format-Num $lvl[$_] '0') + "`t" + $lday[$_] }) -join "`n") + "`n")
Write-Utf8 $al (($keep -join "`n") + "`n")
$old = @(Get-ChildItem -LiteralPath $Sz -Filter '*.tsv' -ErrorAction SilentlyContinue | Where-Object { $_.BaseName -match '^\d{4}-\d\d-\d\d$' } | Sort-Object Name)
if ($old.Count -gt $KeepDays) { foreach ($f in $old[0..($old.Count - $KeepDays - 1)]) { Remove-Own $f.FullName } }
$res
