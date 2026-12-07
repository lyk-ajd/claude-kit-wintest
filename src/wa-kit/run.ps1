# 업무 비서 윈도우 실행. 맥 run.sh 자리. 예약 작업은 이 파일이 아니라 pythonw 로 tools\va_win.py 를 바로 부른다(창이 번쩍이지 않게).
#   run.ps1 process | nightly | morning | weekly     예약 작업과 같은 것을 손으로 한 번
#   run.ps1 process --dry                            시험(드라이브는 미리보기만, 결과는 state\dry-kb 에만)
#   run.ps1 reprocess <기록 id …>                    원본 음성으로 다시 정리. 길면 run.ps1 bg reprocess …
#   run.ps1 open                                     할 일 · 기록 화면을 브라우저로
#   run.ps1 drive-login                              드라이브 로그인(브라우저가 열림, 사람이 한 번)
#   run.ps1 flow-setup                               업무 흐름 임베딩 받기(선택)
# 한글이 든 파일이라 BOM 있는 UTF-8 로 저장한다. 5.1 에 없는 문법(?: ?? && ||)은 쓰지 않는다.
$ErrorActionPreference = 'Stop'
$Here = $PSScriptRoot
. (Join-Path (Join-Path $Here 'win') 'wincommon.ps1')
Initialize-Encoding
$py = Join-Path $Here 'venv\Scripts\python.exe'
if (-not (Test-Path -LiteralPath $py)) { Write-Output '아직 준비가 안 됐어요. 먼저 win\setup.ps1 을 실행하세요.'; exit 1 }
$a = @($args)
if ($a.Count -gt 0 -and [string]$a[0] -eq 'drive-login') {
    $remote = 'gdrive'
    $cfg = Join-Path $Here 'win.json'
    if (Test-Path -LiteralPath $cfg) { try { $r = (Read-Utf8 $cfg | ConvertFrom-Json).remote; if ($r) { $remote = [string]$r } } catch { } }
    & (Join-Path $Here 'bin\rclone.exe') config create $remote drive scope=drive --no-output      # 끝에 찍히는 연결 토큰을 화면 · 대화 기록에 남기지 않음
    if ($LASTEXITCODE -ne 0) { exit $LASTEXITCODE }
    & (Join-Path $Here 'bin\rclone.exe') mkdir ($remote + ':voice-inbox/memo')
    if ($LASTEXITCODE -eq 0) { Write-Output ('드라이브 연결됨: ' + $remote + ' (폰이 올릴 폴더 voice-inbox/memo 를 만들어 뒀어요)') }
    exit $LASTEXITCODE
}
& $py -X utf8 -I (Join-Path $Here 'tools\va_win.py') @a
exit $LASTEXITCODE
