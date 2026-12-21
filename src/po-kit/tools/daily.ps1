# 매일 12:30 (Claude 없이): 추세 한 줄 + 저장 공간 조기 경보.
# 휴지통은 비우지 않는다(휴지통 비우기는 윈도우 저장소 센스에 맡김). 파일은 어떤 것도 지우거나 옮기지 않는다.
# 기준은 맥 판 disk-watch.sh 의 합계 기준을 옮긴 것이다:
#   전날보다 DROP_GB 이상 줄었을 때 · 남은 공간이 FLOOR_PCT% 아래일 때 · 지난 7일 속도로 SOON_DAYS 일 안에 FLOOR_PCT% 에 닿을 때 알림.
#   정리를 한 뒤인데도 7일 평균으로 하루 ISSUE_GB 넘게 줄면 state\ISSUE.md 를 열고(절반 아래로 내려오면 닫음) "논의 필요" 알림.
#   ISSUE.md 의 「## 논의 메모」 절은 세션 · 사람이 붙인 메모라 매일 다시 써도 남기고, 닫을 때는 issues.log 로 옮긴다(맥 판과 같은 뜻).
#   비교는 history.csv 의 daily 줄끼리만 한다(주간 줄은 정리 전 값이라 섞으면 오판). 기록이 3일 쌓일 때까지 ISSUE.md 는 열지도 닫지도 않는다.
# 폴더별 크기 기록 · 원인별 기준(폴더 하나가 갑자기 커짐 · Docker 안 쓰는 볼륨)은 tools\sizes.ps1 이 재고, 여기서 disk.log 한 줄 · 알림에 합친다
#   (맥 판 disk-watch.sh 의 폴더별 크기 · 원인별 기준을 옮김, 12-07). 새 작업 스케줄러 등록 없이 이 daily 안에서 돈다.
$ErrorActionPreference = 'Continue'
. (Join-Path $PSScriptRoot 'lib.ps1')
Initialize-Encoding

$AgentDir = Split-Path -Parent $PSScriptRoot
$St = Join-Path $AgentDir 'state'
$Log = Join-Path $St 'daily.log'
$DiskLog = Join-Path $St 'disk.log'
$Issue = Join-Path $St 'ISSUE.md'
$Hist = Join-Path $St 'history.csv'
$DropGB = 15; $FloorPct = 20; $SoonDays = 30; $IssueGB = 5

New-Item -ItemType Directory -Path $St -Force | Out-Null
Write-Log $Log '시작'

function Get-IssueNotes {
    # ISSUE.md 의 「## 논의 메모」 절부터 끝까지(없으면 빈 글)
    if (-not (Test-Path -LiteralPath $Issue)) { return '' }
    $noteMatch = [regex]::Match((Read-Utf8 $Issue), '(?ms)^## 논의 메모.*\z')
    if ($noteMatch.Success) { return $noteMatch.Value.TrimEnd() }
    return ''
}

# 1) 추세 한 줄
try { & (Join-Path $PSScriptRoot 'history.ps1') -Mode daily | Out-Null } catch { Write-Log $Log ('추세 기록 실패: ' + $_.Exception.Message) }

# 2) 폴더별 크기 (tools\sizes.ps1: state\sizes\<날짜>.tsv 기록, 늘어난 곳 · 원인별 기준). 실패해도 남은 공간 경보는 그대로
$sz = $null
try { $sz = & (Join-Path $PSScriptRoot 'sizes.ps1') | Select-Object -Last 1 } catch { Write-Log $Log ('[sizes] 실패: ' + $_.Exception.Message) }
if ($sz) { Write-Log $Log ('[sizes] 폴더 ' + $sz.Rows + '곳' + $(if ($sz.Late) { ', 시간 넘김: ' + $sz.Late } else { '' })) }

# 3) 저장 공간 조기 경보
try {
    $disk = Get-DiskInfo
    $avail = $disk.FreeGB
    $floor = $disk.SizeGB * $FloorPct / 100
    $rows = @()
    if (Test-Path -LiteralPath $Hist) {
        $rows = @(Import-Csv -LiteralPath $Hist -Encoding UTF8 | Where-Object { $_.mode -eq 'daily' })
    }
    $today = Get-Date
    $prev = $avail
    if ($rows.Count -ge 2) { $prev = [double]::Parse($rows[$rows.Count - 2].avail_gb, $script:Inv) }
    $drop = $prev - $avail

    # 7일(기록이 짧으면 있는 만큼) 평균 하루 줄어든 양
    $days = 0.0; $rate = 0.0
    $since = $today.AddDays(-7)
    foreach ($r in $rows) {
        $t = [datetime]::ParseExact($r.date, 'yyyy-MM-dd HH:mm', $script:Inv)
        if ($t -ge $since) {
            $days = ($today - $t).TotalDays
            if ($days -ge 2) { $rate = ([double]::Parse($r.avail_gb, $script:Inv) - $avail) / $days }
            break
        }
    }
    $soon = $null
    if ($rate -gt 0 -and $avail -ge $floor) { $soon = [math]::Floor(($avail - $floor) / $rate) }

    $why = @()
    if ($drop -ge $DropGB) { $why += ('하루 ' + (Format-Num $drop '0') + 'GB 줄어듦') }
    if ($avail -lt $floor) { $why += ('남은 공간 ' + $FloorPct + '% 아래') }
    if ($null -ne $soon -and $soon -le $SoonDays) { $why += ('이 속도(하루 ' + (Format-Num $rate '0') + 'GB)면 ' + $soon + '일 뒤 ' + $FloorPct + '% 아래') }

    # 논의 필요: 열 때는 ISSUE_GB 이상, 이미 열려 있으면 절반 아래로 내려올 때까지 유지
    #   ($needIssue 이름: PowerShell 변수는 대소문자를 가리지 않아 $issue 로 쓰면 파일 경로 $Issue 를 덮어 ISSUE.md 를 못 열고 못 닫았다, 12-07 시험에서 찾음)
    $needIssue = $false
    if ($days -ge 3) {
        if ($rate -ge $IssueGB) { $needIssue = $true }
        if ((Test-Path -LiteralPath $Issue) -and $rate -ge ($IssueGB / 2.0)) { $needIssue = $true }
    }

    # 알림은 합계 기준 + 새로 걸린 원인별 기준(같은 곳을 며칠 안에 다시 띄우지 않음), disk.log 의 알림: 에는 원인별 기준을 매일 다 남긴다
    $alerts = @($why)
    $grownText = ''
    if ($sz) {
        $alerts += @($sz.Fresh)
        $why += @($sz.Why)
        $grownText = $(if ($sz.Grown) { $sz.Grown } elseif ($sz.HasLast) { '없음' } else { '기록 쌓는 중' })
    }
    $line = ('남은 {0}GB (전날 대비 {1}GB, 7일 평균 하루 {2}GB 줄어듦)' -f (Format-Num $avail '0'), (Format-Num (-1 * $drop) '+0;-0;0'), (Format-Num $rate '0'))
    if ($sz) {
        $line += ' · 늘어난 곳: ' + $grownText
        if ($sz.Late) { $line += ' (시간 넘김: ' + $sz.Late + ')' }
        $line += ' · 잰 곳 밖 ' + $sz.OutGB + 'GB' + $(if ($sz.OutDelta) { '(전날 ' + $sz.OutDelta + 'GB)' } else { '' })
        if ($sz.DockerGB -gt 0) { $line += ' · Docker 안 쓰는 볼륨 ' + (Format-Num $sz.DockerGB '0') + 'GB' }
    }
    if ($why.Count -gt 0) { $line += ' · 알림: ' + ($why -join ', ') }
    if ($needIssue) { $line += ' · 논의 필요' }
    Add-Utf8 $DiskLog ((Get-Date -Format 'yyyy-MM-dd') + ' ' + $line + "`n")
    Write-Log $Log ('[disk] ' + $line)

    if ($needIssue) {
        $issueNotes = Get-IssueNotes
        $opened = Get-Date -Format 'yyyy-MM-dd'
        if (Test-Path -LiteralPath $Issue) {
            $m = [regex]::Match((Read-Utf8 $Issue), '(?m)^- 처음 연 날: (.+)$')
            if ($m.Success) { $opened = $m.Groups[1].Value.Trim() }
        }
        $text = "# 논의 필요: 정리해도 저장 공간이 계속 줄어요`n" +
            "- 처음 연 날: $opened`n" +
            ('- 오늘({0}): 남은 {1}GB, 7일 평균 하루 {2}GB 줄어듦 (기준 {3}GB)' -f (Get-Date -Format 'yyyy-MM-dd'), (Format-Num $avail '0'), (Format-Num $rate '0'), $IssueGB) + "`n" +
            $(if ($sz) {
                '- 전날보다 늘어난 곳: ' + $grownText + "`n" +
                '- 잰 곳 밖(쓰는 공간 - 잰 곳 합 - 시스템 파일): ' + $sz.OutGB + 'GB' + $(if ($sz.OutDelta) { ', 전날 ' + $sz.OutDelta + 'GB' } else { '' }) + '. 이 값이 늘면 재지 않는 곳(윈도우 폴더 · 관리자 전용 폴더 · 복원 지점 · 휴지통 등)에서 는 것' + "`n" +
                "- 크기 큰 곳(파일 크기 합):`n" + ((@($sz.Big) | ForEach-Object { '  - ' + $_.Trim() }) -join "`n") + "`n"
            } else { '' }) +
            "- 할 일: pc-optimizer 를 맡은 Claude 세션에서 원인과 대책을 정한다. 이 파일은 평균이 기준의 절반 아래로 내려오면 저절로 닫힌다.`n"
        if ($issueNotes) { $text += "`n" + $issueNotes + "`n" }
        Write-Utf8 $Issue $text
        Send-Notice '논의 필요: 정리해도 저장 공간이 계속 줄어요' ('하루 ' + (Format-Num $rate '0') + 'GB 줄어듦 · 남은 ' + (Format-Num $avail '0') + 'GB')
    } else {
        if ((Test-Path -LiteralPath $Issue) -and $days -ge 3 -and $rate -lt ($IssueGB / 2.0)) {
            Add-Utf8 (Join-Path $St 'issues.log') ((Get-Date -Format 'yyyy-MM-dd') + ' 닫음 (7일 평균 하루 ' + (Format-Num $rate '0') + "GB)`n")
            $closeNotes = Get-IssueNotes
            if ($closeNotes) {   # 붙여 둔 메모는 닫을 때 기록으로 옮긴다(줄마다 두 칸 들여씀)
                $noteLines = @($closeNotes -split "`r?`n" | ForEach-Object { '  ' + $_ })
                Add-Utf8 (Join-Path $St 'issues.log') (($noteLines -join "`n") + "`n")
            }
            Remove-Own $Issue
        }
        if ($alerts.Count -gt 0) {
            $body = '남은 ' + (Format-Num $avail '0') + 'GB'
            if ($alerts.Count -gt 1) { $body += ' · 그 밖에 ' + ($alerts[1..($alerts.Count - 1)] -join ', ') }
            if ($sz) { $body += ' · 늘어난 곳: ' + $grownText }
            Send-Notice ('저장 공간 주의: ' + $alerts[0]) $body
        }
    }
} catch {
    Write-Log $Log ('[disk] 실패: ' + $_.Exception.Message)
}

Limit-Lines $Log 300
Limit-Lines $DiskLog 400
exit 0
