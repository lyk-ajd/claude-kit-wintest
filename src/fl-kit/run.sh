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

# 실제 시계 상한: perl alarm 으로 건 2시간은 맥이 잠든 시간을 세지 않아 한 번의 실행이 몇 시간씩 이어질 수 있다.
# run_until 은 15초마다 실제 시계(time)를 보고 마감을 넘으면 자식 프로세스 나무(python 과 claude -p 까지)를 TERM, 20초 뒤 KILL 로 끈다.
# 끝 코드 142 는 예전 alarm 과 같은 값. 자식을 따로 프로세스 묶음으로 떼지 않는다: launchd 가 작업을 끌 때 묶음째 정리해 남는 것이 없게.
# nightly.py 는 같은 마감을 FEEDBACK_LOOP_DEADLINE 으로 받아 10분 전부터 새 모델 부르기를 멈추고 보고서를 쓴다. 끄기는 그래도 안 끝날 때의 뒤받침.
run_until() {  # $1 = 마감(epoch), 나머지 = 명령
  perl -MPOSIX=:sys_wait_h,strftime -e '
    my $end = shift;
    my $pid = fork;
    defined $pid or exit 1;
    if (!$pid) { exec @ARGV; exit 127 }
    sub tree {  # $pid 와 그 아래 모든 프로세스
      my %kids;
      for (`ps -axo pid=,ppid=`) { my ($p, $pp) = split; push @{$kids{$pp}}, $p if defined $pp }
      my @out; my @q = ($pid);
      while (@q) { my $x = shift @q; push @out, $x; push @q, @{$kids{$x} || []} }
      return @out;
    }
    sub stop {  # 나무를 TERM, 자식이 20초 안에 안 끝나면 그때 나무에 KILL
      my @t = tree();
      kill "TERM", @t;
      for (1 .. 20) { return if waitpid($pid, WNOHANG) == $pid; sleep 1 }
      kill "KILL", grep { kill 0, $_ } @t;
      waitpid($pid, 0);
    }
    $SIG{$_} = sub { stop(); exit 143 } for qw(TERM INT HUP);
    $SIG{CHLD} = sub {};  # 자식이 끝나면 sleep 을 깨워 바로 끝 코드를 넘김
    while (1) {
      if (waitpid($pid, WNOHANG) == $pid) { exit(($? & 127) ? 128 + ($? & 127) : $? >> 8) }
      if (time >= $end) {
        print STDERR strftime("%Y-%m-%d %H:%M:%S", localtime) . " 실제 시계 마감을 넘어 끔\n";
        stop();
        exit 142;
      }
      sleep 15;
    }' "$@"
}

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

# 밤 실행 한 번과 그 줄 보내기. $1 = 마감(epoch), $2 = 알림판 줄에 적을 이름, 나머지 = nightly 인자
# nightly 끝 코드 3 = 보고서 · 알림판 줄은 썼지만 끝까지 못 봄(모델 부르기 실패 · 멈춤 · 상한, 그 날짜는 다시 돌림 목록에).
# 0 처럼 보내고 끝 코드는 3 으로 남긴다. 실패 갈래(rc != 0)를 먼저 보면 rc 3 밤이 「저녁 일괄 실패(rc 3)」로 덮여 까닭이 사라지므로
# 새로 쓴 알림판 줄이 있는 rc 3 은 보내는 갈래로 먼저 받는다
night() {
  local until_at=$1 what=$2 s r fix
  shift 2
  s=$(date +%s)
  start=$s  # board_risk 가 「이번 밤 실행이 쓴 줄」을 가리는 기준
  export FEEDBACK_LOOP_DEADLINE=$until_at
  run_until $until_at python3 -I "$AGENT_HOME/tools/nightly.py" "$@" >> "$LOG" 2>&1
  r=$?
  echo "$(date '+%F %T') 끝 rc=$r" >> "$LOG"
  if (( ${@[(I)--dry]} || ${@[(I)--plan]} )); then
    :
  elif (( r == 0 || r == 3 )) && [[ -f $ST/board-line.txt ]] && (( $(stat -f %m "$ST/board-line.txt") >= s )); then
    # 이번 실행이 새로 쓴 줄만 보낸다(지난 줄을 다시 보내지 않게)
    python3 -I "$AGENT_HOME/tools/board-send.py" >> "$LOG" 2>&1
    ask_send --src "$ST/ask-line.txt"
  elif (( r != 0 )); then
    # 실패(로그인 만료 · 멈춤 · 시간 초과)면 아침에 지휘자가 보도록 알림판 줄을 위험으로 덮어쓴다
    # 「다음 실행이 다시 돌림」은 꺼져 끝난 때(142 · 143)만 맞다: 그 밖의 실패는 nightly 가 날짜를 다시 돌림 목록에 적기 전에 죽었을 수 있어
    # (대화 기록 읽기 오류 · 인자 오류) 매일 같은 실패가 「손으로 할 것 없음」으로만 나가지 않게 로그를 보라고 한다
    if (( r == 142 || r == 143 )); then
      fix='다음 실행이 그 날짜를 먼저 다시 돌림(손으로 할 것 없음). 세 번 돌려도 안 되면 알림판에 따로 알림'
    else
      fix='지휘자가 state/run.log · state/nightly.log 보고 손으로 다시 돌리기(이 실패는 다시 돌림 목록에 안 남을 수 있음)'
    fi
    board_risk "저녁 일괄 실패(rc $r): $what 실행이 $( (( r == 142 )) && echo '실제 시계 상한을 넘어 꺼져' || echo '중간에 멈춰') 그 날짜 보고 없음" "$fix"
  else
    python3 -I "$AGENT_HOME/tools/board-send.py" --pending-only >> "$LOG" 2>&1
    ask_send --pending-only
  fi
  return $r
}

# 하룻밤: 앞 실행이 끝까지 못 돈 날짜를 먼저 다시 돌리고 그다음 그날(실패한 밤 뒤 아무도 다시 돌리지 않으면
# 그 날짜 메시지가 며칠째 판정 없이 남는다). 다시 돌리기는 모두 시작부터 REDO_SECS(45분) 안에서,
# 하나라도 끝까지 못 돌면(네트워크 · 결제가 아직이면) 나머지는 다음 실행으로. 그날 실행은 자기 시작부터 DAY_SECS(2시간).
# 하룻밤 가중 상한(3.0M)은 nightly 가 이 실행기 한 번 전체로 나눠 쓴다(FEEDBACK_LOOP_START). 손으로 준 날짜(--date) · 시험 실행은 다시 돌리기 없음
NIGHT_START=$(date +%s)
export FEEDBACK_LOOP_START=$NIGHT_START
DAY_SECS=${FEEDBACK_LOOP_DAY_SECS:-7200}
REDO_SECS=${FEEDBACK_LOOP_REDO_SECS:-2700}
if ! (( ${@[(I)--dry]} || ${@[(I)--plan]} || ${@[(I)--date]} )); then
  redo_end=$(( NIGHT_START + REDO_SECS ))
  for d in $(python3 -I "$AGENT_HOME/tools/nightly.py" --redo-list 2>> "$LOG" | grep -E '^[0-9]{4}-[0-9]{2}-[0-9]{2}$'); do
    left=$(( redo_end - $(date +%s) ))
    if (( left < 1200 )); then
      echo "$(date '+%F %T') 다시 돌리기 $d: 남은 시간 ${left}초라 다음 실행으로" >> "$LOG"
      break
    fi
    echo "$(date '+%F %T') 다시 돌리기 $d: 앞 실행이 끝까지 못 돈 날짜" >> "$LOG"
    night $redo_end "$d 다시 돌림" --date $d --redo || break
  done
fi
night $(( $(date +%s) + DAY_SECS )) "그날" "$@"
rc=$?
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
