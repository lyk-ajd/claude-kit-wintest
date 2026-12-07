# 윈도우 알림 하나(맥 osascript display notification 자리). Windows PowerShell 5.1 에서만 돈다(WinRT 글자를 5.1 만 바로 부를 수 있음).
#   powershell.exe -NoProfile -ExecutionPolicy Bypass -File notify.ps1      제목 · 글은 환경 변수 VA_NOTE_TITLE · VA_NOTE_TEXT
#   (명령줄 인자로 받지 않는 까닭: 할 일 글에 따옴표 · 빼기로 시작하는 말이 있으면 인자로 잘못 읽힘)
# 띄웠으면 끝 코드 0, 못 띄웠으면 1(알림이 꺼져 있거나 회사 정책). 부르는 쪽(tools\va\main.py notify)은 못 띄워도 기록만 남기고 계속한다.
# 한글이 든 파일이라 BOM 있는 UTF-8 로 저장한다.
$ErrorActionPreference = 'Stop'
try {
    $title = [string]$env:VA_NOTE_TITLE
    $text = [string]$env:VA_NOTE_TEXT
    $null = [Windows.UI.Notifications.ToastNotificationManager, Windows.UI.Notifications, ContentType = WindowsRuntime]
    $null = [Windows.Data.Xml.Dom.XmlDocument, Windows.Data.Xml.Dom.XmlDocument, ContentType = WindowsRuntime]
    $xml = [Windows.UI.Notifications.ToastNotificationManager]::GetTemplateContent([Windows.UI.Notifications.ToastTemplateType]::ToastText02)
    $nodes = $xml.GetElementsByTagName('text')
    $null = $nodes.Item(0).AppendChild($xml.CreateTextNode($title))
    $null = $nodes.Item(1).AppendChild($xml.CreateTextNode($text))
    $app = '{1AC14E77-02E7-4E5D-B744-2EB1AE5198B7}\WindowsPowerShell\v1.0\powershell.exe'      # 따로 등록하지 않아도 알림을 띄울 수 있는 앱 이름
    $n = [Windows.UI.Notifications.ToastNotificationManager]::CreateToastNotifier($app)
    $n.Show([Windows.UI.Notifications.ToastNotification]::new($xml))
    exit 0
} catch {
    [Console]::Error.WriteLine($_.Exception.Message)
    exit 1
}
