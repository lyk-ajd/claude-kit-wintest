#!/bin/zsh
# 슬랙 지휘 봇 설치 · 갱신: 이 폴더를 ~/Agents/slack-conductor 로 복사하고 워커를 (다시) 켠다.
#   zsh install.sh              설치 또는 갱신(state · config.json · 토큰 · 열쇠는 그대로)
#   zsh install.sh -n           미리 보기(바뀔 파일 · 준비 상태만, 아무것도 안 바꿈)
#   zsh install.sh --uninstall  워커 끄기(폴더 · 기록 · 토큰은 남김)
# 저장소에서 돌릴 때는 main 체크아웃에서만(작업 중인 워크트리 내용이 설치되지 않게). 키트 사본(git 아님)은 그대로 돌린다.
# 토큰이 아직 없으면 파일만 깔고 멈춘다(슬랙 앱 만들기 · 토큰 넣기는 README 「처음 설치」).
set -e
SRC=${0:A:h}
NAME=slack-conductor
DEST=${SC_DEST:-$HOME/Agents/$NAME}
LABEL=com.user.agents.$NAME.worker
PLIST=$HOME/Library/LaunchAgents/$LABEL.plist
TOKENS=${SC_TOKEN_FILE:-$HOME/.slack-conductor.env}
KEY=${SC_KEY_FILE:-$HOME/.slack-conductor.key}
UID_=$(id -u)
EXCLUDES=(--exclude .git --exclude .gitignore --exclude .claude --exclude CLAUDE.md --exclude DESIGN.md --exclude docs
          --exclude test --exclude install.sh --exclude state --exclude config.json --exclude reports --exclude patches
          --exclude .gitattributes --exclude install.ps1 --exclude run.ps1 --exclude win) # 윈도우 전용(DESIGN 22장)
MODE=${1:-}
case $MODE in ''|-n|--uninstall) ;; *) print "모르는 인자: $MODE"; exit 2 ;; esac
NODE_USER=$(whence -p node || true) # 지금 셸의 node(nvm · volta 등), brew 를 앞에 붙이기 전에
export PATH=/opt/homebrew/bin:/usr/local/bin:$PATH

if git -C "$SRC" rev-parse --is-inside-work-tree >/dev/null 2>&1; then
  b=$(git -C "$SRC" rev-parse --abbrev-ref HEAD)
  [[ $b == main ]] || { print "main 체크아웃에서만 설치해요(지금: $b)."; exit 1; }
fi

ready() {
  print "준비 상태:"
  command -v node >/dev/null && print "  node $(node -v)" || print "  node 없음(brew install node)"
  [[ -f $TOKENS ]] && print "  토큰 파일 있음(값은 안 봄)" || print "  토큰 파일 없음: README 「처음 설치」 2~3단계"
  [[ -f $DEST/config.json ]] && print "  설정 있음(config.json)" || print "  설정 없음: 토큰 뒤 설치하면 채널 · 주인을 찾아 씀"
  [[ -f $KEY ]] && print "  승인 열쇠 있음" || print "  승인 열쇠 없음(설치가 만듦)"
  if grep -q 'checkSlackApproval' "$HOME/.claude/hooks/guard-push-deploy.mjs" 2>/dev/null; then
    print "  push · 배포 훅이 슬랙 승인을 읽음"
  else
    print "  push · 배포 훅이 아직 슬랙 승인을 안 읽음(승인 버튼은 되지만 push · 배포는 Orca 허용 창이 뜸, docs/rules-draft.md)"
  fi
  if grep -q 'slack-conductor/bin/perm-hook' "$HOME/.claude/settings.json" 2>/dev/null; then
    print "  허용 창 · 질문 창 훅이 전역 설정에 있음(슬랙으로 받음)"
  else
    print "  허용 창 · 질문 창 훅이 전역 설정에 없음(허용 창은 Orca 에서만, DESIGN.md 11장 줄을 지휘자가 넣음)"
  fi
  if grep -q 'slack-conductor/hooks/guard-key.mjs' "$HOME/.claude/settings.json" 2>/dev/null; then
    print "  키 지킴 훅이 전역 설정에 있음"
  else
    print "  키 지킴 훅이 전역 설정에 없음(README 「키 지킴 훅」 줄을 지휘자가 넣음)"
  fi
  launchctl print gui/$UID_/$LABEL >/dev/null 2>&1 && print "  워커 켜져 있음" || print "  워커 꺼져 있음"
}

if [[ $MODE == -n ]]; then
  print "미리 보기: $SRC → $DEST"
  rsync -a -n -i "${EXCLUDES[@]}" "$SRC/" "$DEST/" | grep -v '^\.' || print "(바뀔 파일 없음)"
  ready
  exit 0
fi

stop_worker() {
  launchctl bootout gui/$UID_/$LABEL 2>/dev/null || true
  [[ -f $PLIST ]] && mv -f "$PLIST" "$HOME/.Trash/$LABEL.plist.$(date +%s)" || true
}

if [[ $MODE == --uninstall ]]; then
  stop_worker
  print "$NAME 워커를 껐어요(폴더 $DEST · 토큰 · 열쇠는 남김)."
  exit 0
fi

# node 22 이상 고르기: 지금 셸의 node → brew · PATH 의 node 순(brew node 가 22 아래면 시험이 까닭 없이 실패하던 것, 지휘자 검토)
nodever() { "$1" -p 'process.versions.node.split(".")[0]' 2>/dev/null || print 0 }
NODE_NOW=
for c in "$NODE_USER" "$(whence -p node || true)"; do
  if [[ -n $c && -x $c ]] && (( $(nodever "$c") >= 22 )); then NODE_NOW=$c; break; fi
done
if [[ -z $NODE_NOW ]]; then
  print "node 22 이상을 못 찾아 설치를 멈췄어요(워커는 그대로). 지금 셸: ${NODE_USER:-없음}${NODE_USER:+ (v$(nodever "$NODE_USER"))}, PATH: $(whence -p node || print 없음)."
  print "brew upgrade node(또는 brew install node), nvm · volta 면 22 이상을 기본으로 둔 셸에서 다시 zsh install.sh"
  exit 1
fi
export PATH=${NODE_NOW:h}:$PATH
print "node: $NODE_NOW (v$(nodever "$NODE_NOW"))"

print "봇 시험:"
out=$(cd "$SRC" && SC_SLACK_MOCK=1 SC_NO_CAFFEINATE=1 node --test 'test/*.test.mjs' 2>&1) || { print -r -- "$out" | grep -E '^not ok|✖' | head -20; print "시험이 실패해 설치를 멈췄어요(워커는 그대로)."; exit 1; }
print -r -- "$out" | grep -E '^ℹ (tests|pass|fail) ' | sed 's/^/  /'

mkdir -p "$DEST/state"
chmod 700 "$DEST/state"
rsync -a "${EXCLUDES[@]}" "$SRC/" "$DEST/"
chmod +x "$DEST/run.sh" "$DEST/bin/sc" "$DEST/bin/perm-hook" "$DEST/bot/slack/token-save.sh"
# launchd 는 셸 PATH 를 안 받아 nvm · volta 의 node 를 못 찾으니, 지금 쓰는 node 의 실제 경로를 적어 둠(run.sh 가 먼저 씀, 키트 시험).
#   위에서 고른 node(whence -p: 별칭 · 함수(nvm 늦게 싣기)가 아니라 파일 경로만)
print -r -- "$NODE_NOW" > "$DEST/state/node-path"
# Orca 명령도 지금 셸이 찾는 곳을 적어 둠(~/bin 같은 곳은 launchd PATH 에 없음). 점검(run.sh --check)도 이 값으로 돌아 워커와 같은 것을 봄
ORCA_NOW=$(cd "$DEST" && "${NODE_NOW:-node}" -e 'import("./bot/lib/orca.mjs").then((m) => console.log(m.ORCA_BIN))' 2>/dev/null || true)
if [[ -n $ORCA_NOW && -x $ORCA_NOW ]]; then print -r -- "$ORCA_NOW" > "$DEST/state/orca-path"; fi
# 지금 도는 옛 워커는 살아 있음 표시를 안 쓰니, 새 워커가 뜰 때까지 sc 가 「꺼짐」으로 보지 않게 한 번 적어 둠
print -r -- "$(date +%s)000" > "$DEST/state/beat"
if [[ ! -f $KEY ]]; then
  ( umask 077; openssl rand -hex 32 > "$KEY" )
  print "승인 열쇠를 만들었어요: $KEY (권한 600, 열어 보지 않음)"
fi

if [[ ! -f $TOKENS ]]; then
  print "파일은 깔았어요. 토큰이 아직 없어 워커는 켜지 않았어요: README 「처음 설치」 2~3단계 뒤 다시 zsh install.sh"
  exit 0
fi
if [[ ! -f $DEST/config.json ]]; then
  print "채널 · 주인 찾기:"
  zsh "$DEST/run.sh" --setup | sed 's/^/  /'
  [[ ${pipestatus[1]} == 0 ]] || { print "설정을 못 써서 워커는 켜지 않았어요(위 안내대로 채널을 고친 뒤 다시)."; exit 1; }
fi
if [[ -n ${SC_CONDUCTOR_TITLE:-} ]]; then
  zsh "$DEST/run.sh" --title "$SC_CONDUCTOR_TITLE" | sed 's/^/  /'
fi
print "점검:"
zsh "$DEST/run.sh" --check | sed 's/^/  /'
[[ ${pipestatus[1]} == 0 ]] || { print "점검이 실패해 워커는 켜지 않았어요."; exit 1; }

stop_worker
mark=0
[[ -f $DEST/state/worker.log ]] && mark=$(wc -l < "$DEST/state/worker.log" | tr -d ' ')
mkdir -p "${PLIST:h}"   # 새 맥에는 이 폴더가 없을 수 있다
sed "s|__AGENT_HOME__|$DEST|g" "$DEST/launchd/worker.plist" > "$PLIST"
plutil -lint "$PLIST" >/dev/null
launchctl bootstrap gui/$UID_ "$PLIST"
print "등록: $LABEL"
for i in {1..30}; do
  tail -n +$((mark + 1)) "$DEST/state/worker.log" 2>/dev/null | grep -q '연결됨' && { print "설치 완료: 슬랙에 붙었어요."; ready; exit 0; }
  sleep 2
done
print "60초 안에 「연결됨」을 못 봄: $DEST/state/launchd.err · worker.log 확인"
exit 3
