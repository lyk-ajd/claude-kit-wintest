#!/bin/zsh
# 다시 돌림 목록 적기 자리 시험(12-22 지휘자, 맥 run.sh 갈래). 가짜 홈(test/sim.py)에서만 돌고 진짜 홈 · 진짜 Orca 는 건드리지 않음.
#   zsh test/redo_test.sh <비어 있는 새 폴더> [코드 폴더(기본: 이 저장소)]
# 대화 기록 읽기에서 죽는 밤은 가짜 홈에 깐 사본의 common.messages_for 를 예외로 덮어 만든다(제품 코드에 시험 장치 없음).
# 끝 코드: 0 모두 통과, 1 하나라도 실패
HERE=${0:A:h}
SIM=$HERE/sim.py
W=${1:?새 폴더를 주세요}
SRC=${2:-${HERE:h}}
[[ -d $W && -z $(ls -A $W) ]] || { echo "비어 있는 폴더를 주세요: $W"; exit 2; }
DAY=$(python3 -I -c "import datetime as d; n=d.datetime.now(); print((n.date() if n.hour>=12 else n.date()-d.timedelta(days=1)).isoformat())")
fails=0
ok() { if [[ $2 == "$3" ]]; then echo "통과 | $1"; else echo "실패 | $1: 기대 「$3」, 실제 「$2」"; fails=$((fails+1)); fi }
tries() { python3 -I -c "import json,sys,os; p=sys.argv[1]; d=json.load(open(p)) if os.path.exists(p) else {}; print(' '.join(f'{k}:{d[k].get(\"tries\")}' for k in sorted(d)))" $1/Agents/feedback-loop/state/redo.json; }
rec() { cat $1/sent.log 2>/dev/null | grep -o '저녁 일괄 실패[^|]*|[^|]*' | tail -1 | sed 's/.*추천: //'; }
# 줄 하나가 그 앞부분으로 시작하는지
okp() { if [[ $2 == "$3"* ]]; then echo "통과 | $1"; else echo "실패 | $1: 기대 「$3…」, 실제 「$2」"; fails=$((fails+1)); fi }
count() { cat $2 2>/dev/null | grep -c "$1"; }
crash() { printf '\n\ndef messages_for(*a, **k):\n    raise RuntimeError("시험: 대화 기록 읽다 죽음")\n' >> $1/Agents/feedback-loop/tools/common.py; }
mk() { python3 $SIM setup $1 $DAY --orca --src $SRC > /dev/null || exit 2; mkdir -p $1/Agents/feedback-loop/state; }
night() { ORCA_BIN=$1/.local/bin/orca python3 $SIM run "$@" > $1/night.out 2>&1; echo $?; }
OLD='{"2026-12-10": {"tries": 1, "first": "2026-12-10T23:00:00+09:00", "why": "앞 실행", "at": "2026-12-10T23:00:00+09:00"}}'

# A. 그날 실행이 대화 기록 읽기에서 죽음: 목록에 남고(시도 +1) 실패 줄은 「다음 실행이 …(손으로 할 것 없음)」
H=$W/a; mk $H; crash $H
r=$(night $H); ok "A 읽기에서 죽은 밤 끝 코드" $r 1
ok "A 그 밤 날짜가 다시 돌림 목록에(시도 1)" "$(tries $H)" "$DAY:1"
okp "A 실패 줄 추천" "$(rec $H)" "다음 실행이 그 날짜를 먼저 다시 돌림(손으로 할 것 없음, 1/3번째)"
r=$(night $H); ok "A 다시 죽은 둘째 실행은 시도 2" "$(tries $H)" "$DAY:2"

# B. 목록에 적기 전에 죽음(모르는 인자 → 끝 코드 2): 목록 없음, 실패 줄은 「손으로 다시 돌리기」
H=$W/b; mk $H
r=$(night $H --bogus); ok "B 인자 오류 끝 코드" $r 2
ok "B 다시 돌림 목록 없음" "$(tries $H)" ""
okp "B 실패 줄 추천" "$(rec $H)" "지휘자가 state/run.log · state/nightly.log 보고 손으로 다시 돌리기(이 실패는 다시 돌림 목록에 안 남음)"

# C. 정상 밤: 목록에 적었다가 끝까지 보고 지움, 실패 줄 없음
H=$W/c; mk $H
r=$(night $H); ok "C 정상 밤 끝 코드" $r 0
ok "C 다시 돌림 목록 비움" "$(tries $H)" ""
ok "C 실패 줄 없음" "$(count '저녁 일괄 실패' $H/sent.log)" 0

# D. 다시 돌릴 지난 날짜가 매번 읽기에서 죽음: 시도가 올라 세 번째 실행에서 그만둠(다음 실행 알림판 위험 줄 몫)
H=$W/d; mk $H; crash $H; print -r -- $OLD > $H/Agents/feedback-loop/state/redo.json
night $H > /dev/null; ok "D 첫 밤 지난 날짜 시도 2" "$(tries $H | cut -d' ' -f1)" "2026-12-10:2"
ok "D 첫 밤 실패 줄 둘 다 손으로 할 것 없음" "$(count '손으로 할 것 없음' $H/sent.log)" 2
night $H > /dev/null; ok "D 둘째 밤 시도 3" "$(tries $H | cut -d' ' -f1)" "2026-12-10:3"
# 마지막 시도가 실패한 밤: 다음 실행은 그 날짜를 안 돌리니 이 줄이 곧 「따로 알림」(보고서까지 못 가도)
ok "D 둘째 밤 마지막 시도 실패는 그만둠 · 손으로" "$(count '2026-12-10 대화는 3번 돌려도 못 끝내 다시 돌리기를 그만둠' $H/sent.log)" 1
night $H > /dev/null; ok "D 셋째 밤 그만둠 기록" "$(count 2026-12-10 $H/Agents/feedback-loop/state/redo-gaveup.jsonl)" 1
# 셋째 밤도 읽기에서 죽어 보고서(그만둠 알림 자리)에 못 감: 실패 줄에 그만둔 날짜를 실음
okp "D 셋째 밤 실패 줄에 그만둔 날짜" "$(rec $H)" "$DAY 대화는 3번 돌려도 못 끝내 다시 돌리기를 그만둠 → 지휘자가 state/run.log · state/nightly.log 로 까닭을 고친 뒤 손으로 run.sh --date $DAY. 앞서 다시 돌리기를 그만둔 날짜(2026-12-10)도"

# E. 하룻밤 상한이 모자라 다시 돌리기를 미룸: 시도로 치지 않음
H=$W/e; mk $H; ST=$H/Agents/feedback-loop/state; print -r -- $OLD > $ST/redo.json
NOW=$(date +%s); print -r -- "{\"ts\": $NOW, \"weight\": 2800000, \"tag\": \"nightly-2026-12-09\"}" >> $ST/usage.jsonl
env -i HOME=$H AGENT_HOME=$H/Agents/feedback-loop PATH=/usr/bin:/bin:/opt/homebrew/bin:/usr/local/bin FEEDBACK_LOOP_START=$((NOW-10)) \
  python3 -I $H/Agents/feedback-loop/tools/nightly.py --date 2026-12-10 --redo > $H/e.out 2>&1
ok "E 상한 모자라 미룸 끝 코드" $? 0
ok "E 시도 수 그대로" "$(tries $H)" "2026-12-10:1"

# F. 다시 돌릴 지난 날짜에 볼 메시지가 없음(뒤 실행이 이미 봄): 보고서 없이 목록에서 뺌, 그날은 정상
H=$W/f; mk $H; print -r -- $OLD > $H/Agents/feedback-loop/state/redo.json
r=$(night $H); ok "F 정상 밤 끝 코드" $r 0
ok "F 볼 것 없는 지난 날짜는 목록에서 뺌" "$(tries $H)" ""
ok "F 그 날짜 보고서 없음" "$(print -l $H/Agents/feedback-loop/reports/2026-12-10*.md(N) | grep -c .)" 0

echo "실패 $fails"
(( fails == 0 ))
