#!/bin/zsh
# 피드백 루프 저녁 일괄 실행(launchd 22:30). 모든 판단은 tools/nightly.py 가 헤드리스 claude -p(도구 없음)로 한다.
#   run.sh            그날 대화
#   run.sh --dry      상태를 갱신하지 않는 시험 실행
#   run.sh --date 2026-11-20 --max-weight 6000000
AGENT_HOME=${0:A:h}
export AGENT_HOME
# 이 실행의 번호: Orca 없는 PC 화면 알림은 실행 한 번에 하나(달력 날짜로 세면 낮에 손으로 돌린 날 밤 새 줄 알림이 사라짐)
export FEEDBACK_LOOP_RUN_ID="$(date '+%Y%m%d-%H%M%S')-$$"
export PATH="$HOME/.local/bin:/opt/homebrew/bin:/usr/local/bin:/usr/bin:/bin:/usr/sbin:/sbin"
ST=$AGENT_HOME/state
mkdir -p "$AGENT_HOME/reports" "$ST"
LOG=$ST/run.log

# 동시에 두 번 돌지 않게. 잠금에 PID 를 적고, 그 프로세스가 없으면(재설치 · 로그아웃 · 전원으로 끊긴 실행) 걷고 진행한다.
# EXIT trap 만으로는 SIGTERM 에 잠금이 남아 그 뒤 모든 밤이 건너뛰어진다(11-20 작업 끝 검토 지적).
LOCK=$ST/lock
if ! mkdir "$LOCK" 2>/dev/null; then
  old=$(cat "$LOCK/pid" 2>/dev/null)
  if [[ -n $old ]] && kill -0 "$old" 2>/dev/null; then
    echo "$(date '+%F %T') 이미 실행 중(pid $old) → 건너뜀" >> "$LOG"; exit 0
  fi
  echo "$(date '+%F %T') 남은 잠금(pid ${old:-없음}) 걷고 진행" >> "$LOG"
  rm -f "$LOCK/pid"
  rmdir "$LOCK" 2>/dev/null
  mkdir "$LOCK" 2>/dev/null || { echo "$(date '+%F %T') 잠금 못 만듦 → 건너뜀" >> "$LOG"; exit 1; }
fi
echo $$ > "$LOCK/pid"
cleanup() { rm -f "$LOCK/pid"; rmdir "$LOCK" 2>/dev/null; }
trap cleanup EXIT
trap 'cleanup; exit 143' TERM INT HUP

# 한 번 실행이 멈춰도 다음 밤이 막히지 않게 상한 2시간(맥에는 timeout 이 없어 perl alarm)
start=$(date +%s)
perl -e 'alarm shift; exec @ARGV' 7200 python3 -I "$AGENT_HOME/tools/nightly.py" "$@" >> "$LOG" 2>&1
rc=$?
echo "$(date '+%F %T') 끝 rc=$rc" >> "$LOG"
# 시험 실행(--dry · --plan)은 알림판 · 지휘자 탭 줄을 건드리지도 보내지도 않는다(--plan 은 줄을 새로 쓰지 않아 지난 줄이 남아 있음).
# 안이 있는 밤은(반영은 사용자 예 뒤에만, 지휘자는 추천을 붙여 묻는다) state/ask-line.txt 의 [결정 요청] 줄을 지휘자 탭(~/.claude/conductor-project 의 main 탭)으로 보낸다.
# 알림판 줄(board-line.txt)은 위험 줄만 차 있고, 위험 없는 밤은 비어 있어 보내지 않는다(안 0 밤 결과는 run.log 에만).
# 알림 탭(이름이 "알림" 으로 끝나는 Orca 탭)에 못 보내면 board-send.py 가 맥 알림을 띄우고 state/board-pending.txt 에 남겨 다음 밤에 먼저 보낸다.
# 지휘자 탭에 못 보내면, 안 있는 밤은 알림판 줄이 비어 아무도 모르니 알림판 줄을 위험으로 덮어쓰고 보낸다(지휘자도 하루 첫 대화에서 그 줄을 봄)
board_risk() {
  # 이번 실행이 이미 위험 줄을 썼으면(판정 실패 등) 덮지 않고 이유를 한 줄에 합친다(알림 탭이 없는 사람은 이 파일만 봄)
  local prev=''
  [[ -s $ST/board-line.txt ]] && (( $(stat -f %m "$ST/board-line.txt") >= start )) && prev=$(<"$ST/board-line.txt")
  local line="[알림판] 위험 | 피드백 루프 | $(date '+%m-%d %H:%M') $1 | 추천: $2 | 답 전할 곳: 지휘자"
  if [[ $prev == '[알림판] 위험'*' | 추천:'* ]]; then
    # 앞 줄은 이미 보냈거나 남은 줄에 있으니 새 이유만 보내고, 파일에는 내용 칸(추천 앞)에 합친 줄을 둔다
    print -r -- "${prev/ | 추천:/ · 또 $1 | 추천:}" > "$ST/board-line.txt"
    python3 -I "$AGENT_HOME/tools/board-send.py" --line "$line" >> "$LOG" 2>&1
  else
    print -r -- "$line" > "$ST/board-line.txt"
    python3 -I "$AGENT_HOME/tools/board-send.py" >> "$LOG" 2>&1
  fi
}
ask_fail() { board_risk '규칙 고칠 안 결정 요청을 지휘자 탭에 못 보냄(state/board-pending-지휘자.txt 에 남아 다음 밤에 다시 보냄)' '지휘자가 그 파일 줄과 state/board-send.log 보고 안 정하기'; }
# board-send 끝 코드 4 = Orca 없는 PC 라 파일에만 남김: 위험이 아니라 ask_fail 을 부르지 않는다(거짓 위험 줄)
ask_send() {
  python3 -I "$AGENT_HOME/tools/board-send.py" --tab 지휘자 "$@" >> "$LOG" 2>&1
  local r=$?
  (( r == 0 || r == 4 )) || ask_fail
}
# nightly 끝 코드 3 = 모델 부르기가 모두 실패(로그인 만료 등). 보고서 · 알림판 줄(판정 못 함 까닭)은 썼으니 0 처럼 보내고 끝 코드는 3 으로 남긴다.
# 실패 갈래(rc != 0)를 먼저 보면 rc 3 밤이 「저녁 일괄 실패(rc 3)」로 덮여 까닭이 사라져서, 새로 쓴 알림판 줄이 있는 rc 3 은 보내는 갈래로 먼저 받는다
if (( ${@[(I)--dry]} || ${@[(I)--plan]} )); then
  :
elif (( rc == 0 || rc == 3 )) && [[ -f $ST/board-line.txt ]] && (( $(stat -f %m "$ST/board-line.txt") >= start )); then
  # 이번 실행이 새로 쓴 줄만 보낸다(지난 줄을 다시 보내지 않게)
  python3 -I "$AGENT_HOME/tools/board-send.py" >> "$LOG" 2>&1
  ask_send --src "$ST/ask-line.txt"
elif (( rc != 0 )); then
  # 실패(로그인 만료 · 멈춤 · 시간 초과)면 아침에 지휘자가 보도록 알림판 줄을 위험으로 덮어쓴다
  board_risk "저녁 일괄 실패(rc $rc), 오늘 아침 보고 없음" '지휘자가 state/run.log · state/nightly.log 보고 손으로 다시 돌리기'
else
  python3 -I "$AGENT_HOME/tools/board-send.py" --pending-only >> "$LOG" 2>&1
  ask_send --pending-only
fi
# 보고서는 30일 뒤 지운다(대화 짧은 인용이 들어 있음). 밤 기록(nightly/*.json)은 지우지 않고 인용 든 칸(res · confirmed · classify 의 안 밖)만 뺀다.
# 안(classify.proposals 의 번호 · 열쇠 · 파일 · 줄 · 바꿀 글)은 오래된 거절 안에 근거가 늘어 다시 정할 때 decide.py 와 이미 낸 안 거르기가 읽는다. 거절 보관 · 답 기록은 남긴다
find "$AGENT_HOME/reports" -type f -mtime +30 -name '*.md' -delete 2>/dev/null
python3 -I - "$ST/nightly" <<'PY' >> "$LOG" 2>&1
import json, os, sys, time
d, cut = sys.argv[1], time.time() - 30 * 86400
for n in sorted(os.listdir(d)) if os.path.isdir(d) else []:
    p = os.path.join(d, n)
    if not n.endswith('.json') or os.path.getmtime(p) > cut:
        continue
    try:
        j = json.load(open(p))
    except Exception:
        continue
    if j.get('slim'):
        continue
    c = j.get('classify') or {}
    keep = ('pid', 'key', 'cause', 'action', 'file', 'line', 'old', 'new', 'ids')  # 안의 why · 쓸모 판정 이유는 모델이 대화를 보고 쓴 글이라 뺀다
    props = [{k: p.get(k) for k in keep if k in p} for p in c.get('proposals') or [] if isinstance(p, dict)]
    j = {'day': j.get('day'), 'dry': j.get('dry'), 'slim': True, 'counts': j.get('counts'), 'classify': {'proposals': props}}
    with open(p, 'w') as f:
        json.dump(j, f, ensure_ascii=False, indent=1)
PY
# Orca 없는 PC: 이 밤에 파일에만 남긴 줄을 쉬운 말 화면 알림 하나로(실행 한 번에 하나). Orca 있는 PC 는 남긴 줄이 없어 아무것도 안 함
(( ${@[(I)--dry]} || ${@[(I)--plan]} )) || python3 -I "$AGENT_HOME/tools/board-send.py" --notify >> "$LOG" 2>&1
exit $rc
