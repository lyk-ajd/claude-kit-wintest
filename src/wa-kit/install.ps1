# 업무 비서(속 이름 voice-archive) 윈도우 설치 · 갱신 · 해제(관리자 권한 필요 없음, 현재 사용자 계정으로 등록). 맥은 install.sh.
#   먼저 win\setup.ps1 로 파이썬 · 실행 파일 · 모델을 받아 둔다.
#   install.ps1                   설치(이미 있으면 갱신): 파일 복사 → 작업 스케줄러 5개 → 시작 메뉴 바로가기
#   install.ps1 -n                미리보기: 무엇을 할지만 보여 주고 아무것도 바꾸지 않음
#   install.ps1 -Desktop          Claude 데스크톱 연결(work-assistant)도 넣음
#   install.ps1 -Uninstall        작업 · 바로가기 · 데스크톱 연결을 뺌. 설치 폴더 · 기록 저장소는 그대로 남김
#   install.ps1 -AgentDir <폴더>  설치 위치(기본 %USERPROFILE%\Agents\voice-archive)
#   install.ps1 -Kb <폴더>        기록 저장소(기본 %USERPROFILE%\VoiceArchive). -Remote <이름> 은 rclone 연결 이름(기본 gdrive)
# 작업(\voice-archive\ 폴더): process 1분마다 · nightly 매일 02:00 · morning 매일 08:30 · weekly 월 08:00 · app 로그인할 때(할 일 · 기록 화면).
#   PC 가 꺼져 있었으면 켜진 뒤 돈다. 겹치면 새것은 건너뜀. 화면을 쓰지 않으려면 설치 폴더 state\no-app 파일을 만들고 다시 설치.
# 설치 위치에 이미 다른 내용의 파일이 있으면 덮기 전에 state\backup\<시각>\ 에 복사해 둔다(최근 5번만).
# CLAUDE.md 는 설치본 맨 위에 넣지 않는다: 헤드리스 claude 가 state\llm 에서 돌며 위 폴더의 CLAUDE.md 를 읽게 된다(맥 install.sh 와 같음).
# 한글이 든 파일이라 BOM 있는 UTF-8 로 저장한다. 5.1 에 없는 문법(?: ?? && ||)은 쓰지 않는다.
param(
    [Alias('n')][switch]$DryRun,
    [switch]$Uninstall,
    [switch]$Desktop,
    [string]$AgentDir = '',
    [string]$Kb = '',
    [string]$Remote = ''
)
$ErrorActionPreference = 'Stop'
$Src = $PSScriptRoot
. (Join-Path (Join-Path $Src 'win') 'wincommon.ps1')
. (Join-Path (Join-Path $Src 'win') 'winacl.ps1')
Initialize-Encoding
$TaskPath = '\voice-archive\'
$TaskNames = @('process', 'nightly', 'morning', 'weekly', 'app')
$LinkName = '업무 비서.lnk'

function Say { param([string]$Text) Write-Output $Text }
function Get-Hash { param([string]$Path) (Get-FileHash -LiteralPath $Path -Algorithm SHA256).Hash }

if (-not $env:USERPROFILE) { Say '사용자 폴더(USERPROFILE)를 알 수 없어 멈춤'; exit 1 }
if (-not $AgentDir) { $AgentDir = Join-Path $env:USERPROFILE 'Agents\voice-archive' }
$AgentDir = [System.IO.Path]::GetFullPath($AgentDir).TrimEnd('\')
$VPy = Join-Path $AgentDir 'venv\Scripts\python.exe'
$VPyw = Join-Path $AgentDir 'venv\Scripts\pythonw.exe'
$Main = Join-Path $AgentDir 'tools\va_win.py'
$Programs = [Environment]::GetFolderPath('Programs')
$Startup = [Environment]::GetFolderPath('Startup')

function Invoke-Main { param([string[]]$A, [int]$Sec = 60) Invoke-Native $VPy (@('-X', 'utf8', '-I', $Main) + $A) $Sec }
function Invoke-Cfg { param([string[]]$A) Invoke-Native $VPy (@('-X', 'utf8', '-I', (Join-Path $AgentDir 'win\wincfg.py')) + $A) 60 }

# Claude 데스크톱 설정 자리: 보통 설치본과 스토어(MSIX) 설치본이 다르다. 있는 자리에, 하나도 없으면 보통 자리에
function Get-DesktopConfigs {
    $l = @()
    foreach ($p in @(Get-ChildItem -Path (Join-Path $env:LOCALAPPDATA 'Packages') -Directory -Filter 'Claude_*' -ErrorAction SilentlyContinue)) {
        $l += (Join-Path $p.FullName 'LocalCache\Roaming\Claude\claude_desktop_config.json')
    }
    $plain = Join-Path $env:APPDATA 'Claude\claude_desktop_config.json'
    if ($l.Count -eq 0 -or (Test-Path -LiteralPath (Split-Path -Parent $plain))) { $l += $plain }
    return $l
}

# 바로가기. WScript.Shell 은 경로 · 인자를 시스템 글자표로 받아, 글자표에 없는 글자가 든 경로(영문 윈도우의 한글 사용자 이름)에서 실패한다.
# 그래서 유니코드 셸 인터페이스(IShellLinkW)로 만들고, 정책으로 Add-Type 이 막힌 PC 에서만 WScript.Shell 로 해 본다
$LinkCode = @'
using System;
using System.Text;
using System.Runtime.InteropServices;
using System.Runtime.InteropServices.ComTypes;
namespace VaWin {
    [ComImport, Guid("00021401-0000-0000-C000-000000000046")]
    internal class ShellLink { }
    [ComImport, InterfaceType(ComInterfaceType.InterfaceIsIUnknown), Guid("000214F9-0000-0000-C000-000000000046")]
    internal interface IShellLinkW {
        void GetPath([Out, MarshalAs(UnmanagedType.LPWStr)] StringBuilder file, int max, IntPtr data, uint flags);
        void GetIDList(out IntPtr list);
        void SetIDList(IntPtr list);
        void GetDescription([Out, MarshalAs(UnmanagedType.LPWStr)] StringBuilder name, int max);
        void SetDescription([MarshalAs(UnmanagedType.LPWStr)] string name);
        void GetWorkingDirectory([Out, MarshalAs(UnmanagedType.LPWStr)] StringBuilder dir, int max);
        void SetWorkingDirectory([MarshalAs(UnmanagedType.LPWStr)] string dir);
        void GetArguments([Out, MarshalAs(UnmanagedType.LPWStr)] StringBuilder args, int max);
        void SetArguments([MarshalAs(UnmanagedType.LPWStr)] string args);
        void GetHotkey(out short key);
        void SetHotkey(short key);
        void GetShowCmd(out int cmd);
        void SetShowCmd(int cmd);
        void GetIconLocation([Out, MarshalAs(UnmanagedType.LPWStr)] StringBuilder path, int max, out int index);
        void SetIconLocation([MarshalAs(UnmanagedType.LPWStr)] string path, int index);
        void SetRelativePath([MarshalAs(UnmanagedType.LPWStr)] string path, uint reserved);
        void Resolve(IntPtr hwnd, uint flags);
        void SetPath([MarshalAs(UnmanagedType.LPWStr)] string file);
    }
    public static class Link {
        public static void Save(string file, string target, string args, string dir, string icon, int index) {
            IShellLinkW l = (IShellLinkW)(object)new ShellLink();
            l.SetPath(target); l.SetArguments(args); l.SetWorkingDirectory(dir); l.SetIconLocation(icon, index);
            ((IPersistFile)l).Save(file, true);
        }
    }
}
'@
function Save-Link {
    param([string]$Dir, [string]$Name, [string]$Target, [string]$Arguments, [string]$WorkDir)
    New-Item -ItemType Directory -Path $Dir -Force | Out-Null
    $file = Join-Path $Dir $Name
    $icon = Join-Path $env:SystemRoot 'System32\imageres.dll'
    $typed = $false
    try { if (-not ('VaWin.Link' -as [type])) { Add-Type -TypeDefinition $LinkCode -ErrorAction Stop }; $typed = $true } catch { }
    if ($typed) { [VaWin.Link]::Save($file, $Target, $Arguments, $WorkDir, $icon, 166); return }
    $tmp = Join-Path $Dir ('va-' + [guid]::NewGuid().ToString('N').Substring(0, 8) + '.lnk')     # 한글 이름으로 바로 못 만드는 PC 가 있어 영문 이름으로 만들고 바꾼다
    $l = (New-Object -ComObject WScript.Shell).CreateShortcut($tmp)
    $l.TargetPath = $Target; $l.Arguments = $Arguments; $l.WorkingDirectory = $WorkDir; $l.IconLocation = $icon + ',166'
    $l.Save()
    Move-Item -LiteralPath $tmp -Destination $file -Force
}

# 화면 서버 끄기(설치 · 해제 전). 작업을 멈추고, 손으로 띄운 것은 stop-app 으로
function Stop-App {
    if (Get-ScheduledTask -TaskPath $TaskPath -TaskName 'app' -ErrorAction SilentlyContinue) { Stop-ScheduledTask -TaskPath $TaskPath -TaskName 'app' -ErrorAction SilentlyContinue }
    if ((Test-Path -LiteralPath $VPy) -and (Test-Path -LiteralPath $Main)) { $null = Invoke-Main @('stop-app') 30 }
}

# ── 해제 ────────────────────────────────────────────────────────────────
if ($Uninstall) {
    $fail = $false
    foreach ($n in $TaskNames) {
        if (-not (Get-ScheduledTask -TaskPath $TaskPath -TaskName $n -ErrorAction SilentlyContinue)) { Say ('작업 ' + $n + ': 등록돼 있지 않음') }
        elseif ($DryRun) { Say ('작업 ' + $n + ': 뺄 예정') }
        else {
            try {
                if ($n -eq 'app') { Stop-App }
                $null = Remove-UserTask -TaskPath $TaskPath -Name $n
                Say ('작업 ' + $n + ': 뺌')
            } catch { Say ('!! 작업 ' + $n + ' 빼기 실패: ' + $_.Exception.Message); $fail = $true }
        }
    }
    if (-not $DryRun) {
        Stop-App
        foreach ($f in @((Join-Path $Programs $LinkName), (Join-Path $Startup $LinkName))) {
            if (Test-Path -LiteralPath $f) { Remove-Item -LiteralPath $f -Force; Say ('바로가기 뺌: ' + $f) }
        }
        if (Test-Path -LiteralPath (Join-Path $AgentDir 'win\wincfg.py')) {
            $r = Invoke-Cfg (@('desktop-remove', $AgentDir) + @(Get-DesktopConfigs))
            if (([string]$r.Out).Trim()) { Say ('Claude 데스크톱 ' + ([string]$r.Out).Trim()) }
        }
        # 비어 있으면 작업 폴더도 뺀다(남아 있어도 탈은 없음)
        try { $svc = New-Object -ComObject Schedule.Service; $svc.Connect(); $svc.GetFolder('\').DeleteFolder('voice-archive', 0) } catch { }
    }
    Say '구글 드라이브 연결(rclone)은 남아 있어요. 끊으려면 구글 계정 > 보안 > 서드파티 앱 연결에서 rclone 을 지우고, %APPDATA%\rclone\rclone.conf 에서 gdrive 부분을 지워요'
    Say ('설치 폴더 · 기록 저장소는 남겨 둠: ' + $AgentDir + ' (지우려면 탐색기에서 휴지통으로)')
    if ($fail) { exit 1 }
    exit 0
}

# ── 복사할 파일: 윈도우에서 쓰는 것만(맥 전용 run.sh · install.sh · launchd · app(Swift) · *.sh, CLAUDE.md, 시험은 뺌) ──
$Files = @('install.ps1', 'run.ps1')
foreach ($f in @('README.md', 'PHONE.md')) { if (Test-Path -LiteralPath (Join-Path $Src $f)) { $Files += $f } }
$root = [System.IO.Path]::GetFullPath($Src).TrimEnd('\')
foreach ($sub in @('tools', 'prompts', 'kb-template', 'win')) {
    foreach ($f in @(Get-ChildItem -LiteralPath (Join-Path $Src $sub) -File -Recurse -Force -ErrorAction SilentlyContinue | Sort-Object FullName)) {
        $rel = $f.FullName.Substring($root.Length + 1)
        if ($rel -match '\\__pycache__\\|\.pyc$|\.sh$|^tools\\va\\bench\\|\\\.DS_Store$') { continue }
        $Files += $rel
    }
}
foreach ($must in @('tools\va_win.py', 'tools\va\main.py', 'tools\va\web.html', 'prompts', 'kb-template', 'win\wincfg.py', 'win\winacl.ps1', 'win\notify.ps1')) {
    if (-not (Test-Path -LiteralPath (Join-Path $Src $must))) { Say ('!! 설치할 파일이 없음: ' + $must); exit 1 }
}

Say ('설치 위치: ' + $AgentDir)
# 5.1 은 BOM 없는 UTF-8 .ps1 을 시스템 코드 페이지로 읽어 한글이 깨진다. 고치다 BOM 이 빠졌으면 복사하기 전에 멈춘다
$nobom = @(Get-NoBomFile @($Files | Where-Object { $_ -like '*.ps1' } | ForEach-Object { Join-Path $Src $_ }))
if ($nobom.Count -gt 0) { Say ('!! 맨 앞에 UTF-8 BOM 이 없음(Windows PowerShell 5.1 에서 한글이 깨짐): ' + ($nobom -join ', ') + '. BOM 을 붙여 저장한 뒤 다시 실행'); exit 1 }

if (-not $DryRun) {
    foreach ($d in @($AgentDir, $Kb)) {
        if (-not $d) { continue }
        try { if (Protect-Folder ([System.IO.Path]::GetFullPath($d).TrimEnd('\'))) { Say ('다른 사용자가 못 보게 권한을 좁힘: ' + $d) } }
        catch { Say ('!! ' + $_.Exception.Message); exit 1 }
    }
}
$ready = (Test-Path -LiteralPath $VPyw)
if (-not $ready) {
    Say ('알림: 실행 환경이 아직 없어요(' + $VPyw + '). 먼저 아래를 실행하세요.')
    Say '  powershell -NoProfile -ExecutionPolicy Bypass -File win\setup.ps1'
    if (-not $DryRun) { exit 1 }
}
$cl = Find-Claude
if ($cl) { Say ('claude: ' + $cl) } else { Say '알림: claude 가 없어요. Claude Code 를 설치하고 한 번 로그인해 주세요(공식 설치본 %USERPROFILE%\.local\bin\claude.exe). 없어도 설치는 되고, 첫 정리 때 실패로 기록돼요' }
if (Get-Command git -ErrorAction SilentlyContinue) { Say 'git: 있음' } else { Say '알림: git 이 없어요. 기록 저장소의 판 이력이 남지 않아요(winget install --id Git.Git -e). 없어도 정리는 돼요' }

# ── 처리 중이면 멈춘다(va_win.py 의 잠금과 같은 파일) ───────────────────
$lock = $null
if (-not $DryRun) {
    $lock = Enter-Lock (Join-Path $AgentDir 'state\run.lock') 5
    if (-not $lock) { Say '지금 녹음 처리 중이에요. 끝난 뒤 다시 실행하세요.'; exit 1 }
}
try {
    $sameDir = ($root -ieq $AgentDir)
    if ($sameDir) { Say '원본 폴더가 설치 위치와 같아 복사는 건너뜀' }
    else {
        if (-not $DryRun) { Stop-App }
        $stamp = Get-Date -Format 'yyyyMMdd-HHmmss'
        $backedUp = 0; $copied = 0
        foreach ($rel in $Files) {
            $from = Join-Path $Src $rel
            $to = Join-Path $AgentDir $rel
            $changed = (-not (Test-Path -LiteralPath $to)) -or ((Get-Hash $from) -ne (Get-Hash $to))
            if (-not $changed) { continue }
            if ($DryRun) { Say ('복사 예정: ' + $rel); continue }
            if (Test-Path -LiteralPath $to) {
                $bk = Join-Path (Join-Path $AgentDir ('state\backup\' + $stamp)) $rel
                New-Item -ItemType Directory -Path (Split-Path -Parent $bk) -Force | Out-Null
                Copy-Item -LiteralPath $to -Destination $bk -Force
                $backedUp++
            }
            New-Item -ItemType Directory -Path (Split-Path -Parent $to) -Force | Out-Null
            Copy-Item -LiteralPath $from -Destination $to -Force
            try { Unblock-File -LiteralPath $to -ErrorAction SilentlyContinue } catch { }
            $copied++
        }
        if (-not $DryRun) { Say ('복사함: ' + $copied + '개(바뀐 것만)') }
        if ($backedUp -gt 0) {
            Say ('이 PC 의 옛 파일 ' + $backedUp + '개를 state\backup\' + $stamp + ' 에 남김')
            foreach ($old in @(Get-ChildItem -LiteralPath (Join-Path $AgentDir 'state\backup') -Directory | Where-Object { $_.Name -match '^\d{8}-\d{6}$' } | Sort-Object Name -Descending | Select-Object -Skip 5)) {
                Remove-Item -LiteralPath $old.FullName -Recurse -Force -ErrorAction SilentlyContinue
            }
        }
    }

    $noApp = Test-Path -LiteralPath (Join-Path $AgentDir 'state\no-app')
    if ($DryRun) {
        Say '작업 등록 예정: process(1분마다) · nightly(매일 02:00) · morning(매일 08:30) · weekly(월 08:00)'
        if ($noApp) { Say '건너뜀: app (state\no-app)' } else { Say ('작업 등록 예정: app(로그인할 때), 시작 메뉴 바로가기 ' + $LinkName) }
        if ($Desktop) { Say ('Claude 데스크톱 연결 예정: ' + (@(Get-DesktopConfigs) -join ', ')) }
        Say '미리보기였으므로 아무것도 바꾸지 않았음'
        exit 0
    }

    # ── 설정 ────────────────────────────────────────────────────────────
    $k = $(if ($Kb) { [System.IO.Path]::GetFullPath($Kb) } else { '-' })
    $rm = $(if ($Remote) { $Remote } else { '-' })
    $r = Invoke-Cfg @('win', $AgentDir, $k, $rm)
    if ($r.Code -ne 0) { Say ('!! win.json 을 쓰지 못함: ' + $r.Out + $r.Err); exit 1 }
    $kbDir = ([string]$r.Out).Trim()
    try { if (Protect-Folder $kbDir.TrimEnd('\')) { Say ('다른 사용자가 못 보게 권한을 좁힘: ' + $kbDir) } } catch { Say ('!! ' + $_.Exception.Message); exit 1 }
    Say ('기록 저장소: ' + $kbDir)
    $r = Invoke-Cfg @('settings', $kbDir)
    if ($r.Code -ne 0) { Say ('!! settings.json 을 쓰지 못함: ' + $r.Out + $r.Err); exit 1 }
    Say ([string]$r.Out).Trim()

    # ── 작업 스케줄러: pythonw 로 바로 부른다(1분마다 powershell 을 띄우면 매번 검은 창이 번쩍임) ──
    $at = [datetime]::Today
    $me = [System.Security.Principal.WindowsIdentity]::GetCurrent().Name
    $jobs = @(
        @{ Name = 'process'; Arg = 'process'; Hours = 12; Text = '1분마다'; Trigger = (New-ScheduledTaskTrigger -Once -At (Get-Date).AddMinutes(1) -RepetitionInterval (New-TimeSpan -Minutes 1)) },
        @{ Name = 'nightly'; Arg = 'nightly'; Hours = 8; Text = '매일 02:00'; Trigger = (New-ScheduledTaskTrigger -Daily -At $at.AddHours(2)) },
        @{ Name = 'morning'; Arg = 'morning'; Hours = 6; Text = '매일 08:30'; Trigger = (New-ScheduledTaskTrigger -Daily -At $at.AddHours(8.5)) },
        @{ Name = 'weekly'; Arg = 'weekly'; Hours = 8; Text = '월 08:00'; Trigger = (New-ScheduledTaskTrigger -Weekly -DaysOfWeek Monday -At $at.AddHours(8)) },
        @{ Name = 'app'; Arg = 'app'; Hours = 0; Text = '로그인할 때'; Trigger = (New-ScheduledTaskTrigger -AtLogOn -User $me) }
    )
    $appTask = $false
    foreach ($j in $jobs) {
        if ($j.Name -eq 'app' -and $noApp) {
            $null = Remove-UserTask -TaskPath $TaskPath -Name 'app'
            Say '건너뜀: app (state\no-app)'; continue
        }
        $limit = $(if ($j.Hours -gt 0) { New-TimeSpan -Hours $j.Hours } else { [TimeSpan]::Zero })
        $sp = @{ StartWhenAvailable = $true; AllowStartIfOnBatteries = $true; DontStopIfGoingOnBatteries = $true; MultipleInstances = 'IgnoreNew'; ExecutionTimeLimit = $limit }
        if ($j.Name -eq 'app') { $sp.RestartCount = 3; $sp.RestartInterval = (New-TimeSpan -Minutes 1) }
        $set = New-ScheduledTaskSettingsSet @sp
        $act = New-ScheduledTaskAction -Execute $VPyw -Argument ('-X utf8 -I "' + $Main + '" ' + $j.Arg) -WorkingDirectory $AgentDir
        try {
            $null = Register-ScheduledTask -TaskPath $TaskPath -TaskName $j.Name -Description ('voice-archive ' + $j.Name) -Settings $set -Action $act -Trigger $j.Trigger -Force -ErrorAction Stop
            $reg = Get-ScheduledTask -TaskPath $TaskPath -TaskName $j.Name -ErrorAction SilentlyContinue
            if (-not $reg) { throw '등록했다는데 작업 스케줄러에 없음' }
            Say ('작업 ' + $j.Name + ': ' + $j.Text + ' 등록함 (' + $reg.State + ')')
            if ($j.Name -eq 'app') { $appTask = $true }
        } catch {
            if ($j.Name -eq 'app') { Say ('알림: 작업 app 등록이 안 돼 시작 프로그램 바로가기로 대신함 (' + $_.Exception.Message + ')') }
            else { Say ('!! 작업 ' + $j.Name + ' 등록 실패: ' + $_.Exception.Message + ' (회사 PC 면 작업 등록이 정책으로 막혔을 수 있어요)'); exit 1 }
        }
    }

    # ── 시작 메뉴 바로가기 · 데스크톱 연결 ──────────────────────────────
    $links = @((Join-Path $Programs $LinkName), (Join-Path $Startup $LinkName))
    if ($noApp) { foreach ($f in $links) { if (Test-Path -LiteralPath $f) { Remove-Item -LiteralPath $f -Force } } }
    else {
        try { Save-Link $Programs $LinkName $VPyw ('-X utf8 -I "' + $Main + '" open') $AgentDir; Say ('시작 메뉴 바로가기: ' + $LinkName) }
        catch { Say ('알림: 시작 메뉴 바로가기를 못 만듦(' + $_.Exception.Message + '). run.ps1 open 으로 열 수 있어요') }
        if (-not $appTask) { try { Save-Link $Startup $LinkName $VPyw ('-X utf8 -I "' + $Main + '" app') $AgentDir } catch { Say ('알림: 시작 프로그램 바로가기도 못 만듦(' + $_.Exception.Message + ')') } }
        elseif (Test-Path -LiteralPath $links[1]) { Remove-Item -LiteralPath $links[1] -Force }
    }
    if ($Desktop) {
        $r = Invoke-Cfg (@('desktop-add', $AgentDir) + @(Get-DesktopConfigs))
        Say ('Claude 데스크톱 ' + ([string]$r.Out).Trim() + ' (Claude 데스크톱을 완전히 끄고 다시 열어야 보여요)')
        if ($r.Code -ne 0) { Say '알림: 데스크톱 연결을 다 넣지 못했어요' }
    }
} finally { if ($lock) { Exit-Lock $lock } }

if ($appTask) { try { Start-ScheduledTask -TaskPath $TaskPath -TaskName 'app' -ErrorAction Stop } catch { Say ('알림: 화면을 지금 띄우지 못함(' + $_.Exception.Message + ')') } }
elseif (-not $noApp) { $null = Invoke-Main @('bg', 'app') 30 }
Say ('설치 완료: ' + $AgentDir)
if (-not (Test-Path -LiteralPath (Join-Path $AgentDir 'state\run.log'))) { Say '다음: 드라이브 로그인 한 줄(브라우저가 열려요)  powershell -NoProfile -ExecutionPolicy Bypass -File run.ps1 drive-login' }
exit 0
