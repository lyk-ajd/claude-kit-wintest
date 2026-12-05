#!/bin/bash
# pj 틀 worktree-setup.sh 끝의 compact-window 부르기 시험(가짜 홈 · 가짜 허브, 맥 · 윈도우 Git Bash).
# 쓰는 법: bash cw-setup-test.sh <틀 경로> <훅 경로> <새 시험 폴더>. 실제 홈 · ~/orca 에는 닿지 않는다(HOME · USERPROFILE 을 가짜 홈으로).
set -u
TPL="$1"; HOOK="$2"; F="$3"
[ -e "$F" ] && { echo "시험 폴더가 이미 있음: $F"; exit 2; }
mkdir -p "$F"; F=$(cd "$F" && pwd -P)
pass=0; fail=0
ok() { if [ "$1" = 0 ]; then echo "통과 | $2"; pass=$((pass+1)); else echo "실패 | $2"; fail=$((fail+1)); fi; }
G="git -c user.name=t -c user.email=t@example.com -c core.autocrlf=false"

# 허브 하나: repos/demo 에 규칙 파일 $2 자
mkhub() {
  local hub="$1" n="$2"
  mkdir -p "$hub/repos/demo"
  (cd "$hub" && git init -q -b main && printf 'demo\tmain\t-\t-\n' > workspace.repos && $G add workspace.repos && $G commit -qm hub)
  (cd "$hub/repos/demo" && git init -q -b main && node -e "process.stdout.write('가'.repeat($n))" > CLAUDE.md && $G add CLAUDE.md && $G commit -qm demo)
}
# node 는 홈을 USERPROFILE(윈도우) · HOME(맥)에서 읽는다. 윈도우는 C:\... 꼴로 넘겨야 훅이 워크트리 자리를 알아봄
up() { if command -v cygpath >/dev/null 2>&1; then cygpath -w "$1"; else echo "$1"; fi; }
run() { # 홈 허브 워크트리이름
  local home="$1" hub="$2" name="$3"
  local wt="$home/orca/workspaces/$(basename "$hub")/$name"
  mkdir -p "$(dirname "$wt")"
  git -C "$hub" worktree add -q -b "$name" "$wt" >/dev/null 2>&1
  HOME="$home" USERPROFILE="$(up "$home")" ORCA_ROOT_PATH="$hub" ORCA_WORKTREE_PATH="$wt" bash "$TPL" > "$F/$name.out" 2>&1
  echo $? > "$F/$name.code"
  echo "$wt"
}
setf() { echo "$1/.claude/settings.local.json"; }

H1="$F/home1"; mkdir -p "$H1/.claude/hooks"; cp "$HOOK" "$H1/.claude/hooks/compact-window.mjs"
mkhub "$F/hubbig" 200000
WT=$(run "$H1" "$F/hubbig" t1)
ok $(grep -q '"autoCompactWindow": 400000' "$(setf "$WT")" 2>/dev/null; echo $?) "규칙 20만 자 워크트리: 세션 전에 문턱 40만을 씀"
ok $(grep -q '^== 요약 문턱 400000 (첫 세션부터)' "$F/t1.out"; echo $?) "준비 출력에 요약 문턱 줄"
ok $(test "$(cat "$F/t1.code")" = 0; echo $?) "준비 스크립트 종료 0"
[ "$(cat "$F/t1.code")" = 0 ] || tail -8 "$F/t1.out" | sed 's/^/    /'
ok $(git -C "$WT" status --porcelain | grep -q settings.local; test $? = 1; echo $?) "설정 파일이 git 상태에 안 보임(exclude)"
ok $(grep -q '"precomputeCompactionEnabled": false' "$(setf "$WT")" 2>/dev/null; echo $?) "미리 요약 끄기도 같이"

mkhub "$F/hubhuge" 450000
WT=$(run "$H1" "$F/hubhuge" t2)
ok $(grep -q '"autoCompactWindow": 500000' "$(setf "$WT")" 2>/dev/null; echo $?) "규칙 45만 자: 문턱 50만"

mkhub "$F/hubsmall" 1000
WT=$(run "$H1" "$F/hubsmall" t3)
ok $(test ! -e "$(setf "$WT")"; echo $?) "규칙 작은 워크트리: 아무것도 안 씀"
ok $(grep -q '요약 문턱' "$F/t3.out"; test $? = 1; echo $?) "작은 워크트리: 문턱 줄 없음"

H2="$F/home2"; mkdir -p "$H2"
mkhub "$F/hubnohook" 200000
WT=$(run "$H2" "$F/hubnohook" t4)
ok $(test ! -e "$(setf "$WT")" && test "$(cat "$F/t4.code")" = 0; echo $?) "훅 없는 컴퓨터: 지나가고 종료 0"
[ "$(cat "$F/t4.code")" = 0 ] || tail -8 "$F/t4.out" | sed 's/^/    /'

# 윈도우 git(autocrlf)이 workspace.repos 를 CRLF 로 꺼낸 꼴: 줄 끝 \r 때문에 설치 칸 "-" 를 명령으로 돌리지 않아야 함
mkhub "$F/hubcrlf" 200000
(cd "$F/hubcrlf" && printf 'demo\tmain\t-\t-\r\n' > workspace.repos && $G add workspace.repos && $G commit -qm crlf)
WT=$(run "$H1" "$F/hubcrlf" t6)
ok $(test "$(cat "$F/t6.code")" = 0 && ! grep -q '설치' "$F/t6.out"; echo $?) "목록 파일이 CRLF 여도 설치 칸 - 를 건너뛰고 종료 0"
[ "$(cat "$F/t6.code")" = 0 ] || tail -8 "$F/t6.out" | sed 's/^/    /'

# 손으로 정한 값은 그대로
mkhub "$F/hubhand" 200000
wt5="$H1/orca/workspaces/hubhand/t5"; mkdir -p "$(dirname "$wt5")"; git -C "$F/hubhand" worktree add -q -b t5 "$wt5" >/dev/null 2>&1
mkdir -p "$wt5/.claude"; printf '{\n  "autoCompactWindow": 350000\n}\n' > "$(setf "$wt5")"
HOME="$H1" USERPROFILE="$(up "$H1")" ORCA_ROOT_PATH="$F/hubhand" ORCA_WORKTREE_PATH="$wt5" bash "$TPL" > "$F/t5.out" 2>&1
ok $(grep -q '"autoCompactWindow": 350000' "$(setf "$wt5")"; echo $?) "손으로 정한 문턱 35만은 그대로"
ok $(grep -q '^== 요약 문턱 350000' "$F/t5.out"; echo $?) "그때도 지금 값을 알려 줌"

echo "끝: 통과 $pass, 실패 $fail"
[ "$fail" = 0 ]
