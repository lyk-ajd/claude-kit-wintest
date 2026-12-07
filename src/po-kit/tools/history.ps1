# 추세 기록 한 줄: state\history.csv 에 사용량 · 남은 공간 · 남은 메모리를 남긴다(시스템 드라이브 기준, 10진수 GB).
# 주간(run.ps1)과 매일(daily.ps1)이 같은 파일에 써서, 공간이 줄어든 날을 하루 단위로 좁힐 수 있다.
#   history.ps1 -Mode real    주간 실행(정리 전 값)
#   history.ps1 -Mode dry     주간 시험 실행
#   history.ps1 -Mode daily   매일 12:30
# 칸: date,used_gb,avail_gb,free_mem_gb,mode (맥 판의 메모리 압박 단계 · 스왑 칸 대신 남은 메모리)
param([string]$Mode = 'real')

. (Join-Path $PSScriptRoot 'lib.ps1')
Initialize-Encoding

$AgentDir = Split-Path -Parent $PSScriptRoot
$Hist = Join-Path $AgentDir 'state\history.csv'
$Cols = 'date,used_gb,avail_gb,free_mem_gb,mode'

if (-not (Test-Path -LiteralPath $Hist)) { Write-Utf8 $Hist ($Cols + "`n") }

$disk = Get-DiskInfo
$mem = Get-FreeMemGB
$memText = ''
if ($null -ne $mem) { $memText = Format-Num $mem '0.0' }
$now = Get-Date -Format 'yyyy-MM-dd HH:mm'
$line = ('{0},{1},{2},{3},{4}' -f $now, (Format-Num $disk.UsedGB '0'), (Format-Num $disk.FreeGB '0'), $memText, $Mode)
Add-Utf8 $Hist ($line + "`n")
if ($Mode -ne 'daily') { Write-Output $now }
