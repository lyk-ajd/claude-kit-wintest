#!/bin/zsh
# 전역 push 확인 훅(~/.claude/hooks/guard-push-deploy.mjs)에 「붙여 넣은 글은 사람이 친 말이 아님」을 넣고,
# 자체 시험(guard-push-deploy.selftest.py)에 그 경우를 더한다(DESIGN 21-4).
# 세션은 훅 폴더를 못 고친다(전역 설정의 고치기 금지 규칙). 사용자가 승인 카드로 이 스크립트를 돌리게 했을 때만 돈다.
#   1. 새 판을 임시 폴더에 만들어 자체 시험을 먼저 돌림(틀리면 아무것도 안 바꿈)
#   2. 고치기 전 사본 <파일>.bak-1201-paste(이미 있고 지금 파일과 다르면 시각을 붙인 새 이름)와 같은 폴더 새 판(.new-1201-paste)을 둘 다 먼저 만듦(여기서 실패하면 바꾼 것 없음)
#   3. 옮겨 바꿈(도는 훅이 반쯤 쓴 파일을 읽지 않게). 둘째가 실패하면 첫째도 되돌림
#   4. 바꾼 자리에서 자체 시험을 다시 돌려 틀리면 이번에 바꾸기 전 것으로 되돌리고 실패로 끝남(되돌림도 임시 파일을 옮겨 바꿈)
# 이미 들어 있으면 바꾸지 않고 자체 시험만 돌린다.
set -eu
SRC=${0:A:h:h}
H=${SC_HOOK_DIR:-$HOME/.claude/hooks}   # SC_HOOK_DIR 은 시험용(다른 폴더의 사본으로 돌려 봄)
HOOK=$H/guard-push-deploy.mjs
ST=$H/guard-push-deploy.selftest.py
HOOK_TAG='function humanWords('
ST_TAG='12-01 붙여 넣은 글은 사람이 친 말이 아님'
[[ -f $HOOK && -f $ST ]] || { print "push 확인 훅이나 자체 시험 파일이 없어요($H). 이 맥은 건너뛰어요."; exit 1; }
T=$(mktemp -d)
stage=''
trap 'rc=$?; rm -rf -- "$T"; rm -f -- "$HOOK.new-1201-paste" "$ST.new-1201-paste" "$HOOK.rb-1201-paste" "$ST.rb-1201-paste" 2>/dev/null || true; [[ $rc -ne 0 && $stage == prep ]] && print "새 판을 준비하다 멈춰 훅 · 자체 시험은 안 바꿨어요."' EXIT
trap 'exit 130' INT TERM   # zsh 는 신호로 끝날 때 EXIT 트랩을 안 부름: exit 로 바꿔 찌꺼기 정리 · 안내가 돌게

hook_new=''
if ! grep -qF "$HOOK_TAG" "$HOOK"; then
  node "$SRC/hooks/guard-patch.mjs" --paste "$HOOK" --out "$T/hook.mjs"
  grep -qF "$HOOK_TAG" "$T/hook.mjs" || { print "훅에서 붙여 넣은 글 가르기 자리를 못 찾아 안 바꿨어요(옛 판 · 손본 훅)."; exit 1; }
  node --check "$T/hook.mjs"
  hook_new=$T/hook.mjs
fi
st_new=''
if ! grep -qF "$ST_TAG" "$ST"; then
  node "$SRC/hooks/guard-patch.mjs" --selftest "$ST" --out "$T/selftest.py"
  st_new=$T/selftest.py
fi

# 1. 새 판 미리 시험(자체 시험은 자기 폴더의 훅을 씀)
mkdir "$T/try"
cat "${hook_new:-$HOOK}" > "$T/try/guard-push-deploy.mjs"
cat "${st_new:-$ST}" > "$T/try/guard-push-deploy.selftest.py"
if ! python3 -I "$T/try/guard-push-deploy.selftest.py" > "$T/try.log" 2>&1; then
  grep -E '^틀림' "$T/try.log" | head -20
  print "새 판 자체 시험이 틀려 아무것도 안 바꿨어요."
  exit 1
fi
[[ -z $hook_new && -z $st_new ]] && { print "이미 들어 있어요: $(tail -1 "$T/try.log")"; exit 0; }

# 2. 사본 · 새 판을 먼저 다 만듦(새 판은 원래 파일을 복사해 권한을 그대로 두고 글만 바꿈)
stage=prep
todo=()
baks=()
stamp=$(date +%Y%m%d-%H%M%S)
for f n in "$HOOK" "$hook_new" "$ST" "$st_new"; do
  [[ -n $n ]] || continue
  cp -p "$f" "$T/orig-${f:t}"
  # 이미 있는 사본이 지금 파일과 다르면(그 뒤 누가 고침) 덮지도 이번 사본이라 안내하지도 않고 새 이름으로 남김
  bak=$f.bak-1201-paste
  [[ -e $bak ]] && ! cmp -s "$bak" "$f" && bak=$f.bak-1201-paste-$stamp
  [[ -e $bak ]] || cp -p "$f" "$bak"
  baks+=("${bak:t}")
  cp -p "$f" "$f.new-1201-paste"
  cat "$n" > "$f.new-1201-paste"
  todo+=("$f")
done

# 되돌림: 바꾸기 전 것을 같은 폴더 임시 파일로 옮겨 바꿈(그 자리 쓰기는 도는 훅이 빈 파일을 읽을 틈이 생김)
restore() {
  local f bad=0
  for f in "$HOOK" "$ST"; do
    [[ -e $T/orig-${f:t} ]] || continue
    cmp -s "$T/orig-${f:t}" "$f" && continue
    cp -p "$T/orig-${f:t}" "$f.rb-1201-paste" && mv -f "$f.rb-1201-paste" "$f" || { print "되돌리지 못함: $f"; bad=1; }
  done
  return $bad
}
undo() {   # 되돌리고 그 결과를 사실대로 알림
  if restore; then print "$1 바꾸기 전 것으로 되돌렸어요."
  else print "$1 되돌리기도 일부 실패했어요. 고치기 전 사본(${(j: · :)baks})으로 직접 되돌려야 해요."; fi
  exit 1
}

# 3. 옮겨 바꿈
stage=swap
for f in "${todo[@]}"; do
  mv -f "$f.new-1201-paste" "$f" || undo "바꾸다 실패해"
done

# 4. 바꾼 자리에서 다시 시험
if ! python3 -I "$ST" > "$T/real.log" 2>&1; then
  grep -E '^틀림' "$T/real.log" | head -20
  undo "바꾼 뒤 자체 시험이 틀려"
fi
print "넣음: push 확인 훅 붙여 넣은 글 가르기 · 자체 시험 경우($(tail -1 "$T/real.log")). 고치기 전 사본: ${(j: · :)baks}"
