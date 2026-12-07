# pc-optimizer 주간 실행: 측정 → 헤드리스 Claude(claude -p)가 판단 · 보고 → 정해진 도구로만 휴지통으로 정리 → 보고서.
#   run.ps1        실제 실행
#   run.ps1 -Dry   시험 실행: Claude 를 한 번 부르지만(비용이 듦) 그가 쓴 정리 블록은 기록만 하고 실행하지 않는다. 보고서는 reports\<날짜>-dry.md
# 판단과 실행을 나눈다: Claude 는 명령 도구를 받지 않고(--disallowedTools), 맨 끝 "정리:" 블록에 쓴 항목 이름과 --keep 만
#   이 스크립트가 골라 tools\clean.ps1 로 실행한다(모르는 줄은 버리고 run.log 에 남김).
# 작성자 기본값: 모델 sonnet, 1회 비용 상한 2달러. 바꾸려면 아래 두 줄만 고친다.
# 환경 변수(시험용): PCOPT_CLAUDE=<claude 실행 파일 대신 쓸 파일>, PCOPT_FAST=1(느린 측정을 줄임), PCOPT_CPU_SAMPLE_SEC=<CPU 재는 간격 초>, PCOPT_NO_NOTIFY=1
param([switch]$Dry)
$ErrorActionPreference = 'Continue'
$Model = 'sonnet'
$BudgetUsd = '2'

$AgentDir = $PSScriptRoot
. (Join-Path $AgentDir 'tools\lib.ps1')
Initialize-Encoding

$St = Join-Path $AgentDir 'state'
$Reports = Join-Path $AgentDir 'reports'
New-Item -ItemType Directory -Path $St -Force | Out-Null
New-Item -ItemType Directory -Path $Reports -Force | Out-Null
$Log = Join-Path $St 'run.log'
$Today = Get-Date -Format 'yyyy-MM-dd'
$ReportName = $Today + $(if ($Dry) { '-dry' } else { '' }) + '.md'
$ReportPath = Join-Path $Reports $ReportName
$Fast = [bool]$env:PCOPT_FAST
$Clean = Join-Path $AgentDir 'tools\clean.ps1'
$ModeName = $(if ($Dry) { 'dry' } else { 'real' })
$AllowedItems = @('temp', 'npm', 'pnpm', 'docker', 'downloads', 'safe')   # 정리 블록에서 받는 항목(selftest 는 사람이 부르는 시험용이라 뺌)

# 한 단락 측정: 실패해도 전체를 멈추지 않는다
function Get-Section {
    param([string]$Title, [scriptblock]$Body)
    try { $t = ((& $Body) | Out-String -Width 220).TrimEnd() } catch { $t = '(못 잼: ' + $_.Exception.Message + ')' }
    if (-not $t) { $t = '(없음)' }
    return ('### ' + $Title + "`n" + $t)
}

function Invoke-Clean {
    param([string]$Item, [bool]$Preview, [string[]]$KeepNames = @())
    $p = @{ Item = $Item }
    if ($Preview) { $p.DryRun = $true }
    if ($KeepNames.Count -gt 0) { $p.Keep = $KeepNames }
    $o = & $Clean @p 2>&1 | ForEach-Object { [string]$_ }
    return (@($o) -join "`n")
}

function Find-Claude {
    if ($env:PCOPT_CLAUDE) {
        if (Test-Path -LiteralPath $env:PCOPT_CLAUDE) { return $env:PCOPT_CLAUDE }
        return $null
    }
    # npm 전역 설치는 claude.ps1 과 claude.cmd 를 같이 만든다. .ps1 은 Start-Process 로 띄울 수 없어 실행 파일(.exe · .cmd)만 고른다
    $c = Get-Command claude -CommandType Application -All -ErrorAction SilentlyContinue | Where-Object { $_.Source -match '\.(exe|cmd|bat)$' } | Select-Object -First 1
    if ($c) { return $c.Source }
    foreach ($p in @((Join-Path $env:USERPROFILE '.local\bin\claude.exe'), (Join-Path $env:APPDATA 'npm\claude.cmd'), (Join-Path $env:LOCALAPPDATA 'Programs\claude\claude.exe'))) {
        if (Test-Path -LiteralPath $p) { return $p }
    }
    return $null
}

function Invoke-Weekly {
    Write-Log $Log ('시작 ' + $ModeName)

    $claude = Find-Claude
    if (-not $claude) {
        Write-Log $Log 'claude 명령을 찾지 못함 → 건너뜀'
        Send-Notice 'pc-optimizer 실행 못 함' ('claude 명령을 찾지 못했어요. 기록: ' + $Log)
        return 1
    }

    # 1) 추세 한 줄(주간은 정리 전 값)
    try { & (Join-Path $AgentDir 'tools\history.ps1') -Mode $ModeName | Out-Null } catch { Write-Log $Log ('추세 기록 실패: ' + $_.Exception.Message) }

    # 2) 시작 항목 변화: 지난 실행과 비교
    $itemsFile = Join-Path $St 'startup-items.txt'
    $prevFile = $itemsFile + '.prev'
    if (Test-Path -LiteralPath $itemsFile) { Copy-Item -LiteralPath $itemsFile -Destination $prevFile -Force }
    $cur = @()
    try { $cur = @(Get-CimInstance Win32_StartupCommand -ErrorAction Stop | ForEach-Object { ('{0} | {1} | {2}' -f $_.Name, $_.Command, $_.Location) } | Sort-Object) } catch { }
    Write-Utf8 $itemsFile ((@($cur) -join "`n") + "`n")
    if (Test-Path -LiteralPath $prevFile) {
        $old = @((Read-Utf8 $prevFile) -split "`r?`n" | Where-Object { $_ })
        $diff = @(Compare-Object -ReferenceObject $old -DifferenceObject $cur | ForEach-Object { $(if ($_.SideIndicator -eq '=>') { '새로 생김: ' } else { '사라짐: ' }) + $_.InputObject })
        $startupDiff = $(if ($diff.Count -eq 0) { '변화 없음' } else { $diff -join "`n" })
    } else {
        $startupDiff = '첫 실행이라 비교 기준 없음 (이번 목록이 기준)'
    }

    # 3) 측정(읽기만)
    $sec = @()
    $sec += Get-Section '이 PC' {
        $cs = Get-CimInstance Win32_ComputerSystem
        $os = Get-CimInstance Win32_OperatingSystem
        $cpu = Get-CimInstance Win32_Processor | Select-Object -First 1
        ('{0} {1} · {2} · 메모리 {3}GB · {4} {5} · 회사 도메인 가입: {6}' -f $cs.Manufacturer, $cs.Model, $cpu.Name.Trim(), [math]::Round($cs.TotalPhysicalMemory / 1073741824), $os.Caption, $os.Version, $cs.PartOfDomain)
    }
    $sec += Get-Section '디스크 (Win32_LogicalDisk, 10진수 GB)' {
        Get-CimInstance Win32_LogicalDisk -Filter 'DriveType=3' | Select-Object DeviceID, @{n = 'SizeGB'; e = { [math]::Round($_.Size / 1e9) } }, @{n = 'FreeGB'; e = { [math]::Round($_.FreeSpace / 1e9) } } | Format-Table -AutoSize
    }
    $sec += Get-Section '메모리 (KB 단위)와 메모리 많이 쓰는 프로세스 8개 (WS 는 GB)' {
        Get-CimInstance Win32_OperatingSystem | Select-Object Caption, Version, TotalVisibleMemorySize, FreePhysicalMemory | Format-List
        Get-Process | Sort-Object WS -Descending | Select-Object -First 8 Name, Id, @{n = 'WSGB'; e = { [math]::Round($_.WS / 1e9, 2) } } | Format-Table -AutoSize
    }
    $sec += Get-Section 'CPU (두 번 재서 늘어난 만큼. 100 = 코어 하나를 꽉 씀)' {
        $sample = 10
        if ($env:PCOPT_CPU_SAMPLE_SEC) { $sample = [int]$env:PCOPT_CPU_SAMPLE_SEC }
        $a = @{}
        foreach ($p in (Get-Process)) { try { if ($null -ne $p.CPU) { $a[$p.Id] = $p.CPU } } catch { } }
        Start-Sleep -Seconds $sample
        $rows = foreach ($p in (Get-Process)) {
            try { if ($null -ne $p.CPU -and $a.ContainsKey($p.Id)) { [pscustomobject]@{ Name = $p.Name; Id = $p.Id; CpuPct = [math]::Round(($p.CPU - $a[$p.Id]) / $sample * 100) } } } catch { }
        }
        $rows | Sort-Object CpuPct -Descending | Select-Object -First 5 | Format-Table -AutoSize
    }
    $sec += Get-Section '시작 프로그램 변화 (지난 실행과 비교)' { $startupDiff }
    $sec += Get-Section '현재 시작 프로그램 전체 (이름 | 명령 | 위치)' { $cur }
    $sec += Get-Section '최근 설치된 업데이트 (일부만 보임. 전체 상태는 설정 > Windows 업데이트)' {
        Get-HotFix | Sort-Object InstalledOn | Select-Object -Last 3 HotFixID, Description, InstalledOn | Format-Table -AutoSize
    }
    $sec += Get-Section 'Defender (다른 백신을 쓰면 꺼져 있는 게 정상일 수 있음)' {
        Get-MpComputerStatus | Select-Object AMServiceEnabled, AntivirusEnabled, RealTimeProtectionEnabled, AntivirusSignatureAge, QuickScanAge, FullScanAge | Format-List
    }
    $sec += Get-Section '설치된 백신 제품 (보안 센터에 등록된 것)' {
        Get-CimInstance -Namespace 'root/SecurityCenter2' -ClassName AntiVirusProduct -ErrorAction Stop | Select-Object -ExpandProperty displayName
    }
    $sec += Get-Section '임시 폴더 (TEMP)' {
        $cut = (Get-Date).AddDays(-7)
        $limit = $(if ($Fast) { 5 } else { 90 })
        $all = [double]0; $old = [double]0
        foreach ($f in (Get-TreeFiles -Root $env:TEMP -LimitSec $limit)) {
            $all += $f.Length
            if ($f.LastWriteTime -lt $cut -and $f.CreationTime -lt $cut) { $old += $f.Length }
        }
        $done = $(if ($script:TreeComplete) { '' } else { ' (시간 안에 다 못 훑음)' })
        ('전체 {0}GB, 만든 지도 고친 지도 7일 넘은 것 {1}GB{2}' -f (Format-Num ($all / 1e9) '0.00'), (Format-Num ($old / 1e9) '0.00'), $done)
    }
    $sec += Get-Section '휴지통 항목 수' {
        $c = Get-RecycleCount
        if ($null -eq $c) { '못 읽음' } else { [string]$c }
    }
    $sec += Get-Section '큰 폴더 크기 (파일 크기 합, 바로가기는 따라가지 않음. OneDrive 에 클라우드로만 있는 파일은 크기에만 잡힐 수 있음)' {
        $limit = $(if ($Fast) { 3 } else { 45 })
        $targets = @(
            @('다운로드', (Join-Path $env:USERPROFILE 'Downloads')),
            @('.claude', (Join-Path $env:USERPROFILE '.claude')),
            @('orca', (Join-Path $env:USERPROFILE 'orca')),
            @('Agents', (Join-Path $env:USERPROFILE 'Agents')),
            @('npm 캐시', (Join-Path $env:LOCALAPPDATA 'npm-cache')),
            @('pnpm', (Join-Path $env:LOCALAPPDATA 'pnpm')),
            @('Docker', (Join-Path $env:LOCALAPPDATA 'Docker')),
            @('Windows 임시', (Join-Path $env:SystemRoot 'Temp'))
        )
        foreach ($t in $targets) {
            if (-not (Test-Path -LiteralPath $t[1])) { continue }
            $s = Get-TreeSize -Root $t[1] -LimitSec $limit
            ('{0,-12} {1,8}GB  {2}{3}' -f $t[0], (Format-Num ($s.Bytes / 1e9) '0.00'), $t[1], $(if ($s.Complete) { '' } else { ' (시간 안에 다 못 잼, 이보다 큼)' }))
        }
        if ($env:OneDrive) { 'OneDrive 폴더: ' + $env:OneDrive + ' (크기는 위 목록에 넣지 않음)' }
    }
    $sec += Get-Section '폴더별 크기 비교 (매일 기록 state\sizes 의 7일 전 → 가장 최근, tools\sizes-diff.ps1)' {
        (& (Join-Path $AgentDir 'tools\sizes-diff.ps1') 2>&1 | ForEach-Object { [string]$_ }) -join "`n"
    }
    $sec += Get-Section 'WSL 배포판 디스크 파일 (크기만 보고, 건드리지 않음)' {
        $any = $false
        $lx = 'HKCU:\Software\Microsoft\Windows\CurrentVersion\Lxss'
        if (Test-Path $lx) {
            foreach ($k in (Get-ChildItem $lx -ErrorAction SilentlyContinue)) {
                $dn = $k.GetValue('DistributionName'); $bp = $k.GetValue('BasePath')
                if (-not $dn) { continue }
                $any = $true
                $vh = (([string]$bp) -replace '^\\\\\?\\', '')
                $sz = '크기 못 잼'
                $f = Join-Path $vh 'ext4.vhdx'
                if (Test-Path -LiteralPath $f) { $sz = (Format-Num ((Get-Item -LiteralPath $f).Length / 1e9) '0.0') + 'GB' }
                ('{0} | {1} | {2}' -f $dn, $vh, $sz)
            }
        }
        if (-not $any) { 'WSL 배포판 없음' }
    }
    $sec += Get-Section 'winget upgrade (보기만, 올리지 않는다)' {
        $w = Get-Command winget -ErrorAction SilentlyContinue
        if ($Fast) { '건너뜀(PCOPT_FAST)' }
        elseif (-not $w) { 'winget 없음' }
        else {
            $r = Invoke-Native -File $w.Source -Arguments @('upgrade', '--accept-source-agreements') -TimeoutSec 90
            if ($r.TimedOut) { '시간 안에 못 잼(90초)' }
            else { (($r.Out -split "`r?`n") | Where-Object { $_ -and $_ -notmatch '^[\s\-\\|/]+$' }) -join "`n" }
        }
    }
    $sec += Get-Section '다 쓴 작업 폴더 검사 (git 워크트리, 보고만 함)' {
        (& (Join-Path $AgentDir 'tools\worktrees.ps1') 2>&1 | ForEach-Object { [string]$_ }) -join "`n"
    }
    $sec += Get-Section '정리 미리보기: clean.ps1 safe -n' { Invoke-Clean 'safe' $true }
    $sec += Get-Section '정리 미리보기: clean.ps1 downloads -n' { Invoke-Clean 'downloads' $true }
    $sec += Get-Section '정리 미리보기: clean.ps1 docker -n' { Invoke-Clean 'docker' $true }

    # 4) 지난 보고서 · 추세 · 조기 경보
    $prevReport = Get-ChildItem -LiteralPath $Reports -Filter '*.md' -ErrorAction SilentlyContinue | Where-Object { $_.Name -notlike '*-dry.md' -and $_.Name -ne $ReportName } | Sort-Object Name | Select-Object -Last 1
    $prevText = '(지난 보고서 없음)'
    if ($prevReport) {
        $prevText = Read-Utf8 $prevReport.FullName
        if ($prevText.Length -gt 15000) { $prevText = $prevText.Substring(0, 15000) + "`n(이하 생략)" }
        $prevText = '(' + $prevReport.Name + ')' + "`n" + $prevText
    }
    $histPath = Join-Path $St 'history.csv'
    $histText = '(추세 기록 없음)'
    if (Test-Path -LiteralPath $histPath) {
        $hl = [System.IO.File]::ReadAllLines($histPath, $script:Utf8NoBom)
        if ($hl.Count -gt 61) { $hl = @($hl[0]) + @($hl[($hl.Count - 60)..($hl.Count - 1)]) }
        $histText = $hl -join "`n"
    }
    $diskLog = '(없음)'
    if (Test-Path -LiteralPath (Join-Path $St 'disk.log')) { $diskLog = ([System.IO.File]::ReadAllLines((Join-Path $St 'disk.log'), $script:Utf8NoBom) | Select-Object -Last 14) -join "`n" }
    $issueText = '(없음: 논의 필요 아님)'
    if (Test-Path -LiteralPath (Join-Path $St 'ISSUE.md')) { $issueText = Read-Utf8 (Join-Path $St 'ISSUE.md') }

    # 5) 보호 이름(사용자 폴더 바로 아래 토큰 · 비밀 파일): 목록은 tools\clean.ps1 맨 위 $Protect 한 곳
    $protect = @(& $Clean -Protected 2>$null | ForEach-Object { [string]$_ } | Where-Object { $_ })
    $protInfo = $(if ($protect.Count -gt 0) { ($protect | ForEach-Object { '~\' + $_ }) -join ', ' } else { '없음' })

    # 6) 프롬프트: 한 줄짜리 <!-- --> 주석은 빼고, $AGENT_HOME 은 실제 경로로
    $raw = Read-Utf8 (Join-Path $AgentDir 'prompt.md')
    $kept = ($raw -split "`r?`n") | Where-Object { $_ -notmatch '^\s*<!--.*-->\s*$' }
    $prompt = (($kept -join "`n")).Replace('$AGENT_HOME', $AgentDir)
    $prompt += "`n`n## 이번 실행 정보 (run.ps1 이 넣음)`n"
    $prompt += '- 오늘: ' + (Get-Date -Format 'yyyy-MM-dd (ddd) HH:mm') + "`n"
    $prompt += '- 보호 파일(열기 · 옮기기 · 지우기 · 추천 모두 하지 않음): ' + $protInfo + "`n"
    $prompt += "- 시작 항목 변화는 아래 측정값에 있음`n`n"
    $prompt += "### 측정값 (읽기만 한 결과)`n" + ($sec -join "`n`n") + "`n`n"
    $prompt += "### 지난 보고서`n" + $prevText + "`n`n"
    $prompt += "### history.csv (끝 60줄)`n" + $histText + "`n`n"
    $prompt += "### disk.log (끝 14줄)`n" + $diskLog + "`n`n"
    $prompt += "### ISSUE.md`n" + $issueText + "`n"
    if ($Dry) {
        $prompt += "`n[시험 실행] 이번에는 정리 결정 블록을 써도 실제로 실행되지 않고 기록만 된다. 보고서 제목에 '시험 실행'이라고 표시한다.`n"
    }

    # 7) Claude 실행. 프롬프트는 UTF-8(BOM 없음) 파일로 만들어 표준 입력으로 넘기고, 출력도 파일로 받아 UTF-8 로 읽는다
    #    (윈도우 명령줄 길이 한도, Windows PowerShell 5.1 의 따옴표 깨짐, 콘솔 글자 설정 문제를 모두 피함)
    $mcpFile = Join-Path $St 'mcp-empty.json'
    Write-Utf8 $mcpFile '{"mcpServers":{}}'
    $promptFile = Join-Path $St 'prompt-now.txt'
    Write-Utf8 $promptFile $prompt
    $deny = @('Bash', 'PowerShell', 'Write', 'Edit', 'NotebookEdit', 'WebFetch', 'WebSearch')
    foreach ($p in $protect) { $deny += ('Read(~/' + $p + ')') }
    $cargs = @('-p', '--model', $Model, '--max-budget-usd', $BudgetUsd, '--no-session-persistence', '--output-format', 'text',
        '--permission-mode', 'dontAsk', '--strict-mcp-config', '--mcp-config', $mcpFile, '--disallowedTools', ($deny -join ','))
    Remove-Item Env:CLAUDECODE -ErrorAction SilentlyContinue
    $env:CLAUDE_CODE_MAX_RETRIES = '15'
    Write-Log $Log ('Claude 실행: ' + [System.IO.Path]::GetFileName($claude))
    $r = Invoke-Native -File $claude -Arguments $cargs -TimeoutSec 3000 -StdinFile $promptFile
    Remove-Own $promptFile
    $code = $r.Code
    $out = ([string]$r.Out).Trim()
    if ($r.TimedOut -or $code -ne 0 -or -not $out) {
        $why = ((([string]$r.Err) -split "`r?`n") | Where-Object { $_ } | Select-Object -First 5) -join ' / '
        Write-Log $Log ('실패 (code=' + $code + $(if ($r.TimedOut) { ', 시간 초과' } else { '' }) + ')' + $(if ($why) { ': ' + $why } else { '' }))
        Send-Notice 'pc-optimizer 실패' ('기록: ' + $Log)
        return 1
    }

    # 8) 긴 줄표 · 엔 대시 거르기(절대 규칙. 지시문에도 있지만 저장 전에 한 번 더). 글자는 코드값으로 만든다
    $D = [string][char]0x2014; $N = [string][char]0x2013
    $out = $out.Replace(' ' + $D + ' ', ', ').Replace($D, ', ').Replace($N, '~')

    # 9) 첫 '요약:' 줄은 알림으로, 그 뒤는 보고서로(요약 줄 앞에 진행 안내가 섞여도 버림. 요약 줄이 없으면 전부 보고서로)
    $lines = @($out -split "`r?`n")
    $si = -1
    for ($i = 0; $i -lt $lines.Count; $i++) { if ($lines[$i] -match '^\s*요약:') { $si = $i; break } }
    $summary = ''
    $body = $lines
    if ($si -ge 0) {
        $summary = ($lines[$si] -replace '^\s*요약:\s*', '').Trim()
        $body = @(); if ($si + 1 -lt $lines.Count) { $body = @($lines[($si + 1)..($lines.Count - 1)]) }
    }

    # 10) 정리 결정 블록: 마지막 "정리:" 줄 뒤. 이름이 아는 항목이고 나머지가 --keep 뿐인 줄만 받는다
    $bi = -1
    for ($i = 0; $i -lt $body.Count; $i++) { if ($body[$i] -match '^\s*정리:\s*$') { $bi = $i } }
    $blockRaw = @()
    $reportLines = $body
    if ($bi -ge 0) {
        $reportLines = @(); if ($bi -gt 0) { $reportLines = @($body[0..($bi - 1)]) }
        if ($bi + 1 -lt $body.Count) { $blockRaw = @($body[($bi + 1)..($body.Count - 1)]) }
    }
    $plan = @()
    $keepPattern = '\s+--?[Kk]eep\s+(?:"([^"]+)"|''([^'']+)''|(\S+))'
    foreach ($l in $blockRaw) {
        $t = $l.Trim()
        if (-not $t -or $t.StartsWith('```')) { continue }
        $t = ($t -replace '^[-*]\s+', '').Trim('`').Trim()
        $m = [regex]::Match($t, '^(?<item>[A-Za-z]+)(?<rest>(\s.*)?)$')
        $item = $(if ($m.Success) { $m.Groups['item'].Value.ToLowerInvariant() } else { '' })
        if (-not $m.Success -or $AllowedItems -notcontains $item) { Write-Log $Log ('정리 블록의 모르는 줄은 버림: ' + $t); continue }
        $rest = $m.Groups['rest'].Value
        $keeps = @()
        foreach ($km in [regex]::Matches($rest, $keepPattern)) {
            foreach ($gi in 1, 2, 3) { if ($km.Groups[$gi].Success) { $keeps += $km.Groups[$gi].Value } }
        }
        $left = [regex]::Replace($rest, $keepPattern, '').Trim()
        if ($left) { Write-Log $Log ('정리 블록의 모르는 줄은 버림: ' + $t); continue }
        if ($item -ne 'downloads') { $keeps = @() }   # --keep 은 downloads 에서만 뜻이 있다
        if (@($plan | Where-Object { $_.Item -eq $item }).Count -gt 0) { continue }
        $plan += [pscustomobject]@{ Item = $item; Keep = $keeps; Line = $t }
    }

    # 11) 실행(시험 실행이면 기록만) + 정리 전후 남은 공간 차이
    $result = New-Object System.Text.StringBuilder
    $freeBefore = (Get-DiskInfo).FreeBytes
    if ($Dry) {
        [void]$result.AppendLine('## 정리 블록 (시험 실행이라 기록만 하고 실행하지 않음)')
        if ($plan.Count -eq 0) { [void]$result.AppendLine('- 받은 정리 항목 없음') }
        foreach ($p in $plan) { [void]$result.AppendLine('- ' + $p.Line) }
    } else {
        [void]$result.AppendLine('## 정리 실행 결과 (run.ps1 이 실행)')
        if ($plan.Count -eq 0) { [void]$result.AppendLine('- 받은 정리 항목 없음') }
        foreach ($p in $plan) {
            Write-Log $Log ('정리 실행: ' + $p.Line)
            $o = Invoke-Clean $p.Item $false $p.Keep
            [void]$result.AppendLine('- ' + $p.Line)
            foreach ($ol in ($o -split "`n")) { if ($ol.Trim()) { [void]$result.AppendLine('  ' + $ol) } }
        }
    }
    $freeAfter = (Get-DiskInfo).FreeBytes
    $gain = ($freeAfter - $freeBefore) / 1e9
    [void]$result.AppendLine()
    [void]$result.AppendLine('남은 공간: 정리 전 ' + (Format-Num ($freeBefore / 1e9) '0.0') + 'GB, 정리 후 ' + (Format-Num ($freeAfter / 1e9) '0.0') + 'GB (차이 ' + (Format-Num $gain '+0.0;-0.0;0.0') + 'GB). 휴지통으로 옮긴 것은 휴지통을 비우기 전에는 공간이 돌아오지 않으니 차이가 작은 게 정상입니다.')

    # 12) 보고서
    $head = ''
    if ($Dry) { $head = "> 시험 실행: 정리 블록은 기록만 하고 실행하지 않았습니다.`n`n" }
    $reportText = $head + (($reportLines -join "`n").TrimEnd()) + "`n`n" + $result.ToString()
    $reportText = $reportText.Replace(' ' + $D + ' ', ', ').Replace($D, ', ').Replace($N, '~')   # 파일 이름 · 명령 출력에 섞인 것까지
    Write-Utf8 $ReportPath $reportText

    $sumFull = $summary
    if (-not $Dry -and $plan.Count -gt 0) { $sumFull = $summary + ' · 정리 전후 남은 공간 차이 ' + (Format-Num $gain '+0.0;-0.0;0.0') + 'GB' }
    Write-Log $Log ('완료: ' + $(if ($sumFull) { $sumFull } else { '요약 없음' }) + ' → ' + $ReportPath)
    Send-Notice 'pc-optimizer 주간 점검' ($(if ($sumFull) { $sumFull } else { '완료' }) + ' · 보고서: ' + $Reports)
    return 0
}

# 동시에 두 번 돌지 않게(폴더 만들기가 실패하면 이미 도는 중). 3시간 넘은 잠금은 죽은 실행이 남긴 것으로 보고 치운다
$lock = Join-Path $St 'lock'
if ((Test-Path -LiteralPath $lock) -and ((Get-Date) - (Get-Item -LiteralPath $lock).LastWriteTime).TotalHours -gt 3) { Remove-Own $lock }
$got = $false
try { New-Item -ItemType Directory -Path $lock -ErrorAction Stop | Out-Null; $got = $true } catch { }
if (-not $got) {
    Write-Log $Log '이미 실행 중 → 건너뜀'
    exit 0
}
$exitCode = 1
try { $res = @(Invoke-Weekly); $exitCode = [int]$res[$res.Count - 1] }   # 함수가 실수로 낸 다른 출력이 있어도 마지막 값(끝 코드)만 쓴다
catch { Write-Log $Log ('예상 못 한 오류: ' + $_.Exception.Message); $exitCode = 1 }
finally { Remove-Own $lock; Limit-Lines $Log 500 }
exit $exitCode
