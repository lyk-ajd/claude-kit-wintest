# wintest-guard 윈도우 시험(test.sh 와 같은 칸): setup.ps1 로 준비한 사본에서
# noreply 가 아닌 메일 커밋은 막히고(작성자 · 커밋한 사람 각각, 워크트리 · hooksPath 사본에서도), kit-test 커밋은 지나가는지 본다.
#   powershell.exe -NoProfile -ExecutionPolicy Bypass -File test\ci.ps1 -OutDir <결과 폴더>
# 시험 메일은 예시 주소(someone@example.com)만 쓴다. 실패 줄이 하나라도 있으면 끝 코드 1.
param([string]$OutDir = '', [string]$Part = '')
$ErrorActionPreference = 'Continue'
try { [Console]::OutputEncoding = New-Object System.Text.UTF8Encoding($false) } catch {}
$Here = Split-Path -Parent $PSScriptRoot
$script:pass = 0; $script:fail = 0; $script:rc = 0
$Lines = New-Object System.Collections.ArrayList
function Ok($cond, $what, $detail) {
    if ($cond) { $script:pass++; $l = '통과 | ' + $what } else { $script:fail++; $l = '실패 | ' + $what + ' | ' + (($detail -replace '\s+', ' ').Trim()) }
    [void]$Lines.Add($l); Write-Output $l
}
function Gx { $o = & git @args 2>&1 | Out-String; $script:rc = $LASTEXITCODE; return $o }
function Add-File($dir, $name) { Set-Content -Path (Join-Path $dir $name) -Value $name -Encoding Ascii }

$Tmp = Join-Path ([System.IO.Path]::GetTempPath()) ('wg-' + [guid]::NewGuid().ToString('N').Substring(0, 8))
New-Item -ItemType Directory -Force -Path (Join-Path $Tmp 'home') | Out-Null
$env:HOME = Join-Path $Tmp 'home'; $env:GIT_CONFIG_NOSYSTEM = '1'
$Nl = Join-Path $Tmp 'names.tsv'; $env:WINTEST_NAMES = $Nl.Replace('\', '/')
[System.IO.File]::WriteAllText($Nl, "# 설명`r`n막을이름`t예시`r`n", (New-Object System.Text.UTF8Encoding($false)))
$Rem = Join-Path $Tmp 'remote.git'; $Cl = Join-Path $Tmp 'c'; $Wt = Join-Path $Tmp 'wt'; $Cl2 = Join-Path $Tmp 'c2'
$BadMail = 'user.email=someone@example.com'
try {
    Gx init -q --bare $Rem | Out-Null
    Gx clone -q $Rem $Cl | Out-Null
    Gx -C $Cl config commit.gpgsign false | Out-Null
    $o = & (Join-Path $Here 'setup.ps1') -Clone $Cl 2>&1 | Out-String; $r = $LASTEXITCODE
    Ok ($r -eq 0) 'setup.ps1 가 끝 코드 0' $o
    $m = (Gx -C $Cl config user.email).Trim()
    Ok ($m -eq 'kit-test@users.noreply.github.com') 'setup 뒤 사본 user.email 이 kit-test' $m
    $hk = Join-Path $Cl '.git\hooks\pre-push'
    $hb = $(if (Test-Path $hk) { [System.IO.File]::ReadAllBytes($hk) } else { @() })
    Ok (($hb.Count -gt 0) -and ([Array]::IndexOf($hb, [byte]13) -lt 0)) '지킴이가 .git\hooks\pre-push 에 CR 없이 깔림' $hk

    # 1 noreply 아닌 메일(작성자 · 커밋한 사람 둘 다) → 막힘
    Add-File $Cl 'a.txt'; Gx -C $Cl add a.txt | Out-Null
    Gx -C $Cl -c 'user.name=Someone' -c $BadMail commit -q -m a | Out-Null
    $o = Gx -C $Cl push -q origin 'HEAD:refs/heads/wintest-x-kit'
    Ok ($script:rc -ne 0) 'noreply 아닌 메일 커밋은 push 가 막힘' $o
    $refs = (Gx -C $Rem for-each-ref refs/heads).Trim()
    Ok ($refs -eq '') '막혔을 때 원격에 아무 가지도 안 생김' $refs
    Ok ($o -notmatch 'someone@example\.com') '막힌 글에 메일 주소를 찍지 않음' $o
    Ok (($o -match '작성자 메일') -and ($o -match '커밋한 사람 메일')) '작성자 · 커밋한 사람 두 칸을 따로 짚음' $o

    # 2 kit-test 로 고친 커밋 → 지나감
    Gx -C $Cl commit -q --amend --reset-author --no-edit | Out-Null
    $o = Gx -C $Cl push -q origin 'HEAD:refs/heads/wintest-x-kit'
    Ok ($script:rc -eq 0) 'kit-test 커밋은 push 가 지나감' $o

    # 3 커밋한 사람만 다른 메일 → 막힘
    Add-File $Cl 'b.txt'; Gx -C $Cl add b.txt | Out-Null
    $env:GIT_COMMITTER_EMAIL = 'someone@example.com'
    Gx -C $Cl commit -q -m b | Out-Null
    Remove-Item Env:\GIT_COMMITTER_EMAIL
    $o = Gx -C $Cl push -q origin 'HEAD:refs/heads/wintest-x-kit'
    Ok ($script:rc -ne 0) '커밋한 사람만 noreply 가 아니어도 막힘' $o
    Ok ($o -notmatch '작성자 메일') '그때 작성자 칸은 짚지 않음' $o

    # 4 아래쪽 나쁜 커밋도 잡음
    Add-File $Cl 'c.txt'; Gx -C $Cl add c.txt | Out-Null; Gx -C $Cl commit -q -m c | Out-Null
    $o = Gx -C $Cl push -q origin 'HEAD:refs/heads/wintest-x-kit'
    Ok ($script:rc -ne 0) '위에 kit-test 커밋을 얹어도 아래 나쁜 커밋 때문에 막힘' $o
    Gx -C $Cl reset -q --hard 'HEAD~2' | Out-Null
    $o = Gx -C $Cl push -q origin 'HEAD:refs/heads/wintest-x-kit'
    Ok ($script:rc -eq 0) '나쁜 커밋을 걷어 낸 뒤 다시 지나감' $o

    # 5 덮어 올리기도 같은 검사
    Gx -C $Cl -c $BadMail commit -q --amend --no-edit --reset-author | Out-Null
    $o = Gx -C $Cl push -q --force-with-lease origin 'HEAD:refs/heads/wintest-x-kit'
    Ok ($script:rc -ne 0) '덮어 올리기도 noreply 아니면 막힘' $o
    Gx -C $Cl commit -q --amend --no-edit --reset-author | Out-Null
    $o = Gx -C $Cl push -q --force-with-lease origin 'HEAD:refs/heads/wintest-x-kit'
    Ok ($script:rc -eq 0) 'kit-test 로 다시 쓴 덮어 올리기는 지나감' $o

    # 6 워크트리
    Gx -C $Cl worktree add -q $Wt -b wt-branch | Out-Null
    Add-File $Wt 'd.txt'; Gx -C $Wt add d.txt | Out-Null
    Gx -C $Wt -c $BadMail commit -q -m d | Out-Null
    $o = Gx -C $Wt push -q origin 'HEAD:refs/heads/wintest-y-kit'
    Ok ($script:rc -ne 0) '워크트리에서 올려도 막힘' $o
    Gx -C $Wt commit -q --amend --reset-author --no-edit | Out-Null
    $o = Gx -C $Wt push -q origin 'HEAD:refs/heads/wintest-y-kit'
    Ok ($script:rc -eq 0) '워크트리 kit-test 커밋은 지나감' $o

    # 7 가지 지우기 · 대문자 noreply
    $o = Gx -C $Cl push -q origin ':refs/heads/wintest-y-kit'
    Ok ($script:rc -eq 0) '가지 지우기 push 는 지나감' $o
    Add-File $Cl 'e.txt'; Gx -C $Cl add e.txt | Out-Null
    Gx -C $Cl -c 'user.email=Kit-Test@Users.NoReply.GitHub.com' commit -q -m e | Out-Null
    $o = Gx -C $Cl push -q origin 'HEAD:refs/heads/wintest-x-kit'
    Ok ($script:rc -eq 0) '대문자로 쓴 noreply 메일도 지나감' $o

    # 8 core.hooksPath 가 잡힌 사본
    Gx clone -q $Rem $Cl2 | Out-Null
    Gx -C $Cl2 config core.hooksPath .githooks | Out-Null
    Gx -C $Cl2 config commit.gpgsign false | Out-Null
    $o = & (Join-Path $Here 'setup.ps1') -Clone $Cl2 2>&1 | Out-String; $r = $LASTEXITCODE
    Ok (($r -eq 0) -and (Test-Path (Join-Path $Cl2 '.githooks\pre-push'))) 'core.hooksPath 가 있으면 그 폴더에 깜' $o
    Add-File $Cl2 'f.txt'; Gx -C $Cl2 add f.txt | Out-Null
    Gx -C $Cl2 -c $BadMail commit -q -m f | Out-Null
    $o = Gx -C $Cl2 push -q origin 'HEAD:refs/heads/wintest-z-kit'
    Ok ($script:rc -ne 0) '그 사본에서도 막힘' $o

    # 9 이름 목록(CRLF 로 저장한 목록도)
    [System.IO.File]::WriteAllText((Join-Path $Cl 'n.txt'), "담당 막을이름`n", (New-Object System.Text.UTF8Encoding($false)))
    Gx -C $Cl add n.txt | Out-Null; Gx -C $Cl commit -q -m n | Out-Null
    $o = Gx -C $Cl push -q origin 'HEAD:refs/heads/wintest-x-kit'
    Ok ($script:rc -ne 0) '목록의 이름이 든 줄은 막힘' $o
    Ok ($o -notmatch '막을이름') '막힌 글에 이름을 찍지 않음' $o
    Gx -C $Cl reset -q --hard 'HEAD~1' | Out-Null
    $env:WINTEST_NAMES = 'C:/none/names.tsv'
    $o = Gx -C $Cl push -q origin 'HEAD:refs/heads/wintest-v-kit'
    Ok ($script:rc -ne 0) '이름 목록이 없으면 올리지 않음' $o
    # 10 놓치던 자리(12-24 검토): 커밋 글 불릿 · 작성자 이름 · 태그 · ref 이름 · 폴더 이름 · UTF-16. 지킴이가 그 까닭으로 막은 것만 통과로 침
    $Hx = 'HEAD:refs/heads/wintest-x-kit'
    $env:WINTEST_NAMES = $Nl.Replace('\', '/')
    $u8 = New-Object System.Text.UTF8Encoding($false)
    function No($ref, $what, $why = '이름 목록에 있는 글자가') {
        $o = Gx -C $Cl push -q --force origin $ref
        Ok (($script:rc -ne 0) -and ($o -match $why) -and ($o -notmatch '막을이름')) $what $o
    }
    $msg = Join-Path $Tmp 'msg.txt'; [System.IO.File]::WriteAllText($msg, "고침`n`n- 막을이름 칸을 바꿈`n", $u8)
    Gx -C $Cl commit -q --allow-empty -F $msg | Out-Null; No $Hx '커밋 글의 불릿 줄에 있어도 막힘'; Gx -C $Cl reset -q --hard 'HEAD~1' | Out-Null
    Gx -C $Cl -c 'user.name=막을이름' commit -q --allow-empty -m a | Out-Null; No $Hx '작성자 이름에 있으면 막힘'; Gx -C $Cl reset -q --hard 'HEAD~1' | Out-Null
    [System.IO.File]::WriteAllText($msg, "막을이름 태그`n", $u8)
    Gx -C $Cl tag -a t1 -F $msg | Out-Null; No 'refs/tags/t1' '주석 태그의 글에 있으면 막힘'
    No 'HEAD:refs/heads/wintest-막을이름' '원격에 생길 브랜치 이름에 있으면 막힘'
    $dd = Join-Path $Cl '막을이름 자료'; New-Item -ItemType Directory -Force -Path $dd | Out-Null; [System.IO.File]::WriteAllText((Join-Path $dd 'a.txt'), "a`n", $u8)
    Gx -C $Cl add -A | Out-Null; Gx -C $Cl commit -q -m d | Out-Null; No $Hx '폴더 이름에만 있어도 막힘'; Gx -C $Cl reset -q --hard 'HEAD~1' | Out-Null
    [System.IO.File]::WriteAllText((Join-Path $Cl 'u.txt'), "첫 줄`n담당 막을이름`n", [System.Text.Encoding]::Unicode)
    Gx -C $Cl add u.txt | Out-Null; Gx -C $Cl commit -q -m u | Out-Null; No $Hx 'UTF-16 파일 속에 있어도 막힘'; Gx -C $Cl reset -q --hard 'HEAD~1' | Out-Null
    Add-File $Cl 'ok.txt'; Gx -C $Cl add ok.txt | Out-Null; Gx -C $Cl commit -q -m '- ok' | Out-Null
    $o = Gx -C $Cl push -q --force origin $Hx
    Ok ($script:rc -eq 0) '이름이 없는 커밋은 지나감' $o
    # 11 압축 속: 윈도우 Git 의 perl · gzip 으로도 열리는지. 시험 압축은 윈도우 tar.exe · .NET 으로 만듦
    Add-Type -AssemblyName System.IO.Compression.FileSystem
    $Zs = Join-Path $Tmp 'zs'; $Zk = Join-Path $Tmp 'zk'; New-Item -ItemType Directory -Force -Path $Zs, $Zk | Out-Null
    $body = (0..400 | ForEach-Object { "글 줄 글 줄 글 줄 $_" }) -join "`n"
    [System.IO.File]::WriteAllText((Join-Path $Zk 'a.txt'), $body, $u8); [System.IO.File]::WriteAllText((Join-Path $Zs 'a.txt'), ($body + "`n담당 막을이름`n"), $u8)
    $tar = Join-Path $env:SystemRoot 'System32\tar.exe'
    function Pack($dir, $out) { if ($out -like '*.zip') { [System.IO.Compression.ZipFile]::CreateFromDirectory($dir, $out) } else { & $tar -czf $out -C $dir . 2>&1 | Out-Null } }
    function Arc($what, $why) {
        Gx -C $Cl add -A | Out-Null; Gx -C $Cl commit -q -m z | Out-Null
        $o = Gx -C $Cl push -q --force origin $Hx
        if ($why) { Ok (($script:rc -ne 0) -and ($o -match $why) -and ($o -notmatch '막을이름')) $what $o } else { Ok ($script:rc -eq 0) $what $o }
        Gx -C $Cl reset -q --hard 'HEAD~1' | Out-Null
    }
    Pack $Zs (Join-Path $Cl 'a.tar.gz'); Arc 'tar.gz 속 글에 있으면 막힘' '이름 목록에 있는 글자가'
    Pack $Zs (Join-Path $Cl 'a.zip'); Arc '실제로 압축된 zip 속 글에 있으면 막힘' '이름 목록에 있는 글자가'
    $Zn = Join-Path $Tmp 'zn'; New-Item -ItemType Directory -Force -Path $Zn | Out-Null; Pack $Zs (Join-Path $Zn 'in.zip'); Pack $Zn (Join-Path $Cl 'two.tar.gz'); Arc 'tar.gz 안의 zip 속에 있어도 막힘' '이름 목록에 있는 글자가'
    $okgz = Join-Path $Tmp 'ok.tar.gz'; Pack $Zk $okgz
    [System.IO.File]::WriteAllBytes((Join-Path $Cl 'cut.tar.gz'), [byte[]]([System.IO.File]::ReadAllBytes($okgz)[0..399])); Arc '이름이 없어도 중간에 끊긴 tar.gz 는 못 올림' '압축을 못 열어'
    Copy-Item $okgz (Join-Path $Cl 'ok.tar.gz'); Pack $Zk (Join-Path $Cl 'ok.zip'); Arc '깨끗한 tar.gz · zip 은 지나감' ''
    [System.IO.File]::WriteAllText($Nl, "막을이름`t예시`r`n", [System.Text.Encoding]::Unicode)
    Add-File $Cl 'ok2.txt'; Gx -C $Cl add ok2.txt | Out-Null; Gx -C $Cl commit -q -m ok2 | Out-Null; No $Hx '목록이 UTF-16 이면 올리지 않음' 'UTF-8 이 아니라'
} catch {
    Ok $false '시험 도중 예외' $_.Exception.Message
} finally {
    Remove-Item Env:\GIT_COMMITTER_EMAIL -ErrorAction SilentlyContinue
    Remove-Item -Recurse -Force -Path $Tmp -ErrorAction SilentlyContinue
}
$sum = '요약 (' + $(if ($PSVersionTable.PSEdition -eq 'Core') { 'pwsh ' } else { 'powershell ' }) + $PSVersionTable.PSVersion + '): 통과 ' + $script:pass + ', 실패 ' + $script:fail
[void]$Lines.Add($sum); Write-Output $sum
if ($OutDir) {
    New-Item -ItemType Directory -Force -Path $OutDir | Out-Null
    [System.IO.File]::WriteAllLines((Join-Path $OutDir 'result.txt'), [string[]]$Lines, (New-Object System.Text.UTF8Encoding($true)))
}
if ($script:fail -gt 0) { exit 1 }
exit 0
