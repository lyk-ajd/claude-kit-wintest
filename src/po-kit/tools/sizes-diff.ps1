# 두 날의 폴더별 크기 기록(state\sizes\<날짜>.tsv, tools\sizes.ps1 이 매일 남김)을 견줘 잰 곳 합 · 잰 곳 밖 · 늘어난 곳 · 줄어든 곳을 보여 준다(읽기만 함).
# 왜(맥 판 sizes-diff.py 를 옮김, 작성자 맥 2026-12-07): 주간 점검이 기록을 직접 견주지 못해 "줄어든 공간 가운데 일부 원인 미확인"으로 끝났다.
#   윈도우판 주간 Claude 는 명령을 못 돌리므로 run.ps1 이 이 결과를 측정값에 넣는다. 손으로도 돌릴 수 있다.
# 쓰기: sizes-diff.ps1 [-Old 2026-11-30] [-New 2026-12-07]
#   -New 를 빼면 가장 최근 기록, -Old 를 빼면 -New 7일 전(그날이 없으면 그 앞 가장 가까운 날, 그것도 없으면 가장 오래된 기록)
# 두 날 모두 있는 폴더끼리 합을 견준다. 한쪽 날에만 있는 폴더(새로 생김 · 지워짐 · 재는 곳을 바꿈)는 따로 세고,
#   시간 넘겨 일부만 잰 날 · 일부만 잰 폴더는 주의 줄로 알린다(그 숫자를 원인으로 쓰지 않게). 지난 값으로 채운 폴더(그날 못 재서 앞 기록 값을 옮김)는
#   잰 곳 합에는 넣되 늘어난 곳 · 줄어든 곳에서 빼고 주의 줄로 알린다(그사이 바뀐 양이 잰 곳 밖 차이로 넘어가므로).
param([string]$Old = '', [string]$New = '', [double]$MinGB = 0.8, [int]$Top = 8)
$ErrorActionPreference = 'Continue'
. (Join-Path $PSScriptRoot 'lib.ps1')

$Sz = Join-Path (Join-Path (Split-Path -Parent $PSScriptRoot) 'state') 'sizes'
$days = @(Get-ChildItem -LiteralPath $Sz -Filter '*.tsv' -ErrorAction SilentlyContinue | Where-Object { $_.BaseName -match '^\d{4}-\d\d-\d\d$' } | Sort-Object Name | ForEach-Object { $_.BaseName })
foreach ($a in @($Old, $New)) {
    if ($a -and $a -notmatch '^\d{4}-\d\d-\d\d$') { '날짜는 YYYY-MM-DD 꼴로 주세요'; exit 0 }
}
if ($days.Count -eq 0) { '폴더별 크기 기록 없음(매일 12:30 daily 가 state\sizes 에 쌓음)'; exit 0 }
if (-not $New) { $New = $days[-1] }
if ($days -notcontains $New) { $New + ' 기록 없음(있는 기록: ' + $days[0] + ' ~ ' + $days[-1] + ', ' + $days.Count + '일)'; exit 0 }
$note = ''
if (-not $Old) {
    $want = ([datetime]::ParseExact($New, 'yyyy-MM-dd', $script:Inv)).AddDays(-7).ToString('yyyy-MM-dd')
    $Old = @($days | Where-Object { $_ -le $want }) | Select-Object -Last 1
    if (-not $Old) {
        $Old = $days[0]
        if ($Old -ne $New) { $note = ' (7일 전 기록이 없어 가장 오래된 기록과 견줌)' }
    }
}
if ($Old -eq $New) { '비교할 기록이 하루뿐(' + $New + '). 기록이 쌓이면 지난주와 견줌'; exit 0 }
if ($days -notcontains $Old) { $Old + ' 기록 없음(있는 기록: ' + $days[0] + ' ~ ' + $days[-1] + ', ' + $days.Count + '일)'; exit 0 }

$o = Read-SizesFile (Join-Path $Sz ($Old + '.tsv'))
$n = Read-SizesFile (Join-Path $Sz ($New + '.tsv'))
$gap = ([datetime]::ParseExact($New, 'yyyy-MM-dd', $script:Inv) - [datetime]::ParseExact($Old, 'yyyy-MM-dd', $script:Inv)).Days
'비교: ' + $Old + ' → ' + $New + ' (' + $gap + '일)' + $note

$both = 0; $oSum = 0; $nSum = 0; $onlyN = 0; $onlyNKB = 0; $onlyO = 0; $onlyOKB = 0; $part = 0
$ch = New-Object System.Collections.ArrayList
foreach ($p in $n.Order) {
    $r = $n.Rows[$p]
    if ($o.Rows.ContainsKey($p)) {
        $q = $o.Rows[$p]
        if ($r.Part -or $q.Part) { $part++; continue }
        $both++; $oSum += $q.KB; $nSum += $r.KB
        if ($r.Stale -or $q.Stale) { continue }
        [void]$ch.Add([pscustomobject]@{ D = $r.KB - $q.KB; Path = $p; A = $q.KB; B = $r.KB })
    } else { $onlyN++; $onlyNKB += $r.KB }
}
foreach ($p in $o.Order) { if (-not $n.Rows.ContainsKey($p)) { $onlyO++; $onlyOKB += $o.Rows[$p].KB } }
function Sign { param([double]$KB) $(if ($KB -lt 0) { '-' } else { '+' }) + (Format-SizeKB $KB) }
'잰 곳 합(두 날 모두 있는 폴더 ' + $both + '곳): ' + (Format-SizeKB $oSum) + ' → ' + (Format-SizeKB $nSum) + ' (' + (Sign ($nSum - $oSum)) + ')'
if ($onlyN -or $onlyO) {
    '한쪽 날에만 있는 폴더: 새 날에만 ' + $onlyN + '곳 ' + (Format-SizeKB $onlyNKB) + '(새로 생겼거나 새로 재기 시작함), 옛 날에만 ' + $onlyO + '곳 ' + (Format-SizeKB $onlyOKB) + '(지워졌거나 재는 곳에서 빠짐)'
}
$om = $o.Meta['잰 곳 밖']; $nm = $n.Meta['잰 곳 밖']
if ($om -and $nm) { '잰 곳 밖(쓰는 공간 - 잰 곳 합 - 시스템 파일): ' + (Format-SizeKB $om.KB) + ' → ' + (Format-SizeKB $nm.KB) + ' (' + (Sign ($nm.KB - $om.KB)) + '). 늘면 재지 않는 곳(윈도우 폴더 · 관리자 전용 폴더 · 복원 지점 · 휴지통 등)에서 는 것' }
$sm = $n.Meta['시스템 파일']; if ($sm) { '시스템 파일(' + $New + '): ' + $sm.Text }
$min = $MinGB * 1e9 / 1024
$up = @($ch | Where-Object { $_.D -ge $min } | Sort-Object D -Descending | Select-Object -First $Top)
$down = @($ch | Where-Object { $_.D -le -$min } | Sort-Object D | Select-Object -First $Top)
'늘어난 곳(' + (Format-Num $MinGB '0.0') + 'GB 이상, 큰 순서):' + $(if ($up.Count) { '' } else { ' 없음' })
foreach ($x in $up) { '  ' + (Sign $x.D) + ' ' + (Get-ShortPath $x.Path) + ' (' + (Format-SizeKB $x.A) + ' → ' + (Format-SizeKB $x.B) + ')' }
'줄어든 곳:' + $(if ($down.Count) { '' } else { ' 없음' })
foreach ($x in $down) { '  ' + (Sign $x.D) + ' ' + (Get-ShortPath $x.Path) + ' (' + (Format-SizeKB $x.A) + ' → ' + (Format-SizeKB $x.B) + ')' }
foreach ($pair in @(@($Old, $o), @($New, $n))) {
    $t = $pair[1].Meta['시간 넘김']
    if ($t) { '주의: ' + $pair[0] + ' 시간 넘김 ' + $t.Text + ' → 그날 잰 곳 밖 차이는 원인으로 쓰지 않음' }
}
$os = @($o.Rows.Values | Where-Object { $_.Stale }).Count; $ns = @($n.Rows.Values | Where-Object { $_.Stale }).Count
if ($os -or $ns) { '주의: 지난 값으로 채운 곳(그날 시간 안에 못 재서 앞 기록 값을 옮김) ' + $Old + ' ' + $os + '곳 · ' + $New + ' ' + $ns + '곳. 옛 값으로 잰 곳 합에 들어가 그사이 바뀐 양이 잰 곳 밖 차이로 넘어감. 늘어난 곳 · 줄어든 곳에서는 뺌' }
if ($part) { '주의: 어느 한 날 일부만 잰 폴더 ' + $part + '곳은 견줌에서 뺌' }
exit 0
