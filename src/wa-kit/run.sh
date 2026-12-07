#!/bin/zsh
# voice-archive 실행
#   run.sh process        드라이브에서 받기 → 받아쓰기·화자 구분 → Claude 정리 → 지식 저장소·내 할 일 → git commit (1분마다)
#   run.sh nightly        밤 정리: 바뀐 엔티티 "현재 상태" 다시 쓰기 · 결정 충돌 찾기
#   run.sh morning        아침 할 일 리포트 (월요일은 "이번 주에 자란 것" 포함)
#   run.sh weekly         주간 자기 점검: 설정 조정(회귀 시험 통과할 때만) · 분류 정리 · 개선 제안 → reports/
#   run.sh process --dry  시험: 드라이브는 미리보기만, 처리 결과는 state/dry-kb 에만 (진짜 저장소·알림 없음)
#   run.sh demo           시험: 합성 녹음 5건을 state/dry-kb 에서 처음부터 끝까지 처리
#   run.sh eval | regress 합성 묶음 채점 · 회귀 시험
#   run.sh flow-catchup | flow-roast | flow-render | flow-shorten | flow-seed <result.json> | flow-setup   업무 흐름(tools/va/flow.py) 손으로 돌리기
#   run.sh bg <명령> …    세션 밖에서 돌리기: 새 세션으로 떼어 내고 바로 돌아옴(Claude 세션 · 터미널이 닫혀도 계속). 긴 reprocess 는 이것으로
AGENT_HOME=${0:A:h}
export PATH="$HOME/.local/bin:/opt/homebrew/bin:/usr/local/bin:/usr/bin:/bin:/usr/sbin:/sbin"
export VA_HOME=${VA_HOME:-$HOME/Agents/voice-archive}
ST=$AGENT_HOME/state; mkdir -p "$ST"; LOG=$ST/run.log
CMD=${1:-process}; DRY=0
[[ $1 == --dry || $2 == --dry ]] && DRY=1; [[ $1 == --dry ]] && CMD=process
PY=$VA_HOME/venv/bin/python
[[ -x $PY ]] || { echo "$(date '+%F %T') venv 없음 → tools/setup.sh 를 먼저 실행" >> "$LOG"; exit 0; }

# 11-11: Claude 세션에서 백그라운드로 돌린 재처리가 계정 전환으로 세션이 닫히며 함께 죽음 → 새 세션(setsid)으로 떼어 낸다
if [[ $1 == bg ]]; then
  shift
  "$PY" -c 'import subprocess, sys; subprocess.Popen(sys.argv[1:], start_new_session=True, stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)' zsh "${0:A}" "$@"
  echo "세션 밖에서 시작: $* (진행은 $LOG)"; exit 0
fi

# 첫 설정(rclone 드라이브 로그인) 전에는 launchd 작업이 아무것도 하지 않고 끝난다 (하루 한 줄만 기록)
# 아이폰(state/iphone)은 드라이브 대신 iCloud 음성 메모로 받으므로 이 검사 · 드라이브 받기를 건너뛴다
# (voicememo 예약의 전용 실행 파일이 state/vm-stage 로 복사해 두면, 아래에서 tools/fetch-voicememos.sh 가 inbox/memo 로 옮김)
REMOTE=${VA_REMOTE:-gdrive}; FETCH=1
[[ -e $ST/iphone ]] && FETCH=0
if [[ $CMD == (process|nightly|morning|weekly) ]] && (( ! DRY && FETCH )); then
  if ! rclone listremotes 2>/dev/null | grep -qx "$REMOTE:"; then
    mark=$ST/.no-remote-$(date +%F)
    [[ -e $mark ]] || { rm -f "$ST"/.no-remote-*(N); touch "$mark"; echo "$(date '+%F %T') rclone 원격 '$REMOTE' 없음 → 아무것도 안 함 (README 의 rclone 로그인 한 줄)" >> "$LOG"; }
    exit 0
  fi
fi

# 동시에 두 번 돌지 않게 (긴 녹음 처리 중에 1분 주기가 와도 건너뜀)
# 잠금 안 pid 의 실행도 va 파이썬도 없으면 죽은 실행이라 바로 푼다(11-11: Claude 세션이 계정 전환으로 닫히며 재처리가 강제 종료,
# 남은 잠금이 3시간 동안 새 녹음 처리를 막을 뻔함). pid 가 없는 잠금(앱 · 설치)은 전처럼 3시간 넘으면 죽은 실행
LOCK=$ST/lock
if ! mkdir "$LOCK" 2>/dev/null; then
  pid=$(cat "$LOCK/pid" 2>/dev/null)
  if [[ -n $(find "$LOCK" -maxdepth 0 -mmin +180 2>/dev/null) ]] || { [[ -n $pid ]] && ! kill -0 "$pid" 2>/dev/null && ! pgrep -f -- "$PY -m va " >/dev/null; }; then
    rm -f "$LOCK/pid"; rmdir "$LOCK" 2>/dev/null; mkdir "$LOCK" 2>/dev/null || exit 0
    echo "$(date '+%F %T') 남은 잠금 풂 (잡았던 실행 ${pid:-?} 없음)" >> "$LOG"
  else exit 0; fi
fi
echo $$ > "$LOCK/pid"
trap 'rm -f "$LOCK/pid"; rmdir "$LOCK" 2>/dev/null' EXIT

if (( DRY )) || [[ $CMD == demo ]]; then export VA_DRY=1 VA_KB=$ST/dry-kb VA_QUIET=1; fi
if [[ $CMD == process ]] && (( ! FETCH )); then   # 아이폰
  if (( DRY )); then zsh "$AGENT_HOME/tools/fetch-voicememos.sh" -n >> "$LOG" 2>&1; else zsh "$AGENT_HOME/tools/fetch-voicememos.sh" >> "$LOG" 2>&1; date +%s > "$ST/last-check"; fi
elif [[ $CMD == process ]]; then
  if (( DRY )); then zsh "$AGENT_HOME/tools/fetch.sh" -n >> "$LOG" 2>&1; else zsh "$AGENT_HOME/tools/fetch.sh" >> "$LOG" 2>&1; date +%s > "$ST/last-check"; fi   # 맥 앱 상태 줄용
fi
ARGS=("${@:#--dry}"); [[ ${ARGS[1]} == $CMD ]] && ARGS=("${ARGS[@]:1}")   # 명령 뒤 인자(예: flow-seed <결과 파일>)
cd "$AGENT_HOME/tools" && "$PY" -m va $CMD "${ARGS[@]}" >> "$LOG" 2>&1
