#!/bin/zsh
# 에이전트 설치/갱신: 이 저장소를 ~/Agents/<이름> 으로 복사하고 launchd 예약을 등록한다.
#   zsh install.sh              설치 또는 갱신 (보고서·상태는 유지)
#   zsh install.sh -n           미리 보기 (바뀔 파일과 예약만 보여 주고 아무것도 안 바꿈)
#   zsh install.sh --uninstall  예약 해제 (~/Agents/<이름> 폴더는 남김)
# 2026-11-08 claude-agents 의 공용 agents/install.sh 를 이 저장소용으로 옮겼다(에이전트마다 독립 프로젝트).
# 실행한 위치의 파일을 복사하므로 main 체크아웃에서만 돌린다(작업 중인 워크트리 내용이 설치되지 않게).
set -e
SRC=${0:A:h}
NAME=feedback-loop
DEST=$HOME/Agents/$NAME
UID_=$(id -u)
# 저장소에만 있고 설치본에는 넣지 않는 것
EXCLUDES=(--exclude .git --exclude .gitignore --exclude .claude --exclude CLAUDE.md --exclude HANDOFF.md
          --exclude install.sh --exclude lib --exclude reports --exclude state --exclude research_notes
          --exclude research --exclude DESIGN.md --exclude install --exclude __pycache__
          --exclude win --exclude test --exclude run.ps1 --exclude install.ps1)  # 윈도우 전용(12-02)은 맥 설치본에 안 둠

branch=$(git -C "$SRC" rev-parse --abbrev-ref HEAD 2>/dev/null || echo "?")
[[ $branch == main ]] || { echo "main 체크아웃에서만 설치해요(지금: $branch)."; exit 1; }

if [[ $1 == -n ]]; then
  echo "미리 보기: $SRC → $DEST"
  rsync -a -n -i "${EXCLUDES[@]}" "$SRC/" "$DEST/" | grep -v '^\.' || echo "(바뀔 파일 없음)"
  for tmpl in $SRC/launchd/*.plist(N); do echo "예약: $(plutil -extract Label raw "$tmpl")"; done
  exit 0
fi

for tmpl in $SRC/launchd/*.plist(N); do
  label=$(plutil -extract Label raw "$tmpl")
  launchctl bootout gui/$UID_/$label 2>/dev/null || true
  rm -f ~/Library/LaunchAgents/$label.plist
done
if [[ $1 == --uninstall ]]; then echo "$NAME 예약을 해제했어요. (폴더 $DEST 는 남겨둠)"; exit 0; fi

mkdir -p "$DEST"
# 되돌릴 앞 설치본: 바꾸기 전에 코드 · 지시문 · 설정만 남긴다(상태 · 보고서는 그대로라 뺌).
#   되돌리기: rsync -a <남긴 폴더>/ ~/Agents/feedback-loop/ 뒤 python3 -I ~/Agents/feedback-loop/tools/selfimp.py lock
if [[ -d $DEST/tools ]]; then
  BK=$DEST/state/backup/$(date +%Y%m%d-%H%M%S)
  mkdir -p "$BK"
  for x in tools prompts config launchd run.sh README.md locks.json; do
    [[ ! -e $DEST/$x ]] || rsync -a --exclude __pycache__ "$DEST/$x" "$BK/"
  done
  echo "앞 설치본: $BK"
fi
rsync -a "${EXCLUDES[@]}" "$SRC/" "$DEST/"
mkdir -p "$DEST/install"
rsync -a "$SRC/install/checks.mjs" "$DEST/install/"   # 검사를 켜기 전에 checks.py 가 이 파일로 읽히는지 봄(훅 등록은 하지 않음)
chmod +x "$DEST"/*.sh(N) "$DEST"/tools/*.sh(N) 2>/dev/null || true
# 루프가 스스로 못 고치는 파일(채점 지시문 · 채점 묶음 · 기준 · 실행 코드)의 해시를 새로 적는다. 사람이 설치할 때만 바뀐다
AGENT_HOME=$DEST python3 -I "$DEST/tools/selfimp.py" lock

# 전용 실행 파일: plist 가 __RUNNER__ 를 쓰면 에이전트별 실행 파일을 만든다 (macOS 권한을 이 에이전트에만 주기 위해).
# 실행 파일이 바뀌면 macOS 가 준 권한이 풀리므로, 소스가 바뀌었을 때만 다시 만든다.
RUNNER=$DEST/bin/$NAME-runner
if grep -q __RUNNER__ $SRC/launchd/*.plist(N) 2>/dev/null; then
  SRC_C=$SRC/lib/agent-runner.c
  sum=$(shasum -a 256 "$SRC_C" | cut -d' ' -f1)
  if [[ ! -x $RUNNER || $(cat "$DEST/bin/.runner.sha" 2>/dev/null) != $sum ]]; then
    mkdir -p "$DEST/bin"
    cc -O2 -o "$RUNNER" "$SRC_C"
    codesign -s - -f -i "com.user.agents.$NAME.runner" "$RUNNER" 2>/dev/null
    echo $sum > "$DEST/bin/.runner.sha"
    echo "전용 실행 파일을 새로 만들었어요: $RUNNER"
    echo "  → 전체 디스크 접근 권한이 필요하면 시스템 설정에서 이 파일을 다시 추가해 주세요."
  fi
fi

for tmpl in $DEST/launchd/*.plist(N); do
  label=$(plutil -extract Label raw "$tmpl")
  mkdir -p ~/Library/LaunchAgents   # 새 맥에는 이 폴더가 없을 수 있다
  out=~/Library/LaunchAgents/$label.plist
  sed "s|__AGENT_HOME__|$DEST|g; s|__RUNNER__|$RUNNER|g" "$tmpl" > "$out"
  plutil -lint "$out" >/dev/null
  launchctl bootstrap gui/$UID_ "$out"
  echo "등록: $label"
done
echo "설치 완료: $NAME → $DEST"
