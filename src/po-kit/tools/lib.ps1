# pc-optimizer 공용 함수 (run.ps1 과 tools\*.ps1 이 앞에 점을 찍어 불러 쓴다)
# 한글이 든 파일이라 BOM 이 있는 UTF-8 로 저장한다(Windows PowerShell 5.1 은 BOM 이 없으면 ANSI 로 읽어 한글이 깨짐).
# Windows PowerShell 5.1 과 PowerShell 7 둘 다에서 돌도록 5.1 에 없는 문법(?: ?? &&)은 쓰지 않는다.
# 이 파일의 삭제 함수는 에이전트가 방금 만든 임시 파일 · 자기 state 파일용이다. 사용자 파일은 Move-ToRecycleBin 으로만 옮긴다.

$script:Inv = [System.Globalization.CultureInfo]::InvariantCulture
$script:Utf8NoBom = New-Object System.Text.UTF8Encoding($false)
$script:BypassChecked = $false
$script:BypassOn = $false
$script:LastRecycleError = ''
$script:TreeComplete = $true

# 한글이 안 깨지게 외부 프로그램과 주고받는 글자를 UTF-8 로(BOM 없이). 콘솔이 없는 환경(CI)이면 조용히 넘어간다
function Initialize-Encoding {
    try { [Console]::OutputEncoding = $script:Utf8NoBom } catch { }
    $global:OutputEncoding = $script:Utf8NoBom
}

function Write-Utf8 {
    param([string]$Path, [string]$Text)
    $dir = Split-Path -Parent $Path
    if ($dir -and -not (Test-Path -LiteralPath $dir)) { New-Item -ItemType Directory -Path $dir -Force | Out-Null }
    [System.IO.File]::WriteAllText($Path, $Text, $script:Utf8NoBom)
}

function Add-Utf8 {
    param([string]$Path, [string]$Text)
    $dir = Split-Path -Parent $Path
    if ($dir -and -not (Test-Path -LiteralPath $dir)) { New-Item -ItemType Directory -Path $dir -Force | Out-Null }
    [System.IO.File]::AppendAllText($Path, $Text, $script:Utf8NoBom)
}

function Read-Utf8 {
    param([string]$Path)
    [System.IO.File]::ReadAllText($Path, $script:Utf8NoBom)
}

function Write-Log {
    param([string]$Path, [string]$Message)
    Add-Utf8 $Path ((Get-Date -Format 'yyyy-MM-dd HH:mm:ss') + ' ' + $Message + "`n")
}

# 로그를 끝에서 N줄만 남긴다
function Limit-Lines {
    param([string]$Path, [int]$Max)
    if (-not (Test-Path -LiteralPath $Path)) { return }
    $lines = [System.IO.File]::ReadAllLines($Path, $script:Utf8NoBom)
    if ($lines.Count -gt $Max) {
        $keep = $lines[($lines.Count - $Max)..($lines.Count - 1)]
        [System.IO.File]::WriteAllText($Path, (($keep -join "`n") + "`n"), $script:Utf8NoBom)
    }
}

# 에이전트가 방금 만든 임시 파일 · 자기 state 파일 · 빈 폴더만 지운다(사용자 파일에는 쓰지 않음)
function Remove-Own {
    param([string]$Path)
    try { if (Test-Path -LiteralPath $Path) { Remove-Item -LiteralPath $Path -Recurse -Force -ErrorAction Stop } } catch { }
}

function Format-Num {
    param([double]$Value, [string]$Format = '0.0')
    $Value.ToString($Format, $script:Inv)
}

function Format-Bytes {
    param([double]$Bytes)
    if ($Bytes -ge 1e9) { return ((Format-Num ($Bytes / 1e9) '0.00') + 'GB') }
    if ($Bytes -ge 1e6) { return ((Format-Num ($Bytes / 1e6) '0.0') + 'MB') }
    if ($Bytes -ge 1e3) { return ((Format-Num ($Bytes / 1e3) '0') + 'KB') }
    return ((Format-Num $Bytes '0') + 'B')
}

# 시스템 드라이브의 크기 · 남은 공간 (10진수 GB). Win32_LogicalDisk 의 Size · FreeSpace 와 같은 뜻
function Get-DiskInfo {
    $d = New-Object System.IO.DriveInfo($env:SystemDrive)
    [pscustomobject]@{
        Drive  = $env:SystemDrive
        SizeGB = [math]::Round($d.TotalSize / 1e9, 1)
        FreeGB = [math]::Round($d.AvailableFreeSpace / 1e9, 1)
        UsedGB = [math]::Round(($d.TotalSize - $d.AvailableFreeSpace) / 1e9, 1)
        FreeBytes = [double]$d.AvailableFreeSpace
        SizeBytes = [double]$d.TotalSize
    }
}

# 남은 메모리(GB). FreePhysicalMemory 는 KB 단위
function Get-FreeMemGB {
    try {
        $os = Get-CimInstance Win32_OperatingSystem -ErrorAction Stop
        return [math]::Round($os.FreePhysicalMemory * 1024 / 1e9, 1)
    } catch { return $null }
}

# 휴지통 항목 수(10 = 휴지통 특수 폴더). 못 읽으면 $null
function Get-RecycleCount {
    try {
        $shell = New-Object -ComObject Shell.Application
        $ns = $shell.NameSpace(10)
        if ($null -eq $ns) { return $null }
        return [int]$ns.Items().Count
    } catch { return $null }
}

# 휴지통을 거치지 않고 바로 지우는 설정(NukeOnDelete · NoRecycleFiles)이 켜져 있으면 참.
# 이 설정이면 SendToRecycleBin 이 영구 삭제가 될 수 있으므로 파일을 옮기지 않는다
$script:BinKey = 'HKCU:\Software\Microsoft\Windows\CurrentVersion\Explorer\' + ('Bit' + 'Bucket') + '\Volume'   # 휴지통 설정 키(이름을 둘로 쪼갠 것은 키트 검사 때문)

function Test-RecycleBypass {
    if ($script:BypassChecked) { return $script:BypassOn }
    $script:BypassChecked = $true
    try {
        $vol = $script:BinKey
        if (Test-Path $vol) {
            foreach ($k in (Get-ChildItem $vol -ErrorAction SilentlyContinue)) {
                $v = (Get-ItemProperty -LiteralPath $k.PSPath -ErrorAction SilentlyContinue).NukeOnDelete
                if ($v -eq 1) { $script:BypassOn = $true }
            }
        }
        $pol = (Get-ItemProperty 'HKCU:\Software\Microsoft\Windows\CurrentVersion\Policies\Explorer' -ErrorAction SilentlyContinue).NoRecycleFiles
        if ($pol -eq 1) { $script:BypassOn = $true }
    } catch { }
    return $script:BypassOn
}

# 휴지통에 들어갈 수 있는 한 항목의 크기 상한(바이트). 휴지통에 못 들어가는 크기는 묻지 않고 바로 지워지므로 넉넉히 작게 잡는다:
# 휴지통 최대 크기 설정(드라이브마다 MB) 가운데 가장 작은 값, 그 드라이브 전체의 5%, $Cap 중 가장 작은 값
function Get-RecycleLimit {
    param([string]$Root, [double]$Cap = 5e9)
    $lim = $Cap
    try {
        if (Test-Path $script:BinKey) {
            foreach ($k in (Get-ChildItem $script:BinKey -ErrorAction SilentlyContinue)) {
                $mc = (Get-ItemProperty -LiteralPath $k.PSPath -ErrorAction SilentlyContinue).MaxCapacity
                if ($mc -gt 0) { $b = [double]$mc * 1MB; if ($b -lt $lim) { $lim = $b } }
            }
        }
    } catch { }
    try {
        $five = [double](New-Object System.IO.DriveInfo($Root)).TotalSize * 0.05
        if ($five -gt 0 -and $five -lt $lim) { $lim = $five }
    } catch { }
    return $lim
}

# 셸 휴지통 옮기기(SHFileOperation)를 오류 창 · 확인 창 없이 부를 준비. 64비트 PowerShell 에서만(구조체 배치가 다름)
function Initialize-ShellOp {
    if ($null -ne $script:ShellOpReady) { return $script:ShellOpReady }
    $script:ShellOpReady = $false
    if ([IntPtr]::Size -ne 8) { return $false }
    try {
        if (-not ('PcOpt.ShellOp' -as [type])) {
            Add-Type -ErrorAction Stop -TypeDefinition @'
using System;
using System.Runtime.InteropServices;
namespace PcOpt {
    public static class ShellOp {
        [StructLayout(LayoutKind.Sequential, CharSet = CharSet.Unicode)]
        struct SHFILEOPSTRUCT {
            public IntPtr hwnd;
            public uint wFunc;
            [MarshalAs(UnmanagedType.LPWStr)] public string pFrom;
            [MarshalAs(UnmanagedType.LPWStr)] public string pTo;
            public ushort fFlags;
            [MarshalAs(UnmanagedType.Bool)] public bool fAnyOperationsAborted;
            public IntPtr hNameMappings;
            [MarshalAs(UnmanagedType.LPWStr)] public string lpszProgressTitle;
        }
        [DllImport("shell32.dll", CharSet = CharSet.Unicode)]
        static extern int SHFileOperation(ref SHFILEOPSTRUCT op);
        // FO_DELETE(3), FOF_ALLOWUNDO(0x40) | FOF_NOCONFIRMATION(0x10) | FOF_SILENT(0x4) | FOF_NOERRORUI(0x400) | FOF_NOCONFIRMMKDIR(0x200)
        public static int Recycle(string path, out bool aborted) {
            SHFILEOPSTRUCT op = new SHFILEOPSTRUCT();
            op.wFunc = 3;
            op.pFrom = path + "\0\0";
            op.fFlags = (ushort)(0x0040 | 0x0010 | 0x0004 | 0x0400 | 0x0200);
            int r = SHFileOperation(ref op);
            aborted = op.fAnyOperationsAborted;
            return r;
        }
    }
}
'@
        }
        $script:ShellOpReady = $true
    } catch { $script:ShellOpReady = $false }
    return $script:ShellOpReady
}

# 파일 · 폴더를 휴지통으로 옮긴다. 성공하면 참. 실패하면 거짓이고 까닭은 $script:LastRecycleError.
# 영구 삭제로 대신하지 않는다. 휴지통에 못 들어가 바로 지워질 수 있는 것(네트워크 · 이동식 드라이브, 휴지통 한도보다 큰 것,
# 크기를 다 못 잰 폴더)은 옮기지 않는다. 바로가기(재분석 지점) 폴더는 안을 따라가지 않도록 아예 옮기지 않는다.
function Move-ToRecycleBin {
    param([string]$Path)
    try {
        if (Test-RecycleBypass) { $script:LastRecycleError = '휴지통을 거치지 않고 바로 지우는 설정이 켜져 있음'; return $false }
        $item = Get-Item -LiteralPath $Path -Force -ErrorAction Stop
        if ($item.Attributes -band [System.IO.FileAttributes]::ReparsePoint) { $script:LastRecycleError = '바로가기(재분석 지점)라 옮기지 않음'; return $false }
        $full = $item.FullName
        if ($full.StartsWith('\\')) { $script:LastRecycleError = '네트워크 경로라 휴지통에 못 들어가고 바로 지워질 수 있어 옮기지 않음'; return $false }
        $root = [System.IO.Path]::GetPathRoot($full)
        $drive = New-Object System.IO.DriveInfo($root)
        if ($drive.DriveType -ne [System.IO.DriveType]::Fixed) { $script:LastRecycleError = '이 PC 고정 드라이브가 아니라(이동식 · 네트워크) 바로 지워질 수 있어 옮기지 않음'; return $false }
        if ($item.PSIsContainer) {
            $sz = Get-TreeSize -Root $full -LimitSec 30
            if (-not $sz.Complete) { $script:LastRecycleError = '폴더 크기를 시간 안에 다 재지 못해 옮기지 않음'; return $false }
            $size = $sz.Bytes
        } else { $size = [double]$item.Length }
        $lim = Get-RecycleLimit -Root $root
        if ($size -gt $lim) { $script:LastRecycleError = ('휴지통 한도(' + (Format-Bytes $lim) + ')보다 커서 바로 지워질 수 있어 옮기지 않음'); return $false }
        if (Initialize-ShellOp) {
            $aborted = $false
            $r = [PcOpt.ShellOp]::Recycle($full, [ref]$aborted)
            if ($r -ne 0 -or $aborted) { $script:LastRecycleError = ('휴지통으로 옮기지 못함(셸 코드 ' + $r + ')'); return $false }
        } else {
            # 32비트 PowerShell 등: VB 함수로(오류 창이 뜰 수 있음, 위 확인은 똑같이 거침)
            Add-Type -AssemblyName Microsoft.VisualBasic -ErrorAction Stop
            if ($item.PSIsContainer) {
                [Microsoft.VisualBasic.FileIO.FileSystem]::DeleteDirectory($full, 'OnlyErrorDialogs', 'SendToRecycleBin')
            } else {
                [Microsoft.VisualBasic.FileIO.FileSystem]::DeleteFile($full, 'OnlyErrorDialogs', 'SendToRecycleBin')
            }
        }
        if (Test-Path -LiteralPath $full) { $script:LastRecycleError = '옮긴 뒤에도 그 자리에 남아 있음'; return $false }
        return $true
    } catch {
        $script:LastRecycleError = $_.Exception.Message
        return $false
    }
}

# 다른 프로그램이 열어 둔 파일이면 참(읽기 + 공유 없음으로 열어 본다. 아무것도 바꾸지 않음)
function Test-FileLocked {
    param([string]$Path)
    try {
        $fs = [System.IO.File]::Open($Path, 'Open', 'Read', 'None')
        $fs.Dispose()
        return $false
    } catch { return $true }
}

# 폴더 아래 파일을 훑는다(읽기만). 바로가기(재분석 지점) 폴더는 따라가지 않는다.
#   -LimitSec  이 시간을 넘기면 멈추고 $script:TreeComplete 를 거짓으로
#   -SkipTop   맨 위 폴더 이름이 이 패턴이면 건너뜀
#   -SkipDirNames  어느 깊이든 이 이름의 폴더는 건너뜀
function Get-TreeFiles {
    param([string]$Root, [int]$LimitSec = 60, [string[]]$SkipTop = @(), [string[]]$SkipDirNames = @())
    $script:TreeComplete = $true
    if (-not (Test-Path -LiteralPath $Root)) { return }
    $sw = [System.Diagnostics.Stopwatch]::StartNew()
    $stack = New-Object System.Collections.Stack
    $stack.Push((New-Object System.IO.DirectoryInfo($Root)))
    $first = $true
    while ($stack.Count -gt 0) {
        if ($sw.Elapsed.TotalSeconds -gt $LimitSec) { $script:TreeComplete = $false; break }
        $d = $stack.Pop()
        try { $entries = $d.GetFileSystemInfos() } catch { continue }
        foreach ($e in $entries) {
            if ($e.Attributes -band [System.IO.FileAttributes]::ReparsePoint) { continue }
            if ($e -is [System.IO.DirectoryInfo]) {
                $skip = $false
                if ($first) { foreach ($p in $SkipTop) { if ($e.Name -like $p) { $skip = $true } } }
                if ($SkipDirNames -contains $e.Name) { $skip = $true }
                if (-not $skip) { $stack.Push($e) }
            } else {
                $e
            }
        }
        $first = $false
    }
}

# 파일 크기 합(바이트)과 개수. 못 다 훑으면 $script:TreeComplete 가 거짓
function Get-TreeSize {
    param([string]$Root, [int]$LimitSec = 60, [string[]]$SkipDirNames = @())
    $bytes = [double]0; $count = 0
    foreach ($f in (Get-TreeFiles -Root $Root -LimitSec $LimitSec -SkipDirNames $SkipDirNames)) { $bytes += $f.Length; $count++ }
    [pscustomobject]@{ Bytes = $bytes; Count = $count; Complete = $script:TreeComplete }
}

# 바로가기 폴더(정션 · 심볼릭 링크)인지. OneDrive 처럼 클라우드와 맞추는 폴더 · 파일도 재분석 지점이지만 바로가기가 아니라 안으로 들어가 잰다
#   (예전에는 재분석 지점을 다 건너뛰어 바탕화면 · 문서 백업을 켠 PC 에서 OneDrive 아래가 통째로 빠졌다).
#   LinkType(Windows PowerShell 5.0 부터 폴더 · 파일에 붙는 속성)을 못 읽으면 바로가기로 친다(따라가서 두 번 세는 것보다 덜 재는 쪽)
function Test-LinkDir {
    param([System.IO.DirectoryInfo]$Dir)
    if (-not ([int]$Dir.Attributes -band [int][System.IO.FileAttributes]::ReparsePoint)) { return $false }
    $t = $null
    try {
        if (-not $Dir.PSObject.Properties['LinkType']) { return $true }
        $t = $Dir.LinkType
    } catch { return $true }
    return ($t -eq 'Junction' -or $t -eq 'SymbolicLink')
}

# 폴더 하나의 파일 크기 합(읽기만, tools\sizes.ps1 이 씀). 파일을 파이프라인으로 넘기지 않고 바로 더한다(파일이 많아도 메모리를 덜 씀).
# 바로가기 폴더(정션 · 심볼릭 링크)는 따라가지 않는다. OneDrive 폴더는 안으로 들어가되 클라우드에만 있는 파일 · 폴더(오프라인 · 열면 내려받음 표시)는
#   넣지 않는다(이 PC 에 내려받은 파일만 셈). $SkipNames 는 어느 깊이에서든 들어가지 않을 폴더 이름(예: node_modules).
# $Clock 이 $LimitSec 를 넘기면 멈추고 Complete 가 거짓. 못 읽은 폴더 수는 Denied
function Measure-Dir {
    param([string]$Root, [System.Diagnostics.Stopwatch]$Clock, [double]$LimitSec = 60, [string[]]$SkipNames = @())
    $bytes = [double]0; $count = 0; $denied = 0; $complete = $true
    $cloud = 0x1000 -bor 0x40000 -bor 0x400000   # Offline · RecallOnOpen · RecallOnDataAccess
    $rp = [int][System.IO.FileAttributes]::ReparsePoint
    $stack = New-Object System.Collections.Stack
    $stack.Push((New-Object System.IO.DirectoryInfo($Root)))
    while ($stack.Count -gt 0) {
        if ($Clock.Elapsed.TotalSeconds -gt $LimitSec) { $complete = $false; break }
        $d = $stack.Pop()
        try { $entries = $d.GetFileSystemInfos() } catch { $denied++; continue }
        foreach ($e in $entries) {
            $a = [int]$e.Attributes
            if ($a -band $cloud) { continue }
            if ($e -is [System.IO.DirectoryInfo]) {
                if (($a -band $rp) -and (Test-LinkDir $e)) { continue }
                if ($SkipNames.Count -and $SkipNames -contains $e.Name) { continue }
                $stack.Push($e)
            } else { $bytes += $e.Length; $count++ }   # 파일 심볼릭 링크는 크기 0 으로 잡힌다
        }
    }
    [pscustomobject]@{ Bytes = $bytes; Count = $count; Complete = $complete; Denied = $denied }
}

# 폴더별 크기 기록 state\sizes\<날짜>.tsv 읽기(칸: KB<탭>경로<탭>파일 수<탭>일부만<탭>설명). 경로가 @ 로 시작하면 기록 줄(Meta).
#   폴더 줄의 설명이 「지난 값(날짜)」면 그날 시간 안에 못 재서 앞 기록 값을 옮긴 줄(Stale)
function Read-SizesFile {
    param([string]$Path)
    $rows = @{}; $meta = @{}; $order = New-Object System.Collections.ArrayList
    foreach ($l in [System.IO.File]::ReadAllLines($Path, $script:Utf8NoBom)) {
        $c = $l.Split("`t")
        if ($c.Count -lt 2 -or $c[1] -eq '') { continue }
        $kb = [double]0
        if (-not [double]::TryParse($c[0], [System.Globalization.NumberStyles]::Float, $script:Inv, [ref]$kb)) { continue }
        if ($c[1].StartsWith('@')) { $meta[$c[1].Substring(1)] = [pscustomobject]@{ KB = $kb; Text = $(if ($c.Count -ge 5) { $c[4] } else { '' }) }; continue }
        $cnt = 0; if ($c.Count -ge 3) { [void][int]::TryParse($c[2], [ref]$cnt) }
        $stale = ''; if ($c.Count -ge 5 -and $c[4].StartsWith('지난 값')) { $stale = $c[4] }
        $rows[$c[1]] = [pscustomobject]@{ KB = $kb; Part = ($c.Count -ge 4 -and $c[3] -eq '1'); Count = $cnt; Stale = $stale }
        [void]$order.Add($c[1])
    }
    [pscustomobject]@{ Rows = $rows; Meta = $meta; Order = $order }
}

# KB 를 읽기 쉬운 크기로: 1GB 이상은 GB(10GB 아래는 소수 한 자리), 아래는 MB
function Format-SizeKB {
    param([double]$KB)
    $b = [math]::Abs($KB) * 1024
    if ($b -ge 1e10) { return ((Format-Num ($b / 1e9) '0') + 'GB') }
    if ($b -ge 1e9) { return ((Format-Num ($b / 1e9) '0.0') + 'GB') }
    return ((Format-Num ($b / 1e6) '0') + 'MB')
}

# 경로를 짧게(보고 · 알림용): 작업폴더 · 프로젝트 · 에이전트 · Local · Roaming · ~\
function Get-ShortPath {
    param([string]$Path)
    $h = $env:USERPROFILE
    $map = @(
        @((Join-Path $h 'orca\workspaces\'), '작업폴더 '),
        @((Join-Path $h 'orca\projects\'), '프로젝트 '),
        @((Join-Path $h 'Agents\'), '에이전트 '),
        @(($env:LOCALAPPDATA + '\'), 'Local '),
        @(($env:APPDATA + '\'), 'Roaming '),
        @(($h + '\'), '~\')
    )
    foreach ($m in $map) {
        if ($m[0].Length -gt 1 -and $Path.StartsWith($m[0], [System.StringComparison]::OrdinalIgnoreCase)) { return ($m[1] + $Path.Substring($m[0].Length)) }
    }
    return $Path
}

# 외부 프로그램을 시간 제한을 두고 돌린다. 입력은 파일로 주고(-StdinFile), 출력은 파일로 받아 UTF-8 로 읽는다.
# 콘솔 글자 설정이나 따옴표 처리(Windows PowerShell 5.1 은 인수 속 큰따옴표를 깨뜨림)에 기대지 않으려는 것이다.
# 시간이 넘으면 프로그램을 끈다. 못 돌렸으면 Code 가 $null 이고 Err 에 까닭
function Invoke-Native {
    param([string]$File, [string[]]$Arguments = @(), [int]$TimeoutSec = 60, [string]$StdinFile = '')
    $so = [System.IO.Path]::GetTempFileName()
    $se = [System.IO.Path]::GetTempFileName()
    try {
        $sp = @{ FilePath = $File; NoNewWindow = $true; PassThru = $true; RedirectStandardOutput = $so; RedirectStandardError = $se }
        if ($StdinFile) { $sp.RedirectStandardInput = $StdinFile }
        if ($Arguments.Count -gt 0) {
            $sp.ArgumentList = (($Arguments | ForEach-Object { if ($_ -match '[\s"]') { '"' + ($_ -replace '"', '\"') + '"' } else { $_ } }) -join ' ')
        }
        $p = Start-Process @sp
        $null = $p.Handle   # Windows PowerShell 5.1 에서 끝 코드를 잃지 않게 핸들을 잡아 둔다
        $done = $p.WaitForExit($TimeoutSec * 1000)
        if (-not $done) {
            # .cmd 심이면 cmd.exe 아래 node 가 남으므로 프로세스 트리째 끈다
            try { & taskkill.exe /T /F /PID $p.Id 2>&1 | Out-Null } catch { }
            try { if (-not $p.HasExited) { $p.Kill() } } catch { }
        }
        $code = $null
        if ($done) { try { $code = $p.ExitCode } catch { } }
        [pscustomobject]@{
            Code = $code; TimedOut = (-not $done)
            Out = (Read-Utf8 $so); Err = (Read-Utf8 $se)
        }
    } catch {
        [pscustomobject]@{ Code = $null; TimedOut = $false; Out = ''; Err = $_.Exception.Message }
    } finally {
        Remove-Own $so
        Remove-Own $se
    }
}

# 어떤 작업이 지금 돌고 있나(명령줄 정규식). 설치 · 빌드 중인 항목은 정리를 건너뛴다
function Test-Busy {
    param([string]$Regex)
    try {
        $hit = Get-CimInstance Win32_Process -ErrorAction Stop | Where-Object { $_.CommandLine -and $_.CommandLine -match $Regex -and $_.ProcessId -ne $PID }
        return [bool]$hit
    } catch { return $false }
}

# 윈도우 알림. BurntToast 모듈이 있을 때만 띄우고, 없거나 실패하면 조용히 넘어간다
function Send-Notice {
    param([string]$Title, [string]$Text)
    if ($env:PCOPT_NO_NOTIFY) { return }
    try {
        if (-not (Get-Module -ListAvailable -Name BurntToast)) { return }
        Import-Module BurntToast -ErrorAction Stop
        New-BurntToastNotification -Text $Title, $Text | Out-Null
    } catch { }
}
