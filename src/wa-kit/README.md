# 업무 비서 (속 이름 voice-archive)

폰(갤럭시)으로 녹음한 메모·회의를 맥이 자동으로 받아 **받아쓰고 · 화자를 나누고 · 업무 지식으로 쌓고 · 내 할 일을 관리**한다.
사용자가 하는 일은 녹음 시작·종료뿐. 처음 설정은 [PHONE.md](PHONE.md), 처음 설계 기록은 [DESIGN.md](DESIGN.md).
코드는 통화 녹음(`voice-inbox/call`)도 처리할 수 있지만 이 판은 **녹음만** 쓰도록 폰을 설정한다(통화 자동 녹음 · 통화 뒤 팝업 없음).

## 흐름
```
폰 녹음 → FolderSync → 개인 드라이브 voice-inbox/memo
  → (1분마다) tools/fetch.sh: rclone move (받고 확인 후 드라이브에서 영구 삭제)
  (아이폰은 음성 메모 → iCloud → 맥 → (1분마다) bin/voice-archive-vmcopy 가 새 녹음만 state/vm-stage 로 복사 → tools/fetch-voicememos.sh 가 inbox/memo 로, 원본은 그대로)
  → ffmpeg 16kHz → whisper.cpp turbo + Silero VAD (단어 시각) → sherpa-onnx 화자 구분 (스테레오 통화는 채널)
  → 회의 · 통화(여러 사람, 1분 이상)면 long_engine(기본 VibeVoice-ASR)으로 받아쓰기 + 화자 구분을 다시 (20분씩, 실패하면 whisper 결과)
    말소리 없는 60초 넘는 구간(whisper 단어 · Silero VAD · pyannote 셋 다 말 없음)은 엔진에 넣지 않고, 결과 시각은 원래 녹음 기준으로 되돌림(원본 녹음은 그대로)
  → 목소리 지문으로 "나"·아는 사람 표시 → Claude(Opus · 노력 xhigh, 도구 없음): 분류·요약·결정·할 일·합치기 판정 JSON → 1분 넘으면 회의록(유형별 양식, prompts/minutes.md)
  → 업무 흐름(tools/va/flow.py): 새 기록의 조각(결정 · 할 일 · 사실 · 아이디어 · 미결)을 여러 회의에 걸친 일 단위 흐름에 넣기
     (기록 1건에 Claude 1번, 기계는 한국어 임베딩으로 후보만) → 밤 정리에서 그날 바뀐 흐름 · 보류를 다시 보기(볶기, Claude 1번)
  → ~/VoiceArchive: 기록 문서 · 엔티티 페이지 · 흐름 페이지(flows/) · 모아 보기 · 인덱스 · todo/todo.md → git commit → 맥 알림
```

### 업무 흐름
- **판단은 Claude**(`claude_model` · `claude_effort`, 지금 Opus 5.5 xhigh): 어느 흐름에 넣을지, 새 흐름 · 보류 · 흐름 아님, 바뀐 결정, 지금 상태. 지시문 `prompts/flow_assign.md` · `prompts/flow_roast.md`.
- **기계는 후보만**: `dragonkue/BGE-m3-ko` 임베딩(전용 venv `~/Agents/voice-archive/engines/st`, 모델 `models/bge-m3-ko`, `run.sh flow-setup`). 시험에서 기계 1순위가 Claude 와 같은 경우 49%, 8순위 안 99% → 진행 중 흐름이 60개를 넘으면 조각마다 기계 후보 8개 + 최근 흐름 15개만 자세히 주고 나머지는 이름만(토큰 줄이기). 임베딩이 없거나 실패해도 흐름은 돈다(후보 없이).
- **언제 도나**: 녹음 처리 끝(새 기록마다 넣기, 실패해도 녹음 처리는 그대로) · 밤 02:00(못 넣은 기록 보충 → 볶기: 합치기 · 나누기 · 옮기기 · 보류 풀기 · 상태 · 끝남 · 공유용 이름). 볶기는 바뀐 흐름이나 새 보류가 없으면 건너뛴다.
- **저장**: `~/VoiceArchive/.va/flows.json`(흐름 · 조각 자리 · 넣은 기록), 사람용 `flows/<이름>.md` · `views/흐름.md`, 인덱스 표 `flows` · `flow_members`. 바뀐 결정은 `fragments.json` 의 `superseded_by`(views/결정.md 의 줄 긋기와 같은 곳).
- **민감**: 흐름 페이지는 민감 조각을 "(민감)"으로 표시해 함께 둔다(개인 저장소). `views/흐름.md` · 데스크톱 `get_flow(public=true)` 는 민감 내용을 뺀다(민감 기록만 나온 흐름은 이름만, 섞인 흐름은 Claude 가 쓴 공유용 이름 · 설명 · 상태).
- **손으로**: `run.sh flow-catchup` · `flow-roast` · `flow-render` · `flow-seed <result.json>`(시험 결과로 처음 깔기, 보통 안 씀) · `flow-setup`. 끄기: 설정 `flows: false`(흐름 전체) · `flow_emb: false`(기계 후보만).
- 시간 · 양(11-08 실측): 넣기 기록 1건 15~51초, 볶기 77초. 넣기 지시문은 흐름 29개 기준 약 2만 5천 자(그중 4할이 상태 문장, 볶기가 200자 안쪽으로 다시 씀).
- 지금 상태 글: 200자 목표, 300자(`flow.STATE_MAX`)를 넘으면 넣기 · 볶기 뒤에 그 글만 따로 보내 줄인다(`flow.shorten`, 넘을 때만 Claude 1번 더). 손으로는 `run.sh flow-shorten`.

## 파일
| 파일 | 하는 일 |
|---|---|
| `run.sh` | 진입점: `process`(1분) · `nightly`(02:00) · `morning`(08:30) · `weekly`(월 08:00) · `demo` · `eval` · `regress` · `--dry` · `flow-*` |
| `tools/setup.sh` | brew(ffmpeg·whisper-cpp·rclone) · venv(파이썬 3.14 + sherpa-onnx) · 모델 4.8GB → `~/Agents/voice-archive/{venv,models}` · 회의 엔진 전용 venv(`engines/`) + 모델 약 9GB (다시 실행해도 안전) |
| `tools/fetch.sh` | 드라이브 → `~/VoiceArchive/inbox/` (`-n` 미리보기) |
| `install.ps1` · `run.ps1` · `win/` | 윈도우판: 설치 · 실행 · 준비(`win/setup.ps1`) · 알림 · 설정. 쓰는 법 · 엔진 근거 · 맥 앱과 짝지은 표는 `win/README.md`. 맥 설치본에는 넣지 않는다 |
| `tools/va_win.py` · `tools/va/web.py` · `web.html` | 윈도우에서 쓰는 실행 앞단(잠금 · 드라이브 받기 · 예약 작업)과 브라우저 화면(맥 앱 자리). 파이프라인(`tools/va`)은 맥과 같은 코드라, 맥에서만 되는 것은 `core.IS_WIN` 으로 가른다 |
| `test/` | 윈도우 시험(본보기 녹음은 키트에 넣지 않아 받은 PC 에서는 돌지 않는다) |
| `lib/vm-copy.c` | 아이폰: 음성 메모 폴더(iCloud 로 맥에 온 것) → `state/vm-stage` 복사만 하는 전용 실행 파일 `bin/voice-archive-vmcopy` 의 소스. 전체 디스크 접근 권한은 이것에만 준다. 다른 프로그램을 실행하지 않고 인자 · 환경 변수를 읽지 않으며, 쓰는 길의 바로가기 · 걸린 파일은 거부. `install.sh` 가 hardened runtime(`codesign -o runtime`)으로 서명해 코드 끼워 넣기를 막는다(소스나 서명 방식이 바뀔 때만 다시 만듦, 그때 권한을 다시 줘야 함, `--uninstall` 은 이 파일을 지움). 처음 복사는 설치 시각(`state/vm-since`) 전 녹음을 본 것으로만 적고(`state/vm-copied.txt`), 목록 DB 로 최근 삭제됨을 거르고 녹음 시각을 `.when-` 옆 파일에 적는다. 상태 한 줄 `state/vm-status`(`ok` · `baseline` · `noperm` · `nodir`, DB 를 못 읽으면 `nodb`). `state/iphone` 이 있을 때만 `install.sh` 가 만들고 `voicememo` 예약(1분)을 단다 |
| `tools/fetch-voicememos.sh` | 아이폰: `state/vm-stage` → `~/VoiceArchive/inbox/memo`(`.qta` 는 m4a 로, `start_after` 12시간 앞보다 오래된 것은 버림, 소리를 못 읽으면 다섯 번 뒤 `state/vm-bad` 로 빼고 `state/vm-recopy` 표시를 남겨 원본이 바뀌면 다시 복사, `-n` 미리보기). `run.sh process` 안에서 권한 없이 돈다 |
| `tools/va/core.py` | 변환 · 받아쓰기 · 화자 구분(+ 몇 초짜리 조각 화자를 비슷한 주요 화자에 합치기) · 단어↔화자 맞추기 · 설정(`DEFAULTS`·`BOUNDS`) |
| `tools/va/asr.py` · `engine_worker.py` | **받아쓰기 엔진 등록표**와 실행. 회의 · 통화 엔진(`long_engine`)을 전용 venv 에서 20분씩 돌리고, 조각 사이 화자를 목소리 지문으로 잇고(다시 돌린 뒷부분은 화자 번호가 새로 붙어 다른 조각처럼 다룸), 이은 뒤에도 몇 초뿐인 화자는 목소리가 같을 때만 합치고 아니면 '?'(`asr.settle_small`), 되풀이를 보면 멈추고 뒤만 다시. 아래 "받아쓰기 엔진 바꾸기" |
| `tools/va/kb.py` | 지식 저장소: 엔티티·별칭(받아쓰기 오기 `mishear` 는 이름 맞추기에만, 힌트에는 안 넣음) · 후보 자동 편입 · 목소리 지문(나·묶음·소급) · 기록 문서 · 모아 보기 · sqlite 인덱스 · git |
| `tools/va/todo.py` | 내 할 일: 사용자 수정 우선 · 합치기 · 자동 완료 · 우선순위 · 아침 리포트 |
| `tools/va/main.py` | 처리 순서 · 밤 정리 · 주간 자기 점검(7.7) · 회귀 시험 · 데모. 주간 점검은 목소리 기준(voice_match)을 안전 범위 0.75~0.85 밖으로 바꾸지 않고 제안만 남김(`core.BOUNDS`, 11-28) |
| `tools/va/evaluate.py` | 합성 시험 묶음(맥 `say` 한국어 9목소리) · 채점 · 모델 고르기 · 실제 통화 재채점 |
| `tools/va/minutes.py` | 회의록 양식 A·B·C·D: Claude 가 뽑은 구조(안건·결정·할 일·이슈)를 마크다운·공유용 HTML 로 그림. `va relayout`(양식 바꾸기)·`va share <id>`(공유 파일)·`va reminutes <id…>`(회의록만 다시) |
| `tools/va/flow.py` · `emb_worker.py` | **업무 흐름**: 조각을 여러 회의에 걸친 일 단위로 넣기(assign) · 보충(catchup) · 볶기(roast) · 페이지(render). 임베딩 일꾼은 전용 venv 에서 따로 |
| `tools/mcp_server.py` | **Claude 데스크톱 앱 연결(MCP, 읽기 전용)**: search · get_record · recent_records · my_todos · get_entity · list_entities · views · list_flows · get_flow. 지식은 맥에, 물을 때 필요한 부분만 대화로. 표준 라이브러리만 |
| `prompts/*.md` | Claude 지시문 (기록 정리 · 밤 정리 · 주간 점검 · 흐름 넣기 · 흐름 볶기) |
| `kb-template/CLAUDE.md` | `~/VoiceArchive/CLAUDE.md` 원본 (업무 논의 세션 안내) |
| `launchd/*.plist` | 예약 4개(처리 1분 · 밤 · 아침 · 주간) + 맥 앱(로그인하면 메뉴 막대). **rclone 원격(`gdrive`)이 없으면 처리는 아무것도 안 하고 끝난다**(아이폰 `state/iphone` 이면 드라이브를 보지 않고 음성 메모 받는 칸을 본다) |
| `app/` | **맥 앱 "업무 비서"**: 할 일 · 기록(검색 · 그 시각부터 재생 · 화자 이름 고치기 · 들어간 흐름 칩) · 흐름 · 물어보기 · 메뉴 막대. 요구사항·쓰기 규칙은 [app/README.md](app/README.md) |

## 받아쓰기 엔진 바꾸기
지금: 짧은 메모 = whisper turbo(짧은 조각 오류 13, 8종 중 최저), 회의 · 통화 = VibeVoice-ASR 9B 8bit(화자 섞임 0줄, 긴 녹음 오류 27 vs whisper 35). 근거는 작성자 맥의 2026-11-06 8종 비교(48GB 맥, VibeVoice 는 20분 조각마다 메모리 25~34GB).
```
python -m va engines                         # 등록된 엔진 · 설치 상태 · 지금 long_engine (tools/ 에서)
~/VoiceArchive/settings.json 에 "long_engine": "whisper"     # 되돌리기 (예전 방식)
```
새 엔진(또는 좋아진 whisper)이 나오면:
1. `tools/va/asr.py` 의 `ENGINES` 에 한 항목(모델 저장소 · 자르는 길이 · 전용 환경), 필요하면 `ENVS` 에 환경 하나
2. `tools/va/engine_worker.py` 의 `ADAPTERS` 에 함수 하나(소리 → `[{s, e, spk, t}]`). 되풀이 멈춤 · 뒤만 다시 · 못 한 구간 whisper 로 메우기는 공통이라 따로 안 짠다
3. `python -m va engine-setup <이름>` → `python -m va engine-try <이름> <작업 폴더> [시작초 길이초]` 로 실제 녹음 시험(결과 `state/bench/`). 처리 끝난 녹음은 작업 폴더 wav 를 지우므로 `engine-try` 가 mono.wav 를 원본에서 다시 만든다. `.keep` 을 둔 작업 폴더는 지우지 않는다
4. 지금 엔진 결과와 나란히 놓고 비교 → 나으면 settings 의 `long_engine` 을 새 이름으로 → `python -m va reprocess` 로 지난 기록 다시

말소리 없는 구간 건너뛰기(11-13, `asr.heard` · `asr.quiet`): 엔진에 넣기 전에 세 감지기 모두 말이 없다고 한 60초 넘는 구간을 빼고 이어 붙여 넣는다. 말소리 앞뒤 5초는 늘 남긴다. 어느 엔진이든 공통이라 새 엔진도 따로 할 것 없음. run.log 에 "말소리 없는 구간 N곳 M초는 넣지 않음", 기록의 `models.long.skipped`. `engine-try` 는 엔진끼리 같은 소리로 비교하려고 빼지 않는다.
```
~/VoiceArchive/settings.json 에 "long_skip_sec": 0     # 끄기 (기준: long_skip_sec 60 · long_skip_pad 5 · long_skip_vad 0.2)
```

## 시험
```
zsh run.sh demo            # 합성 녹음 5건을 state/dry-kb 에서 처음부터 끝까지 (Claude 5번 호출)
zsh run.sh process --dry   # 드라이브는 미리보기만, 결과는 state/dry-kb
zsh run.sh eval            # 합성 묶음 채점 → state/eval/report.md
zsh run.sh regress         # 회귀 시험 (합성 화자 정확도 + 처음 실제 기록 5건 받아쓰기 차이 + 목소리 기준: 목소리 아닌 근거로 확정된 남이 기준 이상으로 붙는 쌍 0)
zsh run.sh demote-voice '<기준을 내린 시각 YYYY-MM-DD HH:MM>' [-n]   # 목소리로만 '확정' 된 화자 중 지금 기준 아래 것을 '추정' 으로(기준을 낮췄다 되돌린 뒤 한 번 씀). 내린 화자는 묶음에서 빼고 묶음 중심 · 내 지문을 다시 만듦. voices/ 는 state/backup 에, 기록은 저장소 커밋 하나로 되돌림
zsh run.sh bg reprocess <기록 id…>   # 처리 방식이 바뀐 뒤 원본 음성으로 다시 정리 (화자 이름을 고친 기록은 건너뜀). 제목이 바뀌어도 기록 id 는 그대로, 지난 정리의 후보 근거 · 목소리 추정은 떼고 다시 셈. bg 는 세션 밖으로 떼어 돌림
zsh run.sh fix-name <오기> <바른 이름>   # 받아쓰기가 사람 · 직함을 잘못 적은 이름 바로잡기(예: `홍길덩 홍길동`, 내 이름 · 직함을 잘못 적었으면 바른 이름 자리에 `나`). 엔티티 이름 바꾸기 또는 오기(mishear)로 묶기, 지난 기록 글 · 화자 · 할 일 · 흐름까지. 받아쓰기 원문 · 따옴표 인용 · 기록 id 는 그대로
zsh run.sh fix-name <오기> <바른 낱말> --only <기록 id> --type topic   # 그 기록과 거기서 나온 흐름 · 할 일만 바꾸기. --type 은 바른 이름을 새로 만들 때 종류(사람이 아니면 topic 등)
zsh run.sh rename-record <옛 id> <새 id>   # 기록 id 바꾸기(같은 날짜 · 시각만): 기록 · 음성 · 목소리 지문 파일 이름과 리포트 · 할 일 · 흐름 · 후보 · 페이지 속 참조를 같이
zsh run.sh relink-stale   # 다시 정리로 없어진 옛 id 를 가리키는 참조를 같은 시각의 지금 기록으로 잇기(다시 정리하면 기록 id 가 바뀌던 옛 판에서 쌓인 것). 같은 녹음이 두 번 세어진 후보 근거 · 목소리 추정도 한 건으로
zsh run.sh demote-double <저장소 판>   # 그 판 때 근거 2건이었는데 같은 녹음이 두 번 세어진 것이라 지금 1건인 사전 항목(엔티티 · 별칭)을 후보 대기로 되돌리기. 지금 기록 2건 이상에 이어졌거나 다른 길(화자 확정 등)로 들어온 것은 둠
zsh run.sh clean-work -n   # 작업 폴더(state/work) 변환 wav 정리 미리 보기, -n 을 빼면 지움. 기록이 있고(처리 성공) 원본이 같은 길이로 있는 녹음의 mono · stereo · 긴 엔진 조각 wav 만. 받은편지함 · 다시 할 목록 · 처리 중 죽은 목록에 있는 녹음, 기록이 없거나 짝을 못 정한 녹음(작업 폴더 이름이 초까지 같은 기록만, 이름에 시각이 없으면 분 열쇠로 하나일 때만), 분석 파일 없음, 긴 엔진이 실패해 whisper 로 대신한 녹음(다시 정리 대상), .keep 이 있는 폴더는 남김. --days 14 는 14일 넘게 손 안 댄 폴더만(밤 정리가 이것으로 돎)
zsh run.sh clean-work-test   # 위 정리 시험(임시 폴더). regress 에도 들어 있음
zsh run.sh restore-wav <작업 폴더…>   # 지운 mono.wav 를 원본에서 다시 만들기(짝이 정확하고 원본 길이가 같을 때만). engine-try 는 저절로
```
- 긴 재처리(회의 1건에 45분 넘게)는 `run.sh bg` 로 돌린다. Claude 세션의 백그라운드 명령은 세션이 닫히면(계정 전환 등) 함께 죽는다(11-11).
- 처리가 중간에 죽어도 1분 주기 처리가 스스로 잇는다: 잠금 안 pid 의 실행도 va 파이썬도 없으면 잠금을 바로 풀고(`run.sh` · `install.sh`, run.log 에 "남은 잠금 풂"), 처리 표시(`seen.json`)만 있고 기록 · `inbox/empty` · `inbox/failed` 에 없는 녹음은 중복으로 비키지 않고 다시 처리한다(run.log 에 "시작 표시만 있고 기록이 없음"). 같은 녹음을 처리하다 프로그램이 통째로 3번 죽으면(파이썬이 못 잡는 C++ 종료 등) `inbox/failed/` 로 빼고 다음 녹음으로 넘어간다(`main.CRASH_MAX`, 횟수 `state/crash.json`, 11-27: 녹음 하나가 1분마다 2,593번 죽어 뒤 녹음 9개가 이틀 넘게 멈췄음).

## 설치 (이 저장소에서)
```
# (선택) 메모리가 48GB 보다 적으면 setup.sh 전에 회의 엔진을 whisper 로 정해 약 9GB 받기를 건너뛴다
mkdir -p ~/VoiceArchive && [ -e ~/VoiceArchive/settings.json ] || echo '{"long_engine": "whisper"}' > ~/VoiceArchive/settings.json
zsh tools/setup.sh   # 이미 깔려 있으면 건너뜀
zsh install.sh -n    # 설치본과 달라지는 파일 미리 보기
zsh install.sh       # ~/Agents/voice-archive 로 복사, launchd 예약 등록
```
맥 앱을 쓰지 않으려면 설치 전에 `mkdir -p ~/Agents/voice-archive/state && touch ~/Agents/voice-archive/state/no-app` (다시 설치해도 앱 예약을 건너뜀).
설치 뒤 처음 실제 통화를 처리할 때 합성 채점 자료가 없으면 한 번 자동으로 만든다(약 3분, Claude 안 씀).

## 지키는 것
- 음성·지식은 이 맥 밖으로 나가지 않는다(`~/VoiceArchive` 원격 없음, `audio/`·`voices/` 는 git 밖). 드라이브는 통로라 받자마자 지운다.
- Claude 는 텍스트를 받아 JSON 만 돌려준다. 쓰기·삭제는 도구가 한다. 실패한 녹음은 `inbox/failed/` 에 로그와 남고 다시 처리하지 않는다. 단 인터넷 끊김 · 연결 오류 · Claude 서버 5xx · 과부하 · 사용량 한도 같은 잠깐 실패는 failed 로 보내지 않는다: Claude 호출 안에서 30 · 90 · 180초 기다리며 다시 → 그래도 안 되면 받은편지함에 둔 채 2 · 5 · 10 · 20 · 40 · 60분 간격으로 다시(받아쓰기 · 화자 구분은 재사용, 상태 `state/retry.json`) → 10번째면 failed. 인터넷(이름 풀이)이 끊겨 있으면 처리를 시작하지 않고 미룬다.
- 남이 보내 준 녹음처럼 드라이브를 거치지 않는 파일은 `~/VoiceArchive/inbox/{memo,call,meeting}/` 에 넣으면 1분 안에 같은 과정으로 처리된다(회의는 `meeting`, 긴 회의 엔진이 붙는다). 녹음 시각은 파일 이름의 `YYMMDD_HHMMSS`, 없으면 파일 수정 시각. **늦게 받은 녹음**(그 뒤 시각의 기록이 이미 있음)은 그 시각 자리에 들어간다: Claude 에게는 그 전에 있던 할 일 · 미결 · 결정만 주고, 나중에 생긴 할 일 · 조각을 옛 녹음으로 끝냄 · 풀림 · 뒤집힘 처리하지 않으며(`main.late_guard`), 뒤에 생긴 내 할 일은 "같은 일이면 잇기만" 용으로 따로 보여 주고(숨기면 같은 일이 새 할 일로 또 생긴다), 이어지면 근거만 보탠다(문구 · 기한은 나중 것 유지). 흐름에서는 나중 결정이 옛 결정을 바꾼 것으로 표시할 수 있다. 정리만 다시 하려면 `run.sh reprocess <기록 id> --keep-asr`(받아쓰기 · 화자 구분은 지난번 것을 씀).
- Claude 계정: 공용 도구 `~/.claude/tools/claude-home` 이 있으면 부를 때마다 Orca 에서 지금 고른 계정을 따른다(11-09, 처리 `llm.py` · 앱 `ClaudeAccount.swift`). 개인 기본 계정이면 `CLAUDE_CONFIG_DIR` 를 비운다(~/.claude 를 넣으면 로그인이 풀린 것처럼 됨). 도구가 없으면(Orca 계정을 하나만 쓰는 맥) 예전처럼 물려받은 환경 그대로, 기본 `~/.claude` 계정으로 돈다.
- 사용자 수정(`todo.md` 체크·문구·기한, 기록 머리말 `speakers:`)이 항상 우선한다. 스스로 바꾼 것은 모두 git 이력에 남아 되돌릴 수 있다.
