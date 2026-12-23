#!/bin/zsh
# 업무 비서(속 이름 voice-archive) 설치·갱신: 이 저장소를 ~/Agents/voice-archive 로 복사하고 launchd 예약을 다시 등록한다.
#   zsh install.sh              설치 또는 갱신 (설치 폴더의 state/ · reports/ · venv/ · models/ 는 그대로)
#   zsh install.sh -n           복사될 파일만 미리 보기 (아무것도 바꾸지 않음)
#   zsh install.sh --uninstall  예약 해제 (설치 폴더는 남김)
# 속 이름(설치 폴더 · 예약 이름 · ~/VoiceArchive)은 바꾸지 않는다(예약 실행 · 경로가 깨진다).
# 맥 앱을 쓰지 않으려면: mkdir -p ~/Agents/voice-archive/state && touch ~/Agents/voice-archive/state/no-app (다시 설치해도 앱 예약을 건너뜀)
set -e
SRC=${0:A:h}
NAME=voice-archive
DEST=$HOME/Agents/$NAME
UID_=$(id -u)
# 윈도우 설치물(install.ps1 · run.ps1 · win)과 시험(test)은 맥 설치본에 넣지 않는다.
# CLAUDE.md 는 설치본에 넣지 않는다: 헤드리스 claude 가 state/llm 에서 돌며 위 폴더의 CLAUDE.md 를 읽게 된다.
EXCL=(--exclude /.git --exclude /CLAUDE.md --exclude /.claude --exclude /install.sh --exclude /install.ps1 --exclude /run.ps1 --exclude /win --exclude /test --exclude reports --exclude state)

if [[ $1 == -n ]]; then
  rsync -anic "${EXCL[@]}" "$SRC/" "$DEST/" | grep -v -E '^\.' || echo "바뀔 파일 없음"   # 내용이 바뀌거나 새로 생기는 파일만
  exit 0
fi


# 녹음 처리 중이면 멈춘다(run.sh 와 같은 잠금). 3시간 넘은 잠금은 죽은 실행으로 본다.
LOCK=$DEST/state/lock
if [[ -d $DEST/state ]]; then
  if ! mkdir "$LOCK" 2>/dev/null; then
    pid=$(cat "$LOCK/pid" 2>/dev/null)   # run.sh 가 남긴 잠금인데 그 실행도 va 파이썬도 없으면 죽은 실행(run.sh 와 같은 규칙)
    if [[ -n $(find "$LOCK" -maxdepth 0 -mmin +180 2>/dev/null) ]] || { [[ -n $pid ]] && ! kill -0 "$pid" 2>/dev/null && ! pgrep -f -- "$DEST/venv/bin/python -m va " >/dev/null; }; then
      rm -f "$LOCK/pid"; rmdir "$LOCK"; mkdir "$LOCK"
    else echo "지금 녹음 처리 중이에요. 끝난 뒤 다시 실행하세요."; exit 1; fi
  fi
  trap 'rmdir "$LOCK" 2>/dev/null' EXIT
fi

# 아이폰이면(state/iphone) 음성 메모 폴더를 복사만 하는 전용 실행 파일(lib/vm-copy.c)을 만든다. 전체 디스크 접근 권한은 이것에만 준다.
# 실행 파일이 바뀌면 macOS 가 준 권한이 풀리므로 소스가 바뀌었을 때만 다시 만든다.
# 예약을 내리기 전에 만든다: 만들기가 실패해도 다른 예약은 그대로 두고 음성 메모 예약만 건너뛴다.
VMCOPY=$DEST/bin/$NAME-vmcopy; VMNEW=
if [[ $1 != --uninstall && -e $DEST/state/iphone ]]; then
  VMSIGN=(-s - -f -o runtime -i "com.user.agents.$NAME.vmcopy")   # hardened runtime: 다른 프로그램이 코드를 끼워 넣지 못하게
  sum=$( { cat "$SRC/lib/vm-copy.c"; print -r -- "cc -O2 -lsqlite3 | codesign $VMSIGN" } | shasum -a 256 | cut -d' ' -f1)   # 소스나 만들기 · 서명 방식이 바뀌면 다시 만듦
  if [[ ! -x $VMCOPY || $(cat "$DEST/bin/.vmcopy.sha" 2>/dev/null) != $sum ]]; then
    VMNEW=$(mktemp -d)/vmcopy
    if ! { cc -O2 -o "$VMNEW" "$SRC/lib/vm-copy.c" -lsqlite3 && codesign "${VMSIGN[@]}" "$VMNEW" 2>/dev/null; }; then
      VMNEW=
      if [[ -x $VMCOPY ]]; then echo "경고: 음성 메모 전용 실행 파일을 새로 못 만들어 예전 것으로 계속해요(Xcode 명령줄 도구 확인: xcode-select --install)."
      else echo "경고: 음성 메모 전용 실행 파일을 못 만들었어요(Xcode 명령줄 도구: xcode-select --install 뒤 다시 설치). 음성 메모 예약만 건너뛰어요."; fi
    fi
  fi
fi

for tmpl in "$SRC"/launchd/*.plist(N); do
  label=$(plutil -extract Label raw "$tmpl")
  launchctl bootout gui/$UID_/$label 2>/dev/null || true
  rm -f ~/Library/LaunchAgents/$label.plist
done
if [[ $1 == --uninstall ]]; then
  echo "$NAME 예약을 해제했어요. (폴더 $DEST 는 남겨둠)"
  if [[ -e $VMCOPY ]]; then   # 권한 받은 파일을 남겨 두지 않는다
    rm -f "$VMCOPY" "$DEST/bin/.vmcopy.sha"
    echo "아이폰 음성 메모 전용 실행 파일을 지웠어요. 시스템 설정 > 개인정보 보호 및 보안 > 전체 디스크 접근 권한 에서 $NAME-vmcopy 줄도 빼 주세요."
  fi
  exit 0
fi

mkdir -p "$DEST"
rsync -a "${EXCL[@]}" "$SRC/" "$DEST/"
chmod +x "$DEST"/*.sh(N) "$DEST"/tools/*.sh(N) 2>/dev/null || true

if [[ -n $VMNEW ]]; then
  mkdir -p "$DEST/bin"; mv -f "$VMNEW" "$VMCOPY"; echo $sum > "$DEST/bin/.vmcopy.sha"
  echo "음성 메모 전용 실행 파일을 새로 만들었어요: $VMCOPY"
  echo "  → 시스템 설정 > 개인정보 보호 및 보안 > 전체 디스크 접근 권한 에 이 파일을 (다시) 더하고 켜 주세요."
fi
# 설치 시각: 처음 복사 때 이보다 앞선 녹음은 본 것으로만 적는다(처음 한 번만 적음)
if [[ -e $DEST/state/iphone && ! -e $DEST/state/vm-since ]]; then date +%s > "$DEST/state/vm-since"; fi

for tmpl in "$DEST"/launchd/*.plist(N); do
  label=$(plutil -extract Label raw "$tmpl")
  if [[ ${tmpl:t} == app.plist && -e $DEST/state/no-app ]]; then echo "건너뜀: $label (state/no-app)"; continue; fi
  if [[ ${tmpl:t} == voicememo.plist ]]; then   # 아이폰일 때만, 전용 실행 파일이 있을 때만
    [[ -e $DEST/state/iphone ]] || continue
    [[ -x $VMCOPY ]] || { echo "건너뜀: $label (전용 실행 파일 없음)"; continue; }
  fi
  mkdir -p ~/Library/LaunchAgents   # 새 맥에는 이 폴더가 없을 수 있다
  out=~/Library/LaunchAgents/$label.plist
  sed "s|__AGENT_HOME__|$DEST|g; s|__VMCOPY__|$VMCOPY|g" "$tmpl" > "$out"
  plutil -lint "$out" >/dev/null
  launchctl bootstrap gui/$UID_ "$out"
  echo "등록: $label"
done
echo "설치 완료: $SRC → $DEST"
