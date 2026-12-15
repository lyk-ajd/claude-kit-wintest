# 슬랙 지휘 봇 워커 실행(윈도우): run.sh 의 짝(DESIGN 22-3). 작업 스케줄러가 로그인 때 부른다.
#   run.ps1                  워커 켜기. 워커가 끝나면 30초 뒤 다시 켬(작업 스케줄러의 다시 살림은 시작 실패에만 확실히 먹어서 여기서 돌림, launchd KeepAlive 자리)
#   run.ps1 --check          점검만(토큰 · 채널 읽기 · Orca 탭 목록, 슬랙에 글을 올리지 않음)
#   run.ps1 --setup          봇이 들어간 「사람 한 명 + 봇」 채널을 찾아 config.json 쓰기
#   run.ps1 --title <제목>   config.json 의 지휘자 탭 제목만 바꿈
# 인자는 그대로 worker.mjs 에 넘긴다(param 을 두지 않음: --check 같은 글을 PowerShell 이 매개변수로 읽지 않게)
$ErrorActionPreference = 'Stop'
$H = $PSScriptRoot
. (Join-Path $H 'tools\wincommon.ps1')
Initialize-Encoding
if (-not $env:SC_HOME) { $env:SC_HOME = $H }
$ST = Join-Path $env:SC_HOME 'state'
if (-not (Test-Path -LiteralPath $ST)) { New-Item -ItemType Directory -Path $ST -Force | Out-Null }

function Get-NodeMajor([string]$p) {
    try { $o = & $p -p "process.versions.node.split('.')[0]" 2>$null; return [int]("$o".Trim()) } catch { return 0 }
}
# 설치 때 쓴 node(install.ps1 이 state\node-path 에 적음). 없거나 지워졌거나 22 아래가 됐으면 PATH 에서
$NODE = ''
$np = Join-Path $ST 'node-path'
if (Test-Path -LiteralPath $np) { $NODE = (Read-Utf8 $np).Trim() }
$v = 0
if ($NODE -and (Test-Path -LiteralPath $NODE -PathType Leaf)) { $v = Get-NodeMajor $NODE }
if ($v -lt 22) {
    $NODE = Find-Node
    if (-not $NODE) { [Console]::Error.WriteLine('node 가 없음(node 22 이상을 깔고 install.ps1 다시)'); exit 1 }
    $v = Get-NodeMajor $NODE
}
if ($v -lt 22) { [Console]::Error.WriteLine("node 22 이상이 필요함(지금 $v, $NODE). node 를 바꿨으면 install.ps1 다시"); exit 1 }
# 설치 때 찾은 Orca 명령(install.ps1 이 state\orca-path 에 적음). SC_ORCA_BIN 을 따로 줬으면 그것
if (-not $env:SC_ORCA_BIN) {
    $op = Join-Path $ST 'orca-path'
    if (Test-Path -LiteralPath $op) {
        $o = (Read-Utf8 $op).Trim()
        if ($o -and (Test-Path -LiteralPath $o -PathType Leaf)) { $env:SC_ORCA_BIN = $o }
    }
}
# node 설정 환경 변수는 비움(맥 bin/sc · perm-hook 과 같음)
Remove-Item Env:NODE_OPTIONS -ErrorAction SilentlyContinue
Remove-Item Env:NODE_PATH -ErrorAction SilentlyContinue
$worker = Join-Path $env:SC_HOME 'bot\worker.mjs'

# 여기부터는 바깥 프로그램(node)을 부름: 5.1 은 Stop 이면 stderr 한 줄에도 멈춰서 Continue 로(실패는 끝 코드로 봄)
$ErrorActionPreference = 'Continue'
if ($args.Count -gt 0) {
    & $NODE $worker @args
    exit $LASTEXITCODE
}

# 상주: 워커가 끝나면 30초 뒤 다시 켬. 자꾸 다시 켜지면(10분에 5번 넘게) 한 시간에 한 번 알림(BurntToast 가 없으면 state\notice.log 에 한 줄)
$err = Join-Path $ST 'worker.err'
$out = Join-Path $ST 'worker.out'
while ($true) {
    $now = [DateTimeOffset]::UtcNow.ToUnixTimeSeconds()
    $sf = Join-Path $ST 'starts'
    $lines = @()
    if (Test-Path -LiteralPath $sf) { $lines = @((Read-Utf8 $sf) -split "`n" | Where-Object { $_ -match '^\d+$' }) }
    $lines = @(@($lines) + @("$now") | Select-Object -Last 20)
    Write-Utf8 $sf (($lines -join "`n") + "`n")
    $recent = @($lines | Where-Object { [long]$_ -gt ($now - 600) }).Count
    $nf = Join-Path $ST 'restart-noted'
    $last = 0
    if (Test-Path -LiteralPath $nf) { try { $last = [long]((Read-Utf8 $nf).Trim()) } catch { $last = 0 } }
    if ($recent -gt 5 -and ($now - $last) -gt 3600) {
        Write-Utf8 $nf "$now"
        $null = Send-Notice '슬랙 지휘 봇' ('10분에 5번 넘게 다시 켜짐: ' + $err + ' 확인') (Join-Path $ST 'notice.log')
    }
    # 지난 판의 오류 출력은 .old 에 덧붙여 남김(1MB 넘으면 새로)
    if ((Test-Path -LiteralPath $err) -and (Get-Item -LiteralPath $err).Length -gt 0) {
        $old = "$err.old"
        if ((Test-Path -LiteralPath $old) -and (Get-Item -LiteralPath $old).Length -gt 1MB) { Remove-Item -LiteralPath $old -Force }
        Add-Utf8 $old ((Get-Date -Format 'yyyy-MM-dd HH:mm:ss') + "`n" + (Read-Utf8 $err) + "`n")
    }
    try {
        $p = Start-Process -FilePath $NODE -ArgumentList ('"' + $worker + '"') -NoNewWindow -PassThru -RedirectStandardError $err -RedirectStandardOutput $out -ErrorAction Stop
        $null = $p.Handle
        $p.WaitForExit()
    } catch {
        Write-Log (Join-Path $ST 'notice.log') ('워커를 못 띄움: ' + $_.Exception.Message)
    }
    Start-Sleep -Seconds 30
}
