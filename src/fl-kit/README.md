# 피드백 루프

대화에서 사용자의 정정 · 불만을 알아채 원인을 셋(지켜지지않음 · 규칙없음 · 방향틀림)으로 나누고, 규칙 파일을 줄 단위로 고칠 안을 만들어 지휘자가 추천을 붙여 사람에게 묻고, 사람이 예라고 한 안만 반영하는 에이전트입니다(권한 · 승인 · 비밀값을 느슨하게 하는 안은 밤에 버림). 작성자 맥의 표본 시험(2026-11-20): 원인 나누기 일치 0.73(기준 0.70), 하룻밤 견본 메시지 67건에 가중 0.41M · 2.5분.

## 흐름

| 때 | 하는 것 | 파일 |
|---|---|---|
| 실시간 | 사람이 친 글이 낱말 규칙에 걸리면 위치만 받은편지에 한 줄(원문 없음, Claude 에게 되돌려 넣지 않음) | `tools/record-hook.mjs` → `state/inbox.jsonl` |
| 저녁 22:30 | 그날 사람 메시지 → 1차 거름(Haiku, 메시지만) → 확정(Opus, 앞뒤 대화) → 원인 · 고칠 안(Opus, 규칙 파일 줄 번호와 함께 읽음, 확정이 많으면 프로젝트 묶음으로 나눔) → 이미 낸 안과 같은 안 거르기 → 쓸모 판정(Opus) → 안이 있으면 `[결정 요청]` 한 줄을 지휘자 탭으로, 위험이면 알림판 한 줄(안 0 · 위험 없는 밤은 `run.log` 에만)을 알림 탭으로 | `run.sh` → `tools/nightly.py`, `prompts/*.md`, `tools/board-send.py` |
| 결정 요청 받음 | 지휘자가 보고서의 안마다 추천을 붙여 사람에게 원문과 함께 물음. 사람이 예라고 한 안만 줄 단위로 반영(`decide.py ... --by 사용자`), 아니오는 거절 보관(지휘자 혼자 정해도 됨, 근거가 늘면 그 안만 다시 물음) | `reports/<날짜>.md`, `tools/decide.py` |

안의 대상은 규칙 파일(홈 안의 `CLAUDE.md` · `~/.claude/docs/*.md`)뿐이고, 다른 파일을 고치자는 안은 밤에 버립니다(그 안을 낸 지침 기억은 다음 밤 한 번 더 봄). 이름 · 메일 주소 · 전화번호는 보고서에 넣기 전에 가립니다.

헤드리스 호출은 `claude -p --setting-sources "" --tools "" --system-prompt …` 로 규칙 파일 · 훅 · 도구 없이 돌고, 대화는 데이터로만 다루라는 지시와 긴 줄표 금지를 지시문에 넣습니다. 저장 전에 긴 줄표 · 엔 대시를 걸러 냅니다. 작업 위치는 `state/work`(그 폴더의 기록은 훑지 않음).

## 명령

```
python3 -I tools/nightly.py --plan                    볼 메시지 수만(모델 안 부름)
python3 -I tools/nightly.py --dry --date 2026-11-20   상태를 바꾸지 않는 시험 실행
python3 -I tools/nightly.py --max-weight 3000000      하룻밤 가중 상한(usage-watch 식)
python3 -I tools/decide.py --list                     답 없는 안
python3 -I tools/decide.py 2026-11-20 P1 yes
python3 -I tools/decide.py 2026-11-20 P2 no "사유"
```

같은 안에 두 번 답하면 마지막 답만 따릅니다(앞 답과 다르면 경고를 찍고 `overrides` 칸에 앞 답을 남김, `--list` 끝과 밤 보고 "경고" 절에 보임).
최상위 `CLAUDE.md` 가 상한(100줄 · 6천 자, 전역 `docs/rules-guide.md`)을 넘었으면 사용자가 늘 지킬 지침을 직접 말한 경우가 아닌 줄더함 안과 글자를 늘리는 줄고침 안(줄일 줄을 셈)은 내지 않고 교훈을 관찰함으로 보냅니다(글자를 늘리지 않는 합치기 · 훅으로 안으로 다시 나오게). 지침이면 줄일 줄과 함께 냅니다.

## 상태 파일 (`state/`, git 밖)

| 파일 | 꼴 |
|---|---|
| `inbox.jsonl` | `{"ts", "sid", "proj", "offset"(기록 파일 바이트 위치), "fam"(걸린 갈래), "len"}` |
| `done-ids.txt` | 판정을 마친 메시지 위치(`<세션 앞 8자>:<줄>`). 상한에 걸려 못 본 것은 다음 밤에 |
| `observe.jsonl` | 관찰함: 한 번 나온 교훈 `{"lesson", "ids", "first_day", "count"}`. 또 나오면 안으로 올림 |
| `rejected.jsonl` | 거절 보관 `{"day", "pid", "key", "file", "line", "action", "old", "new", "reason", "at", "by"}`. 같은 열쇠 · 같은 파일에서 닮은 안은 새로 내지 않고 그 안에 근거로 더함(근거가 늘면 그 안만 다시 물음). 다시 물어 예로 바뀐 안은 거절로 다루지 않음 |
| `decisions.jsonl` | 모든 답 기록. `by` 칸에 누가 정했는지(기본 지휘자, `--by 사용자`) |
| `memory-seen.txt` | 이미 검토한 처리 표시 없는 지침 기억의 내용 열쇠(하룻밤 12개씩, 최근 것부터) |
| `memory-retry.txt` | 안이 규칙 파일 밖을 가리켜 버려진 기억(다음 밤 한 번 더 보고, 또 버려지면 본 것으로) |
| `nightly/<날짜>.json` | 기계용 결과(확정 정정 · 원인 · 안). 30일 뒤 `run.sh` 가 인용 든 칸을 빼고 안만 남김(오래된 거절 안을 다시 정할 때 `decide.py` 가 읽음, `reports/` 는 지움) |
| `board-line.txt` | 알림판에 올릴 한 줄(위험 줄만, 위험 없는 밤은 빈 줄). 저녁 일괄이 실패하거나 지휘자 탭에 못 보내면 `run.sh` 가 `[알림판] 위험` 줄로 덮어씀 |
| `ask-line.txt` | 지휘자 탭에 보낼 `[결정 요청]` 한 줄(안이 없으면 빈 줄). 지휘자 탭은 `~/.claude/conductor-project` 첫 줄의 폴더에서 연 Claude 탭 |
| `board-pending.txt` | 알림 탭(이름이 "알림" 으로 끝나는 Orca 탭)으로 못 보낸 줄(탭 없음 · 창 열림 · 치다 만 글). 맥 알림을 띄우고 다음 밤에 먼저 보냄. 알림 탭을 안 만들었으면 지휘자가 하루 첫 대화에서 `board-line.txt` 를 봄. 지휘자 탭 몫은 `board-pending-지휘자.txt` |
| `board-send.log` | 보낸 줄 · 못 보낸 이유 |
| `usage.jsonl` | 호출마다 단계 · 모델 · 가중 · 시간 |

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

- 필요한 것: 파이썬 3.9 이상(`py -3` 또는 `python`, 스토어 가짜는 뺌), 로그인한 Claude Code(`claude.exe`). 알림판 보내기는 Orca CLI 를 PATH 의 `orca.exe` → 공식 설치본 `%LOCALAPPDATA%\Programs\orca\resources\bin\orca.exe` 순서로 찾음(같은 폴더 `orca.cmd` 는 orchestration send/reply 를 거부해서 안 씀). 없으면 `state/board-pending*.txt` 에 남김.
- 못 보낸 화면 알림은 BurntToast 모듈이 있으면 그것으로, 없으면 Windows PowerShell 5.1 의 기본 토스트(WinRT)로 띄우고, 둘 다 안 되면 기록만 남김.
- 대화 기록은 `~/.claude/projects` 와 Orca 에 더한 Claude 계정 프로필(`%APPDATA%\orca\claude-profiles\<id>\home\projects`)을 같이 읽음(이어 둔 폴더는 한 번만). 키트에서 따로 두기로 고른 프로필(`~/.claude/state/profile-links-skip.txt` 에 id 가 있는 것)은 읽지 않음. 보고서에 읽은 계정 폴더 수 · 건너뛴 프로필(id 앞 8자)이 나옴.
- 기록 훅은 윈도우에 걸지 않음(node 가 없을 수 있음). 보고서에 「기록 훅 받은편지: 없음(윈도우, 판정에는 영향 없음)」으로 나옴.
- 윈도우 공용 함수는 `win/wincommon.ps1`(작업 스케줄러 · 잠금 · 알림 등 공용 틀의 복사본).
- 시험: 작성자 쪽에서 GitHub Actions windows-latest(Windows PowerShell 5.1 · PowerShell 7)로 설치 · 가짜 claude 로 한 바퀴 · 지우기를 통과함(UTF-8 모드를 끈 판 · cp949 흉내 판도). 시험 파일은 키트에 넣지 않음.
