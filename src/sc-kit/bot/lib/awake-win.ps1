# 잠자기 막기(윈도우, 맥 caffeinate -i -w <번호> 의 짝, DESIGN 22-3). worker.mjs 가 하는 일이 있을 때만 띄운다.
#   powershell.exe -NoProfile -NonInteractive -ExecutionPolicy Bypass -File awake-win.ps1 <워커 번호>
#   SetThreadExecutionState 는 부른 스레드에만 먹으므로 이 프로세스가 걸고 워커가 끝날 때까지 기다린다. 워커가 이 프로세스를 끄면 저절로 풀림.
#   덮개 닫기 · 전원 단추 · 최신 대기(Modern Standby)의 잠자기는 막지 못함(맥 caffeinate 와 같음)
param([Parameter(Mandatory = $true)][int]$WorkerPid)
$ErrorActionPreference = 'Stop'
. (Join-Path $PSScriptRoot '..\..\tools\wincommon.ps1')
$null = Set-KeepAwake $true
try {
    Wait-Process -Id $WorkerPid -ErrorAction SilentlyContinue
} finally {
    $null = Set-KeepAwake $false
}
