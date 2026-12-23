#!/bin/sh
# wintest-guard 시험(맥): 빈 원격 · 사본을 임시 폴더에 만들고 setup.sh 로 준비한 뒤
# noreply 가 아닌 메일 커밋은 막히고(작성자 · 커밋한 사람 각각, 워크트리에서도), kit-test 커밋은 지나가는지 본다.
#   sh wintest-guard/test/test.sh <없는 새 폴더>
# 시험 메일은 예시 주소(someone@example.com)만 쓴다.
set -u
here=$(cd "$(dirname "$0")/.." && pwd)
T=${1:?없는 새 폴더를 주세요}
[ ! -e "$T" ] || { echo "이미 있음: $T"; exit 2; }
mkdir -p "$T" && T=$(cd "$T" && pwd)
pass=0; fail=0
ok() { if [ "$1" = 0 ]; then pass=$((pass + 1)); echo "통과 | $2"; else fail=$((fail + 1)); echo "실패 | $2 | $3"; fi; }
G() { git -C "$T/c" "$@"; }
export GIT_CONFIG_NOSYSTEM=1 HOME="$T/home"; mkdir -p "$HOME"; unset WINTEST_NAMES
mkdir -p "$HOME/.config/share-kit"; printf '# 설명\n막을이름\t예시\n' > "$HOME/.config/share-kit/names.tsv"
git init -q --bare "$T/remote.git"
git clone -q "$T/remote.git" "$T/c" 2>/dev/null
G config commit.gpgsign false
out=$(sh "$here/setup.sh" "$T/c" 2>&1); ok $? "setup.sh 가 끝 코드 0" "$out"
[ "$(G config user.email)" = kit-test@users.noreply.github.com ]; ok $? "setup 뒤 사본 user.email 이 kit-test" "$(G config user.email)"
[ -x "$T/c/.git/hooks/pre-push" ]; ok $? "지킴이가 .git/hooks/pre-push 에 실행 권한으로 깔림" ""

# 1 실명 꼴 메일(작성자 · 커밋한 사람 둘 다) → 막힘
echo a > "$T/c/a.txt"; G add a.txt
G -c user.name=Someone -c user.email=someone@example.com commit -q -m a
out=$(G push -q origin HEAD:refs/heads/wintest-x-kit 2>&1); r=$?
[ $r -ne 0 ]; ok $? "noreply 아닌 메일 커밋은 push 가 막힘" "$out"
[ -z "$(git -C "$T/remote.git" for-each-ref refs/heads)" ]; ok $? "막혔을 때 원격에 아무 가지도 안 생김" ""
case "$out" in *someone@example.com*) r=1 ;; *) r=0 ;; esac; ok $r "막힌 글에 메일 주소를 찍지 않음" "$out"
case "$out" in *'작성자 메일'*'커밋한 사람 메일'*) r=0 ;; *) r=1 ;; esac; ok $r "작성자 · 커밋한 사람 두 칸을 따로 짚음" "$out"

# 2 kit-test 로 고친 커밋 → 지나감
G commit -q --amend --reset-author --no-edit
out=$(G push -q origin HEAD:refs/heads/wintest-x-kit 2>&1); ok $? "kit-test 커밋은 push 가 지나감" "$out"

# 3 작성자는 kit-test, 커밋한 사람만 다른 메일 → 막힘
echo b > "$T/c/b.txt"; G add b.txt
env GIT_COMMITTER_EMAIL=someone@example.com git -C "$T/c" commit -q -m b
out=$(G push -q origin HEAD:refs/heads/wintest-x-kit 2>&1); r=$?
[ $r -ne 0 ]; ok $? "커밋한 사람만 noreply 가 아니어도 막힘" "$out"
case "$out" in *'작성자 메일'*) r=1 ;; *) r=0 ;; esac; ok $r "그때 작성자 칸은 짚지 않음" "$out"

# 4 기록 아래쪽에 남은 나쁜 커밋도 잡음(위에 깨끗한 커밋을 얹어도)
echo c > "$T/c/c.txt"; G add c.txt; G commit -q -m c
out=$(G push -q origin HEAD:refs/heads/wintest-x-kit 2>&1); r=$?
[ $r -ne 0 ]; ok $? "위에 kit-test 커밋을 얹어도 아래 나쁜 커밋 때문에 막힘" "$out"
G reset -q --hard HEAD~2
out=$(G push -q origin HEAD:refs/heads/wintest-x-kit 2>&1); ok $? "나쁜 커밋을 걷어 낸 뒤 다시 지나감" "$out"

# 5 덮어 올리기(--force-with-lease)도 같은 검사
G -c user.email=someone@example.com commit -q --amend --no-edit --reset-author
out=$(G push -q --force-with-lease origin HEAD:refs/heads/wintest-x-kit 2>&1); r=$?
[ $r -ne 0 ]; ok $? "덮어 올리기도 noreply 아니면 막힘" "$out"
G commit -q --amend --no-edit --reset-author
out=$(G push -q --force-with-lease origin HEAD:refs/heads/wintest-x-kit 2>&1); ok $? "kit-test 로 다시 쓴 덮어 올리기는 지나감" "$out"

# 6 워크트리에서도 같은 지킴이(hooks 는 사본과 같이 씀)
G worktree add -q "$T/wt" -b wt-branch 2>/dev/null
echo d > "$T/wt/d.txt"; git -C "$T/wt" add d.txt
git -C "$T/wt" -c user.email=someone@example.com commit -q -m d
out=$(git -C "$T/wt" push -q origin HEAD:refs/heads/wintest-y-kit 2>&1); r=$?
[ $r -ne 0 ]; ok $? "워크트리에서 올려도 막힘" "$out"
git -C "$T/wt" commit -q --amend --reset-author --no-edit
out=$(git -C "$T/wt" push -q origin HEAD:refs/heads/wintest-y-kit 2>&1); ok $? "워크트리 kit-test 커밋은 지나감" "$out"

# 7 가지 지우기 push 는 올릴 커밋이 없어 지나감 · 대문자 noreply 도 noreply 로 봄
out=$(G push -q origin :refs/heads/wintest-y-kit 2>&1); ok $? "가지 지우기 push 는 지나감" "$out"
echo e > "$T/c/e.txt"; G add e.txt; G -c user.email=Kit-Test@Users.NoReply.GitHub.com commit -q -m e
out=$(G push -q origin HEAD:refs/heads/wintest-x-kit 2>&1); ok $? "대문자로 쓴 noreply 메일도 지나감" "$out"

# 8 core.hooksPath 가 잡힌 사본은 그 폴더에 깜
git clone -q "$T/remote.git" "$T/c2" 2>/dev/null; git -C "$T/c2" config core.hooksPath .githooks
out=$(sh "$here/setup.sh" "$T/c2" 2>&1); r=$?
[ $r -eq 0 ] && [ -x "$T/c2/.githooks/pre-push" ]; ok $? "core.hooksPath 가 있으면 그 폴더에 깜" "$out"
git -C "$T/c2" config commit.gpgsign false
echo f > "$T/c2/f.txt"; git -C "$T/c2" add f.txt; git -C "$T/c2" -c user.email=someone@example.com commit -q -m f
out=$(git -C "$T/c2" push -q origin HEAD:refs/heads/wintest-z-kit 2>&1); r=$?
[ $r -ne 0 ]; ok $? "그 사본에서도 막힘" "$out"

# 9 이름 목록: 더한 줄 · 파일 이름 · 커밋 글 · 아래 커밋에 있으면 막힘, 지운 줄 · 이미 올라간 커밋은 지나감
echo '담당 막을이름' > "$T/c/n.txt"; G add n.txt; G commit -q -m n
out=$(G push -q origin HEAD:refs/heads/wintest-x-kit 2>&1); r=$?
[ $r -ne 0 ]; ok $? "목록의 이름이 든 줄은 막힘" "$out"
case "$out" in *막을이름*) r=1 ;; *) r=0 ;; esac; ok $r "막힌 글에 이름을 찍지 않음" "$out"
echo x > "$T/c/n.txt"; G commit -qam n2
out=$(G push -q origin HEAD:refs/heads/wintest-x-kit 2>&1); r=$?
[ $r -ne 0 ]; ok $? "위 커밋에서 지워도 아래 커밋 때문에 막힘" "$out"
G reset -q --hard HEAD~2
echo x > "$T/c/막을이름.txt"; G add -A; G commit -q -m n3
out=$(G push -q origin HEAD:refs/heads/wintest-x-kit 2>&1); r=$?
[ $r -ne 0 ]; ok $? "파일 이름에 있어도 막힘" "$out"
G reset -q --hard HEAD~1; G commit -q --allow-empty -m '막을이름 고침'
out=$(G push -q origin HEAD:refs/heads/wintest-x-kit 2>&1); r=$?
[ $r -ne 0 ]; ok $? "커밋 글에 있어도 막힘" "$out"
G reset -q --hard HEAD~1
echo '담당 막을이름' > "$T/c/n.txt"; G add n.txt; G commit -q -m n4; G push -q --no-verify origin HEAD:refs/heads/wintest-x-kit 2>/dev/null
echo '담당 예시' > "$T/c/n.txt"; G commit -qam n5
out=$(G push -q origin HEAD:refs/heads/wintest-x-kit 2>&1); ok $? "이미 올라간 커밋은 다시 안 보고, 지운 줄은 안 걸림" "$out"
out=$(WINTEST_NAMES="$T/none" git -C "$T/c" push -q origin HEAD:refs/heads/wintest-v-kit 2>&1); r=$?
[ $r -ne 0 ]; ok $? "이름 목록이 없으면 올리지 않음" "$out"

# 10 놓치던 자리(12-24 검토): 커밋 글 불릿 · 작성자 이름 · 태그 · ref 이름 · 풀어 쓴 한글 · UTF-16 · 목록 모양 · 원격에서 걷어 낸 옛 커밋
G push -q --no-verify --force origin HEAD:refs/heads/wintest-x-kit 2>/dev/null
B=$(G rev-parse HEAD)
# 지킴이가 그 까닭으로 막은 것만 통과로 침(git 이 거절했거나 훅이 고장 나 멈춘 것은 실패). 셋째 칸이 까닭, 없으면 이름이 걸린 것. 새어 나갔으면 원격을 되돌려 다음 칸이 물들지 않게 함
no() { out=$(G push -q --force origin "$1" 2>&1); r=$?; case "$r$out" in 0*) r=1 ;; *"${3:-이름 목록에 있는 글자가}"*) r=0 ;; *) r=1 ;; esac; ok $r "$2" "$out"; G push -q --no-verify --force origin "$B:refs/heads/wintest-x-kit" 2>/dev/null; case "$out" in *막을이름*) ok 1 "$2: 이름을 찍지 않음" "$out" ;; esac; G reset -q --hard "$B"; }
H=HEAD:refs/heads/wintest-x-kit
G commit -q --allow-empty -m '고침

- 막을이름 칸을 바꿈'; no $H "커밋 글의 불릿 줄에 있어도 막힘"
G -c user.name=막을이름 commit -q --allow-empty -m a; no $H "메일은 noreply 인데 작성자 이름에 있으면 막힘"
G tag -a t1 -m '막을이름 태그'; no refs/tags/t1 "주석 태그의 글에 있으면 막힘"
G -c user.name=막을이름 tag -a t2 -m x; no refs/tags/t2 "태그 단 사람 이름에 있으면 막힘"
G -c user.email=someone@example.com tag -a t3 -m x; no refs/tags/t3 "태그 단 사람 메일이 noreply 가 아니면 막힘" "태그 단 사람 메일"
G tag -a t4 -m x; out=$(G push -q origin refs/tags/t4 2>&1); ok $? "깨끗한 주석 태그는 지나감" "$out"
no HEAD:refs/heads/wintest-막을이름 "원격에 생길 브랜치 이름에 있으면 막힘"
N=$(perl -MUnicode::Normalize -CSA -e 'print NFD($ARGV[0])' 막을이름)
[ "$N" != 막을이름 ]; ok $? "시험 준비: 풀어 쓴 한글이 다른 바이트임" ""
printf '담당 %s\n' "$N" > "$T/c/o.txt"; G add o.txt; G commit -q -m o; no $H "풀어 쓴 한글(NFD)로 적혀 있어도 막힘"
printf '첫 줄\n담당 막을이름\n' | iconv -f UTF-8 -t UTF-16LE > "$T/c/u.txt"; G add u.txt; G commit -q -m u; no $H "UTF-16 파일 속에 있어도 막힘"
printf 'x\377\376\n담당 막을이름\n' > "$T/c/b.txt"; G add b.txt; G commit -q -m b; no $H "글자가 깨진 파일 속에 있어도 막힘"
printf 'x\377\376담당 %s\n' "$N" > "$T/c/b2.txt"; G add b2.txt; G commit -q -m b2; no $H "글자가 깨진 파일 속 풀어 쓴 한글도 막힘"
printf '담당 막을이름\n' | iconv -f UTF-8 -t CP949 > "$T/c/k.txt"; G add k.txt; G commit -q -m k; no $H "CP949 파일 속에 있어도 막힘"
printf '*.v diff=x\n' > "$T/c/.gitattributes"; echo 막을이름 > "$T/c/a.v"; G config diff.x.textconv 'echo 가림'; G add -A; G commit -q -m v; no $H "보기 바꾸기(textconv)로 가려도 막힘"
echo '막을이름 옛 글' > "$T/c/p.txt"; G add p.txt; G commit -q -m p; P=$(G rev-parse HEAD)
G push -q --no-verify origin HEAD:refs/heads/wintest-old-kit 2>/dev/null; git -C "$T/remote.git" update-ref -d refs/heads/wintest-old-kit
[ "$(G rev-parse refs/remotes/origin/wintest-old-kit)" = "$P" ]; ok $? "시험 준비: 걷어 낸 옛 커밋이 로컬 추적 ref 에 남음" ""
no $H "원격에서 걷어 낸 옛 커밋을 다시 올리면 막힘"
mkdir -p "$T/c/막을이름 자료"; echo 글 > "$T/c/막을이름 자료/a.txt"; G add -A; G commit -q -m d; no $H "폴더 이름에만 있어도 막힘"
G checkout -q -b m1; echo 1 > "$T/c/m1.txt"; G add -A; G commit -q -m m1; G checkout -q -; echo 2 > "$T/c/m2.txt"; G add -A; G commit -q -m m2
G merge -q --no-commit m1 2>/dev/null; echo 막을이름 > "$T/c/m3.txt"; G add -A; G commit -q -m merge; no $H "머지 커밋에서 새로 넣은 글도 막힘"
# 압축 속: 이름이 든 큰 글(실제로 압축됨) · 안의 파일 이름만 · 압축 안의 압축 · 못 여는 압축
mkdir -p "$T/z/자료" "$T/zc" "$T/zn"; { i=0; while [ $i -lt 400 ]; do echo "글 줄 글 줄 글 줄 $i"; i=$((i + 1)); done; } > "$T/zc/a.txt"
cp "$T/zc/a.txt" "$T/z/자료/a.txt"; echo '담당 막을이름' >> "$T/z/자료/a.txt"; echo a > "$T/zn/막을이름.txt"
add() { G add -A; G commit -q -m z; }
one() { LC_ALL=C grep -qF "막을이름" "$1"; [ $? -ne 0 ]; ok $? "시험 준비: $(basename "$1") 는 글이 실제로 압축됨" ""; }
(cd "$T/z" && tar -czf "$T/c/setup.tar.gz" 자료); one "$T/c/setup.tar.gz"; add; no $H "tar.gz 속 글에 있으면 막힘"
(cd "$T/z" && zip -qr "$T/c/a.zip" 자료); one "$T/c/a.zip"; add; no $H "실제로 압축된 zip 속 글에 있으면 막힘"
(cd "$T/zn" && tar -czf "$T/c/n.tgz" .); add; no $H "tgz 속 파일 이름에만 있어도 막힘"
(cd "$T/zn" && zip -qr "$T/c/n.zip" .); add; no $H "zip 속 파일 이름에만 있어도 막힘"
(cd "$T/z" && zip -qr "$T/zc/in.zip" 자료 && cd "$T/zc" && tar -czf "$T/c/two.tar.gz" in.zip); add; no $H "tar.gz 안의 zip 속에 있어도 막힘"
mkdir -p "$T/zd"; (cd "$T/z" && tar -czf "$T/zd/in.tgz" 자료 && cd "$T/zd" && zip -q "$T/c/two.zip" in.tgz); add; no $H "zip 안의 tgz 속에 있어도 막힘"
(cd "$T/z" && tar -czf "$T/c/자료.bin" 자료); add; no $H "확장자를 바꾼 압축도 내용을 보고 열어 막음"
gzip -c "$T/z/자료/a.txt" > "$T/c/a.txt.gz"; add; no $H "글 하나를 gzip 한 것도 막힘"
rm -f "$T/zc/in.zip"; (cd "$T/zc" && tar -czf "$T/zd/ok.tar.gz" a.txt && zip -q "$T/zd/ok.zip" a.txt && zip -q -P abcd "$T/zd/pw.zip" a.txt)
head -c 600 "$T/zd/ok.tar.gz" > "$T/c/cut.tar.gz"; add; no $H "이름이 없어도 중간에 끊긴 tar.gz 는 못 올림" "압축을 못 열어"
head -c 600 "$T/zd/ok.zip" > "$T/c/cut.zip"; add; no $H "이름이 없어도 중간에 끊긴 zip 은 못 올림" "zip 을 못 열어"
echo '압축 아님' > "$T/c/not.tar.gz"; add; no $H "내용이 압축이 아닌 tar.gz 는 못 올림" "열 줄 몰라"
cp "$T/zd/pw.zip" "$T/c/pw.zip"; add; no $H "암호가 걸린 zip 은 못 올림" "암호가 걸림"
cp "$T/zd/ok.tar.gz" "$T/zd/ok.zip" "$T/c/"; (cd "$T/zd" && tar -czf "$T/c/ok2.tar.gz" ok.tar.gz ok.zip); add
out=$(G push -q --force origin $H 2>&1); ok $? "깨끗한 tar.gz · zip · 압축 안의 압축은 지나감" "$out"; G reset -q --hard "$B"; G push -q --no-verify --force origin "$B:refs/heads/wintest-x-kit" 2>/dev/null
L="$HOME/.config/share-kit/names.tsv"
printf '지우\t예시\n' > "$L"; echo '옛 줄을 지운 뒤 지울 것' > "$T/c/j.txt"; add; out=$(G push -q --force origin $H 2>&1); ok $? "받침 없는 이름이 받침 있는 다른 글자에 걸리지 않음" "$out"
G reset -q --hard "$B"; G push -q --no-verify --force origin "$B:refs/heads/wintest-x-kit" 2>/dev/null; printf '막을이름\t예시\n' > "$L"
lst() { echo '담당 막을이름' > "$T/c/n.txt"; G add n.txt; G commit -q -m n; no $H "$1"; }
printf '\357\273\277막을이름\t예시\n' > "$L"; lst "목록 맨 앞에 BOM 이 있어도 첫 이름을 봄"
printf '막을이름 \t예시\r\n' > "$L"; lst "이름 뒤에 빈칸이 있어도 봄"
printf '막을이름\t예시\n' | iconv -f UTF-8 -t UTF-16 > "$L"; echo w > "$T/c/w.txt"; G add -A; G commit -q -m w; no $H "목록이 UTF-16 이면 깨끗한 커밋도 올리지 않음" "UTF-8 이 아니라"
printf '# 설명\n\t예시\n' > "$L"; echo q > "$T/c/q.txt"; G add -A; G commit -q -m q; no $H "쓸 이름이 하나도 없으면 올리지 않음" "목록이 비어"
printf '없는이름\t예시\n\t예시\n막을이름\t예시\n' > "$L"; echo z > "$T/c/z.txt"; G add -A; G commit -q -m '- 깨끗한 글'
out=$(G push -q --force origin $H 2>&1); ok $? "깨끗한 커밋은 지나감(첫 칸이 빈 줄이 있어도)" "$out"

git init -q --bare "$T/r3.git"; git init -q "$T/c3"; sh "$here/setup.sh" "$T/c3" >/dev/null 2>&1; git -C "$T/c3" config commit.gpgsign false
mkdir -p "$T/c3/자료"; printf '담당 예시\n- 불릿 줄\n' > "$T/c3/자료/글.txt"; git -C "$T/c3" add -A; git -C "$T/c3" commit -q -m '첫 커밋

- 불릿 줄'; git -C "$T/c3" tag -a v1 -m '첫 태그'
out=$(git -C "$T/c3" push -q "$T/r3.git" HEAD:refs/heads/wintest-깨끗한 refs/tags/v1 2>&1); ok $? "이름이 없는 저장소는 브랜치와 태그가 모두 지나감" "$out"
[ "$(git -C "$T/r3.git" for-each-ref | wc -l | tr -d ' ')" = 2 ]; ok $? "그때 원격에 실제로 둘이 생김" ""

# 11 scrub.py 도 같은 목록을 같은 뜻으로 봄
SC="$here/../scrub.py"
if [ -f "$SC" ]; then
  mkdir -p "$T/s/막을이름 자료" "$T/s2" "$T/s3"; echo 글 > "$T/s/막을이름 자료/a.txt"; printf '담당 막을이름 me@corp.example.net\n' > "$T/s2/a.txt"; echo abc > "$T/s3/a.txt"
  sc() { out=$(SCRUB_NAMES="$L" python3 -I -B "$SC" "$@" 2>&1); r=$?; }
  sc "$T/s"; [ $r -ne 0 ]; ok $? "scrub: 폴더 이름에만 있어도 걸림" "$out"
  case "$out" in *막을이름*) r=1 ;; *) r=0 ;; esac; ok $r "scrub: 폴더 이름을 그대로 찍지 않음" "$out"
  sc "$T/s2"; case "$out" in *막을이름*) r=1 ;; *'메일 주소'*) r=0 ;; *) r=1 ;; esac; ok $r "scrub: 다른 규칙에 걸린 줄에서도 이름을 가림" "$out"
  sc --fix-names "$T/s3"; [ "$(cat "$T/s3/a.txt")" = abc ]; ok $? "scrub: 첫 칸이 빈 줄이 글을 망가뜨리지 않음" "$(cat "$T/s3/a.txt")"
  printf '담당 %s\n' "$N" > "$T/s3/n.txt"; sc --fix-names "$T/s3"; [ "$(cat "$T/s3/n.txt")" = '담당 예시' ]; ok $? "scrub: 풀어 쓴 한글도 예시로 바꿈" "$(cat "$T/s3/n.txt")"
  sc "$T/s3"; ok $r "scrub: 깨끗한 폴더는 0" "$out"
  printf '담당 막을이름\n' | iconv -f UTF-8 -t UTF-16 > "$T/s3/u.txt"; sc "$T/s3"; [ $r -ne 0 ]; ok $? "scrub: UTF-16 파일도 걸림" "$out"
  mkdir -p "$T/s5" "$T/s6" "$T/s7" "$T/s8"; (cd "$T/z" && tar -czf "$T/s5/a.tar.gz" 자료 && zip -qr "$T/s6/a.zip" 자료); cp "$T/zd/ok.tar.gz" "$T/zd/ok.zip" "$T/s7/"; (cd "$T/zd" && tar -czf "$T/s7/ok2.tar.gz" ok.tar.gz ok.zip); head -c 600 "$T/zd/ok.tar.gz" > "$T/s8/cut.tar.gz"
  sc "$T/s5"; case "$r$out" in 1*'[이름 목록]'*) r=0 ;; *) r=1 ;; esac; ok $r "scrub: tar.gz 속에 있어도 걸림" "$out"
  sc "$T/s6"; case "$r$out" in 1*'[이름 목록]'*) r=0 ;; *) r=1 ;; esac; ok $r "scrub: zip 속에 있어도 걸림" "$out"
  sc "$T/s7"; ok $r "scrub: 깨끗한 압축은 0" "$out"
  sc "$T/s8"; case "$r$out" in 1*'[못 연 압축]'*) r=0 ;; *) r=1 ;; esac; ok $r "scrub: 깨진 압축은 걸린 것으로" "$out"
  mkdir -p "$T/s9"; printf 'x\377\376\n담당 막을이름\n' > "$T/s9/a.bin"; sc "$T/s9"; case "$r$out" in 1*'[이름 목록]'*) r=0 ;; *) r=1 ;; esac; ok $r "scrub: 글자가 깨진 파일 속에 있어도 걸림" "$out"
  mkdir -p "$T/s4"; echo '담당 막을이름' > "$T/s4/a.txt"; printf '\357\273\277막을이름\t예시\n' > "$L"; sc "$T/s4"; [ $r -ne 0 ]; ok $? "scrub: 목록 맨 앞 BOM 이 있어도 첫 이름을 봄" "$out"
  printf '막을이름\t예시\n' | iconv -f UTF-8 -t UTF-16 > "$L"; sc "$T/s3"; case "$out" in *'이름 검사를 못 함'*) r=0 ;; *) r=1 ;; esac; ok $r "scrub: 목록이 UTF-16 이면 못 했다고 알림" "$out"
fi

echo "합계 통과 $pass · 실패 $fail"
[ $fail -eq 0 ]
