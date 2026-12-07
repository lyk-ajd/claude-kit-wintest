# 공개 윈도우 시험 저장소 사본 준비(윈도우): 작성자를 중립 kit-test 로, pre-push 지킴이를 사본에 깐다(setup.sh 와 같은 일).
#   powershell -NoProfile -ExecutionPolicy Bypass -File wintest-guard\setup.ps1 <사본 폴더>
# Git for Windows 가 pre-push 를 sh 로 돌린다. 줄 끝이 CRLF 로 바뀌면 sh 가 못 읽으므로 바이트 그대로 복사한다.
param([Parameter(Mandatory = $true)][string]$Clone)
$ErrorActionPreference = 'Stop'
$git = (Get-Command git -ErrorAction Stop).Source
& $git -C $Clone rev-parse --git-dir | Out-Null
if ($LASTEXITCODE -ne 0) { Write-Error "git 사본이 아니에요: $Clone"; exit 1 }
& $git -C $Clone config user.name kit-test
& $git -C $Clone config user.email kit-test@users.noreply.github.com
$hp = (& $git -C $Clone config --get core.hooksPath) | Select-Object -First 1
if ($hp) {
    $hooks = $(if ([System.IO.Path]::IsPathRooted($hp)) { $hp } else { Join-Path $Clone $hp })
} else {
    $common = (& $git -C $Clone rev-parse --git-common-dir) | Select-Object -First 1
    $base = $(if ([System.IO.Path]::IsPathRooted($common)) { $common } else { Join-Path $Clone $common })
    $hooks = Join-Path $base 'hooks'
}
New-Item -ItemType Directory -Force -Path $hooks | Out-Null
$src = Join-Path $PSScriptRoot 'pre-push'
$bytes = [System.IO.File]::ReadAllBytes($src)
if ([Array]::IndexOf($bytes, [byte]13) -ge 0) { Write-Error "pre-push 에 CR 이 있어요(sh 가 못 읽음): $src"; exit 1 }
[System.IO.File]::WriteAllBytes((Join-Path $hooks 'pre-push'), $bytes)
Write-Output "준비함: $Clone (작성자 kit-test, 지킴이 $(Join-Path $hooks 'pre-push'))"
exit 0
