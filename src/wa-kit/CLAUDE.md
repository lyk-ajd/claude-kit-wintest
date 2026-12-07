# 업무 비서 (속 이름 voice-archive)

폰으로 녹음한 메모 · 회의를 이 맥이 받아서 받아쓰고, 화자를 나누고, 회의록 · 할 일 · 아침 브리핑 · 사람/프로젝트 기록으로 쌓는 업무 관리 도구.
지휘자 전달 키트에서 시작했다. 이 맥은 **녹음만** 쓴다(통화 녹음 · 통화 뒤 팝업 없음). 아래 "작성자 기본값"은 이 맥에서 정한 값으로 `PROGRESS.md` 에 적고 바꾼다.

## 문서 지도

| 문서 | 언제 읽나 |
|---|---|
| `PROGRESS.md` | 세션을 시작할 때 맨 먼저: 지금 상태, 다음 할 일, 이 맥에서 정한 값 |
| `README.md` | 무엇을 왜 하는지, 흐름 · 파일 · 시험 · 설치를 볼 때. 받아쓰기 엔진을 바꿀 때는 그 안 "받아쓰기 엔진 바꾸기" |
| `PHONE.md` | 폰 · 맥 처음 한 번 설정을 안내하거나 고칠 때(녹음만 판) |
| `DESIGN.md` | 처음 설계 기록을 볼 때(통화 포함 옛 판, 지금 방식과 다른 곳이 있다) |
| `app/README.md` | 맥 앱(할 일 · 기록 · 물어보기 화면)을 고칠 때 |
| `tools/doc-ds/README.md` | 회의록 HTML · 문서 DS 모양을 바꿀 때(같이 고칠 곳 · 확인 순서) |
| `kb-template/CLAUDE.md` | 지식 저장소 `~/VoiceArchive` 의 구조 · 규칙(그 저장소에 까는 틀)을 볼 때 |

## 늘 지킬 지침
- **로컬 git 만** 쓴다. 원격을 붙이거나 push 하지 않는다(음성 · 업무 기록이 맥 밖으로 나가지 않게). 지식 저장소 `~/VoiceArchive` 도 같다.
- 이 폴더(main)에서 바로 작업하고 고친 것은 바로 커밋한다.
- 눈에 보이는 이름은 **업무 비서**: Orca 프로젝트, 맥 앱 이름, Claude 데스크톱 연결 이름.
- **속 이름은 그대로 둔다**: 설치 폴더 `~/Agents/voice-archive`, launchd `com.user.agents.voice-archive.*`, 기록 저장소 `~/VoiceArchive`, 파이썬 패키지 · 명령 `va`, 환경 변수 `VA_*`. 바꾸면 예약 실행 · 경로가 깨진다.
- Claude 는 판단만, 쓰기 · 삭제는 도구 스크립트가 한다. 헤드리스 `claude -p` 의 권한은 최소로.
- 헤드리스 `claude -p` 는 `--setting-sources project` 로 격리돼 전역 훅이 안 닿는다 → 지시문에 긴 줄표 금지를 넣고 저장 전에 `core.nodash` 로 거른다.
- 모델 · 노력은 `~/VoiceArchive/settings.json` 의 `claude_model` · `claude_effort` · `minutes_model` 이 정한다. 사람이 정한 값을 세션이 스스로 낮추거나 올리지 않는다. 토큰은 지시문 · 캐시로 줄인다.
- 사람에게 안내할 때는 한 번에 한 단계, 짧게.
- 예약 실행 결과 · 처리 기록 · 앱 상태를 볼 때는 묻는 것만 답하지 말고 기록에서 낭비 · 오판 · 버그를 먼저 찾아 "문제 → 바꿀 점 → 근거(날짜 · 숫자)"로 제안한다. 근거 없는 일반론은 제안하지 않는다.
- 녹음 파일 · 회의록 · 사람 페이지는 이 맥의 개인 기록이다. 다른 곳에 붙여 넣거나 올리지 않는다.

## 구성 · 실행
- 운영본은 설치 폴더 `~/Agents/voice-archive` 다. 예약 실행 5개(process 1분 · nightly 02:00 · morning 08:30 · weekly 월 08:00 · app 로그인 때), 맥 앱, Claude 데스크톱 연결(`tools/mcp_server.py`)이 모두 그 폴더를 본다. 이 저장소를 고쳐도 설치하기 전에는 운영이 바뀌지 않는다.
- 설치 · 재설치는 이 프로젝트 세션이 사람이 정한 뒤 한다: `zsh install.sh -n`(미리 보기) → `zsh install.sh`. 녹음 처리 중이면 스스로 멈춘다(`state/lock`). 맥 앱을 안 쓰면 `~/Agents/voice-archive/state/no-app` 을 두고 설치한다.
- 설치본에는 `CLAUDE.md` · `.claude/` · `install.sh` · 윈도우 파일(`install.ps1` · `run.ps1` · `win/`) · `test/` 를 복사하지 않는다(헤드리스 claude 가 `state/llm` 에서 돌며 위 폴더의 `CLAUDE.md` 를 읽지 않게).
- 시험은 `zsh run.sh --dry`, 회귀는 `zsh run.sh regress`. 실제 삭제 · launchd 변경은 사람이 정한 뒤에만.
- 받아쓰기 엔진: 짧은 메모 whisper, 회의(1분 넘고 둘째 화자가 있는 녹음) `long_engine`. 등록표 `tools/va/asr.py`, 바꾸는 법은 README "받아쓰기 엔진 바꾸기". 엔진을 코드 곳곳에 박지 말고 등록표 · 일꾼 함수로만 넣는다.

## 작성자 기본값 (이 맥에 맞는지 확인하고 PROGRESS.md 에 정한 값을 적는다)
| 무엇 | 작성자 기본값 | 이 맥에서 볼 것 |
|---|---|---|
| 회의 엔진 `long_engine` | `vibevoice`(모델 약 9GB, 20분 조각마다 메모리 25~34GB) | 메모리 48GB 미만이면 `whisper` |
| 정리 · 물어보기 `claude_model` · `claude_effort` | `claude-opus-5-5` · `xhigh` | 요금제 사용량 |
| 회의록 `minutes_model` | `claude-opus-5-5` | 같음 |
| 회의록 양식 `minutes_layout` | `B`(결론 먼저) | 취향 |
| 업무 흐름 `flows` · 임베딩 `flow_emb` | 둘 다 켬(임베딩은 `run.sh flow-setup` 으로 약 3GB 받아야 쓰임) | 디스크 |
| 업무 영역 사전 | 초안 7개(`~/VoiceArchive/taxonomy.yaml` 의 `areas`) | 이 사람의 일 |
| 폰 | 갤럭시 + FolderSync 하나 | 다른 안드로이드면 메뉴 이름 |
