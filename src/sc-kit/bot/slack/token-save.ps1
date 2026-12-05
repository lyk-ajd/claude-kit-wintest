# 클립보드에 복사한 슬랙 지휘 봇 앱 토큰을 %USERPROFILE%\.slack-conductor.env 에 저장한다(이 사용자만 권한). token-save.sh 의 짝(DESIGN 22장).
#   powershell -NoProfile -ExecutionPolicy Bypass -File bot\slack\token-save.ps1
#   xoxb- 로 시작하면 SLACK_BOT_TOKEN(OAuth & Permissions 의 Bot User OAuth Token)
#   xapp- 로 시작하면 SLACK_APP_TOKEN(Basic Information 의 App-Level Token, connections:write)
# 값은 화면에 찍지 않고, 저장 뒤 클립보드를 비운다. 해당 줄만 바꾸고 나머지 줄은 남긴다. 새 파일은 빈 파일을 만들어 권한부터 막은 뒤 값을 씀
$ErrorActionPreference = 'Stop'
. (Join-Path $PSScriptRoot '..\..\tools\wincommon.ps1')
Initialize-Encoding
$F = $(if ($env:SC_TOKEN_FILE) { $env:SC_TOKEN_FILE } else { Join-Path ([Environment]::GetFolderPath('UserProfile')) '.slack-conductor.env' })
$T = (@(Get-Clipboard -Raw) -join '') -replace '\s', ''
if ($T -like 'xoxb-*') { $K = 'SLACK_BOT_TOKEN' }
elseif ($T -like 'xapp-*') { $K = 'SLACK_APP_TOKEN' }
else { $T = $null; [Console]::Out.WriteLine('클립보드에 xoxb- 나 xapp- 로 시작하는 토큰이 없음(저장 안 함)'); exit 1 }
$len = $T.Length
$tmp = "$F.tmp.$PID"
[System.IO.File]::WriteAllText($tmp, '', (New-Object System.Text.UTF8Encoding($false)))
Protect-UserFile $tmp
$keep = @()
if (Test-Path -LiteralPath $F) { $keep = @((Read-Utf8 $F) -split "`r?`n" | Where-Object { $_ -ne '' -and -not $_.StartsWith("$K=") }) }
else { $keep = @('# 슬랙 지휘 봇 토큰. 값은 열거나 출력하지 않는다.') }
[System.IO.File]::WriteAllText($tmp, ((@($keep) + @("$K=$T")) -join "`n") + "`n", (New-Object System.Text.UTF8Encoding($false)))
Move-Item -LiteralPath $tmp -Destination $F -Force
Protect-UserFile $F
Set-Clipboard -Value ' '
# 클립보드 기록(Win+V)이 켜져 있으면 복사한 토큰이 기록에 남고 클라우드 클립보드로 다른 기기에 갈 수 있음:
#   같은 글의 기록 항목을 지우고(WinRT, 5.1 만), 못 지우면 손으로 지우라고 알림. 값은 찍지 않음
$hist = $false
try { $hist = ((Get-ItemProperty -Path 'HKCU:\Software\Microsoft\Clipboard' -Name EnableClipboardHistory -ErrorAction Stop).EnableClipboardHistory -eq 1) } catch { }
$histMsg = ''
if ($hist) {
    $gone = $false
    try {
        if ($PSVersionTable.PSVersion.Major -ne 5) { throw 'WinRT 는 5.1 에서만' }
        Add-Type -AssemblyName System.Runtime.WindowsRuntime
        $null = [Windows.ApplicationModel.DataTransfer.Clipboard, Windows.ApplicationModel.DataTransfer, ContentType = WindowsRuntime]
        $null = [Windows.ApplicationModel.DataTransfer.ClipboardHistoryItemsResult, Windows.ApplicationModel.DataTransfer, ContentType = WindowsRuntime]
        $asTask = [System.WindowsRuntimeSystemExtensions].GetMethods() | Where-Object {
            $_.Name -eq 'AsTask' -and $_.GetParameters().Count -eq 1 -and $_.GetParameters()[0].ParameterType.Name -eq 'IAsyncOperation`1'
        } | Select-Object -First 1
        $hr = $asTask.MakeGenericMethod([Windows.ApplicationModel.DataTransfer.ClipboardHistoryItemsResult]).Invoke($null, @([Windows.ApplicationModel.DataTransfer.Clipboard]::GetHistoryItemsAsync()))
        if (-not $hr.Wait(10000)) { throw '시간 넘음' }
        if ("$($hr.Result.Status)" -ne 'Success') { throw "$($hr.Result.Status)" }
        $gone = $true
        foreach ($it in @($hr.Result.Items)) {
            $txt = $null
            try {
                $tt = $asTask.MakeGenericMethod([string]).Invoke($null, @($it.Content.GetTextAsync()))
                if ($tt.Wait(5000)) { $txt = $tt.Result }
            } catch { }
            if ($txt -and (($txt -replace '\s', '') -ceq $T)) {
                if (-not [Windows.ApplicationModel.DataTransfer.Clipboard]::DeleteItemFromHistory($it)) { $gone = $false }
            }
        }
    } catch { $gone = $false }
    $histMsg = $(if ($gone) { ', 클립보드 기록(Win+V)의 토큰 항목도 지움' } else { '. 클립보드 기록(Win+V)이 켜져 있어 토큰이 기록에 남았을 수 있어요. Win+V 를 열고 그 항목을 지워 주세요' })
    # 클라우드 클립보드(다른 기기와 동기화)가 켜져 있으면 이미 다른 기기로 간 사본은 여기서 못 지움
    $cloud = $false
    try { $cloud = ((Get-ItemProperty -Path 'HKCU:\Software\Microsoft\Clipboard' -Name EnableCloudClipboard -ErrorAction Stop).EnableCloudClipboard -eq 1) } catch { }
    if ($cloud) { $histMsg += '. 클라우드 클립보드가 켜져 있어 다른 기기로 간 사본은 그 기기에서 지워 주세요' }
}
$T = $null
[Console]::Out.WriteLine("저장함: $K → $F (길이 $len, 클립보드 비움$histMsg)")
