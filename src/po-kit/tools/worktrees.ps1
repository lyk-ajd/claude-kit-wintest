# 다 쓴 작업 폴더(git 워크트리) 검사. 보고만 한다: 아무것도 지우거나 옮기지 않는다.
# 맥 판 tools/worktrees.py 의 판단을 git 명령으로 옮겼다.
#   worktrees.ps1                  표를 화면에 내고 state\worktrees.json 에 남김
#   worktrees.ps1 -Root <폴더>      기준 폴더(기본 %USERPROFILE%\orca\projects, 환경 변수 PCOPT_PROJECTS_DIR 로도 바꿈). 없으면 0건으로 조용히 끝
#   worktrees.ps1 -IdleDays 7      "다 씀"으로 보는 쉰 날수(기본 7)
#   worktrees.ps1 -MaxSeconds 3600 실행 전체 상한(초, 기본 3600). -SizeSec 120 은 후보 하나의 크기 재기 상한(초)
# 기준 폴더 아래 저장소마다 git worktree list 로 딸린 작업 폴더를 찾는다(저장소 본체 폴더는 대상 아님).
# "확실히 다 씀"(모두 맞아야 함):
#   마지막 활동이 IdleDays 일 이상 · 미커밋 0 · 원격(원격이 없으면 기본 브랜치)에 없는 커밋 0
#   · 열린 PR 0(원격이 GitHub 이고 gh 로 확인할 수 있을 때만. 확인 못 하면 후보 아님. 기본 브랜치에 이미 합쳐진 곳은 PR 이 의미 없어 확인하지 않음)
# 마지막 활동 = 마지막 커밋 · HEAD 이동 · 파일 수정(node_modules · 빌드 산출물 제외) 중 가장 늦은 것.
# 맥 판과 다른 점(윈도우판은 확인하지 않음): Orca 탭이 떠 있는지, 그 폴더를 작업 위치로 쓰는 프로세스, Claude 대화 기록의 마지막 입력.
#   그래서 "확실히 다 씀"은 후보일 뿐이고 지우기 전에 사람이 확인한다. 지우는 일은 이 스크립트가 하지 않는다.
# 시간 안에 다 못 잰 크기는 「약 0.0GB」로 쓰지 않고 「못 잼(○GB 이상)」으로 쓰고, 다 잰 지난 값이 있으면 날짜와 함께 붙인다(맥 판과 같은 뜻).
#   왜(맥 판 작성자 12-21): PC 가 잠든 사이 도는 날은 시간 안에 다 못 재서 큰 폴더가 「약 0.0GB」로 적혀 지울 값어치가 없어 보였다.
# 실행 전체 상한(-MaxSeconds): 실제 시계(Get-Date)로 재서 PC 가 잠든 시간도 센다. 넘으면 남은 작업 폴더는 검사하지 않고
#   worktrees.json 은 지난 검사 결과 그대로 둔다(표를 반만 쓰면 지난 값이 끊긴다). 끄는 것은 자기가 띄운 gh 뿐이다.
param(
    [string]$Root = $(if ($env:PCOPT_PROJECTS_DIR) { $env:PCOPT_PROJECTS_DIR } else { Join-Path $env:USERPROFILE 'orca\projects' }),
    [int]$IdleDays = 7,
    [int]$MaxSeconds = 3600,
    [int]$SizeSec = 120
)
$ErrorActionPreference = 'Continue'
. (Join-Path $PSScriptRoot 'lib.ps1')
Initialize-Encoding

$AgentDir = Split-Path -Parent $PSScriptRoot
$St = Join-Path $AgentDir 'state'
$SkipNames = @('node_modules', '.next', '.turbo', '.git', 'dist', 'build', 'out', 'coverage', '.cache', '__pycache__', '.vercel', '.pnpm-store')

function ConvertTo-DayText {
    # ConvertFrom-Json 은 PowerShell 7 에서 날짜 꼴 글자를 날짜 값으로 바꾼다. 어느 쪽이든 yyyy-MM-dd 글자로
    param($Value)
    if ($Value -is [datetime]) { return $Value.ToString('yyyy-MM-dd', $script:Inv) }
    $txt = [string]$Value
    if ($txt.Length -ge 10) { return $txt.Substring(0, 10) }
    return $txt
}

function Get-PrevSizes {
    # 지난 worktrees.json 에서 경로마다 마지막으로 다 잰 크기 { size_gb, at }. 그날도 다 못 쟀거나 후보가 아니면 그 전 값을 이어받는다
    $map = @{}
    $file = Join-Path $St 'worktrees.json'
    if (-not (Test-Path -LiteralPath $file)) { return $map }
    try {
        $old = (Read-Utf8 $file) | ConvertFrom-Json
        $oldAt = ConvertTo-DayText $old.at
        foreach ($w in @($old.worktrees)) {
            if ($null -eq $w -or -not $w.path) { continue }
            if ($w.size_complete -eq $true -and $null -ne $w.size_gb) {
                $map[[string]$w.path] = [pscustomobject]@{ size_gb = [double]$w.size_gb; at = $oldAt }
            } elseif ($w.size_prev) {
                $map[[string]$w.path] = [pscustomobject]@{ size_gb = [double]$w.size_prev.size_gb; at = (ConvertTo-DayText $w.size_prev.at) }
            }
        }
    } catch { }
    return $map
}

function Get-LastCheckText {
    $file = Join-Path $St 'worktrees.json'
    if (-not (Test-Path -LiteralPath $file)) { return '없음' }
    try {
        $old = (Read-Utf8 $file) | ConvertFrom-Json
        if ($old.at -is [datetime]) { return $old.at.ToString('yyyy-MM-dd HH:mm', $script:Inv) }
        return [string]$old.at
    } catch { return '읽지 못함' }
}

function Get-Left {
    # 실행 전체 상한까지 남은 초(실제 시계)
    return ($Deadline - (Get-Date)).TotalSeconds
}

function Get-Cap {
    # 한 번 재는 상한(초)을 남은 시간 안으로
    param([int]$Budget)
    return [int][math]::Min($Budget, [math]::Floor((Get-Left)))
}

function Get-SizeText {
    # 지우면 돌아올 크기 글. 시간 안에 다 못 잰 곳은 「못 잼(○GB 이상)」, 다 잰 지난 값이 있으면 붙인다
    param($Row)
    if ($null -eq $Row.size_gb) { return '' }
    $tail = ' (pnpm 하드링크는 겹쳐 셈)'
    if ($Row.size_complete) { return ', 크기 합 약 ' + (Format-Num $Row.size_gb '0.0') + 'GB' + $tail }
    $prevText = ''
    if ($Row.size_prev) { $prevText = ', 지난 값 ' + (Format-Num $Row.size_prev.size_gb '0.0') + 'GB · ' + ([string]$Row.size_prev.at).Substring(5) }
    return ', 크기 합 못 잼(' + (Format-Num $Row.size_gb '0.0') + 'GB 이상' + $prevText + ')' + $tail
}

function Get-GitLines {
    # 한 줄씩 문자열 배열로 돌려준다. 실패하면 $LASTEXITCODE 가 0 이 아님
    param([string]$Dir)
    $a = @('-C', $Dir) + $args
    $o = & git @a 2>$null
    if ($null -eq $o) { return @() }
    return @($o | ForEach-Object { [string]$_ })
}

if (-not (Get-Command git -ErrorAction SilentlyContinue)) { Write-Output '[worktrees] git 이 없어 건너뜀'; exit 0 }
if (-not (Test-Path -LiteralPath $Root)) { Write-Output '[worktrees] 작업 폴더 0곳 검사 (기준 폴더 없음)'; exit 0 }

$now = Get-Date
$Deadline = $now.AddSeconds($MaxSeconds)
$prevSizes = Get-PrevSizes   # worktrees.json 을 덮어쓰기 전에 읽는다
$checked = 0
$rows = @()

foreach ($repo in @(Get-ChildItem -LiteralPath $Root -Directory -Force -ErrorAction SilentlyContinue)) {
    if (-not (Test-Path -LiteralPath (Join-Path $repo.FullName '.git'))) { continue }
    $lines = Get-GitLines $repo.FullName worktree list --porcelain
    if ($LASTEXITCODE -ne 0) { continue }
    # 기본 브랜치: origin 의 기본 > main > master
    $base = $null
    $sym = @(Get-GitLines $repo.FullName symbolic-ref --short refs/remotes/origin/HEAD)
    if ($sym.Count -gt 0 -and $sym[0]) { $base = $sym[0] }
    if (-not $base) {
        foreach ($cand in @('main', 'master')) {
            $null = Get-GitLines $repo.FullName rev-parse --verify -q ('refs/heads/' + $cand)
            if ($LASTEXITCODE -eq 0) { $base = $cand; break }
        }
    }
    # worktree list 를 블록으로 나눈다. 첫 블록이 저장소 본체
    $paths = @()
    foreach ($l in $lines) { if ($l.StartsWith('worktree ')) { $paths += ($l.Substring(9) -replace '/', '\') } }
    for ($i = 1; $i -lt $paths.Count; $i++) {
        $wt = $paths[$i]
        if (-not (Test-Path -LiteralPath $wt)) { continue }
        if ((Get-Left) -le 0) {
            # 표를 반만 쓰면 지난 값이 끊기므로 지난 검사 결과를 통째로 둔다
            Write-Output ('[worktrees] 실행 ' + [int][math]::Round($MaxSeconds / 60) + '분 상한을 넘겨 작업 폴더 ' + $checked + '곳까지만 검사하고 멈춤(PC 가 잠든 사이 돈 것일 수 있음). worktrees.json 은 지난 검사(' + (Get-LastCheckText) + ') 그대로')
            exit 0
        }
        $checked++
        $why = @()
        $branch = ((Get-GitLines $wt branch --show-current) | Select-Object -First 1)
        $dirty = @(Get-GitLines $wt status --porcelain).Count
        if ($dirty -gt 0) { $why += ('미커밋 ' + $dirty) }

        $hasRemote = (@(Get-GitLines $wt remote).Count -gt 0)
        $ahead = $null
        if ($hasRemote) {
            $r = @(Get-GitLines $wt rev-list --count HEAD --not --remotes)
            if ($LASTEXITCODE -eq 0 -and $r.Count -gt 0) { $ahead = [int]$r[0] }
            $aheadBase = '원격'
        } elseif ($base) {
            $r = @(Get-GitLines $wt rev-list --count HEAD --not $base)
            if ($LASTEXITCODE -eq 0 -and $r.Count -gt 0) { $ahead = [int]$r[0] }
            $aheadBase = $base
        }
        if ($null -eq $ahead) { $why += '커밋 확인 못 함' }
        elseif ($ahead -gt 0) { $why += ($aheadBase + ' 에 없는 커밋 ' + $ahead) }

        # 기본 브랜치에 합쳐졌나
        $kind = ''
        if ($base) {
            $m = @(Get-GitLines $wt rev-list --count HEAD --not $base)
            if ($LASTEXITCODE -eq 0 -and $m.Count -gt 0 -and [int]$m[0] -eq 0) {
                $h = (Get-GitLines $wt rev-parse HEAD) | Select-Object -First 1
                $b = (Get-GitLines $wt rev-parse $base) | Select-Object -First 1
                if ($h -eq $b) { $kind = '바뀐 것 없음' } else { $kind = '머지됨' }
            }
        }

        # 열린 PR (원격이 있고 브랜치가 기본 브랜치가 아니고, 합쳐진 곳이 아닐 때만 본다)
        if ($hasRemote -and $branch -and @('main', 'master', 'develop') -notcontains $branch -and -not $kind) {
            $url = ((Get-GitLines $wt remote get-url origin) | Select-Object -First 1)
            $gh = Get-Command gh -ErrorAction SilentlyContinue
            $mm = [regex]::Match([string]$url, 'github\.com[:/]([^/]+/[^/.]+)')
            if (-not $mm.Success -or -not $gh -or (Get-Left) -le 0) { $why += 'PR 확인 못 함' }   # 실행 상한을 넘기면 gh 를 부르지 않는다
            else {
                $ghSec = [int][math]::Max(1, [math]::Min(30, [math]::Floor((Get-Left))))
                $res = Invoke-Native -File $gh.Source -Arguments @('pr', 'list', '--repo', $mm.Groups[1].Value, '--head', $branch, '--state', 'open', '--json', 'number', '--jq', 'length') -TimeoutSec $ghSec
                if ($res.TimedOut -or $res.Code -ne 0) { $why += 'PR 확인 못 함' }
                else {
                    # 개수를 gh 가 세어 숫자로 준다(Windows PowerShell 5.1 의 ConvertFrom-Json 은 빈 배열도 1개로 셈)
                    $n = -1
                    $s = ([string]$res.Out).Trim()
                    if ($s -match '^\d+$') { $n = [int]$s }
                    if ($n -lt 0) { $why += 'PR 확인 못 함' } elseif ($n -gt 0) { $why += ('열린 PR ' + $n) }
                }
            }
        }

        # 마지막 활동
        $times = @()
        foreach ($t in @((Get-GitLines $wt log -1 --format=%ct), (Get-GitLines $wt log -g -1 --format=%ct HEAD))) {
            if ($t -and ([string]$t) -match '^\d+$') { $times += [double]$t }
        }
        $last = [datetime]'1970-01-01'
        if ($times.Count -gt 0) { $last = ([datetime]'1970-01-01').AddSeconds(($times | Measure-Object -Maximum).Maximum).ToLocalTime() }
        foreach ($f in (Get-TreeFiles -Root $wt -LimitSec (Get-Cap 20) -SkipDirNames $SkipNames)) { if ($f.LastWriteTime -gt $last) { $last = $f.LastWriteTime } }
        if (-not $script:TreeComplete) { $why += '최근 활동을 시간 안에 다 확인 못 함' }
        $idle = [math]::Max(0, ($now - $last).TotalDays)
        if ($idle -lt $IdleDays) { $why += ((Format-Num $idle '0.0') + '일 전 활동') }

        $row = [ordered]@{
            name = (Split-Path -Leaf $wt); path = $wt; repo = $repo.Name; branch = $branch
            last = $last.ToString('yyyy-MM-dd'); idle_days = [math]::Round($idle, 1)
            dirty = $dirty; ahead = $ahead; merged = $kind
            done = ($why.Count -eq 0); why_not = $why
        }
        if ($why.Count -eq 0) {
            # 후보만 크기를 잰다. 하드링크(pnpm)는 겹쳐 세므로 지우면 실제로 돌아오는 양보다 클 수 있다
            if ((Get-Left) -gt 0) { $sz = Get-TreeSize -Root $wt -LimitSec (Get-Cap $SizeSec) }
            else { $sz = [pscustomobject]@{ Bytes = [double]0; Count = 0; Complete = $false } }   # 실행 상한을 넘김: 재지 않고 「못 잼」
            $row.size_gb = [math]::Round($sz.Bytes / 1e9, 2)
            $row.size_complete = $sz.Complete
            $ign = @()
            foreach ($l in (Get-GitLines $wt status --porcelain --ignored)) {
                if ($l.StartsWith('!! ')) {
                    $p = $l.Substring(3).TrimEnd('/')
                    $segs = $p -split '/'
                    $isBuild = $false
                    foreach ($s in $segs) { if ($SkipNames -contains $s) { $isBuild = $true } }
                    if (-not $isBuild) { $ign += $p }
                }
            }
            $row.ignored_files = @($ign | Select-Object -First 12)
        }
        # 다 못 잰 날 · 후보가 아닌 날에도 마지막으로 다 잰 값을 이어 둔다(다음 날 「지난 값」으로 쓰려고)
        if (($null -eq $row.size_complete -or $row.size_complete -eq $false) -and $prevSizes.ContainsKey($wt)) { $row.size_prev = $prevSizes[$wt] }
        $rows += [pscustomobject]$row
    }
}

foreach ($r in ($rows | Sort-Object -Property @{ Expression = { -1 * $_.idle_days } })) {
    $nm = $r.name; if ($nm.Length -gt 26) { $nm = $nm.Substring(0, 26) }
    if ($r.done) {
        $sizeText = Get-SizeText $r
        $ignText = ''
        if ($r.ignored_files.Count -gt 0) { $ignText = ', git 에 없는 파일: ' + ($r.ignored_files -join ' ') }
        Write-Output ('{0,-26} 마지막 {1} ({2}일) 확실히 다 씀: {3}{4}{5}' -f $nm, $r.last, (Format-Num $r.idle_days '0.0'), $(if ($r.merged) { $r.merged } else { '원격에 올라가 있음' }), $sizeText, $ignText)
    } else {
        Write-Output ('{0,-26} 마지막 {1} ({2}일) 남김: {3}' -f $nm, $r.last, (Format-Num $r.idle_days '0.0'), (($r.why_not | Select-Object -First 4) -join ', '))
    }
}
$doneCount = @($rows | Where-Object { $_.done }).Count
$partCount = @($rows | Where-Object { $_.done -and $_.size_complete -eq $false }).Count
$partText = ''
if ($partCount -gt 0) { $partText = ', 크기를 시간 안에 다 못 잰 곳 ' + $partCount + '곳' }
Write-Output ('[worktrees] 작업 폴더 ' + $rows.Count + '곳 검사, 확실히 다 씀 ' + $doneCount + '곳' + $partText + ' (보고만, 지우지 않음)')

try {
    $json = [pscustomobject]@{ at = $now.ToString('yyyy-MM-dd HH:mm'); idle_days = $IdleDays; worktrees = @($rows) } | ConvertTo-Json -Depth 6
    Write-Utf8 (Join-Path $St 'worktrees.json') $json
} catch { }
exit 0
