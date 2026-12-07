# win-common: 키트 프로젝트들이 같이 쓰는 윈도우 공용 함수 (맥의 launchd · caffeinate · security · chmod · pgrep · lsof 자리)
# 쓰는 법: 이 파일을 자기 프로젝트 안(예: tools\wincommon.ps1)에 복사하고 앞에 점을 찍어 불러 쓴다.  . (Join-Path $PSScriptRoot 'tools\wincommon.ps1')
#   프로젝트마다 복사본을 두는 까닭: 키트는 프로젝트 폴더째 옮기고 원본 대조도 폴더 단위라, 밖의 파일을 가리키면 받는 쪽에서 빠진다.
#   원본 틀은 share-kit 의 win-common\ 하나. 고칠 때는 거기서 고치고 시험(test\ci.ps1)을 통과시킨 뒤 각 프로젝트 복사본을 바꾼다.
# 한글이 든 파일이라 BOM 이 있는 UTF-8 로 저장한다(Windows PowerShell 5.1 은 BOM 이 없으면 시스템 코드 페이지로 읽어 한글이 깨짐).
# Windows PowerShell 5.1 과 PowerShell 7 둘 다에서 돌도록 5.1 에 없는 문법(?: ?? && ||)은 쓰지 않는다.
# 함수가 실패하면 까닭을 담은 예외를 던진다(조용히 넘어가는 것은 Send-Notice 하나). 부르는 쪽이 try/catch 로 받아 기록한다.

$script:WcUtf8 = New-Object System.Text.UTF8Encoding($false)

# ── 글자 ────────────────────────────────────────────────────────────────
# 외부 프로그램과 주고받는 글자를 UTF-8 로(BOM 없이). 콘솔이 없는 환경(작업 스케줄러 · CI)이면 조용히 넘어간다
function Initialize-Encoding {
    try { [Console]::OutputEncoding = $script:WcUtf8 } catch { }
    $global:OutputEncoding = $script:WcUtf8
}

# 다른 프로그램(node · python)이 표준 출력을 받아 읽는 스크립트용. 콘솔 없이 돌면(분리된 프로세스) Initialize-Encoding 이
# Console.OutputEncoding 을 못 바꿔 Write-Output 글이 시스템 코드 페이지로 나가고 받는 쪽에서 한글이 깨진다.
# 그런 스크립트는 결과를 이 함수로 UTF-8 바이트째 쓴다(-Err 면 표준 오류). 줄바꿈은 붙이지 않는다.
# 한 스크립트 안에서 Write-Output 과 섞으면 나가는 순서가 뒤바뀔 수 있으니 받는 쪽이 읽는 출력은 이 함수로만
function Write-StdoutUtf8 {
    param([string]$Text, [switch]$Err)
    $st = $(if ($Err) { [Console]::OpenStandardError() } else { [Console]::OpenStandardOutput() })
    $b = $script:WcUtf8.GetBytes($Text)
    $st.Write($b, 0, $b.Length)
    $st.Flush()
}

function Write-Utf8 {
    param([string]$Path, [string]$Text)
    $dir = Split-Path -Parent $Path
    if ($dir -and -not (Test-Path -LiteralPath $dir)) { New-Item -ItemType Directory -Path $dir -Force | Out-Null }
    [System.IO.File]::WriteAllText($Path, $Text, $script:WcUtf8)
}

function Add-Utf8 {
    param([string]$Path, [string]$Text)
    $dir = Split-Path -Parent $Path
    if ($dir -and -not (Test-Path -LiteralPath $dir)) { New-Item -ItemType Directory -Path $dir -Force | Out-Null }
    [System.IO.File]::AppendAllText($Path, $Text, $script:WcUtf8)
}

function Read-Utf8 {
    param([string]$Path)
    # 다른 프로세스가 아직 쓰는 중이어도 읽게 ReadWrite 공유로 연다(시간 넘겨 끈 자식이 출력 파일을 잠깐 더 잡고 있음)
    $fs = New-Object System.IO.FileStream($Path, [System.IO.FileMode]::Open, [System.IO.FileAccess]::Read, ([System.IO.FileShare]::ReadWrite -bor [System.IO.FileShare]::Delete))
    try { $sr = New-Object System.IO.StreamReader($fs, $script:WcUtf8, $true); try { $sr.ReadToEnd() } finally { $sr.Dispose() } } finally { $fs.Dispose() }
}

function Write-Log {
    param([string]$Path, [string]$Message)
    Add-Utf8 $Path ((Get-Date -Format 'yyyy-MM-dd HH:mm:ss') + ' ' + $Message + "`n")
}

# 맨 앞 UTF-8 BOM 이 없는 파일 경로를 하나씩 내보낸다(없으면 아무것도 안 냄). 부르는 쪽: $bad = @(Get-NoBomFile $files)
function Get-NoBomFile {
    param([string[]]$Paths)
    foreach ($p in $Paths) {
        if (-not (Test-Path -LiteralPath $p)) { continue }
        $b = [System.IO.File]::ReadAllBytes($p)
        if ($b.Length -lt 3 -or $b[0] -ne 0xEF -or $b[1] -ne 0xBB -or $b[2] -ne 0xBF) { Write-Output $p }
    }
}

# ── 프로그램 찾기 · 돌리기 ──────────────────────────────────────────────
# 실행 파일(.exe · .cmd · .bat)만 고른다. npm 전역 설치는 .ps1 도 같이 만드는데 .ps1 은 Start-Process 로 띄울 수 없다
function Find-Command {
    param([string]$Name, [string[]]$Extra = @())
    $c = Get-Command $Name -CommandType Application -All -ErrorAction SilentlyContinue |
        Where-Object { $_.Source -match '\.(exe|cmd|bat)$' -and $_.Source -notmatch '\\WindowsApps\\' } | Select-Object -First 1
    if ($c) { return $c.Source }
    foreach ($p in $Extra) { if ($p -and (Test-Path -LiteralPath $p)) { return $p } }
    return $null
}

function Find-Claude {
    param([string]$Override = '')
    if ($Override) { if (Test-Path -LiteralPath $Override) { return $Override }; return $null }
    Find-Command 'claude' @((Join-Path $env:USERPROFILE '.local\bin\claude.exe'), (Join-Path $env:APPDATA 'npm\claude.cmd'), (Join-Path $env:LOCALAPPDATA 'Programs\claude\claude.exe'))
}

function Find-Node {
    param([string]$Override = '')
    if ($Override) { if (Test-Path -LiteralPath $Override) { return $Override }; return $null }
    Find-Command 'node' @((Join-Path $env:ProgramFiles 'nodejs\node.exe'))
}

# 윈도우에는 python3 가 없거나, 있어도 스토어로 보내는 가짜(경로에 \WindowsApps\)일 수 있다.
# py -3 → python → python3 순서로 찾고 WindowsApps 는 뺀다. 실제로 3 판이 도는지까지 본다.
# 돌려주는 값: Exe(경로) · Pre(앞에 붙일 인자, py 면 -3) 또는 $null. 부르기: & $py.Exe @($py.Pre + @('script.py'))
function Find-Python {
    param([string]$Override = '')
    if ($Override) {
        if (Test-Path -LiteralPath $Override) { return [pscustomobject]@{ Exe = $Override; Pre = @() } }
        return $null
    }
    $tries = @()
    $py = Find-Command 'py'
    if ($py) { $tries += , @($py, @('-3')) }
    foreach ($n in @('python', 'python3')) {
        $c = Get-Command $n -CommandType Application -All -ErrorAction SilentlyContinue |
            Where-Object { $_.Source -match '\.exe$' -and $_.Source -notmatch '\\WindowsApps\\' } | Select-Object -First 1
        if ($c) { $tries += , @($c.Source, @()) }
    }
    foreach ($t in $tries) {
        $r = Invoke-Native $t[0] (@($t[1]) + @('-c', 'import sys;print(sys.version_info[0])')) 30
        if ($r.Code -eq 0 -and $r.Out.Trim() -eq '3') { return [pscustomobject]@{ Exe = $t[0]; Pre = @($t[1]) } }
    }
    return $null
}

# 외부 프로그램을 돌려 끝 코드 · 출력을 받는다. 시간을 넘기면 프로세스 트리째 끈다(.cmd 심 아래 node 가 남지 않게)
function Invoke-Native {
    param([string]$File, [string[]]$Arguments = @(), [int]$TimeoutSec = 60, [string]$StdinFile = '')
    $so = [System.IO.Path]::GetTempFileName()
    $se = [System.IO.Path]::GetTempFileName()
    $timedOut = $false
    try {
        $sp = @{ FilePath = $File; NoNewWindow = $true; PassThru = $true; RedirectStandardOutput = $so; RedirectStandardError = $se }
        if ($StdinFile) { $sp.RedirectStandardInput = $StdinFile }
        $a = @($Arguments | Where-Object { $null -ne $_ -and $_ -ne '' })
        if ($a.Count -gt 0) {
            $sp.ArgumentList = (($a | ForEach-Object { if ($_ -match '[\s"]') { '"' + ($_ -replace '"', '\"') + '"' } else { $_ } }) -join ' ')
        }
        $p = Start-Process @sp
        $null = $p.Handle   # Windows PowerShell 5.1 에서 끝 코드를 잃지 않게 핸들을 잡아 둔다
        $done = $p.WaitForExit($TimeoutSec * 1000)
        if (-not $done) {
            $timedOut = $true
            try { & taskkill.exe /T /F /PID $p.Id 2>&1 | Out-Null } catch { }
            try { if (-not $p.HasExited) { $p.Kill() } } catch { }
            try { $null = $p.WaitForExit(5000) } catch { }   # 끈 뒤 출력 파일을 놓을 때까지 잠깐
        }
        $code = $null
        if ($done) { try { $code = $p.ExitCode } catch { } }
        $o = ''; $e = ''
        try { $o = Read-Utf8 $so } catch { $e = $_.Exception.Message }
        try { $e = (Read-Utf8 $se) + $e } catch { $e += ' ' + $_.Exception.Message }
        [pscustomobject]@{ Code = $code; TimedOut = (-not $done); Out = $o; Err = $e }
    } catch {
        [pscustomobject]@{ Code = $null; TimedOut = $timedOut; Out = ''; Err = $_.Exception.Message }
    } finally {
        Remove-Item -LiteralPath $so -Force -ErrorAction SilentlyContinue
        Remove-Item -LiteralPath $se -Force -ErrorAction SilentlyContinue
    }
}

# ── 작업 스케줄러 (launchd 자리) ────────────────────────────────────────
# 지금 사용자 계정으로(관리자 없이) 등록하고, 등록된 것을 다시 읽어 확인한 작업을 돌려준다. 실패하면 까닭 글을 던진다.
#   -When Daily|Weekly : 정해진 시각(-AtHour 12.5 = 12:30). 시각은 글자('10am')가 아니라 값으로 준다(한국어 윈도우에서는 am/pm 글자를 못 읽을 수 있음)
#   -When AtLogOn      : 로그인할 때 시작하는 상주 프로그램(launchd KeepAlive 자리). -LimitMinutes 0(시간 제한 없음) · -RestartCount 로 죽으면 다시 살림
# 사람 계정으로 로그인해 있을 때만 돈다(LogonType Interactive). PC 가 꺼져 있었으면 켜진 뒤 돈다(StartWhenAvailable). 이미 돌고 있으면 새로 띄우지 않는다
function Register-UserTask {
    param(
        [Parameter(Mandatory = $true)][string]$TaskPath,
        [Parameter(Mandatory = $true)][string]$Name,
        [Parameter(Mandatory = $true)][string]$Script,
        [string]$ScriptArgs = '',
        [ValidateSet('Daily', 'Weekly', 'AtLogOn')][string]$When = 'Daily',
        [double]$AtHour = 12,
        [string]$Day = 'Monday',
        [int]$LimitMinutes = 60,
        [int]$RestartCount = 0,
        [string]$Description = ''
    )
    if ($TaskPath -notmatch '^\\.+\\$') { throw ('작업 폴더는 \이름\ 꼴이어야 함: ' + $TaskPath) }
    if ($When -eq 'Daily') { $trigger = New-ScheduledTaskTrigger -Daily -At ([datetime]::Today.AddHours($AtHour)) }
    elseif ($When -eq 'Weekly') { $trigger = New-ScheduledTaskTrigger -Weekly -DaysOfWeek $Day -At ([datetime]::Today.AddHours($AtHour)) }
    else { $trigger = New-ScheduledTaskTrigger -AtLogOn -User ([System.Security.Principal.WindowsIdentity]::GetCurrent().Name) }
    $limit = $(if ($LimitMinutes -gt 0) { New-TimeSpan -Minutes $LimitMinutes } else { [TimeSpan]::Zero })
    $sp = @{ StartWhenAvailable = $true; AllowStartIfOnBatteries = $true; DontStopIfGoingOnBatteries = $true; MultipleInstances = 'IgnoreNew'; ExecutionTimeLimit = $limit }
    if ($RestartCount -gt 0) { $sp.RestartCount = $RestartCount; $sp.RestartInterval = (New-TimeSpan -Minutes 1) }
    $set = New-ScheduledTaskSettingsSet @sp
    $arg = '-NoProfile -ExecutionPolicy Bypass -WindowStyle Hidden -File "' + $Script + '"'
    if ($ScriptArgs) { $arg += ' ' + $ScriptArgs }
    $action = New-ScheduledTaskAction -Execute 'powershell.exe' -Argument $arg -WorkingDirectory (Split-Path -Parent $Script)
    if (-not $Description) { $Description = $Name }
    # 작업 스케줄러 명령은 모듈 함수라 부르는 쪽의 오류 설정이 안 닿는다. 하나씩 -ErrorAction Stop 을 주고 다시 읽어 확인한다
    $null = Register-ScheduledTask -TaskPath $TaskPath -TaskName $Name -Description $Description -Settings $set -Action $action -Trigger $trigger -Force -ErrorAction Stop
    $reg = Get-ScheduledTask -TaskPath $TaskPath -TaskName $Name -ErrorAction SilentlyContinue
    if (-not $reg) { throw ('작업 ' + $TaskPath + $Name + ': 등록했다는데 작업 스케줄러에 없음') }
    return $reg
}

# 작업을 뺀다. 없으면 $false, 뺐으면 $true. 뺐는데 남아 있으면 던진다
function Remove-UserTask {
    param([string]$TaskPath, [string]$Name)
    if (-not (Get-ScheduledTask -TaskPath $TaskPath -TaskName $Name -ErrorAction SilentlyContinue)) { return $false }
    Unregister-ScheduledTask -TaskPath $TaskPath -TaskName $Name -Confirm:$false -ErrorAction Stop
    if (Get-ScheduledTask -TaskPath $TaskPath -TaskName $Name -ErrorAction SilentlyContinue) { throw ('작업 ' + $TaskPath + $Name + ': 뺐는데 아직 남아 있음') }
    return $true
}

# 작업을 지금 한 번 돌리고 끝날 때까지 기다린다. Done(끝났나) · Result(작업 끝 코드, 0 이 정상) · Sec(걸린 초)
#   Start-ScheduledTask 는 시작만 시키고 바로 돌아오므로, 지난 실행 시각이 바뀌고 Running 이 풀릴 때까지 본다
function Start-UserTaskAndWait {
    param([string]$TaskPath, [string]$Name, [int]$TimeoutSec = 120)
    $before = (Get-ScheduledTaskInfo -TaskPath $TaskPath -TaskName $Name -ErrorAction Stop).LastRunTime
    Start-ScheduledTask -TaskPath $TaskPath -TaskName $Name -ErrorAction Stop
    $sw = [System.Diagnostics.Stopwatch]::StartNew()
    while ($sw.Elapsed.TotalSeconds -lt $TimeoutSec) {
        Start-Sleep -Milliseconds 500
        $t = Get-ScheduledTask -TaskPath $TaskPath -TaskName $Name -ErrorAction SilentlyContinue
        $i = Get-ScheduledTaskInfo -TaskPath $TaskPath -TaskName $Name -ErrorAction SilentlyContinue
        if ($t -and $i -and [string]$t.State -ne 'Running' -and $i.LastRunTime -ne $before) {
            return [pscustomobject]@{ Done = $true; Result = $i.LastTaskResult; Sec = [math]::Round($sw.Elapsed.TotalSeconds, 1) }
        }
    }
    [pscustomobject]@{ Done = $false; Result = $null; Sec = [math]::Round($sw.Elapsed.TotalSeconds, 1) }
}

# ── 잠금 (fcntl · flock 자리) ───────────────────────────────────────────
# 파일을 다른 누구와도 나눠 쓰지 않게 열어 잡는다. 잡았으면 그 핸들, 남이 잡고 있으면 $null.
# 잡은 프로세스가 죽으면 윈도우가 핸들을 닫아 잠금이 저절로 풀린다(오래된 잠금 파일을 치울 일이 없음). 다 쓰면 Exit-Lock
function Enter-Lock {
    param([string]$Path, [int]$WaitSec = 0)
    $dir = Split-Path -Parent $Path
    if ($dir -and -not (Test-Path -LiteralPath $dir)) { New-Item -ItemType Directory -Path $dir -Force | Out-Null }
    $sw = [System.Diagnostics.Stopwatch]::StartNew()
    while ($true) {
        try { return [System.IO.File]::Open($Path, [System.IO.FileMode]::OpenOrCreate, [System.IO.FileAccess]::ReadWrite, [System.IO.FileShare]::None) }
        catch {
            # .NET 예외는 MethodInvocationException 에 싸여 오므로 안쪽까지 보고, 남이 잡은 경우(IOException)만 기다린다
            $e = $_.Exception; $busy = $false
            while ($e) { if ($e -is [System.IO.IOException]) { $busy = $true }; $e = $e.InnerException }
            if (-not $busy) { throw }
            if ($sw.Elapsed.TotalSeconds -ge $WaitSec) { return $null }
            Start-Sleep -Milliseconds 200
        }
    }
}

function Exit-Lock {
    param($Handle)
    if ($Handle) { try { $Handle.Dispose() } catch { } }
}

# ── 비밀값 (키체인 security find-generic-password 자리) ─────────────────
$script:WcCredSrc = @'
using System;
using System.Runtime.InteropServices;
using System.Text;
public static class WinCommonCred {
    [StructLayout(LayoutKind.Sequential, CharSet = CharSet.Unicode)]
    private struct CREDENTIAL {
        public int Flags; public int Type; public string TargetName; public string Comment;
        public System.Runtime.InteropServices.ComTypes.FILETIME LastWritten;
        public int CredentialBlobSize; public IntPtr CredentialBlob; public int Persist;
        public int AttributeCount; public IntPtr Attributes; public string TargetAlias; public string UserName;
    }
    [DllImport("advapi32.dll", EntryPoint = "CredReadW", CharSet = CharSet.Unicode, SetLastError = true)]
    private static extern bool CredRead(string target, int type, int flags, out IntPtr cred);
    [DllImport("advapi32.dll", EntryPoint = "CredWriteW", CharSet = CharSet.Unicode, SetLastError = true)]
    private static extern bool CredWrite(ref CREDENTIAL cred, int flags);
    [DllImport("advapi32.dll", EntryPoint = "CredDeleteW", CharSet = CharSet.Unicode, SetLastError = true)]
    private static extern bool CredDelete(string target, int type, int flags);
    [DllImport("advapi32.dll")]
    private static extern void CredFree(IntPtr p);
    public static int LastError;
    public static string Read(string target) {
        IntPtr p;
        if (!CredRead(target, 1, 0, out p)) { LastError = Marshal.GetLastWin32Error(); return null; }
        try {
            CREDENTIAL c = (CREDENTIAL)Marshal.PtrToStructure(p, typeof(CREDENTIAL));
            if (c.CredentialBlobSize == 0 || c.CredentialBlob == IntPtr.Zero) return "";
            return Marshal.PtrToStringUni(c.CredentialBlob, c.CredentialBlobSize / 2);
        } finally { CredFree(p); }
    }
    public static int Write(string target, string user, string secret) {
        byte[] b = Encoding.Unicode.GetBytes(secret);
        CREDENTIAL c = new CREDENTIAL();
        c.Type = 1; c.TargetName = target; c.UserName = user; c.Persist = 2;
        c.CredentialBlobSize = b.Length; c.CredentialBlob = Marshal.AllocCoTaskMem(Math.Max(b.Length, 1));
        try {
            Marshal.Copy(b, 0, c.CredentialBlob, b.Length);
            if (!CredWrite(ref c, 0)) return Marshal.GetLastWin32Error();
            return 0;
        } finally { Marshal.FreeCoTaskMem(c.CredentialBlob); }
    }
    public static int Delete(string target) {
        if (!CredDelete(target, 1, 0)) return Marshal.GetLastWin32Error();
        return 0;
    }
}
'@

function Initialize-Cred {
    if (-not ('WinCommonCred' -as [type])) { Add-Type -TypeDefinition $script:WcCredSrc -ErrorAction Stop }
}

# 윈도우 자격 증명 관리자(일반 자격 증명)에 넣고 읽고 뺀다. 사람이 직접 넣을 때는 값을 채팅에 쓰지 않고:
#   cmdkey /generic:<이름> /user:<아무 이름> /pass     (값은 cmdkey 가 화면에서 따로 묻는다)
# 회사 PC 정책(제한 언어 모드)으로 Add-Type 이 막히면 던진다 → 부르는 쪽은 Save-SecretFile 로 갈래
function Set-StoredSecret {
    param([string]$Name, [string]$Value, [string]$User = 'kit')
    Initialize-Cred
    $e = [WinCommonCred]::Write($Name, $User, $Value)
    if ($e -ne 0) { throw ('자격 증명 관리자에 못 넣음(오류 ' + $e + '): ' + $Name) }
}

# 없으면 $null
function Get-StoredSecret {
    param([string]$Name)
    Initialize-Cred
    return [WinCommonCred]::Read($Name)
}

function Remove-StoredSecret {
    param([string]$Name)
    Initialize-Cred
    $e = [WinCommonCred]::Delete($Name)
    if ($e -eq 0) { return $true }
    if ($e -eq 1168) { return $false }   # ERROR_NOT_FOUND
    throw ('자격 증명 관리자에서 못 뺌(오류 ' + $e + '): ' + $Name)
}

# 비밀값을 파일로 둘 때: 이 사용자 · 이 PC 에서만 풀리게 암호화(DPAPI)하고 파일 권한도 이 사용자만으로
function Save-SecretFile {
    param([string]$Path, [string]$Value)
    $enc = ConvertFrom-SecureString (ConvertTo-SecureString $Value -AsPlainText -Force)
    Write-Utf8 $Path $enc
    Protect-UserFile $Path
}

function Read-SecretFile {
    param([string]$Path)
    if (-not (Test-Path -LiteralPath $Path)) { return $null }
    $sec = ConvertTo-SecureString ((Read-Utf8 $Path).Trim())
    $b = [System.Runtime.InteropServices.Marshal]::SecureStringToBSTR($sec)
    try { return [System.Runtime.InteropServices.Marshal]::PtrToStringBSTR($b) }
    finally { [System.Runtime.InteropServices.Marshal]::ZeroFreeBSTR($b) }
}

# ── 파일 권한 (chmod 600 자리) ──────────────────────────────────────────
# 물려받은 권한을 끊고 지금 사용자만 모든 권한. 한국어 윈도우에서도 되게 이름 대신 SID 로 준다. 끝에 다시 읽어 확인한다
function Protect-UserFile {
    param([string]$Path)
    $sid = [System.Security.Principal.WindowsIdentity]::GetCurrent().User.Value
    $out = & icacls.exe $Path /inheritance:r /grant:r ('*' + $sid + ':(F)') 2>&1
    if ($LASTEXITCODE -ne 0) { throw ('icacls 실패: ' + (@($out) -join ' ')) }
    foreach ($o in @(Get-OtherAccess $Path $sid)) {
        $null = & icacls.exe $Path /remove:g ('*' + $o) 2>&1
    }
    $left = @(Get-OtherAccess $Path $sid)
    if ($left.Count -gt 0) { throw ('지금 사용자 말고도 권한이 남음: ' + ($left -join ', ')) }
}

# 지금 사용자 말고 권한이 있는 SID 들
function Get-OtherAccess {
    param([string]$Path, [string]$Sid)
    $acl = Get-Acl -LiteralPath $Path
    $acl.GetAccessRules($true, $true, [System.Security.Principal.SecurityIdentifier]) |
        Where-Object { $_.IdentityReference.Value -ne $Sid } | ForEach-Object { $_.IdentityReference.Value } | Select-Object -Unique
}

# ── 잠자기 막기 (caffeinate -i 자리) ────────────────────────────────────
$script:WcPowerSrc = @'
using System;
using System.Runtime.InteropServices;
public static class WinCommonPower {
    [DllImport("kernel32.dll")]
    public static extern uint SetThreadExecutionState(uint flags);
}
'@

# 이 스레드가 도는 동안 PC 가 잠들지 않게(켬) 또는 원래대로(끔). 바로 앞 상태 값을 돌려준다(켠 뒤 다시 부르면 2147483649)
function Set-KeepAwake {
    param([bool]$On)
    if (-not ('WinCommonPower' -as [type])) { Add-Type -TypeDefinition $script:WcPowerSrc -ErrorAction Stop }
    if ($On) { return [WinCommonPower]::SetThreadExecutionState([uint32]2147483649) }   # ES_CONTINUOUS | ES_SYSTEM_REQUIRED
    return [WinCommonPower]::SetThreadExecutionState([uint32]2147483648)                # ES_CONTINUOUS 만: 원래대로
}

# 명령이 도는 동안 PC 가 잠들지 않게 한다(화면은 꺼져도 됨). 끝나면 원래대로. 명령의 끝 코드를 돌려준다
#   SetThreadExecutionState 는 부른 스레드에만 먹으므로, 이 함수가 명령이 끝날 때까지 기다린다
function Invoke-KeepAwake {
    param([string]$File, [string[]]$Arguments = @(), [string]$WorkDir = '')
    $null = Set-KeepAwake $true
    try {
        $sp = @{ FilePath = $File; NoNewWindow = $true; PassThru = $true }
        if ($WorkDir) { $sp.WorkingDirectory = $WorkDir }
        $a = @($Arguments | Where-Object { $null -ne $_ -and $_ -ne '' })
        if ($a.Count -gt 0) { $sp.ArgumentList = (($a | ForEach-Object { if ($_ -match '[\s"]') { '"' + ($_ -replace '"', '\"') + '"' } else { $_ } }) -join ' ') }
        $p = Start-Process @sp
        $null = $p.Handle
        $p.WaitForExit()
        return $p.ExitCode
    } finally {
        $null = Set-KeepAwake $false
    }
}

# ── 프로세스 · 포트 (pgrep -f · lsof -i 자리) ───────────────────────────
# 명령줄이 정규식에 맞는 프로세스(자기 자신은 뺌). ProcessId · Name · CommandLine
function Get-ProcessByCommandLine {
    param([string]$Regex)
    Get-CimInstance Win32_Process -ErrorAction Stop |
        Where-Object { $_.CommandLine -and $_.CommandLine -match $Regex -and $_.ProcessId -ne $PID } |
        Select-Object ProcessId, Name, CommandLine
}

# 그 포트를 듣고 있는 프로세스 번호들
function Get-PortOwner {
    param([int]$Port)
    @(Get-NetTCPConnection -LocalPort $Port -State Listen -ErrorAction SilentlyContinue | ForEach-Object { $_.OwningProcess } | Select-Object -Unique)
}

# 프로세스와 그 아래 자식까지 끈다
function Stop-ProcessTree {
    param([int]$Id)
    $ErrorActionPreference = 'Continue'   # 5.1 은 부른 쪽이 Stop 이면 taskkill 의 오류 글(이미 꺼진 번호 등)을 예외로 바꿔 멈춘다
    $null = & taskkill.exe /T /F /PID $Id 2>&1
    Start-Sleep -Milliseconds 300
    return (-not (Get-Process -Id $Id -ErrorAction SilentlyContinue))
}

# ── 알림 (osascript display notification 자리) ──────────────────────────
# BurntToast 모듈이 있으면 윈도우 알림을 띄우고 $true. 없거나 실패하면 -LogPath 에 한 줄 남기고 $false(알림 때문에 일이 멈추지 않게)
#   환경 변수 WINCOMMON_NO_NOTIFY 가 있으면 띄우지 않는다(시험용)
function Send-Notice {
    param([string]$Title, [string]$Text, [string]$LogPath = '')
    $shown = $false
    if (-not $env:WINCOMMON_NO_NOTIFY) {
        try {
            if (Get-Module -ListAvailable -Name BurntToast) {
                Import-Module BurntToast -ErrorAction Stop
                New-BurntToastNotification -Text $Title, $Text | Out-Null
                $shown = $true
            }
        } catch { }
    }
    if (-not $shown -and $LogPath) { Write-Log $LogPath ('알림(못 띄움): ' + $Title + ' | ' + $Text) }
    return $shown
}
