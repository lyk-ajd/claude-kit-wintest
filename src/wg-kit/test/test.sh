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
export GIT_CONFIG_NOSYSTEM=1 HOME="$T/home"; mkdir -p "$HOME"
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

echo "합계 통과 $pass · 실패 $fail"
[ $fail -eq 0 ]
