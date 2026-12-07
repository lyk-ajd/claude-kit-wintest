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
