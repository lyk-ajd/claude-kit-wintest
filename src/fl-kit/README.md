# 피드백 루프

대화에서 사용자의 정정 · 불만을 알아채 원인을 셋(지켜지지않음 · 규칙없음 · 방향틀림)으로 나누고, 규칙 파일을 줄 단위로 고칠 안을 만들어 지휘자가 추천을 붙여 사람에게 묻고, 사람이 예라고 한 안만 반영하는 에이전트입니다(권한 · 승인 · 비밀값을 느슨하게 하는 안은 밤에 버림). 작성자 맥의 표본 시험(2026-11-20): 원인 나누기 일치 0.73(기준 0.70), 하룻밤 견본 메시지 67건에 가중 0.41M · 2.5분.

## 흐름

| 때 | 하는 것 | 파일 |
|---|---|---|
| 실시간 | 사람이 친 글이 낱말 규칙에 걸리면 위치만 받은편지에 한 줄(원문 없음, Claude 에게 되돌려 넣지 않음) | `tools/record-hook.mjs` → `state/inbox.jsonl` |
| 저녁 22:30 | 그날 사람 메시지(대화 기록 + 슬랙 지휘 봇 스레드의 사용자 글, 봇 폴더는 읽기만 · 봇 없는 PC 는 대화 기록만) → 1차 거름(Haiku, 메시지만) → 확정(Opus, 앞뒤 대화) → 원인 · 고칠 안(Opus, 규칙 파일 줄 번호와 함께 읽음, 확정이 많으면 프로젝트 묶음으로 나눔) → 이미 낸 안과 같은 안 거르기 → 쓸모 판정(Opus) → 안이 있으면 `[결정 요청]` 한 줄을 지휘자 탭으로, 위험이면 알림판 한 줄(안 0 · 위험 없는 밤은 `run.log` 에만)을 알림 탭으로. 못 보낸 줄은 남겨 두고 다음 밤에 먼저 보내되, 만든 지 30시간 넘은 줄은 탭 대신 그 밤 보고서에 「못 보낸 옛 줄 N개」로 묶음(결정 요청 줄에는 「다시 확인 필요」). 모델 부르기가 모두 실패한 밤(로그인 만료 등)은 요약에 「판정 못 함 N건(모델 부르기 실패: 로그인 필요)」을 넣어 알림판 위험 줄로 보내고 끝 코드 3. 끝까지 못 본 날짜(모델 부르기 실패 · 멈춤 · 상한 · 실행이 꺼짐)는 `state/redo.json` 에 남아 다음 정규 밤이 먼저 다시 돌림(세 번까지, 한 번에 둘까지). 실제 시계 상한 2시간(잠든 시간 포함), 연속 실패 8번이면 남은 모델 부르기를 멈춤 | `run.sh` → `tools/nightly.py`, `prompts/*.md`, `tools/board-send.py` |
| 저녁, 원인 · 안 뒤 | 규칙 효과: 예로 받아 넣은 규칙마다 막으려던 지적이 다시 나왔는지(Opus)와 그 규칙이 쓰일 상황이 몇 번 있었는지(Haiku) 세어 줄었음 · 그대로 · 늘었음 · 노출 부족으로 판정. 그대로 · 늘었음은 고쳐 쓰기 · 지우기 · 자동 검사 · 되돌리기 안을 내고, 글이 늘어난 파일은 합치기 · 지우기 안을 하나. 보안 · 권한 · 돈 · 남에게 보내는 메시지처럼 지키는 규칙에 닿는 안은 아래 「지키는 규칙」대로 버리거나 사용자만 정함 | `tools/ledger.py`, `prompts/target.md` · `recur.md` · `expose.md` · `revise.md` |
| 저녁, 이어서 | 28일에 두 번 넘게 안 지킨 규칙은 글자로 가릴 수 있는지 보고 검사 초안을 만들어 지난 기록에 돌린 숫자(잡았을 지적 · 잘못 걸기)와 함께 안으로. 사용자가 예라고 한 검사만 켜짐 | `tools/checks.py`, `install/checks.mjs` · `checks-hook.json` |
| 목요일 저녁 | 자기 지시문(찾기 · 확정 · 원인과 안) 하나를 고쳐 시험 문제에서 견주고, 정한 폭보다 오를 때만 새 버전으로. 실제 결과가 나빠지면 앞 버전으로. 시험 문제는 기록이 차면 밤 실행이 스스로 만들고(며칠에 나눔), 그전에는 고치지 않음 | `tools/selfimp.py`, `config/criteria.json` |
| 결정 요청 받음 | 지휘자가 보고서의 안마다 추천을 붙여 사람에게 원문과 함께 물음. 사람이 예라고 한 안만 줄 단위로 반영(`decide.py ... --by 사용자`), 아니오는 거절 보관(지휘자 혼자 정해도 됨, 근거가 늘면 그 안만 다시 물음) | `reports/<날짜>.md`, `tools/decide.py` |

Orca 가 아예 없는 PC 는 탭으로 보내지 않고 `state/board-pending*.txt` 에만 남기고(위험으로 올리지 않음), 그 밤 새로 남긴 줄을 쉬운 말 화면 알림 하나로 띄웁니다(밤 실행 한 번에 하나). 아침에 지휘자(그 PC 의 Claude)가 남은 줄을 사람에게 알리고 `--done` 으로 비웁니다.

안의 대상은 규칙 파일(홈 안의 `CLAUDE.md` · `~/.claude/docs/*.md`)뿐이고, 다른 파일을 고치자는 안은 밤에 버립니다(그 안을 낸 지침 기억은 다음 밤 한 번 더 봄). 이름 · 메일 주소 · 전화번호 · 주민번호 · 카드번호 · 계좌번호는 보고서와 기록에 쓰기 전에 가립니다. 님이나 직함 없이 적은 이름과 계좌번호 셋(이름표 없이 이어 쓴 것, 「하나 110…」처럼 은행인지 모호한 말 뒤의 것, 이름표와 열두 자 넘게 떨어진 것)은 못 가립니다.

헤드리스 호출은 `claude -p --setting-sources "" --tools "" --system-prompt …` 로 규칙 파일 · 훅 · 도구 없이 돌고, 대화는 데이터로만 다루라는 지시와 긴 줄표 금지를 지시문에 넣습니다. 저장 전에 긴 줄표 · 엔 대시를 걸러 냅니다. 작업 위치는 `state/work`(그 폴더의 기록은 훑지 않음).

## 명령

```
python3 -I tools/nightly.py --plan                    볼 메시지 수만(모델 안 부름)
python3 -I tools/nightly.py --dry --date 2026-11-20   상태를 바꾸지 않는 시험 실행
python3 -I tools/nightly.py --max-weight 3000000      하룻밤 가중 상한(usage-watch 식)
python3 -I tools/decide.py --list                     답 없는 안
python3 -I tools/decide.py 2026-11-20 P1 yes "사유" --by 사용자
python3 -I tools/decide.py 2026-11-20 P2 no "사유"
python3 -I tools/ledger.py --report                    규칙 효과 장부를 화면에(모델 안 부름)
python3 -I tools/ledger.py --backfill                  지난 밤 기록으로 장부를 거슬러 채움(모델 부름)
python3 -I tools/ledger.py --live <밤> <P번호> <날짜>    검사 안을 다른 장치로 넣은 날 적기(그 이튿날부터 집계)
python3 -I tools/ledger.py --dropped <밤> <P번호> <날짜> 예였지만 넣지 않은 안을 「넣지 않은 쪽」으로 옮김
python3 -I tools/checks.py --on 2026-12-20 P3          사용자가 예라고 한 검사 안 켜기(--off <검사 id> 끄기, --live 켠 것 보기)
python3 -I tools/checks.py --scout --drafts 4          안 지키는 규칙의 검사 초안과 숫자(모델 부름)
python3 -I tools/checks.py --test <spec.json>          검사 하나를 지난 28일 기록에 돌려 봄(모델 안 부름)
python3 -I tools/selfimp.py check                      루프가 못 고치는 파일의 잠금 확인
python3 -I tools/selfimp.py build → noise → lock --new  채점 묶음을 다시 만들어 바꿈(사람만. 처음 한 번은 밤 실행이 스스로 함)
python3 -I tools/export.py                             규칙과 효과를 남에게 줄 수 있는 파일로(보내지 않음, 개인정보 검사)
```

같은 안에 두 번 답하면 마지막 답만 따릅니다(앞 답과 다르면 경고를 찍고 `overrides` 칸에 앞 답을 남김, `--list` 끝과 밤 보고 "경고" 절에 보임).
최상위 `CLAUDE.md` 가 상한(100줄 · 6천 자, 전역 `docs/rules-guide.md`)을 넘었으면 사용자가 늘 지킬 지침을 직접 말한 경우가 아닌 줄더함 안과 글자를 늘리는 줄고침 안(줄일 줄을 셈)은 내지 않고 교훈을 관찰함으로 보냅니다(글자를 늘리지 않는 합치기 · 훅으로 안으로 다시 나오게). 지침이면 줄일 줄과 함께 냅니다.

## 채점 묶음 (자기 지시문 고치기의 시험지)

- 판정 기록이 기준(`criteria.json` 의 `self.exam`)만큼 차면 밤 실행이 하룻밤 상한의 남은 몫으로 만듭니다: 문제 고르기 · 정답 채점 → 같은 지시문을 세 번씩 돌려 흔들림 측정 → 통과 폭을 정하고 잠금. 모자라면 며칠에 나눠 끊긴 데서 이어 갑니다(지시문이나 묶음이 바뀐 때만 처음부터). 상한에 걸려 멈춘 밤이 이어지면 보고서에 한 줄로 알리고, 세 번 실패하면 멈추고 알립니다.
- 한 번 잠근 묶음은 루프가 다시 만들지도 고치지도 못합니다(파일이 지워지거나 달라지면 자기 고치기를 멈춤). 다시 만드는 것은 사람만: `build` → `noise` → `lock --new`.
- 묶음은 이 PC 밖으로 나가지 않습니다. 대화 기록과 달리 오래 남으므로 비밀값 · 전화번호 · 이메일 · 주민번호 · 카드 · 계좌 번호 모양과 「○○님」 처럼 불린 이름을 가려 저장합니다. 부르는 말 없이 적힌 이름은 못 가리니, 꼭 빠져야 할 이름은 `sensitive.txt` 에 적습니다.
- 바탕 지시문이 새 설치로 바뀌면 그 지시문의 통과 폭은 다시 정해야 합니다: `noise --only <이름>` → `lock`.

## 지키는 규칙

보안 · 권한 · 비밀값 · 돈 · 남에게 보내는 메시지 · 되돌릴 수 없는 일에 닿는 규칙은 루프가 스스로 없애거나 고치지 못합니다. 새 안 · 이미 낸 안의 새 글 후보 · 장부가 낸 안 · 답 기록이 모두 `common.gate` 한 곳에서 갈립니다.

- 안에 적힌 글이 아니라 반영하면 실제로 바뀌는 줄 전체로 가립니다. 어느 줄인지 못 고르면 사용자만 정합니다. 밤에 물을 때와 `decide.py` 가 같은 함수 · 같은 줄(안의 `full`)로 봐서, 물어 놓고 예를 거절하지 않습니다.
- 안의 지금 줄 · 바꿀 줄은 가려서 고쳐 쓰지 않습니다. 진짜 비밀값이 든 안은 버리고 자리만 알립니다.
- 보고서에는 반영하면 바뀌거나 지워질 줄을 전체로 적습니다(「줄일 줄」도). 새 글이 없으면 「지움」, 옮길 문서가 있으면 「옮김」입니다. 보고서에 보이지 않은 줄은 바뀌지 않습니다.
- 지우기 · 되돌리기 · 합치면서 지우기는 없어질 줄을 보고 셋으로 나눕니다(`common.tier`).
  - 막음: 위 주제이면서 막거나 묻게 하는 말(하지 않는다 · 묻는다 · 때만 등)이나 「사용자 몫 · 사용자만 · 직접」이 있는 줄. 안을 내지 않고 기록만 남기고, `decide.py` 도 예로 받지 않습니다. 예: 「토큰은 출력하지 않는다」
  - 사용자만: 위 주제를 다루지만 막는 말이 없는 줄. 안을 내되 「사용자만 결정」으로 표시합니다. 예: 「커밋 메시지는 한국어로 쓴다」
  - 보통: 나머지
- 권한 · 승인 · 비밀값을 느슨하게 하는 새 글: 안을 내지 않고, `decide.py` 도 예로 받지 않습니다(`config/criteria.json` 의 `loosen` 이 「버림」). 꼭 필요하면 사람이 직접 고칩니다.
- 위 주제인데 막는 말이 없는 새 글, 막는 줄을 고쳐 쓰는 안: 「사용자만 결정」 표시와 까닭을 붙여 묻습니다.
- 낱말로 가리는 것이라, 위 주제의 낱말이 하나도 없는 글(예: 「남의 스레드에 바로 답글을 단다」)은 표시 없이 나올 수 있습니다. 모든 안은 사용자가 예라고 해야 반영됩니다.

## 상태 파일 (`state/`, git 밖)

| 파일 | 꼴 |
|---|---|
| `inbox.jsonl` | `{"ts", "sid", "proj", "offset"(기록 파일 바이트 위치), "fam"(걸린 갈래), "len"}` |
| `done-ids.txt` | 판정을 마친 메시지 위치(`<세션 앞 8자>:<줄>`, 슬랙 글은 `slack:<스레드>:<글 번호>`). 상한에 걸려 못 본 것은 다음 밤에 |
| `slack-since.txt` | 슬랙 지휘 봇 글을 처음 읽은 날. 그 앞 날 슬랙 글은 보지 않음(첫 밤 다음에 앞 이틀치가 한꺼번에 들어오지 않게) |
| `observe.jsonl` | 관찰함: 한 번 나온 교훈 `{"lesson", "ids", "first_day", "count"}`. 또 나오면 안으로 올림 |
| `rejected.jsonl` | 거절 보관 `{"day", "pid", "key", "file", "line", "action", "old", "new", "reason", "at", "by"}`. 같은 열쇠 · 같은 파일에서 닮은 안은 새로 내지 않고 그 안에 근거로 더함(근거가 늘면 그 안만 다시 물음). 다시 물어 예로 바뀐 안은 거절로 다루지 않음 |
| `decisions.jsonl` | 모든 답 기록. `by` 칸에 누가 정했는지(기본 지휘자, `--by 사용자`) |
| `memory-seen.txt` | 이미 검토한 처리 표시 없는 지침 기억의 내용 열쇠(하룻밤 12개씩, 최근 것부터) |
| `memory-retry.txt` | 안이 규칙 파일 밖을 가리켜 버려진 기억(다음 밤 한 번 더 보고, 또 버려지면 본 것으로) |
| `nightly/<날짜>.json` | 기계용 결과(확정 정정 · 원인 · 안). 30일 뒤 `tools/tidy.py`(밤 실행 끝, 맥 · 윈도우 같음)가 인용 든 칸을 빼고 안만 남김(오래된 거절 안을 다시 정할 때 `decide.py` 가 읽음, `reports/` 는 지움) |
| `board-line.txt` | 알림판에 올릴 한 줄(위험 줄만, 위험 없는 밤은 빈 줄). 저녁 일괄이 실패하거나 지휘자 탭에 못 보내면 `run.sh` 가 `[알림판] 위험` 줄로 덮어씀 |
| `ask-line.txt` | 지휘자 탭에 보낼 `[결정 요청]` 한 줄(안이 없으면 빈 줄). 지휘자 탭은 `~/.claude/conductor-project` 첫 줄의 폴더에서 연 Claude 탭 |
| `board-pending.txt` | 알림 탭(이름이 "알림" 으로 끝나는 Orca 탭)으로 못 보낸 줄(탭 없음 · 창 열림 · 치다 만 글, 두 주치까지). 맥 알림을 띄우고 다음 밤에 먼저 보냄. 알림 탭을 안 만들었으면 지휘자가 하루 첫 대화에서 `board-line.txt` 를 봄. 지휘자 탭 몫은 `board-pending-지휘자.txt`. Orca 없는 PC 는 다시 보내지 않고, 첫 줄(`#`)에 비우는 명령을 적음: 아침 지휘자가 사람에게 알린 뒤 `python3 -I ~/Agents/feedback-loop/tools/board-send.py --done`(지휘자 탭 몫도 같이 비움) |
| `board-pending-handled.log` | `--done` 이 옮긴 줄(언제 · 어느 파일 · 줄) |
| `board-pending-at.json` · `board-pending-stale.log` | 남은 줄마다 만든 때(남은 줄 파일 꼴은 그대로) · 만든 지 30시간 넘어 탭으로 보내지 않고 보고서로 돌린 줄 |
| `report-run.txt` | nightly 가 적는 「실행 번호 · 이 실행 보고서」. 옛 줄을 그 밤 보고서에 묶는 데 씀(맞는 보고서가 없으면 `reports/<오늘>-old-lines.md`) |
| `board-new.txt` · `board-notify-run.txt` | Orca 없는 PC: 그 실행에 새로 남긴 줄(끝의 `--notify` 가 알림 하나로 모으고 지움) · 화면 알림을 띄운 실행 번호(실행 한 번에 하나, 번호는 run.sh · run.ps1 의 FEEDBACK_LOOP_RUN_ID) |
| `board-send.log` | 보낸 줄 · 못 보낸 이유 |
| `redo.json` · `redo-gaveup.jsonl` | 끝까지 못 돈 날짜와 시도 수(`{"날짜": {"tries", "why", "first", "at"}}`, 모델을 부르기 전에 적어 실행이 꺼져도 남음) · 세 번 돌려도 못 끝내 그만둔 날짜(다음 실행 알림판 위험 줄로 한 번 알리고 지움) |
| `ledger.jsonl` | 규칙 효과 장부. 한 줄에 규칙 하나: 번호 · 반영 날짜 · 파일 · 지금 자리(줄 번호가 아니라 글로 찾음) · 막으려던 지적 · 쓰일 상황 · 보호 표시 · 앞뒤 숫자(`stat`) · 판정. 아니오로 정한 안은 `group: control`(규칙을 안 넣었을 때와 견줄 것) |
| `complaints.jsonl` · `exposure.jsonl` | 확정된 지적마다 같은 지적인 규칙 번호 · 본 메시지마다 쓰일 상황이던 규칙 번호. `u` 는 몇 번 규칙까지 봤는지. 지적의 짧은 인용은 30일 뒤 비움 |
| `checks/groups.json` · `checks/checks.json` · `checks/live.json` | 안 지킨 규칙 묶음 · 검사 초안과 숫자 · 사용자가 예라고 해 켠 검사(훅은 이 파일만 읽음) |
| `exam/` | 자기 고치기 시험 문제: `dev.jsonl`(볼 때) · `test.jsonl`(채점만, 잠금) · `rules.txt` · `margin.json`(통과 폭, 잠금). 대화 원문이 들어 이 컴퓨터에만 |
| `prompts/<이름>/vN.md` · `prompts/active.json` | 스스로 고친 지시문 버전과 켜진 버전. 바탕은 설치 폴더의 `prompts/` |
| `self/weekly.jsonl` | 주 1회 실제 표본 숫자 · 고친 까닭 · 결과 |
| `sensitive.txt` | 시험 문제 · 인용에서 뺄 글(한 줄에 정규식 하나, `proj:` 는 프로젝트 폴더 이름). 쓴 적 없는 PC 는 설명만 든 파일이 저절로 생김. `sensitive-used.txt` 는 목록을 쓴 적이 있다는 표시라, 쓰던 목록이 사라지면 자기 고치기를 멈추고 알림 |
| `exam-draft/` · `exam/` | 만드는 중인 채점 묶음 / 잠근 채점 묶음(문제 `test.jsonl` · 고칠 때 볼 사례 `dev.jsonl` · 규칙 `rules.txt` · 통과 폭 `margin.json`) |
| `backup/<때>/` | 설치기가 남긴 앞 설치본(코드 · 지시문 · 설정) |
| `usage.jsonl` | 호출마다 단계 · 모델 · 가중 · 시간 |

## 검사 켜기 (지휘자, 사용자가 검사 안에 예라고 한 뒤)

검사는 같은 규칙을 두 번 넘게 어겼을 때 그 규칙을 글 대신 자동으로 확인하는 장치입니다. 켠 검사만 돌고, 밤마다 새로 생기는 초안은 저절로 켜지지 않습니다.

1. 답을 남기고 켭니다: `decide.py <날짜> <P번호> yes "사유" --by 사용자` → `python3 -I ~/Agents/feedback-loop/tools/checks.py --on <날짜> <P번호>`.
2. 처음 켜는 것이면 훅을 한 번만 붙입니다. `bash ~/.claude/tools/cfg-snap.sh "규칙 검사 훅 더하기 전"` 뒤, `install/checks-hook.json` 의 세 항목(Stop · PreToolUse · PostToolUse)을 `~/.claude/settings.json` 의 같은 이름 배열 끝에 더합니다(있던 훅은 그대로 둠, `checks.mjs` 가 이미 있으면 더하지 않음). 새로 여는 세션부터 돕니다. `node` 가 없는 컴퓨터는 붙이지 않고 사용자에게 한 줄로 알립니다.
3. 엉뚱한 데 걸린다고 하면 바로 끕니다: `checks.py --off <검사 id>`(켠 것 보기 `--live`). 모두 빼려면 설정에서 `checks.mjs` 가 든 세 항목을 지웁니다.

「막음」은 Claude 가 고치고 다시 하게 하고, 「알림」은 한 줄만 알려 줍니다. 훅은 무엇이 잘못돼도 일을 막지 않습니다.

## 이 컴퓨터 설정 (`config/`)

`default.json` 은 공통 기본값이고, 이 컴퓨터에서만 다른 값은 `local.json` 에 같은 이름으로 적습니다(없어도 됨, 다시 설치해도 남음).

| 이름 | 뜻 | 적지 않으면 |
|---|---|---|
| `decider` | 안의 예 · 아니오를 정하는 쪽. 「사용자」면 모든 예에 `--by 사용자` 가 있어야 함. 보고서 · 결정 요청 글의 이름 | 사용자 |
| `tidy` | `true` 면 밤마다 30일 지난 보고서를 지우고 밤 기록 · 지적 장부의 인용을 비움(`tools/tidy.py`). 끄려면 `config/local.json` 에 `false` | `true` |
| `ask_tab` | 결정 요청을 보낼 Orca 탭. 빈 글(`""`)이면 알림 탭 | 지휘자(`~/.claude/conductor-project` 폴더의 탭) |
| `owners` | 주인이 따로 있는 규칙 파일 → 넘길 곳 | 없음 |

`criteria.json` 은 판정 · 통과 기준입니다. 루프가 스스로 못 고치고(해시로 확인), 바꾸려면 사람이 고친 뒤 다시 설치합니다. 그 안의 `loosen` 은 권한 · 승인 · 비밀값을 느슨하게 하는 안을 어떻게 할지입니다: `버림`(기본, 안을 내지 않음) 또는 `사용자만`(「사용자만 결정」으로 내고 사용자 예만 받음). `local.json` 으로는 바꾸지 못합니다.

## 설치 (지휘자 몫)

1. `zsh install.sh` (main 체크아웃에서) → `~/Agents/feedback-loop` 복사 + launchd `com.user.agents.feedback-loop.nightly` 22:30 등록.
2. 기록 훅: `install/settings-hook.json` 의 UserPromptSubmit 항목을 `~/.claude/settings.json` 의 `hooks.UserPromptSubmit` 배열에 더한다. 파일이 없으면 조용히 넘어가는 꼴이라 설치 전에 더해도 안전합니다.
3. 확인: `launchctl kickstart gui/$(id -u)/com.user.agents.feedback-loop.nightly` 뒤 `~/Agents/feedback-loop/state/run.log`.

## 윈도우 (12-02)

맥과 같은 일을 PowerShell 실행기로 합니다. 관리자 권한 없이 현재 사용자 계정으로 등록합니다.

```
powershell -NoProfile -ExecutionPolicy Bypass -File install.ps1 -n          미리보기(아무것도 안 바꿈)
powershell -NoProfile -ExecutionPolicy Bypass -File install.ps1             %USERPROFILE%\Agents\feedback-loop 에 복사 + 작업 스케줄러 \feedback-loop\nightly 매일 22:30
powershell -NoProfile -ExecutionPolicy Bypass -File install.ps1 -Uninstall  작업만 뺌(보고서 · state 는 남김)
powershell -NoProfile -ExecutionPolicy Bypass -File %USERPROFILE%\Agents\feedback-loop\run.ps1 --dry   한 번 돌려 보기(claude 를 부름)
```

- 필요한 것: 파이썬 3.9 이상(`py -3` 또는 `python`, 스토어 가짜는 뺌), 로그인한 Claude Code(`claude.exe`). 알림판 보내기는 Orca CLI 를 PATH 의 `orca.exe` → 공식 설치본 `%LOCALAPPDATA%\Programs\orca` → 모든 사용자 설치 `%ProgramFiles%\Orca`(32비트 파이썬이면 `%ProgramW6432%` 로) → `%ProgramFiles(x86)%\Orca`(각각 `resources\bin\orca.exe`) 순서로 찾음(지휘자 공용 orca_paths 와 같은 순서, 맥은 PATH → `/Applications` → `~/Applications`)(같은 폴더 `orca.cmd` 는 orchestration send/reply 를 거부해서 안 씀). 없으면 `state/board-pending*.txt` 에 남김.
- 못 보낸 화면 알림은 BurntToast 모듈이 있으면 그것으로, 없으면 Windows PowerShell 5.1 의 기본 토스트(WinRT)로 띄우고, 둘 다 안 되면 기록만 남김. Orca 없는 PC 갈래(파일에만 · 알림 하나 · `--done`)는 맥과 같음.
- 대화 기록은 `~/.claude/projects` 와 Orca 에 더한 Claude 계정 프로필(`%APPDATA%\orca\claude-profiles\<id>\home\projects`)을 같이 읽음(이어 둔 폴더는 한 번만). 키트에서 따로 두기로 고른 프로필(`~/.claude/state/profile-links-skip.txt` 에 id 가 있는 것)은 읽지 않음. 목록 줄은 키트 결정 (차)대로 주석 없이 id 전체로 씀(밤 실행은 앞 8자 이상 · 줄 끝 `# 주석` 도 알아듣지만, 맥 링크 블록 · 규칙 검사는 줄 전체로 견줘서). 맞는 계정이 없는 줄 · 평소 계정과 대화를 같은 곳에 저장해 못 뺀 계정은 알림판 위험 줄(쉬운 말, 예 · 아니오 물음)로 올림. 다만 id 전체로 적었는데 이 PC 에 그 계정이 없으면(Orca 에서 지운 계정) 보고서 줄 「따로 두기 목록에 있으나 이 PC 에 없는 계정 n(앞 8자, 지운 계정으로 봄)」에만 적고, 있는 계정과 두 글자 이하만 다르면 오타로 보고 위험 줄(「앞 8자 오타 같음」). 따로 둔 계정 폴더 안 프로젝트 하나만 다른 곳으로 이어 둔 것도 프로젝트 단위로 뺌. 대화가 아직 없는 따로 두기 계정 탭에서 손으로 돌려도 판정은 기본 계정으로. 보고서 한 줄: 「대화 읽은 Claude 계정 N(평소 쓰는 계정, 계정 <id 앞 8자>) · 따로 두기로 해서 안 읽은 계정 M(…)」.
- 기록 훅은 윈도우에 걸지 않음(node 가 없을 수 있음). 보고서에 「기록 훅 받은편지: 없음(윈도우, 판정에는 영향 없음)」으로 나옴.
- 윈도우 공용 함수는 `win/wincommon.ps1`(작업 스케줄러 · 잠금 · 알림 등 공용 틀의 복사본).
- 시험: 작성자 쪽에서 GitHub Actions windows-latest(Windows PowerShell 5.1 · PowerShell 7)로 설치 · 가짜 claude 로 한 바퀴 · 지우기를 통과함(UTF-8 모드를 끈 판 · cp949 흉내 판도). 시험 파일은 키트에 넣지 않음.
