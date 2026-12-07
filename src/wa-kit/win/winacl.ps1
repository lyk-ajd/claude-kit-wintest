# 업무 비서 윈도우판: 설치 폴더 · 기록 저장소에 다른 사용자가 못 들어오게 하는 함수(setup.ps1 · install.ps1 이 불러 씀).
# 한글이 든 파일이라 BOM 있는 UTF-8 로 저장한다. 5.1 에 없는 문법(?: ?? && ||)은 쓰지 않는다.
# 사용자 폴더 밖(D:\ 같은 데이터 드라이브)은 보통 「인증된 사용자: 수정」을 물려줘, 그대로 두면 다른 로그인 사용자가 녹음을 읽거나 1분마다 도는 프로그램을 바꿀 수 있다
$MySid = [System.Security.Principal.WindowsIdentity]::GetCurrent().User.Value
$OkSids = @($MySid, 'S-1-5-18', 'S-1-5-32-544', 'S-1-3-0', 'S-1-3-4')     # 본인 · SYSTEM · 관리자 · 만든 사람 · 소유자 권한
function Get-Strangers {
    param([string]$Path, [int]$Mask = -1, $Acl = $null)
    $acl = $(if ($Acl) { $Acl } else { Get-Acl -LiteralPath $Path })
    @($acl.GetAccessRules($true, $true, [System.Security.Principal.SecurityIdentifier]) |
        Where-Object { $_.AccessControlType -eq 'Allow' -and $OkSids -notcontains $_.IdentityReference.Value -and $_.IdentityReference.Value -notlike 'S-1-15-*' -and $_.IdentityReference.Value -notlike 'S-1-5-80-*' -and ((([int]$_.FileSystemRights) -band $Mask) -ne 0) -and ($Mask -eq -1 -or (([int]$_.PropagationFlags) -band 2) -eq 0) } |
        ForEach-Object { $_.IdentityReference.Value } | Select-Object -Unique)
}
$WriteMask = 0xD0046      # 쓰기 · 붙이기 · 아래 것 지우기 · 지우기 · 권한 바꾸기 · 소유자 되기
$SwapMask = 0xD0040       # 이름을 바꿔 다른 것으로 바꿔치기할 수 있는 것(지우기 · 아래 것 지우기 · 권한 바꾸기 · 소유자 되기)
function Get-Owner { param([string]$Path, $Acl = $null) $(if ($Acl) { $Acl } else { Get-Acl -LiteralPath $Path }).GetOwner([System.Security.Principal.SecurityIdentifier]).Value }
# 윗폴더를 남이 바꿔치기할 수 있으면 아래를 좁혀도 소용없다. 그런 윗폴더를 돌려준다(없으면 빈 글). 사용자 폴더부터 위는 윈도우가 지키므로 안 본다.
# 드라이브 맨 위의 「지우기」는 뜻이 없어 빼고 본다(데이터 드라이브 기본값이 「인증된 사용자: 수정」)
function Find-OpenParent {
    param([string]$Path)
    $up = Split-Path -Parent $Path
    while ($up -and ($up.TrimEnd('\') -ine $env:USERPROFILE.TrimEnd('\'))) {
        $top = -not (Split-Path -Parent $up)
        $w = @(Get-Strangers $up $(if ($top) { 0xC0040 } else { $SwapMask }))
        if ($w.Count -gt 0) { return ($up + ' (' + ($w -join ', ') + ')') }
        $up = Split-Path -Parent $up
    }
    return ''
}
# 폴더 안 전체: 남이 만든 것 · 다른 곳으로 이어진 것이 있으면 예외, 남의 권한이 붙은 것의 수를 돌려준다
function Test-Inside {
    param([string]$Path)
    $ErrorActionPreference = 'Stop'
    $n = 0
    $todo = New-Object System.Collections.Stack
    $todo.Push($Path)
    while ($todo.Count -gt 0) {
        foreach ($e in @(Get-ChildItem -LiteralPath $todo.Pop() -Force -ErrorAction Stop)) {
            if (([int]$e.Attributes -band 0x400) -ne 0 -and @('Junction', 'SymbolicLink') -contains [string]$e.LinkType) { throw ('다른 곳으로 이어진 폴더 · 파일이 안에 있어 쓸 수 없음: ' + $e.FullName) }
            try { $x = Get-Acl -LiteralPath $e.FullName; $owner = Get-Owner $e.FullName $x; $s = @(Get-Strangers $e.FullName -Acl $x).Count }
            catch { if (Test-Path -LiteralPath $e.FullName) { throw } else { continue } }      # 처리 중에 생겼다 지워진 임시 파일
            if ($OkSids -notcontains $owner) { throw ('다른 사용자가 만든 것이 안에 있어 쓸 수 없음: ' + $e.FullName + '. 살펴보고 옮기거나 지운 뒤 다시 실행해 주세요') }
            if ($s -gt 0) { $n++ }
            if ($e.PSIsContainer) { $todo.Push($e.FullName) }
        }
    }
    return $n
}
# 남의 권한이 있으면 본인 · SYSTEM · 관리자만 남기고(안쪽까지) 다시 읽어 확인한다. 못 하면 예외. 바꿨으면 참
function Protect-Folder {
    param([string]$Path)
    $ErrorActionPreference = 'Stop'
    New-Item -ItemType Directory -Path $Path -Force | Out-Null
    if ($OkSids -notcontains (Get-Owner $Path)) { throw ('다른 사용자가 만든 폴더: ' + $Path) }
    $open = Find-OpenParent $Path
    if ($open) { throw ('다른 사용자가 바꿀 수 있는 폴더 아래라 쓸 수 없음: ' + $open + '. 사용자 폴더 안(' + $env:USERPROFILE + ')으로 정해 주세요') }
    $mine = ($Path + '\').StartsWith($env:USERPROFILE.TrimEnd('\') + '\', [System.StringComparison]::OrdinalIgnoreCase)
    $top = @(Get-Strangers $Path).Count
    if ($mine -and $top -eq 0) { return $false }      # 사용자 폴더 안이면 남이 안에 무엇을 둘 수 없다. 그 밖(D: 등)은 좁히기 전에 남이 넣어 둔 것이 있을 수 있어 안쪽도 본다
    if (((Test-Inside $Path) + $top) -eq 0) { return $false }
    $r = Invoke-Native 'icacls.exe' @($Path, '/inheritance:r', '/grant:r', ('*' + $MySid + ':(OI)(CI)F'), '*S-1-5-18:(OI)(CI)F', '*S-1-5-32-544:(OI)(CI)F') 120
    if ($r.Code -ne 0) { throw ('폴더 권한을 좁히지 못함(NTFS 드라이브인지 확인해 주세요): ' + $Path + ' ' + (($r.Out + $r.Err) -replace '\s+', ' ')) }
    foreach ($o in @(Get-Strangers $Path)) { $null = Invoke-Native 'icacls.exe' @($Path, '/remove:g', ('*' + $o)) 120 }
    if (@(Get-ChildItem -LiteralPath $Path -Force | Select-Object -First 1).Count -gt 0) { $null = Invoke-Native 'icacls.exe' @((Join-Path $Path '*'), '/reset', '/T', '/C', '/Q') 900 }
    $left = @(Get-Strangers $Path)
    if ($left.Count -gt 0) { throw ('다른 사용자 권한이 남음: ' + $Path + ' (' + ($left -join ', ') + '). NTFS 드라이브인지 확인해 주세요') }
    $in = Test-Inside $Path
    if ($in -gt 0) { throw ('다른 사용자 권한이 안쪽에 남음: ' + $Path + ' ' + $in + '곳') }
    return $true
}
# 이 실행 파일이 든 폴더를 남이 바꿀 수 있나(파이썬 본체처럼 1분마다 도는 것)
function Find-OpenProgram {
    param([string]$Exe)
    $d = Split-Path -Parent $Exe
    if (($d + '\').StartsWith($env:USERPROFILE.TrimEnd('\') + '\', [System.StringComparison]::OrdinalIgnoreCase)) { return '' }      # 사용자 폴더 안은 윈도우가 지킨다(회사 관리자 계정이 붙어 있을 수 있음)
    foreach ($p in @($d, $Exe, (Join-Path $d 'Lib'), (Join-Path $d 'DLLs'))) {
        if ((Test-Path -LiteralPath $p) -and @(Get-Strangers $p $WriteMask).Count -gt 0) { return ($p + ' (' + (@(Get-Strangers $p $WriteMask) -join ', ') + ')') }
    }
    return (Find-OpenParent $d)
}
