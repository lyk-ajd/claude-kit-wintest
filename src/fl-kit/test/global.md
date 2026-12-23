# 갈래 A-1: 전역 층(`~/.claude`) 설치 명세

이 문서는 받는 맥의 지휘자 세션(Claude)이 읽고 그대로 따른다. 키트는 `~/conductor-kit/` 에 풀려 있고, 이 갈래의 파일은 `~/conductor-kit/global/` 에 있다.

| 키트 파일 | 들어갈 곳 | 하는 일 |
|---|---|---|
| `global/CLAUDE.md.template` | `~/.claude/CLAUDE.md` | 모든 세션이 늘 따르는 규칙(자리표시를 채워서) |
| `global/docs/*.md` (10개) | `~/.claude/docs/` | 문서 지도에서 필요할 때 읽는 하위 문서 |
| `global/hooks/*` (mjs 18개 · py 5개 · json 1개) | `~/.claude/hooks/` | 규칙을 지키게 하는 장치와 그 계산기 · 시험 · 사전 |
| `global/tools/claude-home` | `~/.claude/tools/claude-home` | Orca 에서 지금 고른 Claude 계정의 설정 폴더를 알려 주는 도구(정해진 시간에 도는 에이전트 · 업무 비서가 같은 계정으로 돌려고 부른다) |
| `global/tools/msg-copy.py` | `~/.claude/tools/msg-copy.py` | 남에게 보낼 문안을 복사 버튼 페이지로 만드는 도구 |
| `global/tools/cfg-snap.sh` | `~/.claude/tools/cfg-snap.sh` | `~/.claude` 의 규칙 · 문서 · 훅 · 도구 · 설정을 이 맥 안의 맨 저장소(`~/.local/share/claude-config.git`)에 스냅숏으로 쌓는 도구. 처음 부르면 저장소와 넣을 것 목록을 스스로 만들고, 원격은 없다. 규칙이 잘못 바뀌었을 때 되돌리는 용도 |
| `global/tools/heavy-line.py` | `~/.claude/tools/heavy-line.py` | 무거운 시험 · 빌드를 한 줄로 세워 한 번에 하나만 돌리는 도구(맥 · 윈도우). 세션 여럿이 같은 때 돌려 시간 초과로 실패하는 것을 막음(`docs/review-step.md` 가 부름) |
| `global/tools/docker-local.py` | `~/.claude/tools/docker-local.py` | Docker Desktop 의 컨테이너 포트를 이 컴퓨터(127.0.0.1 · [::1])에만 열게 하고 막혔는지 확인하는 도구(묶음 4, 맥 · 윈도우) |
| `global/tools/sc-hook-check.py` | `~/.claude/tools/sc-hook-check.py` | 슬랙 지휘 봇의 키 지킴 훅이 설정 파일마다 정한 꼴로 걸렸는지 보는 읽기 도구(슬랙 지휘 봇 묶음 4절 6번이 깜, 그 묶음을 안 깔면 안 씀) |
| `global/agents/code-reviewer.md` | `~/.claude/agents/code-reviewer.md` | 작업 끝 검토를 맡는 하위 에이전트 정의 |
| `global/settings.fragment.json` | `~/.claude/settings.json` 에 **합침** | 훅 등록 + 설정 값 |
| `global/merge-settings.py` | (설치 도구) | settings 합치기. 같은 훅은 하나만, 기본은 미리 보기 |
| `global/fill-templates.py` | (설치 도구) | 템플릿 · 문서의 자리표시 채우기. 준비 폴더에만 쓴다 |
| (키트에 없음, 만든다) | `~/.claude/conductor-project` | 지휘자 프로젝트 경로 한 줄 |

순서: 공통 준비 → 묶음 1(지휘자 설정 파일) → 묶음 2(규칙 파일 · 하위 문서) → 묶음 3(훅 · settings) → 묶음 4(도커 포트, 맥에 Docker Desktop 이 있을 때만). 결정 거리는 묶음 2 · 3 것을 처음에 모아 하나씩 묻는다(한 답에 하나, 남은 것은 이름만 보인다). 묻지 않고 정한 것은 마지막 보고에 적는다.
커넥터(Drive · Calendar · Notion · Slack)는 `parts/connectors.md`(갈래 A-3). 스킬 팩(`doc-ds` 등)은 갈래 A-2 명세(`parts/skills.md`), 지휘자 프로젝트 안의 파일(점검 스크립트 `rules-check.sh`, 지휘자 훅)은 갈래 B 명세가 맡는다. 이 갈래의 하위 문서들은 `<지휘자 프로젝트>/.claude/conductor/rules-check.sh` 를 가리키므로 갈래 B 를 함께 설치한다.

## 0. 공통 준비

```bash
KIT="$HOME/conductor-kit"
B="$HOME/conductor-kit-backup/$(cat ~/conductor-kit/.backup-stamp)"; mkdir -p "$B"
ORCA="$(command -v orca || echo /Applications/Orca.app/Contents/Resources/bin/orca)"
STAGE="$(mktemp -d)"   # 채운 템플릿을 먼저 여기 만들고 비교한 뒤 옮긴다
```
- 원본에서 지우는 것은 영구 삭제하지 않고 휴지통(`mv <것> ~/.Trash/`)으로 옮긴다.
- Orca 계정 프로필 폴더(`~/Library/Application Support/orca/claude-profiles/<id>/home/`, Orca 에서 Claude 계정을 여럿 쓸 때 생긴다)에서는 아래 이름들(결정 (차)의 26개)이 링크인지 따로인지만 본다. 내용은 열지 않는다. `.claude.json`(계정 로그인) · 인증 파일 · `remote-settings.json`(조직 관리 설정)은 열지 않는다.
- 이 세션이 어느 계정 폴더에서 도는지와 프로필마다 무엇이 링크이고 무엇이 따로인지 먼저 본다(프로필이 없으면 계정을 하나만 쓰는 맥이다. 결정 (차)와 프로필 이야기가 나오는 줄은 모두 건너뛴다):
```bash
echo "이 세션: ${CLAUDE_CONFIG_DIR:-기본 계정(~/.claude)}"
setopt null_glob 2>/dev/null || true   # zsh 에서 프로필이 없을 때 블록이 멈추지 않게(bash 에서는 아무 일도 안 한다)
for h in "$HOME"/Library/Application\ Support/orca/claude-profiles/*/home; do
  [ -d "$h" ] || continue; echo "== $h"
  for n in CLAUDE.md settings.json settings.local.json keybindings.json history.jsonl agents brand compact-notes debug-voice docs file-history go hooks paste-cache plans plugins projects qa-tools session-env shell-snapshots skills state tasks todos tools transcripts; do
    if [ -L "$h/$n" ]; then echo "  링크 $n → $(readlink "$h/$n")"; elif [ -e "$h/$n" ]; then echo "  따로 $n"; else echo "  없음 $n"; fi
  done
done
```
- Orca 가 계정을 준비할 때 하는 일: `hooks/` · `docs/` · `skills/` · `tools/` 같은 폴더는 `~/.claude` 로 링크하고, `CLAUDE.md` 는 가져오기 한 줄(`@~/.claude/CLAUDE.md`)로, `settings.json` 은 개인 쪽에서 바뀐 키만 옮겨 적고, 그 밖의 파일(`settings.local.json` · `keybindings.json`)은 통째로 복사한다. 이미 링크인 파일은 건드리지 않는다.
- 셸 블록은 bash · zsh 둘 다에서 돈다. zsh 는 맞는 파일이 없는 글롭(`*`)에서 블록 전체를 멈추므로, 프로필 글롭을 쓰는 블록은 맨 앞(또는 그 줄 앞)에 `setopt null_glob 2>/dev/null || true` 를 둔다. 블록을 고쳐 쓸 때도 이 줄을 빼지 않는다.
- 셸 변수는 명령 사이에 이어지지 않을 수 있다. 블록마다 필요한 변수(`KIT`, `B`, `CONDUCTOR` 등)를 다시 정한다.

---

## 묶음 1: 지휘자 설정 파일 `~/.claude/conductor-project`

### 1. 무엇인가
이 맥에서 여러 프로젝트를 지휘하는 프로젝트(지휘자)가 어디인지 한 줄로 적은 파일이다. 훅 `memory-to-rules.mjs` 가 "이 세션이 지휘자인가"를 이 파일로 알아보고, 하위 문서의 `<지휘자 프로젝트>` 자리에 이 경로가 들어간다.

### 2. 필요한 것
git, Orca CLI(`$ORCA`).

### 3. 현황 파악
```bash
cat ~/.claude/conductor-project 2>/dev/null                     # 이미 있나
git rev-parse --show-toplevel; git worktree list | head -1     # 지금 세션의 저장소와 main 체크아웃
"$ORCA" repo list --json | python3 -c 'import json,sys
d=json.load(sys.stdin); r=d.get("result",d); r=r.get("repos",r) if isinstance(r,dict) else r
for x in (r if isinstance(r,list) else []): print(x.get("displayName"), x.get("path"))'
grep -l "지휘자" ~/orca/projects/*/CLAUDE.md 2>/dev/null       # 지휘자 규칙이 적힌 프로젝트
grep -n "지휘자" ~/.claude/CLAUDE.md 2>/dev/null | head -5      # 옛 전역에 적힌 지휘자 경로
```
- 이 명세를 읽고 있는 세션이 지휘자 세션이다. 지금 저장소의 맨 위 폴더가 main 체크아웃(`git worktree list` 첫 줄)과 같으면 그것이 지휘자 프로젝트다.

### 4. 백업
```bash
if [ -f ~/.claude/conductor-project ]; then cp -p ~/.claude/conductor-project "$B/conductor-project"; fi
```

### 5. 결정 거리
- 묻지 않는다: 지금 세션의 main 체크아웃이 곧 지휘자 프로젝트다. 그 경로가 옛 전역 · 다른 프로젝트 `CLAUDE.md` 에 적힌 지휘자 경로와 다르거나, 지금 세션이 워크트리(linked)이면 그때만 사람에게 묻는다: "여러 프로젝트에 일을 나눠 주는 탭(지휘자)은 `<경로>` 프로젝트가 맞나요?" (추천: 지금 이 탭의 프로젝트).

### 6. 설치
```bash
ROOT="$(git worktree list --porcelain | sed -n '1s/^worktree //p')"
printf '%s\n' "$ROOT" > ~/.claude/conductor-project
CONDUCTOR="$(head -1 ~/.claude/conductor-project)"
```

### 7. 확인
`cat ~/.claude/conductor-project` 가 지휘자 프로젝트의 main 체크아웃 경로 한 줄이다. 훅이 이 파일을 쓰는지는 묶음 3 의 확인(memory-to-rules 시험)에서 본다.

### 8. 되돌리기
`cp -p "$B/conductor-project" ~/.claude/conductor-project` (백업이 없었으면 `mv ~/.claude/conductor-project ~/.Trash/`).

### 9. 사람이 할 일
없음.

---

## 묶음 2: 전역 규칙 파일 · 하위 문서

### 1. 무엇인가
이 맥의 모든 Claude Code 세션이 늘 따르는 규칙(`~/.claude/CLAUDE.md`, 100줄 · 6천 자 이하)과, 필요할 때 그때마다 읽는 하위 문서 10개(`~/.claude/docs/`: 규칙 파일 쓰는 법, Orca 세션 역할, 브라우저, 묻기 · 결정 보고, 장치, 에이전트 공통 규칙, 남에게 보낼 메시지, 슬랙 봇, 기획서 쓰는 법, 작업 끝 검토). 내용: 규칙 파일 세 층, 묻지 않고 진행하고 보고로 확인받기, 한국어, 토큰 아끼기, 남에게 보낼 문안의 말투, 긴 줄표 금지, 브라우저, 문서 DS, 지휘자 · 프로젝트 메인 · 워크트리 역할, 할 일 안내하는 꼴.

### 2. 필요한 것
python3(macOS 기본 3.9 이상이면 된다).

### 3. 현황 파악
```bash
ls -la ~/.claude/CLAUDE.md ~/.claude/docs/ 2>&1
python3 -c 'import os;p=os.path.expanduser("~/.claude/CLAUDE.md");t=open(p).read() if os.path.exists(p) else "";print(len(t),"자",t.count("\n"),"줄")'
setopt null_glob 2>/dev/null || true
for p in ~/Library/Application\ Support/orca/claude-profiles/*/home/CLAUDE.md; do ls -la "$p" 2>/dev/null; done    # 계정 프로필의 규칙 파일(링크인지도)
```
- 지금 `~/.claude/CLAUDE.md` 를 끝까지 읽는다. 작성자가 예전에 깔아 준 옛 판(같은 절 이름: "규칙 파일 세 층", "일하는 방식", "Orca 세션 역할" 등)인지, 그 사람이 직접 더한 규칙이 섞였는지 가른다.
- 결정(아래 5) 뒤 `fill-templates.py` 로 준비 폴더에 채운 판을 만들고 비교한다:
```bash
diff -u ~/.claude/CLAUDE.md "$STAGE/CLAUDE.md"
for f in "$STAGE"/docs/*.md; do diff -u ~/.claude/docs/"$(basename "$f")" "$f"; done
ls ~/.claude/docs/ | grep -v -x -e rules-guide.md -e orca-roles.md -e browser.md -e asking.md -e devices.md -e agents.md -e messages.md -e slack.md -e planning-docs.md -e review-step.md   # 키트에 없는 문서(그대로 둔다)
```

### 4. 백업
```bash
[ -f ~/.claude/CLAUDE.md ] && cp -p ~/.claude/CLAUDE.md "$B/CLAUDE.md"
[ -d ~/.claude/docs ] && cp -Rp ~/.claude/docs "$B/docs"
setopt null_glob 2>/dev/null || true
for p in ~/Library/Application\ Support/orca/claude-profiles/*/home/CLAUDE.md; do if [ -f "$p" ]; then cp -p "$p" "$B/profile-$(basename "$(dirname "$(dirname "$p")")")-CLAUDE.md"; fi; done
```

### 5. 결정 거리
사람에게 물을 것(이어서 묶음 3 결정까지 하나씩 묻는다):
- **(가) 브라우저:** Claude 가 브라우저 일을 할 때 쓸 브라우저. 그 브라우저에 Claude in Chrome 확장이 깔려 있어야 한다. 작성자 기본값은 Aside 브라우저. 먼저 직접 알아본다: 이 세션에 `mcp__claude-in-chrome__*` 도구가 있으면 `list_connected_browsers` 로 연결된 브라우저를 보고, 하나뿐이면 묻지 않고 그것으로 정한다. `ls /Applications | grep -i -E 'chrome|aside|arc|brave|edge|whale|vivaldi'` 로 깔린 브라우저도 본다. 둘 이상이거나 모르면 묻는다: "Claude 가 웹 화면을 볼 때 늘 쓰시는 브라우저(로그인이 살아 있는 것)를 쓰려고 합니다. ○○ 가 맞나요?" (추천: 확장이 연결된 브라우저, 없으면 Chrome).
- **(나) 긴 줄표 · 엔 대시 금지:** 답 · 문서 · 코드에서 긴 줄표(U+2014)와 엔 대시(U+2013)를 쓰지 않게 막는 규칙. 작성자 기본값은 켜기(절대 규칙). 물을 때 쉬운 말: "AI 가 쓴 글 티가 나는 가로로 긴 줄 모양 문장 부호를 답과 문서에서 아예 못 쓰게 막을까요?" (추천: 예). 끄면 묶음 3 에서 `no-emdash.mjs` 를 깔지 않는다.

묻지 않고 Claude 가 정하고 보고에 적는 것:
- 언어: 한국어(그 사람이 한국어로 일하면 묻지 않는다).
- 옛 전역에 그 사람이 직접 더한 규칙(작성자 옛 판에 없던 줄)은 버리지 않는다. 키트 판의 맞는 절에 한 줄로 더하거나, 맞는 절이 없으면 맨 끝에 `## 이 맥에서 더한 규칙` 절을 만들어 옮긴다. 키트 규칙과 정면으로 어긋나는 것(예: "push 도 묻지 마")은 여기서 따로 묻지 않고, 마무리(INSTALL.md 5절 2번 「틀린 규칙 찾기」)에서 다른 어긋난 규칙과 한 번에 모아 추천과 함께 묻는다. 그때까지는 더 조심스러운 쪽을 따른다.
- 옛 판에 있고 키트 판에 없는 작성자 규칙(옛 경로 · 옛 도구 이름)은 옮기지 않는다. 백업에 남는다.
- "사용자는 자리를 비우고 모바일 원격으로 지켜볼 때가 있다" 줄은 그대로 둔다(원격을 안 써도 해가 없다).
- 키트에 없는 `~/.claude/docs/*.md` 는 그대로 둔다. 전역 문서 지도에 없던 것이면 보고에 적는다.
- 키트와 같은 이름의 문서가 이미 있고 내용이 다르면(그 사람이 만든 것) 덮어쓰지 않는다. 6의 명령이 그 사람 문서를 `<이름>-mine.md` 로 옮기고, 키트 판 끝에 함께 읽으라는 한 줄을 붙인다. 깐 뒤 `-mine.md` 를 읽고 키트 규칙과 정면으로 어긋나는 줄은 위 기준대로 마무리에서 모아 묻는다.

### 6. 설치
```bash
# 결정 (가) · (나) 를 넣어 준비 폴더에 채운다. 앱 이름은 open -a 에 쓰는 이름(예: "Google Chrome")
python3 "$KIT/global/fill-templates.py" --out "$STAGE" --conductor "$CONDUCTOR" \
  --browser "Chrome" --browser-app "Google Chrome"          # 긴 줄표 규칙을 끄면 --no-emdash-rule 를 더한다
```
- 종료 코드가 0 이고 "CLAUDE.md: ...자 · ...줄 (통과)" 가 나와야 한다. 남은 자리표시가 있다고 나오면 고친다. 본문의 `<프로젝트>`, `<브랜치>`, `<주제>` 같은 자리표시는 규칙 설명용이라 그대로 둔다.
- 옛 전역에서 옮길 그 사람 규칙이 있으면 `$STAGE/CLAUDE.md` 에 넣는다(5의 기준). 채운 틀은 6천 자에 400자쯤 여유가 있다. 옮길 규칙이 세 줄을 넘거나 넣은 뒤 100줄 · 6천 자(python `len`)를 넘으면, 처음부터 `$STAGE/docs/my-rules.md` 에 `# 이 맥에서 더한 규칙` 으로 모으고 전역 문서 지도에 `| ~/.claude/docs/my-rules.md | 일하는 방식 · 말투 · 도구를 정할 때(이 맥에서 더한 규칙) |` 한 줄만 더한다.
- 옮긴다:
```bash
mkdir -p ~/.claude/docs
cp "$STAGE/CLAUDE.md" ~/.claude/CLAUDE.md
# 같은 이름 문서가 이미 있고 내용이 다르면 그 사람 것이라 덮어쓰지 않는다: <이름>-mine.md 로 옮기고 키트 판 끝에 한 줄.
# 처음 깔 때만 돈다. 옛 키트가 있으면(새 판 올리기) 같은 이름 문서는 옛 키트가 깐 것이라 INSTALL.md 6절 4번 세 판 비교로 합친다
if find ~/conductor-kit-backup -maxdepth 2 -name 'conductor-kit-이전판' 2>/dev/null | grep -q .; then
  echo "새 판 올리기: 같은 이름 문서는 6절 4번에서 합친다(여기서 옮기지 않음)"
else
  for f in "$STAGE"/docs/*.md; do
    n=$(basename "$f" .md); d="$HOME/.claude/docs/$n.md"
    if [ -f "$d" ] && ! cmp -s "$d" "$f"; then
      if [ -e "$HOME/.claude/docs/$n-mine.md" ]; then echo "이미 옮겨 둠: $n-mine.md"; else mv "$d" "$HOME/.claude/docs/$n-mine.md"; echo "옮김: $n.md → $n-mine.md"; fi
      grep -q "$n-mine.md" "$f" || printf '\n## 이 맥에서 쓰던 같은 이름 문서\n- 키트를 깔기 전부터 쓰던 `~/.claude/docs/%s-mine.md` 도 함께 읽는다(그 사람이 쓴 규칙, 이 문서와 어긋나면 사람에게 어느 쪽인지 묻는다).\n' "$n" >> "$f"
    fi
  done
fi
cp "$STAGE"/docs/*.md ~/.claude/docs/
```
- Orca 계정 프로필의 `CLAUDE.md` 가 있으면: `~/.claude/CLAUDE.md` 로 가는 링크이거나 가져오기 한 줄(`@~/.claude/CLAUDE.md`)만 있는 파일이면 그대로 둔다(같은 전역을 쓴다. 결정 (차)가 예면 묶음 3 에서 링크로 바꾼다). 내용이 따로 적혀 있으면 그 내용을 위 5 의 기준으로 `~/.claude/CLAUDE.md` 에 합치고, 프로필 파일은 `@~/.claude/CLAUDE.md` 한 줄로 바꾼다(백업은 4에서 했다). 장치(`rules-refresh.mjs`)는 가져오기 한 줄짜리 파일을 빈 것으로 보고 전역을 한 번만 넣는다.

### 7. 확인
```bash
python3 -c 'import os;t=open(os.path.expanduser("~/.claude/CLAUDE.md")).read();print(len(t),"자",t.count("\n"),"줄")'    # 6000 · 100 이하
grep -n -e '<지휘자 프로젝트>' -e '<브라우저' ~/.claude/CLAUDE.md ~/.claude/docs/*.md            # 아무것도 안 나와야 한다
python3 -c 'import glob,os
d=chr(0x2014)+chr(0x2013)
for p in [os.path.expanduser("~/.claude/CLAUDE.md")]+glob.glob(os.path.expanduser("~/.claude/docs/*.md")):
    n=sum(open(p).read().count(c) for c in d)
    if n: print(p, n)'                                                                          # 아무것도 안 나오면 긴 줄표 0
```
- 갈래 B 를 깐 뒤 `bash "$CONDUCTOR/.claude/conductor/rules-check.sh"` 에서 전역이 "통과"(크기, 문서 지도의 경로가 모두 있음)인지 본다. `doc-ds` 스킬 줄은 갈래 A-2 를 깐 뒤에 통과한다.

### 8. 되돌리기
```bash
cp -p "$B/CLAUDE.md" ~/.claude/CLAUDE.md
mv ~/.claude/docs ~/.Trash/claude-docs-kit-$(date +%H%M%S) && cp -Rp "$B/docs" ~/.claude/docs
```
(백업에 없던 파일은 원래 없던 것이니 휴지통으로 옮긴다.)

### 9. 사람이 할 일
결정 (가) · (나)에 예 · 아니오로 답하기뿐이다.

---

## 묶음 3: 훅 · settings 합치기

### 1. 무엇인가
규칙을 말로만 두지 않고 장치로 지키게 하는 훅 24개(와 계산기 · 시험 파일)와 설정 값이다. 사람에게는 이렇게 말한다: "한국어로만 답하기, 긴 줄표 막기, push · 배포 전에 꼭 물어보기, 하위 에이전트를 너무 많이 띄워 사용량이 새지 않게 상한 두기, 남에게 보낼 문안을 복사 버튼 페이지로만 내기, 개발 서버를 끈 것이 실패로 뜨지 않게 하기, 규칙이 바뀌면 열린 탭에도 알려 주기, 대화가 요약돼도 하던 일 안 잃기, 인터넷이 잠깐 끊기거나 사용량 한도에 걸려 멈춘 탭 다시 이어 가기, 휴대폰 · 웹에서 보는 세션 제목을 Orca 에 붙인 이름으로 맞추기를 자동으로 하는 장치입니다."

| 훅 | 이벤트 | 하는 일 |
|---|---|---|
| `rules-refresh.mjs` | SessionStart · UserPromptSubmit | 규칙 파일이 바뀌면 바뀐 절만, 대화가 10만 토큰 길어지면 전부 다시 넣기 |
| `memory-to-rules.mjs` | PostToolUse(Edit · Write) | 지침 기억을 쓰면 규칙 파일로 올리라고 알림(지휘자 판정은 묶음 1 파일) |
| `compact-guard.mjs` | PreCompact · SessionStart(compact) | 요약 전 기록을 `~/.claude/compact-notes/` 에 떠 두고 요약 직후 안내 |
| `net-resume.mjs` | StopFailure | 연결 문제로 멈춘 Orca 탭을 연결이 돌아오면 이어 가게 함(최대 24시간 기다림, 그 사이 직접 이어 갔거나 탭 · claude 가 바뀌면 안 보냄). 사용량 한도(5시간 · 주간)로 멈췄으면 풀리는 시각에 이어 감(결정 (자)) |
| `korean-reminder.mjs` | UserPromptSubmit | 메시지마다 한국어 안내(긴 줄표 규칙을 켰으면 그 안내도) |
| `korean-stop-guard.mjs` | Stop | 영어로 답을 끝내면 한국어로 다시 쓰게 함 |
| `no-emdash.mjs` | PreToolUse · Stop | 긴 줄표 · 엔 대시를 새로 넣는 쓰기 · 명령 · 답을 막음 |
| `guard-push-deploy.mjs` | PreToolUse(Bash) | push · 머지 · 배포 명령 전에 확인 창. 이 맥 안 폴더로 가는 단독 push 는 묻지 않고, 사용자가 그 탭에서 10분 넘게 말이 없고 push · 머지 · 배포를 시킨 말도 6시간 안에 없으면 창 대신 거절하며 "사용자 할 일로 남기고 계속" 을 돌려줌(창이 떠 아무도 못 누르면 밤샘 · 원격 세션이 멈추므로). 사람이 목록(`ALWAYS_DENY_PATHS`)에 적은 운영 저장소는 늘 거절. 명령 앞의 `FOO=1 ` · `env` · `command` · `sudo` · `xargs` · `/usr/bin/git` 같은 앞붙임도 알아봄. 기능 브랜치 push 를 묻지 않는 예외는 그 레포 origin 과 같은 호스트 · 계정(조직)의 원격으로 가고 보호 브랜치(`main` · `master` · `develop` · `trunk` · `staging` · `gh-pages` · `release*` · `prod*`, `HEAD:main` 꼴 포함)가 아닐 때만(주소를 직접 준 push · 낯선 원격은 계속 묻는다). 사람 말인지 볼 때 붙여 넣은 글(Claude Code 가 `<pasted_content>` 로 감싼 글)은 사람이 친 말로 치지 않는다: 다른 세션 줄을 통째 붙여 넣은 말은 사람이 있다는 표시가 아니고, 붙여 넣은 글 속 push · 배포 낱말은 시킨 말이 아니다. 기록 파일은 권한 600. 실수 막기용이지 악의적인 에이전트를 막는 장치가 아님 |
| `rm-alone.mjs` | PreToolUse(Bash) | 승인 생략 모드에서 `rm` 이 다른 명령 · 변수 · `bash -c` · `xargs` 와 섞이면 실행 전에 거절하고 "rm 은 따로" 를 돌려줌(그대로 두면 허용 창이 떠 아무도 못 누르면 세션이 멈춤). 다른 모드에서는 아무것도 안 함. 단독 `rm` 이어도 루트(`/`) · 홈 폴더 자체(`~` · `$HOME`) · 홈 바로 아래 폴더 하나(`~/Documents` 같은, 파일이면 통과) · `.git` 폴더 · `*` 만 있는 꼴 · `/usr` 같은 시스템 최상위 폴더를 지우는 것은 거절하고 휴지통(`mv <경로> ~/.Trash/`)을 안내함. 끄기 `RM_ALONE_OFF=1` |
| `zsh-flags-alone.mjs` | PreToolUse(Bash) | 승인 생략 모드에서 zsh 매개변수 확장 플래그(`${(f)…}` · `${(@f)…}` · `${(s:,:)…}`)가 든 명령을 실행 전에 거절하고 다른 꼴로 다시 쓰게 함(그대로 두면 셸 해석 경고 창이 떠 세션이 멈춤). 다른 모드에서는 아무것도 안 함. 끄기 `ZSH_FLAGS_ALONE_OFF=1` |
| `cred-print-guard.mjs` | PreToolUse(Bash) | 토큰 · 비밀번호 · 키 값을 도구 출력(대화 기록)으로 꺼내는 명령(`gh auth token` · `git credential fill` · 키체인 `-w` · 자격 파일 통째 출력 · `env` 전체 출력 같은 것)을 실행 전에 거절하고 다른 꼴을 돌려줌. 집 폴더 바로 아래 값 파일(`~/.이름.env`)은 값이 보이는 읽기를, 레포 등 그 밖의 `.env*` 는 거르기 없는 통째 출력(`cat .env` · `head` · `git show REV:.env` · 주석만 빼는 `grep -v`)을 막고, `grep` · `awk` · `cut` 처럼 거르는 읽기와 예시 파일(`.env.example`)은 통과. 값을 변수 · 다른 명령 · `wc -c` 로 넘기기는 통과. 글 분석이라 보안 경계는 아니고 실수를 줄이는 장치. 끄기 `CRED_PRINT_GUARD_OFF=1`(Claude Code 를 띄운 환경에서만) |
| `slack-type-guard.mjs` | PreToolUse · PostToolUse(브라우저 도구 `mcp__claude-in-chrome__*`) | 슬랙 웹 대화 탭에서 글자 입력 · 키 누르기(Enter 포함) · 입력 칸 값 넣기 · 파일 붙이기 · 쓰기 스크립트를 실행 전에 거절함(읽기 · 스크린샷 · 스크롤 · 클릭은 그대로). 워크스페이스 주소의 `/archives/` 같은 슬랙 링크를 브라우저로 열 때 데스크톱 Slack 앱이 그 채널로 넘어가지 않게 `app.slack.com/client` 주소로 바꿔 열거나 막음. 어느 탭이 슬랙인지는 도구 결과의 탭 목록을 `~/.claude/hooks/state/chrome-tabs.json` 에 적어 앎. 설정 · 로그인 화면은 막지 않음. 끄기 `SLACK_TYPE_GUARD_OFF=1` |
| `favicon-guard.mjs` | PreToolUse · PostToolUse(Bash · PowerShell) | `git push` · `gh pr create` 전에, 올라갈 커밋이 바꾼 Next · Vite · CRA 앱의 탭 아이콘이 프레임워크 기본 아이콘이거나 없으면 거절하고 고칠 명령을 돌려줌. 정한 제품 아이콘(설정 `~/.claude/hooks/favicon-guard.json` 의 `brand`)이면 통과, 다른 그림은 알림만. 남이 만든 앱 · 저장소는 넘김. 새 앱 명령(`create-next-app` · `create vite` · `new-app`) 뒤에는 아이콘을 바꾸라는 한 줄. 규칙은 `docs/product-build.md`. 끄기 `FAVICON_GUARD_OFF=1` |
| `agent-budget.mjs` | PreToolUse(Agent · Task) | 세션마다 하위 에이전트를 한 시간 · 하루 상한까지만 띄우게 함(결정 (카)). 작업 끝 검토는 하루 상한에서 뺌 |
| `token-watch.mjs` + `token-budget.py` | PreToolUse(모든 도구) | 2분마다 뒤에서 사용량을 계산해 이상 사용을 `state/token-anomalies.jsonl` 에 적음. 아무것도 막지 않음. `python3 -I ~/.claude/hooks/token-budget.py --status` · `--why <세션>` |
| `bg-stop-ok.mjs` | PreToolUse(Bash · PowerShell) | 일부러 끈 백그라운드 명령(개발 서버 등)이 빨간 "실패(143)"로 뜨지 않게 함. zsh 에서 따옴표 없는 `$변수` 낱말 나누기 함정과, `pkill` · `killall` · `kill $(pgrep …)` · `taskkill /IM` · `Stop-Process -Name` 처럼 이름 · 패턴으로 프로세스를 끄는 명령은 되돌려 보냄 |
| `msg-in-chat.mjs` | Stop | 남에게 보낼 문안을 채팅 코드 블록으로 내면 한 번 되돌려 복사 버튼 페이지로 다시 내게 함(결정 (파)) |
| `msg-copy-check.py` | PreToolUse(Artifact 게시) | 손으로 짠 복사 버튼 페이지를 게시 직전에 막고 `msg-copy.py` 로 만들게 함(결정 (파)) |
| `dictation-fix.mjs` + `dictation-fixes.json` | UserPromptSubmit | 음성 받아쓰기가 잘못 알아들은 말을 사전에서 찾아 원래 뜻을 Claude 에게 알림. 사전은 처음에 비어 있음(결정 (하)) |
| `guard-push-deploy.selftest.py` | (시험용) | 배포 감지 훅의 시험 299건(긴 옵션 시간 시험, 맥 안 push · 사용자 부재 거절 · 운영 저장소 목록, 붙여 넣은 글 속 push 낱말 가르기 포함). 등록하지 않음 |
| `rm-alone.selftest.py` | (시험용) | rm-alone 훅의 시험 122건. 등록하지 않음 |
| `repo-harness.mjs` | PreToolUse(Bash · Read · Grep · Glob · Edit · Write 등) · PostToolUse(Bash · Read · Write · Edit) | 허브(시작 폴더) 안 `repos/<레포>` 의 `.claude/settings.json` 훅을 그 레포를 건드리는 도구에도 돌림(Claude Code 는 시작 폴더 훅만 읽어서, 허브에서 연 세션에서는 레포의 보안 · 비밀값 훅이 처음부터 안 돎). 막기(exit 2)는 그대로 막음. **신뢰 목록(`~/.claude/repo-harness-trust`, 줄마다 `github.com/<조직>`)에 있는 조직 · 계정의 레포만 돌림**(남의 레포를 받아 두기만 해도 그 레포의 명령이 도는 것을 막음. 목록 파일이 없거나 원격이 없거나 목록 밖이면 안 돌고 세션마다 한 번 알림. 결정 (거)). 끄기 `REPO_HARNESS_OFF=1`, 시험 `--selftest` |
| `compact-window.mjs` | SessionStart | Orca 워크트리(`~/orca/workspaces/` 아래) · 레포를 품은 프로젝트 main(`~/orca/projects/<이름>` 에 `repos/` 가 있음, 지휘자 빼고)에서 추적되는 규칙 파일 합이 15만 자를 넘으면 그 폴더 `.claude/settings.local.json` 에 요약 문턱 40만(40만 자 넘으면 50만)을 넣고 git 에서 뺌. 손으로 정한 값은 건드리지 않음. 다음에 열 때부터 먹고, pj 허브 틀의 워크트리 준비가 끝에서 한 번 불러 새 워크트리는 첫 세션부터 |
| `docker-port-watch.mjs` | SessionStart(startup) | 맥에서 키트 도커 도구(`~/.claude/tools/docker-local.py`)가 있고 Docker Desktop 설정 파일에 컨테이너 포트를 이 컴퓨터에만 여는 키가 빠졌으면(업데이트로 빠질 수 있음) "도커 포트 확인해 줘"라고 말하라고 한 줄 알림. 읽기만 하고 아무것도 바꾸지 않음(묶음 4 짝), 끄기 `DOCKER_PORT_WATCH_OFF=1` |
| `paused-targets.mjs` | PreToolUse(SendMessage) | `state/paused-targets.json` (`[{"match":"<세션 이름 일부>","why":"..."}]`)에 적은 멈춘 세션으로 가는 메시지를 막음(받은 세션은 한 줄에도 깨어나 큰 맥락을 다시 읽음). 지휘자 저장소는 막지 않음. 목록이 없으면 아무것도 안 함 |
| `artifact-watch-stop.py` | SessionEnd | 세션이 끝날 때 아티팩트 댓글 감시를 대화 기록에 "꺼짐"으로 적어, 다시 열 때 감시마다 노란 경고가 찍히지 않게 함. 손으로 한 번에: `python3 -I ~/.claude/hooks/artifact-watch-stop.py --dry` |
| `orca-title.mjs` | UserPromptSubmit | Orca 탭 세션 제목을 "<프로젝트> - <워크트리 표시 이름>" 으로 맞춤(휴대폰 · 웹 원격 제목, 세션 이름도 같이). Orca 밖 세션은 아무것도 안 함, 끄기 `ORCA_TITLE_OFF=1` |

설정 조각(`settings.fragment.json`)에는 이 훅들의 등록 항목과 doc-ds 게시 직전 검사(PreToolUse, `~/.claude/skills/doc-ds/scripts/check.py`, 스킬이 없으면 조용히 통과), toss-funnel-ux 안내(UserPromptSubmit · PostToolUse, `~/.claude/skills/toss-funnel-ux/scripts/hint.mjs`, 주문서 · 신청서 같은 단계형 화면 이야기나 그런 파일을 고치면 세션당 한 번 그 스킬을 읽으라고 알림, 스킬을 안 켰으면 조용히 통과), 그리고 `autoCompactWindow: 300000`(30만 토큰에서 자동 요약), `env.CLAUDE_CODE_MAX_RETRIES: "15"`(끊김 재시도), `crossSessionInbound: "accept"`(다른 세션 메시지를 승인 창 없이 받음), `language: "korean"`, `cleanupPeriodDays: 3650`(대화 기록 오래 보관)이 들어 있다. 등록 명령은 모두 `f="$HOME/.claude/hooks/<파일>"; [ -f "$f" ] && node "$f" || true` 꼴이다(파일이 없으면 조용히 건너뜀).

### 2. 필요한 것
- node 18 이상: `node --version`. 없으면 `brew install node` (brew 가 없으면 nodejs.org 의 macOS 설치 파일).
- python3, git.
- Claude Code: `claude --version`. 작성자 맥은 2.1.322 에서 쓴다. 많이 낮으면 `claude update`. `StopFailure` 이벤트 · `autoCompactWindow` · `crossSessionInbound` 를 모르는 옛 판은 그 부분만 먹지 않는다.
- Orca(net-resume 이 `orca terminal read · send` 를 쓴다). Orca 밖에서는 net-resume 이 아무것도 하지 않는다.

### 3. 현황 파악
```bash
ls -la ~/.claude/hooks/ 2>&1
for f in "$KIT"/global/hooks/*.mjs "$KIT"/global/hooks/*.py; do n=$(basename "$f"); if [ -f ~/.claude/hooks/$n ]; then diff -q "$f" ~/.claude/hooks/$n >/dev/null && echo "같음 $n" || echo "다름 $n"; else echo "없음 $n"; fi; done
python3 -m json.tool ~/.claude/settings.json >/dev/null && echo "settings JSON 정상"
# 지금 등록된 훅 목록(Orca 항목은 한 줄로 줄임) + 가리키는 파일이 없는 항목
python3 - <<'EOF'
import json,os,re
H=os.path.expanduser("~"); s=json.load(open(H+"/.claude/settings.json"))
for ev,arr in s.get("hooks",{}).items():
    for e in arr:
        for h in e.get("hooks",[]):
            c=h.get("command","")
            if "claude-hook" in c: print(ev, e.get("matcher"), "(Orca 훅)"); continue
            m=re.search(r'(\$HOME|\$\{HOME\}|~|'+re.escape(H)+r')(/[^"\'\s;]+\.(?:mjs|js|py|sh))', c)
            miss = m and not os.path.exists(H+m.group(2))
            print(ev, e.get("matcher"), ("[파일 없음] " if miss else "")+c[:140])
print("그 밖의 키:", {k:v for k,v in s.items() if k not in ("hooks","statusLine")})
EOF
python3 "$KIT/global/merge-settings.py"          # 합치면 무엇이 바뀌는지 미리 보기(파일은 그대로)
setopt null_glob 2>/dev/null || true
for p in ~/Library/Application\ Support/orca/claude-profiles/*/home/settings.json; do ls -la "$p" 2>/dev/null; done   # 계정 프로필 설정(링크면 개인 설정과 같은 파일)
ls -la ~/.claude/tools/ ~/.claude/agents/ 2>&1 || true      # 키트 도구 claude-home · msg-copy.py 와 검토자 정의가 있나
```
- "다름"인 훅은 옛 판(작성자가 예전에 준 것)이거나 그 사람이 고친 것이다. `diff -u` 로 보고, 그 사람이 직접 더한 동작(예: 다른 예외 목록)이 있으면 6 에서 키트 판에 옮겨 넣는다.
- 키트에 없는 훅 파일 · 등록 항목(그 사람 것, 다른 프로젝트 것, Orca 것)은 건드리지 않는다. 단 "[파일 없음]"이면서 `[ -f ... ] ||` 보호가 없는 항목은 매번 오류를 내니 6 에서 뺀다.

### 4. 백업
```bash
[ -d ~/.claude/hooks ] && [ ! -e "$B/hooks" ] && python3 -I "$KIT/global/kit-put.py" tree ~/.claude/hooks "$B/hooks"   # 훅 폴더째 cp 는 고치기 막기 규칙(결정 (더))에 걸릴 수 있어 이 도구로
cp -p ~/.claude/settings.json "$B/settings.json" 2>/dev/null
[ -d ~/.claude/tools ] && cp -Rp ~/.claude/tools "$B/tools"
[ -d ~/.claude/agents ] && cp -Rp ~/.claude/agents "$B/agents"
setopt null_glob 2>/dev/null || true
for p in ~/Library/Application\ Support/orca/claude-profiles/*/home/settings.json; do if [ -f "$p" ]; then cp -p "$p" "$B/profile-$(basename "$(dirname "$(dirname "$p")")")-settings.json"; fi; done
```
(`merge-settings.py --write` 도 쓰기 직전 같은 백업 시각 폴더의 `settings/` 에 `.claude__settings.json` 꼴로 원본을 한 번 더 둔다.)

### 5. 결정 거리
사람에게 물을 것(묶음 2 결정에 이어 하나씩):
- **(다) 기능 브랜치 push:** "새 작업 브랜치에 올리는 push(PR 미리보기용)는 묻지 않고, main 으로 가는 push · PR 머지 · 운영 배포만 매번 물어볼까요?" 작성자 기본값: 예(`FEATURE_PUSH_ASK = false`). 아니오면 모든 push 를 묻는다(`true`).
- **(라) 기본 모델 · 생각 깊이:** 작성자는 `model: "opus"` 와 `modelSettings: {"<그 모델 ID>": {"effortLevel": "xhigh"}}`(생각을 가장 깊게)로 쓴다. 더 꼼꼼하지만 느리고 사용량이 빨리 찬다. 묻기 전에 요금제와 지난 2주 한도 걸림을 직접 본다:
```bash
claude auth status --json | python3 -c 'import json,sys;d=json.load(sys.stdin);print(d.get("subscriptionType"),d.get("planTier"))'   # 이 두 값만 뽑는다(이메일 · 조직 이름은 출력하지 않는다)
find ~/.claude/projects -name '*.jsonl' -mtime -14 -print0 | xargs -0 grep -l -E "hit your [a-z0-9 -]{0,20}limit|\"error\":\"rate_limit\"" 2>/dev/null | wc -l   # 지난 2주 사용량 한도에 걸린 대화 수(기록이 많으면 1분쯤 걸린다)
```
  추천 기준: Max 의 가장 큰 등급(예: `max_20x`)이나 넉넉한 팀 · 기업 좌석이고 한도 걸림이 거의 없으면 Opus + `xhigh`, 그보다 작은 Max(예: `max_5x`)면 Opus + `high`, Pro · API 키 과금이거나 지난 2주 한도 걸림이 잦으면(대략 5번 이상) 넣지 않고 지금 값을 둔다. 물을 때: "기본 모델을 Opus, 생각 깊이를 ○○ 로 둘까요? 더 꼼꼼해지는 대신 사용량이 빨리 찹니다." 이미 값이 있으면 그 값을 보여 주고 바꿀지만 묻는다. `effortLevel` 값은 `low` · `medium` · `high` · `xhigh`.
- **(마) Chrome 연동 늘 켜기:** `env.CLAUDE_CODE_ENABLE_CFC: "1"`(세션마다 `/chrome` 을 치지 않아도 Claude in Chrome 도구가 붙는다). Claude 안 `/chrome` 의 "Enabled by default" 는 계정마다 따로 저장되고 원격 조종으로 연 탭(Orca 가 `--remote-control` 로 여는 탭)에서는 무시되므로 env 로 켠다. 사용자 설정에 있어야 먹는다(프로젝트 설정의 값은 무시). 묶음 2 의 브라우저 규칙을 쓰면 추천: 예. Orca 에서 계정을 여럿 쓰면 확장 프로그램은 거기에 로그인한 계정의 탭에만 보인다는 것을 같이 알린다(9 의 사람이 할 일).
- **(바) 권한 우회 모드 경고 건너뛰기:** `skipDangerousModePermissionPrompt: true`. 권한 확인을 끈 모드(bypass, `--dangerously-skip-permissions`, Orca 가 그 모드로 탭을 열 때)로 들어갈 때 뜨는 경고 확인 창을 이미 받아들였다는 표시다. 권한을 더 넓히지는 않는다. 그 사람이 이미 bypass 모드로 탭을 쓰고 있을 때만 "권한 우회 모드로 열 때마다 뜨는 경고 창을 끌까요?"를 묻는다(추천: 이미 쓰고 있으면 예). 이 맥의 Claude Code 판에서 키 이름이 다르면(`claude config` 도움말이나 설정 문서로 확인) 넣지 않는다.
- **(사) 입력창을 마우스로 고치기:** `tui: "fullscreen"`(Claude Code 전체 화면 렌더러). 쓴 글 중간을 클릭해 커서를 옮기고, 끌어서 고른 부분이나 전체 선택한 글을 Delete · Backspace 로 지울 수 있다. 기본 렌더러는 입력창 클릭이 안 된다. 물을 때: "Claude 입력창에서 글 중간을 마우스로 눌러 고치고, 고른 부분을 지울 수 있게 할까요? Claude 화면이 터미널 전체를 쓰는 방식으로 바뀌고, 다음에 여는 Claude 부터 적용돼요." 추천: 예(작성자 기본값). 이미 `tui` 값이 있으면 그 값을 보여 주고 바꿀지만 묻는다. 끄려면 Claude 안에서 `/tui default`.
- **(아) 폰으로 알림 받기:** `agentPushNotifEnabled: true`(Claude 안 `/config` 의 "Push when Claude decides"). 긴 일이 끝났을 때처럼 Claude 가 알릴 만하다고 볼 때 그 사람 폰의 Claude 앱으로 알림을 보낸다. 이 맥에서 연 세션은 원격 조종(Remote Control)이 연결돼 있을 때만 간다. 끝까지 완수(`/go`) 스킬이 일을 마치고 한 줄 알릴 때 쓴다. 물을 때: "자리를 비운 사이 맡긴 일이 끝나면 폰으로 알림을 받을까요? 폰에 Claude 앱이 같은 계정으로 로그인돼 있어야 해요." 추천: 폰에 Claude 앱이 있으면 예(작성자 기본값). 이미 값이 있으면 그대로 둔다. 기본값은 꺼짐이다.
- **(자) 사용량 한도로 멈춘 탭 자동 이어 가기:** net-resume 훅이 5시간 · 주간 사용량 한도로 멈춘 Orca 탭을 화면에 나온 풀리는 시각("resets 3:20am") 2분 뒤에 "한도가 풀렸으니 멈춘 곳부터 이어서 해 주세요"로 다시 움직인다(시각을 못 읽으면 10분 뒤, 같은 탭 6시간에 4번까지, 8일 넘게 남았으면 안 함). 자리를 비운 사이 맡긴 일이 한도 때문에 멈춰 있지 않게 하려는 것이다. 물을 때: "사용량 한도에 걸려 멈춘 탭을, 한도가 풀리는 시각에 자동으로 이어서 일하게 할까요? 풀리자마자 다시 사용량을 쓰기 시작합니다." 작성자 기본값: 예(`LIMIT_RESUME = true`). 추천: 한도가 풀리면 바로 이어 써도 되면 예, 사용량을 아껴 직접 고른 일에만 쓰고 싶거나 API 키 과금이면 아니오(`false`, 연결 끊김만 이어 감).
- **(카) 하위 에이전트 상한 · 사용량 감시:** 하위 에이전트(`Agent` 도구)는 세션마다 대화 전체를 따로 읽어 사용량을 크게 쓴다. 작성자 맥은 세션마다 **한 시간 8번 · 하루 20번**까지만 띄우게 하고(`agent-budget.mjs`, 작업 끝 검토는 하루 상한에서 뺌), 사용량 계산기(`token-watch.mjs` + `token-budget.py`)가 이상 사용을 기록한다(막지 않음). 물을 때: "하위 에이전트를 세션마다 한 시간 8번 · 하루 20번까지만 띄우게 하고, 사용량이 이상하게 새는 곳을 자동으로 기록해 둘까요? 넘으면 Claude 가 이유를 말하고 직접 하거나 지휘자에게 허락을 구합니다." 추천: 예(작성자 기본값). 그 사람 요금제가 작으면(Pro 이거나 지난 2주 한도에 자주 걸림) 숫자를 줄이고(예: 4번 · 10번), 요금제가 아주 크거나 하위 에이전트로 일을 많이 나누는 일이 주업이면 늘린다. 숫자는 `~/.claude/hooks/agent-budget.mjs` 맨 위 `HOUR_MAX` · `DAY_MAX` 에서 `kit-put.py sub` 로 바꾼다(6 의 첫 줄). 사용량 기준 숫자(한 시간 가중 1500만 · 2000만, 하루 5500만 · 7000만, 한 세션 한 시간 800만 등)는 작성자 계정(주간 한도가 큰 계정)에 맞춘 **작성자 기본값**이라, 그 사람 계정에는 맞지 않을 수 있다. 기본값 그대로 두면 경고가 거의 안 나오거나 너무 자주 나올 수 있으니 설치 직후 `--status` 결과를 보고, 필요하면 `~/.claude/hooks/state/token-budget-config.json` 에 `{"hour_slow": 8000000, ...}` 꼴로 줄인다(임시 폴더에 그 이름으로 만든 뒤 `kit-put.py put ~/.claude/hooks/state <그 파일>`, 키 이름은 `token-budget.py` 맨 위 `DEFAULT`). 아니오면 6 에서 `--without agent-budget.mjs,token-watch.mjs` 를 더하고, `~/.claude/CLAUDE.md` 의 "토큰 아끼기" 절에서 하위 에이전트 상한 · `token-budget.py` 문장을 지운다.
- **(타) 하위 에이전트 기본 모델과 검토자 모델:** 하위 에이전트가 가벼운 모델로 돌게 하면 사용량이 크게 준다. 작성자 맥: 하위 에이전트 기본 Sonnet · 생각 깊이 high(`env.CLAUDE_CODE_SUBAGENT_MODEL: "sonnet"`, `CLAUDE_CODE_SUBAGENT_EFFORT: "high"`), 작업 끝 검토자(`code-reviewer`)만 Opus · xhigh 로 돈다. 내장 Explore(찾기 에이전트)는 이 기본을 따르지 않고 Opus 로 돌며, 그대로 둔다(작성자 비교, 전수 찾기: 정답 15 중 Opus 15 · Sonnet 14와 부분 1, 정답 밖 진짜 자리 Opus 4 · Sonnet 0, Sonnet 토큰 28% 적음). (검토자 정의 파일에 모델이 적혀 있으면 그것이 이긴다. `CLAUDE_CODE_SUBAGENT_MODEL_FORCE` 는 그 정의까지 덮으므로 쓰지 않는다). 곁들여 `bashOutputMaxChars: 30000`(긴 출력을 너무 자르면 다시 읽느라 한 번 더 오감), `idleCompaction: false` · `awaySummaryEnabled: false` · `responseComparisonEnabled: false`(쉬는 세션을 깨우거나 답을 두 번 쓰게 하는 기능을 끔)도 같은 취지의 작성자 설정이다. 물을 때: "하위 에이전트가 기본으로 Sonnet 으로 돌게 해서 사용량을 아낄까요? 작업 끝 검토만 Opus 로 돕니다." 추천: (라)에서 Opus 를 골랐거나 요금제가 크면 예, 이미 Sonnet 이 기본이면 해당 없음, 한도가 넉넉하고 하위 에이전트도 최고 품질로 돌리고 싶으면 아니오. 요금제가 작으면 검토자의 `effort: xhigh` 를 `high` 로 낮출 수도 있다(`~/.claude/agents/code-reviewer.md` 머리, 작성자 비교: 진짜 버그 8개 중 Sonnet high 3 · Opus high 4 · Opus xhigh 5). 곁들인 설정 넷은 묻지 않고 같이 넣되 보고에 "지금 값 / 키트 값"을 적는다(이미 값이 있으면 그대로 둔다).
- **(파) 남에게 보낼 문안 장치:** `msg-in-chat.mjs` · `msg-copy-check.py` · `tools/msg-copy.py`. 남에게 보낼 슬랙 · 메일 문안을 채팅에 쓰지 않고 복사 버튼 페이지로만 내게 한다(채팅에서 복사하면 줄바꿈이 깨지고 슬랙에서 별표 · 기호가 그대로 남는다). 물을 때: "남에게 보낼 글(슬랙 · 메일)은 채팅에 쓰지 않고 '복사' 버튼이 있는 페이지로만 만들게 할까요? 붙여 넣으면 목록 · 굵은 글씨가 제대로 붙습니다." 추천: 예(작성자 기본값). 아니오면 `--without msg-in-chat.mjs,msg-copy-check.py` 를 더하고 `~/.claude/CLAUDE.md` 의 해당 줄을 "남에게 보낼 문안은 받는 사람마다 복사할 수 있게 낸다" 정도로 고친다. 도구 파일(`msg-copy.py`)은 예 · 아니오와 상관없이 둔다.
- **(하) 받아쓰기 보정:** 음성 받아쓰기(말로 입력)를 쓰는 사람만 묻는다. 쓰지 않으면 묻지 않고 `--without dictation-fix.mjs` 를 더한다. 물을 때: "말로 입력하면 개발 용어가 이상한 한국어로 적힐 때가 있는데(예: '머지해'가 '뭐지 해'), 그런 말을 사전에 적어 두면 Claude 가 원래 뜻으로 읽게 할까요? 처음에는 사전이 비어 있고 틀리게 들리는 말이 보일 때마다 하나씩 더합니다." 추천: 받아쓰기를 쓰면 예. 작성자 사전의 말은 작성자 목소리에 맞춘 것이라 넣지 않았다.
- **(거) 허브 안 레포 훅을 믿을 GitHub 조직 · 계정:** `repo-harness.mjs` 는 허브(`~/orca/projects/<이름>`) 안 `repos/<레포>` 의 `.claude/settings.json` 훅을 대신 돌린다. 그 훅은 레포를 낸 사람의 명령이라, 남의 레포를 받아 두기만 해도 읽는 순간 돌면 안 된다. 그래서 신뢰 목록 `~/.claude/repo-harness-trust`(줄마다 `github.com/<조직 또는 계정>`, 레포 하나만이면 `github.com/<조직>/<레포>`, `#` 주석 가능)에 적은 곳의 레포만 돌리고, 파일이 없거나 원격이 없는 레포는 아무것도 안 돌린다(안전한 기본). 자리도 본다: `repos/<레포>` 맨 위의 git 저장소만 돌리고, 그 안 하위 폴더 · 내려받아 푼 폴더 · `.git` 이 바로가기인 폴더의 훅은 안 돌린다. 먼저 이 맥 허브 레포들의 원격 주인을 본다(없으면 비어 나옴):
```bash
find ~/orca/projects -mindepth 3 -maxdepth 3 -type d -path '*/repos/*' 2>/dev/null | while read -r d; do git -C "$d" remote get-url origin 2>/dev/null; done | sed -E 's#^(https?://([^@/]+@)?|ssh://git@|git@)##; s#:#/#; s#^([^/]+/[^/]+)/.*#\1#' | sort | uniq -c | sort -rn
```
  물을 때: "허브 안 레포에 걸린 자동 검사 훅은 어느 GitHub 조직 · 계정의 레포에서만 돌게 할까요? 남의 레포를 받아 두기만 해도 그 레포의 명령이 도는 것을 막으려는 것입니다. 위에서 본 본인 계정 · 회사 조직만 고르시면 됩니다." 추천: 그 사람 자기 GitHub 계정과 회사 조직(위 목록에서 본인 · 회사 것). ssh 별칭(`~/.ssh/config` 의 `Host`)으로 받은 레포는 별칭 그대로 적는다(예: `<별칭>/<조직>`). 허브가 아직 없는 사람도 물어 두면 나중에 허브를 만들 때 바로 돈다. 정하기 어렵다고 하면 목록을 비워 두고(주석만) "필요할 때 파일에 한 줄 더하면 된다"고 알린다. **새 판을 올리는 맥(옛 판이 이미 깔림)도 이 파일이 없으면 같은 질문을 한다.** 옛 판은 허브 안 모든 레포의 훅을 돌렸고 새 판은 목록에 있는 곳만 돌리므로, 답하기 전까지는 허브 레포의 훅이 건너뛰어진다고 같이 알린다.
- **(너) 대화 기록을 얼마나 둘까요:** `cleanupPeriodDays`. Claude Code 는 기본으로 대화 기록(`~/.claude/projects` 의 대화 파일)을 30일 뒤 지운다. 작성자 맥은 3650(10년)으로 둬서 지난 대화에서 값 · 결정을 찾고 옛 세션을 옮긴다(pj 스킬). 대신 대화에 섞인 비밀값 · 개인정보도 그만큼 오래 디스크에 남는다. 물을 때: "Claude 와 나눈 대화 기록을 Claude 기본대로 30일 뒤 지울까요, 오래(10년) 둘까요? 오래 두면 지난 대화에서 찾기 좋지만, 대화에 붙인 비밀번호 · 키 같은 것도 그만큼 오래 남아요." 추천: 기본(30일, 키에 아무것도 넣지 않음). 지난 대화를 자주 찾는다고 하면 오래. 오래를 고르면 6절 합치기 뒤 `~/.claude/settings.json` 맨 위에 `"cleanupPeriodDays": 3650` 한 줄을 넣는다(키트 설정 조각에는 이 키가 없다). 이미 값이 있으면 그 값을 보여 주고 바꿀지만 묻는다. **옛 판을 올리는 맥:** 옛 판이 넣은 3650 이 있으면 지우지 않고 그대로 두되, 이 질문을 한 번 해서 기본을 고르면 그 줄만 뺀다(빼면 다음 Claude 실행부터 30일 지난 대화 기록이 지워져 되돌릴 수 없다. 그 말을 한 번 더 하고 예일 때만 뺀다).
- **(차) Orca 계정 프로필을 개인 설정 하나로 묶기:** 0 의 현황에 프로필이 있을 때만. 프로필의 26개(규칙 `CLAUDE.md`, 설정 세 파일, 입력 기록 `history.jsonl`, 폴더 `docs` · `hooks` · `skills` · `agents`(작업 끝 검토자 같은 하위 에이전트) · `tools` · `plugins` · `projects`(대화 기록 · 프로젝트 기억) · `todos` · `tasks` · `plans` · `file-history` · `session-env` · `shell-snapshots` · `paste-cache` · `state` · `transcripts` · `compact-notes` · `go` · `brand` · `qa-tools` · `debug-voice`)를 `~/.claude` 의 같은 이름으로 가는 링크로 바꾼다(작성자의 계정 도구가 계정을 바꿀 때 맞추는 목록과 같다). 어느 계정으로 연 탭이든 규칙 · 훅 · 설정 · 허용한 권한 · 단축키 · 기억 · 할 일이 같아지고, 계정을 바꿔도 대화를 그대로 이어 가며 한 곳만 고치면 된다. 이 맥에 없는 이름은 건너뛴다. 링크가 아니면 Orca 가 계정을 준비할 때 개인 설정에서 바뀐 키만 옮겨 적거나 파일을 통째로 덮어써서, 프로필 탭에서 허용한 권한이 사라지거나 값이 어긋난다. `.claude.json`(계정 로그인 · 폴더 신뢰)은 계정마다 따로라 링크하지 않는다. 작성자 기본값: 링크. 묻지 않고 Claude 가 정한다. 단 6 의 비교에서 프로필 `settings.json` 에 개인 쪽과 다른 값(훅 · Orca 항목 빼고)이 나오면 그 키와 값을 보여 주고 묻는다: "계정마다 따로 두신 설정 ○○ 가 있습니다. 계정을 바꿔도 같은 설정을 쓰도록 하나로 합칠까요? 합치면 ○○ 는 △△ 값을 씁니다." (추천: 예). 아니오면 그 프로필은 링크하지 않고 조각만 합친다. 그 id 는 6 의 링크 블록을 돌리기 전에 `~/.claude/state/profile-links-skip.txt` 에 적는다(블록이 이 목록의 프로필을 건너뛴다). 이 목록은 밤 되짚기도 같이 써서 그 계정 대화는 밤 되짚기에서도 빠지니, 물을 때 "합치지 않으면 이 계정 대화는 밤 되짚기에서도 빠져요" 를 끝에 붙인다.
- **(차)에 딸린 질문, 계정마다 밤 정리에 넣을지(맥 · 윈도우, 2026-12-06):** 0 의 현황에 프로필이 하나라도 있으면(기본 계정 `~/.claude` 와 합쳐 계정 폴더가 둘 이상) 한 번 묻는다. 피드백 루프(14번)의 밤 실행은 이 컴퓨터의 Orca 계정 대화를 모두 밤 실행 계정(기본 계정)의 Claude 로 읽기 때문이다. 맥은 (차)를 묻지 않고 링크로 정하더라도 이 질문은 한다. 계정을 알아보게 프로필마다 번호 · 조직 이름 · 메일 도메인만 보여 준다. 개인 계정은 조직 이름에 메일 전체가 들어 있어(「<메일>'s Organization」) 「개인 계정」으로 바꿔 찍는다. 메일 전체 · 로그인 파일은 보지 않는다:
  ```bash
  setopt null_glob 2>/dev/null || true
  n=0
  for h in "$HOME"/Library/Application\ Support/orca/claude-profiles/*/home; do   # 윈도우는 "$(cygpath "$APPDATA")"/orca/claude-profiles/*/home
    [ -d "$h" ] || continue
    n=$((n+1)); printf '%s. ' "$n"
    CLAUDE_CONFIG_DIR="$(cygpath -w "$h" 2>/dev/null || printf %s "$h")" claude auth status --json 2>/dev/null | PYTHONUTF8=1 python3 -c 'import json,sys;t=sys.stdin.read().strip();d=json.JSONDecoder().raw_decode(t)[0] if t.startswith("{") else {};e=d.get("email") or "";o=d.get("orgName") or "";o="개인 계정" if "@" in o or (e and e in o) or o.endswith(chr(39)+"s Organization") else (o or "조직 없음");print(o if d else "로그인 정보 못 읽음", ("@"+e.split("@")[-1]) if "@" in e else "", end="")' 2>/dev/null
    printf '  (id %s)\n' "$(basename "$(dirname "$h")")"
  done
  ```
  윈도우는 `python3` 를 2-B 3번대로 그 PC 에서 되는 이름으로 바꾼다(`claude` 는 윈도우 꼴 경로를 받게 `cygpath -w` 로 넘기고, 앞의 `PYTHONUTF8=1` 은 한글이 깨지지 않게 그대로 둔다). 사람에게는 번호 · 소속 이름 · 메일 주소 뒷부분만 보이고 괄호 안 id 는 보이지 않는다. 물을 때: "이 컴퓨터에 평소 쓰는 계정 말고 Orca 에 더한 Claude 계정이 N개 있어요. 아래에 번호, 소속 이름, 메일 주소 뒷부분을 보여 드려요. 밤마다 하는 '아쉬웠던 대화 되짚기'는 이 계정들로 나눈 대화를 모두 평소 쓰는 계정으로 읽어요. 다른 회사 계정처럼 되짚기에 넣지 않았으면 하는 계정이 있으면 번호를 알려 주세요. 그 계정으로 나눈 대화는 읽지 않아요. 없으면 '없어요'라고 답해 주세요." 추천: 없어요(모두 넣기).
  줄마다 「로그인 정보 못 읽음」이거나 이름 칸이 비면 사람은 번호만 보고 어느 계정인지 모른다(번호는 Orca 화면 순서와 다르다). 그때는 아래 블록으로 계정마다 마지막으로 대화한 때를 같은 번호로 보이고 이렇게 묻는다: "Orca 에 더한 Claude 계정이 N개 있는데 어느 회사 계정인지는 제가 읽지 못했어요. 대신 계정마다 마지막으로 대화한 때를 보여 드려요. 밤 되짚기에서 빼고 싶은 다른 회사 계정이 있으면 번호를 알려 주세요. 잘 모르시겠으면 그 계정으로 연 Orca 화면에서 아무 말이나 한 줄 보내고 '보냈어요'라고 답해 주세요. 방금 대화한 계정을 제가 찾을게요. 없으면 '없어요'라고 답해 주세요." '보냈어요'면 블록을 다시 돌려 방금 시각인 번호를 그 계정으로 보고 맞는지 한 번 확인한다(「평소 계정과 같이 저장」인 계정은 이 방법으로 못 찾는다. 그 계정이면 아래 이어 묻기로 간다):
  ```bash
  setopt null_glob 2>/dev/null || true
  n=0
  for h in "$HOME"/Library/Application\ Support/orca/claude-profiles/*/home; do   # 윈도우는 "$(cygpath "$APPDATA")"/orca/claude-profiles/*/home
    [ -d "$h" ] || continue
    n=$((n+1)); printf '%s. 마지막 대화 ' "$n"
    PYTHONUTF8=1 python3 -c 'import glob,os,sys,time;j=os.path.join(sys.argv[1],"projects");f=glob.glob(os.path.join(j,"*","*.jsonl"));print("평소 계정과 같이 저장" if os.path.islink(j) else (time.strftime("%Y-%m-%d %H:%M",time.localtime(max(map(os.path.getmtime,f)))) if f else "없음"),end="")' "$(cygpath -w "$h" 2>/dev/null || printf %s "$h")"
    printf '  (id %s)\n' "$(basename "$(dirname "$h")")"
  done
  ```
  고른 계정은 그 번호 줄의 괄호 안 id 전체(번호 · 앞 몇 자 아님)를 `~/.claude/state/profile-links-skip.txt` 에 한 줄에 하나, 뒤에 주석 없이 적는다(밤 실행은 앞 8자 · 주석도 알아듣지만, 아래 맥 링크 블록과 지휘자 규칙 점검은 줄 전체를 id 로 견준다). 맥이면 그 프로필은 (차)를 아니오로 본다(아래 6 의 링크 블록이 이 목록에 든 프로필을 건너뛰고, "(차)가 아니오인 프로필" 처리로 조각만 합친다):
  ```bash
  mkdir -p ~/.claude/state && echo '<고른 id>' >> ~/.claude/state/profile-links-skip.txt
  ```
  그 목록에 든 프로필 대화는 밤 실행이 읽지 않고, 지휘자 규칙 점검도 링크하라고 잡지 않는다. 답했으면 `mkdir -p ~/.claude/state && date +%F > ~/.claude/state/profile-nightly-asked` 로 물은 날을 남긴다(새 판을 올릴 때 이 파일이 없고 프로필이 있으면 한 번 묻는다).
  **답을 받기 전에 14번(피드백 루프)을 깔거나 올리게 되면**(새 판 올리기는 이 질문이 끝 메시지라 늘 그렇다) 그 전에 아래 블록으로 대화 폴더가 이어지지 않은 프로필을 모두 목록에 임시로 적는다. 답이 없는 동안 이 판 전처럼 평소 계정 대화만 읽게 두려는 것이다(답이 없다고 다른 회사 계정 대화를 읽는 쪽으로 기울지 않게). 맥 링크 블록도 이 프로필들을 건너뛰니, 답을 받아 임시 줄을 뺀 뒤 (차)가 예이면 링크 블록을 다시 돌린다(목록에 든 프로필은 건너뛰므로 다시 돌려도 된다):
  ```bash
  mkdir -p ~/.claude/state; setopt null_glob 2>/dev/null || true
  for h in "$HOME"/Library/Application\ Support/orca/claude-profiles/*/home; do   # 윈도우는 "$(cygpath "$APPDATA")"/orca/claude-profiles/*/home
    [ -d "$h" ] && [ ! -L "$h/projects" ] || continue
    id="$(basename "$(dirname "$h")")"
    grep -qxF "$id" ~/.claude/state/profile-links-skip.txt 2>/dev/null && continue
    echo "$id" >> ~/.claude/state/profile-links-skip.txt; echo "$id" >> ~/.claude/state/profile-skip-pending.txt
  done
  ```
  답을 받으면 임시로 적은 줄을 먼저 빼고(줄째 견줌) 고른 id 만 위 방식으로 적는다:
  ```bash
  S=~/.claude/state; [ -f "$S/profile-skip-pending.txt" ] && awk 'NR==FNR{p[$0]=1;next} !($0 in p)' "$S/profile-skip-pending.txt" "$S/profile-links-skip.txt" > "$S/pls.tmp" && mv "$S/pls.tmp" "$S/profile-links-skip.txt" && mv "$S/profile-skip-pending.txt" "$S/profile-skip-pending.$(date +%Y%m%d-%H%M%S).done"
  ```
  30분 넘게 답이 없으면 임시 목록을 그대로 두고 PROGRESS.md "다음 할 일"에 "계정 질문 답 기다림(지금은 평소 계정 대화만 읽음)"을 적는다. `profile-nightly-asked` 는 답을 받았을 때만 남긴다.
  맥에서 이미 링크된 프로필을 고르면 대화 폴더가 기본 계정과 하나라서 목록에 적어도 빠지지 않는다(밤 보고서가 「못 뺌」 위험 줄을 낸다). 그때는 이어서 묻는다: "이 계정은 지금 평소 쓰는 계정과 대화를 같은 곳에 저장하고 있어요. 되짚기에서 빼려면 저장 장소를 따로 나눠야 해요. 나누면 이 계정으로 여는 Orca 화면은 평소 계정과 규칙 · 설정 · 기억을 따로 갖게 되고, 지금까지 이 계정으로 나눈 대화는 평소 계정 쪽에 남아 이 계정 화면에서는 이어 하기 어려워요. 오늘 이미 나눈 대화는 오늘 밤 한 번 더 읽힐 수 있고, 그다음부터는 읽지 않아요. 따로 나눌까요? 예 · 아니오로 답해 주세요." 추천: 예(따로 두려고 고른 계정이므로). 예면 그 계정으로 연 Orca 탭을 모두 닫게 한 뒤 아래 블록을 그 id 로 돌린다. 키트를 여러 번 깔고 올렸으면 링크 목록이 백업 폴더마다 나뉘어 있어서(새 이름을 더할 때마다 새 폴더) 백업 폴더를 모두 돌고, 끝에 남은 링크 수를 센다:
  ```bash
  ONLY='<그 id>'; T="$(date +%Y%m%d-%H%M%S)"; h="$HOME/Library/Application Support/orca/claude-profiles/$ONLY/home"
  [ -d "$h" ] || { echo "프로필 폴더 없음: $ONLY"; exit 1; }
  setopt null_glob 2>/dev/null || true
  for L in "$HOME"/conductor-kit-backup/*/profile-links-made.txt; do        # 이미 되돌린 목록(.undone)은 보지 않는다
    [ -f "$L" ] || continue; D="${L%/*}"
    while read -r id n; do
      [ "$id" = "$ONLY" ] && [ -L "$h/$n" ] || continue
      mv "$h/$n" ~/.Trash/"profile-link-$id-$n-$T"
      [ -e "$D/profile-$id-$n.before-link" ] && cp -Rp "$D/profile-$id-$n.before-link" "$h/$n"
    done < "$L"
    awk -v id="$ONLY" '$1!=id' "$L" > "$L.tmp" && mv "$L.tmp" "$L"           # 그 id 줄만 뺀다(글자 그대로 견줌)
  done
  for x in "$h"/* "$h"/.[!.]*; do            # 목록에 없던 링크(10판 수정 1 전에 링크함): 가장 최근 백업이 있으면 되살리고, 없으면 링크 전에 없던 이름이라 링크만 치운다
    [ -L "$x" ] || continue
    case "$(readlink "$x")" in "$HOME/.claude/"*) ;; *) continue ;; esac
    n="${x##*/}"; f=""
    for g in "$HOME"/conductor-kit-backup/*/"profile-$ONLY-$n.before-link"; do [ -e "$g" ] && f="$g"; done
    mv "$x" ~/.Trash/"profile-link-$ONLY-$n-$T"; [ -n "$f" ] && cp -Rp "$f" "$x"
  done
  n=0; for x in "$h"/* "$h"/.[!.]*; do [ -L "$x" ] && n=$((n+1)); done; echo "남은 링크 $n (0 이어야)"
  ```
  "남은 링크 0" 이 아니면 "따로 나눴다"고 보고하지 않고 남은 이름을 PROGRESS.md "막힌 일"에 적는다. 0 이면 그 프로필에 아래 6 의 "(차)가 아니오인 프로필" 처리(조각 합치기)를 한다. 아니오면 PROGRESS.md "막힌 일"에 적고, 지휘자가 밤 보고서의 위험 줄을 보고 다음에 다시 묻는다.
- **(더) 장치 파일 고치기 막기:** `settings.json` 의 `permissions.deny` 에 다섯 줄 `Edit(~/.claude/hooks/*.mjs)` · `Edit(~/.claude/hooks/*.py)` · `Edit(~/.claude/hooks/*.sh)` · `Edit(~/.claude/settings*.json)` · `Edit(//**/claude-profiles/*/home/settings*.json)`(Orca 계정 프로필 설정) 을 넣는다(슬랙 지휘 봇을 깔면 봇 설치 폴더 한 줄 `Edit(~/Agents/slack-conductor/**)` 이 더해진다). Claude 가 일하다 실수로 개인 훅 코드 · 설정 파일을 고쳐 지킴 장치가 꺼지는 일을 막는다. 막지 않는 것: 훅 폴더의 상태 · 자료 파일(`hooks/state/` 아래, `dictation-fixes.json`), 프로젝트 · 워크트리의 `.claude/` 하네스(평소 일이라 막으면 지휘자 일 · 프로젝트 일이 멈춘다). **고치기 막기 규칙은 Claude 의 Edit · Write 도구와 셸 쓰기(cp · mv · rm · `>` 리다이렉트)만 막고 python 같은 스크립트는 못 막는다.** 실수 막기용이지, 마음먹고 돌아가는 에이전트를 막는 벽이 아니다(작성자 맥에서 시험 도구가 python 으로 진짜 훅을 덮은 일이 있었다). 그래서 키트 설치 · 새 판 올리기는 이 규칙이 켜져 있어도 되도록 그 자리 쓰기를 `global/kit-put.py`(python) 로 하고, 사람이 시키지 않은 장치 고치기에는 쓰지 않는다. 슬랙 지휘 봇을 깐 맥에서는 키 지킴 훅이 설정 파일을 고치는 heredoc · 셸 쓰기를 막고 이 규칙이 Edit 도구를 막으니, 설정은 `merge-settings.py` 나 경로를 인자로 받는 python 스크립트 파일로 고친다(키 지킴 훅이 허용 창으로 한 번 묻는다). 물을 때: "Claude 가 일하다 실수로 지킴 장치(개인 훅 코드) · 설정 파일을 고치지 못하게 막아 둘까요? 장치를 바꿀 일이 생기면 Claude 에게 말하면 키트 도구로 바꾸고, 끄려면 Claude 안 `/permissions` 에서 그 줄을 지우면 돼요. 프로젝트 폴더의 설정은 막지 않아요." 추천: 예(작성자 기본값). 그 사람이 이미 넣은 deny 줄은 지우지 않고 빠진 줄만 더한다. 아니오면 6 의 합치기에 `--no-deny` 를 붙여 `--write` 한다(설정 옆 `state/kit-deny.json` 에 적혀, 다음부터 이 플래그 없이 돌려도 넣지 않는다). 넣은 줄을 사람이 `/permissions` 로 지웠으면 같은 기록으로 다시 넣지 않는다. 다시 켜려면 `--deny`. **새 판을 올리는 맥도 그 기록 파일도 이 줄도 없으면 한 번 묻는다.**
- (Vercel 에 배포하는 프로젝트가 있을 때만) 공식 `vercel` 플러그인을 켤지 같이 묻는다. 찾는 법 · 설치는 6 의 "플러그인" 줄.
- (나) 긴 줄표 결정은 묶음 2 에서 한 번만 묻는다.
- 스킬 팩 원격 push 예외(`ALLOW_PUSH_REMOTES`)는 갈래 A-2 에서 팩에 개인 원격을 붙이기로 했을 때만 묻는다: "스킬 팩 저장소 push 는 묻지 않을까요?" 기본은 빈 목록.

묻지 않고 Claude 가 정하고 보고에 적는 것:
- `autoCompactWindow` · `CLAUDE_CODE_MAX_RETRIES` · `CLAUDE_CODE_ARTIFACT_AUTO_OPEN` · `crossSessionInbound` · `language`: 없으면 키트 값으로 넣는다(`cleanupPeriodDays` 는 키트 값이 없고 5절 (너)대로). 이미 다른 값이 있으면 그대로 두고 보고에 "지금 값 / 키트 값"을 적는다. 그 값이 작성자 옛 판이 넣은 것이 확실하면(예: 옛 판의 같은 키) `--set-keys` 로 키트 값으로 맞춘다. `crossSessionInbound: "accept"` 는 지휘자가 다른 탭에 일을 전할 때 승인 창에 막히지 않게 하는 값이고, 받는 세션이 메시지를 사용자 승인으로 치지 않는 규칙은 그대로라고 보고에 적는다. `CLAUDE_CODE_ARTIFACT_AUTO_OPEN: "0"` 은 아티팩트를 만들 때마다 브라우저 창이 저절로 뜨지 않게 하는 값이다(링크만 오고 누를지는 사용자가 정함, 다시 켜려면 그 줄을 뺌).
- Orca 계정 프로필 `settings.json` 이 결정 (차)로 링크되면 따로 합칠 것이 없다. 링크하지 않는 프로필만 같은 조각을 거기에도 합친다(계정을 바꿔도 장치가 같게).
- net-resume: Orca 를 쓰는 맥이면 넣는다(Orca 밖에서는 아무것도 안 한다).
- `rm-alone.mjs`: 묻지 않고 넣는다(승인 생략 모드가 아닌 세션은 건드리지 않고, `rm` 이 다른 명령과 섞였을 때만 "rm 은 따로" 로 되돌려 보낸다). 보고에 한 줄: "rm 이 다른 명령과 섞이면 허용 창이 떠 세션이 멈추므로, 창 대신 따로 실행하게 되돌리는 장치를 넣었습니다".
- `zsh-flags-alone.mjs`: 묻지 않고 넣는다(rm-alone 과 같은 까닭, 승인 생략 모드가 아닌 세션은 건드리지 않음). 윈도우에서는 Git Bash 가 zsh 가 아니라 이 꼴을 쓸 일이 드물지만 넣어도 해가 없다.
- `cred-print-guard.mjs`: 묻지 않고 넣는다(값을 화면에 찍을 때만 막고, 넘기기 · 개수 세기는 그대로). 보고에 한 줄: "토큰 · 비밀번호 값을 화면에 찍는 명령을 실행 전에 막는 장치를 넣었습니다. 값을 다른 명령에 넘기는 것은 그대로 됩니다".
- `slack-type-guard.mjs`: 묻지 않고 넣는다(슬랙 웹 대화 탭에 쓰는 동작만 막고 읽기는 그대로, 브라우저 도구를 안 쓰면 아무것도 안 함). 보고에 한 줄: "Claude 가 슬랙 웹 화면에 글자를 치거나 Enter 를 눌러 글이 나가는 일을 막는 장치를 넣었습니다. 슬랙을 읽는 것은 그대로 됩니다. Claude 가 슬랙 링크를 열어도 쓰시던 슬랙 앱이 그 채널로 넘어가지 않게 했습니다".
- `favicon-guard.mjs`: 묻지 않고 넣는다(push · PR 명령에서만 돌고, 제품 웹 앱이 아닌 저장소 · 남이 만든 앱은 건드리지 않음). 설정 파일은 만들지 않는다(없으면 프레임워크 기본 아이콘 · 아이콘 없음만 막음). 사람이 쓸 제품 아이콘을 정해 두고 싶다면 그 svg 를 `~/.claude/assets/` 에 두고 `{"brand":{"file":"~/.claude/assets/<그림>.svg","name":"<이름>"}}` 를 `kit-put.py put ~/.claude/hooks <설정 파일>` 로 놓는다. 보고에 한 줄: "제품 앱을 올릴 때 탭 아이콘이 프레임워크 기본 그림이거나 비어 있으면 먼저 바꾸게 하는 장치를 넣었습니다".
- `bg-stop-ok.mjs`: 묻지 않고 넣는다(감싸기는 승인 생략 모드 세션만, zsh 낱말 나누기 검사는 zsh 를 쓰는 맥 · 리눅스에서만 켜진다. 이름으로 프로세스 끄기 막기는 모든 세션에서, 숫자 pid 로 끄는 것은 그대로). 보고에 한 줄: "개발 서버를 끈 것이 빨간 실패로 뜨는 일과, 이름으로 프로세스를 끄다 다른 프로그램까지 같이 꺼지는 일을 막는 장치를 넣었습니다".
- `docker-port-watch.mjs`: 묻지 않고 넣는다(맥 · 키트 도커 도구가 있을 때만 읽고, 키가 그대로면 아무것도 안 한다). 보고는 묶음 4 줄로 대신한다.
- `compact-window.mjs` · `paused-targets.mjs`: 묻지 않고 넣는다(큰 규칙 워크트리 · 멈춤 목록이 없으면 아무것도 안 한다). 보고에 한 줄: "규칙 파일이 큰 워크트리 · 프로젝트 탭은 요약 문턱을 넓히고(떠 있는 탭은 다시 열 때부터 적용), 멈춘 세션에는 메시지를 못 보내게 하는 장치를 넣었습니다".
- `repo-harness.mjs`: 훅 파일은 넣되 어느 레포의 훅을 돌릴지는 결정 (거)로 정한다(신뢰 목록 파일이 없으면 아무 레포도 안 돈다). 보고에 한 줄: "허브에서 연 세션에서도 안쪽 레포의 훅이 돌게 하되, 믿는 GitHub 조직 · 계정으로 적은 곳의 레포만 돌게 했습니다".
- `artifact-watch-stop.py`(SessionEnd): 묻지 않고 넣고 보고에 한 줄 적는다: "세션을 다시 열 때 아티팩트 댓글 감시가 되살아나지 못해 노란 경고가 줄줄이 찍히는 것을 막으려고, 세션이 끝날 때 감시를 꺼짐으로 적습니다. 아티팩트 댓글로 일을 주고받으면 빼 달라고 하세요". 빼 달라면 `settings.json` 의 SessionEnd 항목만 지운다.
- `statusline-tap.mjs`(작성자 맥의 상태줄 받아 적기)는 키트에 없다. Orca 가 관리하는 상태줄 스크립트를 감싸야 해서 Orca 판이 바뀌면 상태줄이 깨질 수 있고, 키트 `token-budget.py` 는 상태줄 값 없이 추정 기준으로만 판단한다. 작성자 맥에 있다는 이유로 사람에게 권하지 않는다.

### 6. 설치
- **훅 자리 쓰기는 `kit-put.py` 로:** 결정 (더)가 켜진 맥(전에 키트를 깔아 이미 켜진 맥 포함)에서는 `~/.claude/hooks/` 아래와 `settings*.json` 을 편집 도구 · cp · mv · `>` 로 쓰면 막힌다. 이 묶음과 다른 묶음의 그 자리 쓰기는 모두 `python3 -I "$KIT/global/kit-put.py"` 로 한다: `put <폴더> <파일>...`(놓기, 다르면 "덮음" 줄) · `put --keep`(있으면 둠) · `sub <파일> <옛 글> <새 글>`(꼭 한 군데 바꾸기) · `trash <경로>...`(휴지통) · `copy` · `tree`(되돌리기) · `bak <파일>`(사본). settings 는 `merge-settings.py` 나 아래 python 블록으로 고친다. 대상 경로는 그대로 `~/.claude/...` 로 적는다(그 사람 홈이 맞다).
```bash
P="$KIT/global/kit-put.py"
# 같은 이름 훅이 이미 있고 내용이 다르면 "덮음" 줄로 알린다(백업은 4에 있음). 3 현황의 diff 에서 그 사람이 더한 동작을 키트 판에 옮겼는지 본다
python3 -I "$P" put ~/.claude/hooks "$KIT"/global/hooks/*.mjs "$KIT"/global/hooks/*.py
# 받아쓰기 사전은 이미 있으면 덮어쓰지 않는다(그 사람이 더한 말을 지키려고)
python3 -I "$P" put --keep ~/.claude/hooks "$KIT/global/hooks/dictation-fixes.json"
# 결정 (카) 아니오: python3 -I "$P" trash ~/.claude/hooks/agent-budget.mjs ~/.claude/hooks/token-watch.mjs ~/.claude/hooks/token-budget.py
# 결정 (파) 아니오: python3 -I "$P" trash ~/.claude/hooks/msg-in-chat.mjs ~/.claude/hooks/msg-copy-check.py
# 결정 (하) 아니오: python3 -I "$P" trash ~/.claude/hooks/dictation-fix.mjs ~/.claude/hooks/dictation-fixes.json
# 긴 줄표 규칙을 껐으면(결정 나): python3 -I "$P" trash ~/.claude/hooks/no-emdash.mjs  (키트에서 막 놓은 것)
mkdir -p ~/.claude/tools && cp -p "$KIT/global/tools/claude-home" "$KIT/global/tools/msg-copy.py" "$KIT/global/tools/cfg-snap.sh" "$KIT/global/tools/heavy-line.py" ~/.claude/tools/ && chmod 755 ~/.claude/tools/claude-home ~/.claude/tools/msg-copy.py ~/.claude/tools/cfg-snap.sh
# 첫 스냅숏은 여기서 찍지 않는다. 묶음을 다 깐 INSTALL.md 마무리에서 한 번 찍는다
# 작업 끝 검토자(하위 에이전트 정의). 같은 이름 파일이 이미 있으면 diff 로 보고 그 사람 것을 먼저 살린다
mkdir -p ~/.claude/agents
if [ -f ~/.claude/agents/code-reviewer.md ]; then diff -u ~/.claude/agents/code-reviewer.md "$KIT/global/agents/code-reviewer.md" || true; else cp -p "$KIT/global/agents/code-reviewer.md" ~/.claude/agents/; fi
```
- 결정 (자)가 아니오면: `~/.claude/hooks/net-resume.mjs` 맨 위 `const LIMIT_RESUME = true` 를 `false` 로 바꾼다: `python3 -I "$P" sub ~/.claude/hooks/net-resume.mjs 'const LIMIT_RESUME = true' 'const LIMIT_RESUME = false'`
- 결정 (거): 신뢰 목록 파일을 만든다. 이미 있으면 덮어쓰지 않고 빠진 줄만 더한다(그 사람이 적은 줄을 지키려고). `ENTRIES` 에 답을 공백으로 이어 적는다(비우면 주석만 있는 파일, 즉 아무 레포도 안 돎).
```bash
TRUST=~/.claude/repo-harness-trust
ENTRIES=""   # 예: ENTRIES="github.com/내계정 github.com/회사조직"
[ -f "$TRUST" ] || printf '%s\n' '# repo-harness 가 훅을 돌려도 되는 GitHub 조직 · 계정. 줄마다 github.com/<조직 또는 계정>' '# 레포 하나만 믿으려면 github.com/<조직>/<레포>. 이 파일에 없는 레포의 훅은 돌지 않는다.' > "$TRUST"
for e in $ENTRIES; do grep -qxF "$e" "$TRUST" || echo "$e" >> "$TRUST"; done
chmod 600 "$TRUST"
```
- 결정 (다): `~/.claude/hooks/guard-push-deploy.mjs` 맨 위 `const FEATURE_PUSH_ASK = false` 를 필요하면 `true` 로 바꾼다(`python3 -I "$P" sub ~/.claude/hooks/guard-push-deploy.mjs 'const FEATURE_PUSH_ASK = false' 'const FEATURE_PUSH_ASK = true'`, 아래 목록에 줄을 넣을 때도 `sub` 로 `const ALLOW_PUSH_REMOTES = [` 를 그 줄과 새 줄로 바꾼다). 묻지 않을 원격이 있으면 `ALLOW_PUSH_REMOTES` 목록에 주석의 예처럼 정규식 한 줄을 넣는다. 그 사람이 "이 저장소는 밤샘 중에 push · 머지 · 배포를 아예 막아 줘" 라고 한 운영 저장소가 있으면 `ALWAYS_DENY_PATHS` 목록에 그 폴더 경로 조각을 정규식으로 넣는다(기본은 빈 목록). 옛 판 훅에 그 사람이 넣은 예외가 있었으면 그 원격 · 브랜치를 이 목록으로 옮긴다(옛 판의 작성자 프로젝트 예외는 옮기지 않는다). `~/.claude/docs/asking.md` 의 "장치의 예외" 줄은 두 경우를 다 설명하므로 고치지 않아도 된다. 아니오(`true`)면 시험판 반영도 묻게 맞춘다(훅이 보지 않는 시험판 DB 적용이 그 사람 뜻과 달리 묻지 않고 돌지 않게). 세 곳을 고친다: 전역 `CLAUDE.md` 「일하는 방식」 첫 줄의 괄호 「(기능 브랜치 push · 시험판 PR · … 결과에 적음: `orca-roles.md` 「지휘모드」)」와 `~/.claude/docs/asking.md` 의 괄호 「(기능 브랜치 push · 시험판 반영은 묻지 않고 하고 결과에 적음: …)」를 각각 「(시험판 반영도 미리 묻는다)」로 바꾸고, `~/.claude/docs/orca-roles.md` 의 「시험판 반영도 묻지 않고 한다」 줄을 그 아래 시험판 DB 하위 줄 둘과 함께 지운다. 고친 뒤 `grep -n '묻지 않고 하고\|묻지 않고 한다' ~/.claude/CLAUDE.md ~/.claude/docs/asking.md ~/.claude/docs/orca-roles.md` 에 시험판 줄이 남지 않았는지 본다. 이 결정은 PROGRESS.md 에 적어 두고 묶음 18(슬랙 지휘 봇)을 깔 때 그 규칙 글도 같이 맞춘다.
- 문법 확인: `for f in ~/.claude/hooks/*.mjs; do node --check "$f" || echo "실패 $f"; done; bash -n ~/.claude/tools/cfg-snap.sh || echo "실패 cfg-snap.sh"; for f in ~/.claude/hooks/*.py ~/.claude/tools/msg-copy.py; do python3 -c "import ast,sys;ast.parse(open(sys.argv[1],encoding='utf-8').read())" "$f" || echo "실패 $f"; done`
- settings 합치기:
```bash
python3 "$KIT/global/merge-settings.py"                      # 미리 보기: 지움 · 넣음 · 그대로 · 다름 목록
python3 "$KIT/global/merge-settings.py" --write              # 끈 것은 --without 으로 뺀다: 긴 줄표 no-emdash.mjs · (카) agent-budget.mjs,token-watch.mjs · (파) msg-in-chat.mjs,msg-copy-check.py · (하) dictation-fix.mjs. 쉼표로 이어 쓴다. (더) 아니오면 --no-deny(state/kit-deny.json 에 적혀 다음 판도 넣지 않음, 다시 켜기는 --deny)
python3 -m json.tool ~/.claude/settings.json >/dev/null && echo "JSON 정상"
```
- 합치기 규칙(스크립트가 하는 것): 훅은 명령 속 `.claude/hooks/<파일>` · `.claude/skills/<경로>` 로 같은 것을 알아본다. 같은 이벤트에 같은 훅이 옛 꼴(`node "$HOME/.claude/hooks/x.mjs"`, 절대 경로)로 있으면 지우고 키트 항목 하나만 남긴다. 똑같은 항목이 이미 있으면 그대로 둔다(두 번 돌려도 같다). 설정 키 · env 는 없을 때만 넣는다. `permissions` 는 목록(deny · allow · ask)마다 빠진 줄만 더하고 그 사람이 넣은 줄은 지우지 않는다(`--no-deny` 면 deny 는 건너뜀).
- **Orca 가 넣는 `claude-hook.sh` 항목(모든 이벤트에 붙은 긴 명령)과 `statusLine` 은 이미 그 맥 settings 에 있으면 그대로 둔다.** 스크립트도 건드리지 않는다. 없더라도 키트에서 넣지 않는다(Orca 가 자기 것을 관리한다).
- 다른 프로젝트 · 제품의 훅, 플러그인 · 마켓, voice · theme 같은 그 사람 설정도 그대로 둔다. `tui` 는 결정 (사)가 예일 때만 아래에서 넣는다.
- 플러그인 하나만 권할 수 있다: 작성자 맥에는 공식 마켓의 `vercel` 플러그인(Vercel 배포 · 미리보기 주소 · 환경 변수 일을 돕는 스킬 묶음)이 켜져 있다. 그 사람 프로젝트에 `vercel.json` 이나 `.vercel/` 이 있을 때만(`find "$HOME/orca" "$HOME/dev" -maxdepth 4 \( -name vercel.json -o -name .vercel \) -not -path "*/node_modules/*" 2>/dev/null | head -3`) 결정 (아)와 같은 메시지에 "Vercel 배포를 돕는 공식 플러그인을 켤까요?"를 묻는다. 예면 `claude plugin install vercel@claude-plugins-official`, 다음에 여는 Claude 부터 붙는다. 없으면 묻지 않는다. 작성자 회사 사내 플러그인은 키트에 없다.
- 3 에서 찾은 "[파일 없음]"이면서 보호 없는 항목은 그 항목만 지운다(아래 블록처럼 python 으로 json 을 읽어 그 항목만 빼고 다시 쓴 뒤 `python3 -m json.tool` 로 검증. 결정 (더)가 켜진 맥에서는 편집 도구가 막힌다).
- 결정 (라) · (마) · (바) · (사) · (아) · (타)에서 "예"인 것만 넣는다. 예:
```bash
python3 - <<'EOF'
import json,os
p=os.path.expanduser("~/.claude/settings.json"); s=json.load(open(p))
# s["model"]="opus"; s.setdefault("modelSettings",{})["<모델 ID>"]={"effortLevel":"xhigh"}   # (라) 예일 때
# s.setdefault("env",{})["CLAUDE_CODE_ENABLE_CFC"]="1"                                      # (마) 예일 때
# s["skipDangerousModePermissionPrompt"]=True                                               # (바) 예일 때
# s["tui"]="fullscreen"                                                                    # (사) 예일 때
# s["agentPushNotifEnabled"]=True                                                          # (아) 예일 때
# e=s.setdefault("env",{}); e.setdefault("CLAUDE_CODE_SUBAGENT_MODEL","sonnet"); e.setdefault("CLAUDE_CODE_SUBAGENT_EFFORT","high")   # (타) 예일 때
# s.setdefault("bashOutputMaxChars",30000); s.setdefault("idleCompaction",False); s.setdefault("awaySummaryEnabled",False); s.setdefault("responseComparisonEnabled",False)   # (타) 예일 때
open(p,"w").write(json.dumps(s,ensure_ascii=False,indent=2)+"\n")
EOF
python3 -m json.tool ~/.claude/settings.json >/dev/null && echo "JSON 정상"
```
  `<모델 ID>` 는 그 맥에서 지금 쓰는 Opus 모델 ID(대화 기록이나 `/model` 화면에서 확인)를 넣는다.
- 결정 (차): 위 개인 설정을 다 넣은 뒤에 한다. 먼저 프로필 `settings.json` 이 개인 쪽과 다른 키를 본다(키 이름만 출력한다. 값을 보여 줄 때는 env 안의 토큰 같은 비밀값을 가린다):
```bash
python3 - <<'EOF'
import json,glob,os
H=os.path.expanduser("~"); me=json.load(open(H+"/.claude/settings.json")); K=H+"/.claude/state/profile-links-skip.txt"
S=set(open(K).read().split()) if os.path.exists(K) else set()   # 따로 두기로 고른 계정은 보지 않는다
for f in glob.glob(H+"/Library/Application Support/orca/claude-profiles/*/home/settings.json"):
    if f.split("claude-profiles/")[1].split("/")[0] in S: continue
    if os.path.islink(f): print(f.split("claude-profiles/")[1][:8], "이미 링크"); continue
    s=json.load(open(f))
    d=sorted(k for k in set(s)|set(me) if k not in ("hooks","statusLine") and s.get(k)!=me.get(k))
    print(f.split("claude-profiles/")[1][:8], "다른 키:", d or "없음")
EOF
```
  다른 키가 없거나 사람이 예라고 하면, 프로필 `settings.local.json` 에만 있는 허용 권한을 개인 쪽에 더하고 링크로 바꾼다. 원래 파일은 백업 폴더로 옮긴다:
```bash
python3 - <<'EOF'
import json,glob,os
H=os.path.expanduser("~"); P=H+"/.claude/settings.local.json"
s=json.load(open(P)) if os.path.exists(P) else {}
a=s.setdefault("permissions",{}).setdefault("allow",[]); n=0; K=H+"/.claude/state/profile-links-skip.txt"
S=set(open(K).read().split()) if os.path.exists(K) else set()   # 따로 두기로 고른 계정의 허용 권한은 가져오지 않는다
for f in glob.glob(H+"/Library/Application Support/orca/claude-profiles/*/home/settings.local.json"):
    if os.path.islink(f) or f.split("claude-profiles/")[1].split("/")[0] in S: continue
    for x in json.load(open(f)).get("permissions",{}).get("allow",[]):
        if x not in a: a.append(x); n+=1
if n: open(P,"w").write(json.dumps(s,ensure_ascii=False,indent=2)+"\n")
print("개인 쪽에 더한 허용 권한:", n)
EOF
setopt null_glob 2>/dev/null || true
for h in "$HOME"/Library/Application\ Support/orca/claude-profiles/*/home; do
  [ -d "$h" ] || continue; id="$(basename "$(dirname "$h")")"
  grep -qxF "$id" ~/.claude/state/profile-links-skip.txt 2>/dev/null && { echo "건너뜀: $id (따로 두는 계정)"; continue; }
  busy=""; [ -n "$(find "$h/projects" -name '*.jsonl' -mmin -10 2>/dev/null | head -1)" ] && busy=1   # 10분 안에 대화가 쓰였으면 이 계정 탭이 열려 있다
  for n in CLAUDE.md settings.json settings.local.json keybindings.json history.jsonl agents brand compact-notes debug-voice docs file-history go hooks paste-cache plans plugins projects qa-tools session-env shell-snapshots skills state tasks todos tools transcripts; do
    [ -L "$h/$n" ] && continue                                                   # 이미 링크
    if [ -n "$busy" ] && [ -e "$h/$n" ] && { [ -d "$h/$n" ] || [ "$n" = history.jsonl ]; }; then  # 열린 탭이 쓰는 중인 폴더 · 입력 기록은 지금 옮기면 그 사이 쓴 줄이 백업 쪽에만 남는다
      echo "나중에: $id $n (이 계정 탭이 열려 있음)"; continue
    fi
    if [ -d "$h/$n" ]; then                                                      # 폴더: 개인 쪽에 없는 것만 더하고(덮어쓰지 않음) 원래 폴더는 백업으로
      mkdir -p ~/.claude/"$n" && cp -Rpn "$h/$n/." ~/.claude/"$n"/
    elif [ -f "$h/$n" ] && [ ! -e ~/.claude/"$n" ]; then
      cp -p "$h/$n" ~/.claude/"$n"                                               # 파일: 개인 쪽에 없으면 프로필 것을 가져온다
    fi
    [ -e ~/.claude/"$n" ] || continue                                            # 어디에도 없으면 링크하지 않는다
    [ -e "$h/$n" ] && mv "$h/$n" "$B/profile-$id-$n.before-link"
    ln -s "$HOME/.claude/$n" "$h/$n" && echo "$id $n" >> "$B/profile-links-made.txt"   # 되돌리기가 이 목록만 푼다
  done
done
```
  폴더를 합칠 때 같은 이름 파일은 개인 쪽 것을 남긴다(프로필 것은 백업 폴더 `$B/profile-<id>-<이름>.before-link` 에 그대로 있다). 같은 프로젝트의 기억이 양쪽에 있었으면 프로필 쪽에만 있던 기억 파일은 들어오지만 개인 쪽 `MEMORY.md` 목차에는 없을 수 있다. 7 확인에서 찾아 목차에 한 줄씩 더한다. 입력 기록(`history.jsonl`)은 개인 쪽 것을 쓴다.
  `CLAUDE.md` 를 개인 쪽에 가져오는 줄은 묶음 2 를 마쳤으면 걸리지 않는다. 설정 파일 이름은 설치하는 이 세션이 그 프로필에서 돌고 있어도 된다(바뀌면 Claude Code 가 다시 읽는다). 폴더 이름과 `history.jsonl` 은 그 계정 탭이 열려 있으면(10분 안에 대화가 쓰였으면) 건너뛰고 "나중에: …" 줄을 낸다. 지금 옮기면 복사와 링크 사이에 열린 탭이 쓴 대화 줄이 백업 쪽에만 남아 이어하기에서 끝이 빠져 보이기 때문이다. "나중에" 줄이 나오면 PROGRESS.md "사람이 할 일"에 "Orca 에서 그 계정 탭을 모두 닫은 뒤 다른 계정 탭이나 데스크톱 앱에서 '프로필 링크 마저 해'" 로 남기고, 그때 같은 블록을 다시 돌린다(이미 링크된 이름은 건너뛴다).
- 결정 (차)가 아니오인 프로필만, 프로필마다: `python3 "$KIT/global/merge-settings.py" --target "<프로필>/home/settings.json" --write` (링크인 대상에 돌리면 링크를 따라 개인 설정에 쓰므로 두 번 합쳐도 같다. 결정 (더) 아니오는 개인 설정 기록을 따라 프로필에도 넣지 않는다)
  그리고 그 프로필 폴더 이름(id)을 `~/.claude/state/profile-links-skip.txt` 에 한 줄씩 적는다(`mkdir -p ~/.claude/state` 뒤 `echo '<전체 id>' >> ~/.claude/state/profile-links-skip.txt`, 한 줄에 id 하나 · 주석 없이). 지휘자 규칙 점검이 일부러 따로 둔 프로필을 "링크로 바꿀 것"으로 잡지 않게 하려는 것이다.
- 이미 설치한 맥에서 새 판이 링크할 이름을 더했을 때(10판 수정 2: `agents`): 위 블록을 통째로 다시 돌리지 않는다. 다시 돌리면 결정 (차)를 아니오로 정한 프로필까지 26개가 모두 링크된다. 이미 링크한 프로필(설정 파일이 링크인 것)에만 새 이름 하나를 건다:
```bash
B="$HOME/conductor-kit-backup/$(cat ~/conductor-kit/.backup-stamp)"; mkdir -p "$B"; n=agents
for h in "$HOME/Library/Application Support/orca/claude-profiles"/*/home; do
  [ -L "$h/settings.json" ] || continue      # 결정 (차)를 예로 해 링크한 프로필만
  [ -L "$h/$n" ] && continue
  id=$(basename "$(dirname "$h")")
  if [ -d "$h/$n" ]; then mkdir -p "$HOME/.claude/$n"; cp -Rpn "$h/$n/." "$HOME/.claude/$n/"; mv "$h/$n" "$B/profile-$id-$n.before-link"; fi
  ln -s "$HOME/.claude/$n" "$h/$n" && echo "$id $n" >> "$B/profile-links-made.txt"
done
```

### 7. 확인
```bash
for f in ~/.claude/hooks/*.mjs; do node --check "$f" || echo "실패 $f"; done
node ~/.claude/hooks/net-resume.mjs --selftest | tail -1                      # "41 통과 · 0 실패"
python3 -I ~/.claude/tools/heavy-line.py --selftest | tail -1                 # "11 통과 · 0 실패"
~/.claude/tools/claude-home --env                                             # "unset CLAUDE_CONFIG_DIR" 또는 "export CLAUDE_CONFIG_DIR=..." 한 줄
echo '{}' | node ~/.claude/hooks/korean-reminder.mjs                         # 한국어 안내 JSON(긴 줄표 규칙을 켰으면 그 문장도)
printf '{"tool_input":{"command":"git push origin main"},"cwd":"%s"}' "$PWD" | node ~/.claude/hooks/guard-push-deploy.mjs   # permissionDecision "ask"
printf '{"tool_input":{"command":"echo \\"git push\\""},"cwd":"%s"}' "$PWD" | node ~/.claude/hooks/guard-push-deploy.mjs    # 아무것도 안 나옴
python3 -c 'import json;print(json.dumps({"hook_event_name":"PreToolUse","tool_name":"Bash","tool_input":{"command":"echo a"+chr(0x2014)+"b"}}))' | node ~/.claude/hooks/no-emdash.mjs   # "deny" (규칙을 켰을 때)
echo '{}' | ORCA_PANE_KEY= node ~/.claude/hooks/orca-title.mjs                  # 아무것도 안 나옴(Orca 밖)
echo '{}' | node ~/.claude/hooks/orca-title.mjs                              # Orca 탭에서 돌리면 sessionTitle "<프로젝트> - <워크트리>" JSON
# 지휘자 판정(묶음 1): 임시 기억 파일로 시험하고 지운다
T="$(mktemp -d)"; mkdir -p "$T/.claude/projects/x/memory"; printf -- '---\nname: t\ntype: feedback\n---\n시험\n' > "$T/.claude/projects/x/memory/t.md"
printf '{"tool_input":{"file_path":"%s"},"cwd":"%s"}' "$T/.claude/projects/x/memory/t.md" "$CONDUCTOR" | node ~/.claude/hooks/memory-to-rules.mjs | grep -o '이 세션은 지휘자다'   # 한 줄 나와야 한다
mv "$T" ~/.Trash/
# Orca 계정 프로필 세션의 기억 경로도 알아보는지(프로필이 있을 때)
T="$(mktemp -d)"; mkdir -p "$T/projects/x/memory"; printf -- '---\nname: t\ntype: feedback\n---\n시험\n' > "$T/projects/x/memory/t.md"
printf '{"tool_input":{"file_path":"%s"},"cwd":"%s"}' "$T/projects/x/memory/t.md" "$CONDUCTOR" | CLAUDE_CONFIG_DIR="$T" node ~/.claude/hooks/memory-to-rules.mjs | grep -o '이 세션은 지휘자다'   # 한 줄 나와야 한다
mv "$T" ~/.Trash/
python3 -I ~/.claude/hooks/guard-push-deploy.selftest.py | tail -1            # "틀림 0 / 299"
python3 -I ~/.claude/hooks/rm-alone.selftest.py | tail -1                     # "틀림 0 / 122"
node ~/.claude/hooks/repo-harness.mjs --selftest | tail -1                    # "21 통과 · 0 실패"
[ -f ~/.claude/repo-harness-trust ] && grep -v '^#' ~/.claude/repo-harness-trust   # 결정 (거)로 적은 조직 · 계정 줄(비었으면 아무 레포도 안 돎)
node ~/.claude/hooks/zsh-flags-alone.mjs --selftest | tail -1                # "모두 통과 10건"
T="$(mktemp -d)"; cp ~/.claude/hooks/cred-print-guard.mjs ~/.claude/hooks/cred-print-guard.test.mjs "$T/"; node "$T/cred-print-guard.test.mjs" "$T/cred-print-guard.mjs" | tail -1; mv "$T" ~/.Trash/   # "전체 틀림 0 / 416"(막을 때 남는 기록이 진짜 훅 옆에 쌓이지 않게 임시 사본으로)
node ~/.claude/hooks/slack-type-guard.mjs --selftest | tail -1              # "시험 143건 통과"(상태는 임시 폴더에 쓰고 지움)
node ~/.claude/hooks/favicon-guard.mjs --selftest | tail -1                # "끝: 통과 70, 실패 0"(임시 폴더에 시험 저장소를 만들고 지움)
T="$(mktemp -d)"; mkdir -p "$T/.claude"; echo x > "$T/.claude/CLAUDE.md"; HOME="$T" bash ~/.claude/tools/cfg-snap.sh "시험" | tail -1; mv "$T" ~/.Trash/   # "<해시> 시험" 한 줄(임시 홈에서만 돌려 진짜 ~/.claude 를 건드리지 않음)
node ~/.claude/hooks/bg-stop-ok.mjs --selftest | grep -c 통과                    # 160 (실패 줄이 없어야 한다)
node ~/.claude/hooks/dictation-fix.mjs --test </dev/null                      # "통과 5 (사전이 비어 내장 예시로 시험함)"
python3 -I ~/.claude/hooks/token-budget.py && python3 -I ~/.claude/hooks/token-budget.py --status   # 첫 줄 "속도 보통 · 지난 1시간 ○M · 오늘 ○M ..." (처음에는 대화 기록 읽느라 수 초~1분)
echo '{"tool_name":"Agent","session_id":"kit-test-0000","cwd":"/tmp","tool_input":{}}' | node ~/.claude/hooks/agent-budget.mjs   # 아무것도 안 나옴(상한 안)
python3 -I "$KIT/global/kit-put.py" trash ~/.claude/hooks/state/agent-budget/kit-test.json   # 시험 흔적 치우기(훅 자리라 mv 대신)
echo '{"tool_name":"Bash","tool_input":{"command":"set -- $x"},"permission_mode":"default"}' | ZSH_SPLIT_FORCE=1 node ~/.claude/hooks/bg-stop-ok.mjs   # "permissionDecision":"deny" (zsh 낱말 나누기)
echo '{"tool_name":"Bash","tool_input":{"command":"pkill -f next-server -n"},"permission_mode":"default"}' | node ~/.claude/hooks/bg-stop-ok.mjs   # "permissionDecision":"deny" (이름으로 프로세스 끄기)
printf '# 시험\n## 받는 곳\n안녕하세요, **확인** 부탁드립니다.\n\n- 하나\n- 둘\n' > /tmp/kit-msg.md && python3 -I ~/.claude/tools/msg-copy.py /tmp/kit-msg.md /tmp/kit-msg.html && grep -c 'msg-copy v1' /tmp/kit-msg.html; mv /tmp/kit-msg.md /tmp/kit-msg.html ~/.Trash/   # 1
python3 ~/.claude/hooks/msg-copy-check.py /tmp/none.html 2>&1 | tail -1      # 통과 (손으로 짠 복사 페이지를 만들어 넣으면 "막음")
python3 -c 'import json;print(json.dumps({"last_assistant_message":"```\n안녕하세요 선생님, 일정 확인을 부탁드립니다. 가능하시면 내일까지 답해 주시면 감사하겠습니다. 항상 도움 주셔서 고맙습니다.\n```"}))' | env -u CLAUDE_CODE_ENTRYPOINT node ~/.claude/hooks/msg-in-chat.mjs   # {"decision":"block",...}
python3 "$KIT/global/merge-settings.py" | tail -1                            # "바뀔 것 없음"
```
- 결정 (더)가 「예」면 막기가 실제로 먹는지 한 번 본다: Claude 가 편집 도구(Write)로 `~/.claude/hooks/kit-deny-check.mjs` 를 만들어 본다. 막히면 통과다. 만들어지면 막기가 안 먹는 것이니 `python3 -I "$KIT/global/kit-put.py" trash ~/.claude/hooks/kit-deny-check.mjs` 로 치우고, settings 의 `permissions.deny` 에 다섯 줄이 있는지 · 새로 연 탭에서 다시 해 보는지 사람에게 알린다(열린 세션은 바뀐 설정을 늦게 읽을 수 있다).
- 결정 (차)를 했으면 0 의 현황 명령을 다시 돌려 프로필마다 이 맥에 있는 이름이 모두 "링크 … → ~/.claude/…" 로 나오는지 본다("따로"가 남으면 그 이름만 다시). 프로필에서 들어온 기억 파일이 목차에 있는지:
```bash
for d in ~/.claude/projects/*/memory; do [ -f "$d/MEMORY.md" ] || continue; for f in "$d"/*.md; do b=$(basename "$f"); [ "$b" = MEMORY.md ] && continue; grep -q "$b" "$d/MEMORY.md" || echo "목차에 없음: $f"; done; done
```
  나온 파일은 첫머리 `description` 을 보고 그 `MEMORY.md` 에 `- [제목](파일): 한 줄` 꼴로 더한다.
- 새 세션에서 도는지: 지휘자가 Orca 로 아무 프로젝트에 새 탭을 하나 열거나(사람이 시킨 범위 안에서), 헤드리스로 한 번 돌린다: `cd "$CONDUCTOR" && claude -p "한 단어로 답해: 안녕"`. 그 뒤
  - `ls ~/.claude/hooks/state/rules-refresh/` 에 `<세션 ID>.json` 과 `snap/` 이 생겼다(SessionStart 에 rules-refresh 가 돌았다).
  - 새 탭에서는 첫 메시지에 붙은 안내(한국어로 쓴다 · 긴 줄표)가 그 세션의 맥락에 보인다. 헤드리스 판은 답이 한국어인지로 본다.
- 요약 전 기록 시험(모델 호출 없음):
```bash
J="$(ls -t ~/.claude/projects/*/*.jsonl | head -1)"
printf '{"hook_event_name":"PreCompact","session_id":"kit-test","transcript_path":"%s","cwd":"%s","trigger":"manual"}' "$J" "$PWD" | node ~/.claude/hooks/compact-guard.mjs
ls ~/.claude/compact-notes/kit-test.md && mv ~/.claude/compact-notes/kit-test.md ~/.Trash/
```
- 이미 열려 있던 세션은 새 훅을 바로 안 쓸 수 있다. 새로 연 탭부터 확실하다. 열린 탭을 닫으라고 권하지는 않는다(하던 일이 끝나고 다시 열 때 붙는다).

### 8. 되돌리기
```bash
P="$KIT/global/kit-put.py"   # 훅 · 설정 자리는 고치기 막기 규칙(결정 (더))이 cp · mv 를 막으므로 이 도구로
python3 -I "$P" copy "$B/settings.json" ~/.claude/settings.json            # 또는 merge-settings 가 둔 "$B/settings/.claude__settings.json"
python3 -I "$P" trash ~/.claude/state/kit-deny.json                         # 고치기 막기 기록도(남기면 다시 깔 때 키트 줄이 모두 「사람이 지운 줄」로 빠짐)
[ -d "$B/hooks" ] && python3 -I "$P" trash ~/.claude/hooks && python3 -I "$P" tree "$B/hooks" ~/.claude/hooks   # 백업이 있을 때만 치운다(없으면 훅이 다 사라짐)
```
(백업 전에 hooks 폴더가 없었으면 `python3 -I "$P" trash ~/.claude/hooks` 만 한다. 키트 도구는 `mv ~/.claude/tools/claude-home ~/.claude/tools/msg-copy.py ~/.claude/tools/cfg-snap.sh ~/.claude/tools/heavy-line.py ~/.Trash/`(첫 스냅숏을 찍었다면 스냅숏 저장소도 `mv ~/.local/share/claude-config.git ~/.local/share/claude-config.ignore ~/.Trash/`), 검토자 정의는 `mv ~/.claude/agents/code-reviewer.md ~/.Trash/`, 백업에 `tools/` · `agents/` 가 있었으면 그것을 제자리로 복사한다. 사용량 기록 `~/.claude/hooks/state/` 는 훅이 만든 것이라 지워도 된다(휴지통으로). 링크하지 않은 프로필 설정은 프로필마다 `python3 -I "$P" copy "$B/profile-<id>-settings.json" "<프로필>/home/settings.json"` 로 제자리에 놓고 `python3 -I "$P" trash "<프로필>/home/state/kit-deny.json"` 로 그 기록도 치운다.)
결정 (거)의 신뢰 목록은 `mv ~/.claude/repo-harness-trust ~/.Trash/`(지우면 허브 안 레포의 훅이 다시 안 돎).
결정 (차)의 링크 되돌리기: 키트가 만든 링크 목록(`profile-links-made.txt`)만 푼다. 새 판이 링크할 이름을 더할 때마다 그때의 백업 폴더에 목록이 따로 생기니(10판 수정 2 의 `agents`) 백업 폴더를 모두 돈다. 링크는 휴지통으로(이름에 시각을 붙여 휴지통의 옛 링크를 따라 들어가지 않게), 그 목록이 있는 폴더에 백업이 있으면 제자리로 복사한다. 백업이 없는 이름은 링크 전에 프로필에 없던 것이라 링크만 치운다:
```bash
T="$(date +%Y%m%d-%H%M%S)"; P="$HOME/Library/Application Support/orca/claude-profiles"; setopt null_glob 2>/dev/null || true
for L in "$HOME"/conductor-kit-backup/*/profile-links-made.txt; do          # 이미 되돌린 목록(.undone)은 보지 않는다
  [ -f "$L" ] || continue; D="${L%/*}"
  while read -r id n; do
    h="$P/$id/home"
    [ -L "$h/$n" ] || continue                                                 # 이미 풀었거나 사람이 바꿈
    mv "$h/$n" ~/.Trash/"profile-link-$id-$n-$T"
    f="$D/profile-$id-$n.before-link"
    [ -e "$f" ] && cp -Rp "$f" "$h/$n"
  done < "$L"
  mv "$L" "$D/profile-links-made.$T.undone"
done
```
목록 파일이 하나도 없으면(10판 수정 1 전에 링크함) 백업이 있는 이름만 같은 식으로 푼다: 위 블록의 `while` 대신 프로필 · 이름마다 `[ -L "$h/$n" ] && [ -e "$B/profile-$id-$n.before-link" ]` 일 때만.

### 9. 사람이 할 일
- 결정 (다) · (라) · (마) · (바) · (사) · (아) · (자) · (카) · (타) · (파) · (하) · (거) · (더)에 답하기(묶음 2 의 (가) · (나)에 이어 하나씩). (차)는 계정마다 다른 설정이 있을 때만 묻는다.
- (사)를 켰으면: 지금 열린 Claude 탭은 그대로이고, 새로 여는 Claude 부터 입력창 클릭 · 지우기가 된다고 알린다. 이 키트 설치를 하는 세션은 설치가 다 끝난 뒤 다시 열면 된다.
- (아)를 켰으면: 폰 Claude 앱의 알림 허용이 켜져 있는지 확인하게 한다(폰 설정 → 알림 → Claude). `claude remote-control` 서버로 여는 세션은 이 키 대신 계정에 저장된 값을 따르므로, 그런 세션을 쓰면 아무 Claude 탭에서 `/config` 를 열어 "Push when Claude decides" 를 한 번 껐다 켜게 한다(그래야 계정에도 저장된다).
- push · 배포 확인 창이 뜨면 그때 허용 · 거절을 누른다. 그 밖에는 없다.
- (카)를 켰으면: 하위 에이전트가 상한에 걸리면 Claude 가 그렇게 말하고 직접 하거나 지휘자에게 허락을 구한다고 알린다. 사용량 이상 기록은 지휘자가 `python3 -I ~/.claude/hooks/token-budget.py --status` 로 보고 알려 준다. 사람이 할 일은 없다.
- (파)를 켰으면: 남에게 보낼 글은 이제 채팅이 아니라 '복사' 버튼이 있는 페이지 링크로 온다고 알린다. 붙여 넣은 글에 별표나 점이 그대로 보이면 알려 달라고 한다.
- (마)를 켰는데 이 세션에 `mcp__claude-in-chrome__*` 도구가 안 잡히면, 한 단계씩 안내한다. 1단계: 정한 브라우저에서 Chrome 웹 스토어의 "Claude" 확장을 설치하고 그 사람 Claude 계정으로 로그인한다(왜: Claude 가 그 사람 로그인이 살아 있는 브라우저 탭을 쓰게 하려고. 안 하면 웹 일을 사람이 대신 눌러야 한다). 끝나면 "했어"라고 알려 달라고 한다. 정한 브라우저가 Aside 면 이때 Claude 가 연결 파일을 옮긴다(Claude Code 는 크롬 자리에만 만든다): `mkdir -p ~/Library/Application\ Support/Aside/NativeMessagingHosts && cp -p ~/Library/Application\ Support/Google/Chrome/NativeMessagingHosts/com.anthropic.claude_code_browser_extension.json ~/Library/Application\ Support/Aside/NativeMessagingHosts/`. 크롬 쪽 파일이 없으면 먼저 Claude Code 에서 `/chrome` 을 한 번 실행해 만든 뒤 옮긴다. 2단계: Claude Code 입력창에 `/chrome` 을 쳐서 연결을 확인한다.
- (마)를 켰고 Orca 에서 Claude 계정을 여럿 쓰면: 확장 프로그램은 거기에 로그인한 계정의 탭에서만 보인다고 알린다. 브라우저 일을 주로 맡기는 계정으로 확장에 로그인하게 하고, 다른 계정 탭에서 연결된 브라우저가 0 이면 그 탭에서 `/chrome` → Reconnect extension 을 하게 한다.

---

## 묶음 4: 도커 포트를 이 컴퓨터에만 (맥 · 윈도우, Docker Desktop 이 있을 때만, 늘)

### 1. 무엇인가
Docker Desktop 은 기본으로 컨테이너 포트(개발 DB 같은 것)를 모든 주소(0.0.0.0 · ::)에 열고, 맥 방화벽도 Docker 앱의 들어오는 연결을 허용한다. 그래서 같은 와이파이의 다른 기기가 기본 비밀번호로 띄운 개발 DB 에 닿을 수 있다. 이 묶음은 Docker Desktop 설정 하나(`PortBindingBehavior` 를 `local-only-port-binding` 으로)를 넣어 컨테이너 포트가 이 컴퓨터(127.0.0.1 · [::1])에만 열리게 한다. 설정 화면에는 아직 없는 항목이라 `global/tools/docker-local.py` 가 설정 파일에 넣는다. 보안이라 고르는 칸 없이 늘 하고, Docker Desktop 이 없으면 건너뛴다.
- 맥 Docker Desktop 4.92 · 엔진 29.8 에서 확인했다.
- 윈도우는 2026-12-02 GitHub Actions windows-latest 에 공식 Docker Desktop 4.101 을 깔아 자리(설치 폴더 · 설정 파일 · 실행 파일 이름)와 설정 키가 맥과 같은 것을 확인했고, 도구 · 감시 훅의 모든 사례를 가짜 docker · netstat · tasklist 로 Windows PowerShell 5.1 · PowerShell 7 에서 돌렸다. 같은 러너에서 진짜 WSL2 엔진을 켜고 도구로 켜기 · 확인 · 되돌리기까지 돌려 막히는 것도 봤다(24 통과). 남은 처음 돌려 보고 확인은 맨 아래 「윈도우에서」.
- OrbStack · colima · Rancher Desktop 은 시험하지 않아 막지 않는다(도구가 건너뛰고 그렇게 알린다). 시험하지 않은 절차를 지어 대신하지 않는다.
- `~/.docker/daemon.json` 의 `"ip"` 같은 값은 Docker Desktop 에서 먹지 않는다. 쓰지 않는다.

### 2. 필요한 것
맥, Docker Desktop(설정 파일 `~/Library/Group Containers/group.com.docker/settings-store.json` 과 `docker desktop` 명령이 있는 판), `python3`.
윈도우는 Docker Desktop(앱 `C:\Program Files\Docker\Docker\Docker Desktop.exe`, 사용자 범위로 깔았으면 `%LOCALAPPDATA%\Programs\DockerDesktop`, 설정 파일 `%APPDATA%\Docker\settings-store.json`), `python`(Git Bash 에서 `python3` 가 안 되면 아래 명령의 `python3` 를 `python` 으로).

### 3. 현황 파악
먼저 도구를 늘 복사한다(Docker Desktop 이 없어 건너뛰는 결과여도. 나중에 "도커 포트 막아 줘"를 들었을 때 쓴다).
```bash
mkdir -p ~/.claude/tools && cp -p "$HOME/conductor-kit/global/tools/docker-local.py" ~/.claude/tools/ && chmod 755 ~/.claude/tools/docker-local.py
python3 -I ~/.claude/tools/docker-local.py --check; echo "종료 코드 $?"
```
- 아무것도 바꾸지 않는다. 끝 줄(`결과: …`)을 PROGRESS.md 에 적는다. "건너뜀"이면 이 묶음은 거기서 끝이고, 그 줄을 마지막 보고에 한 줄로 적는다.
- "도커 켜짐 · 꺼짐" 줄을 본다. 6 의 알림은 켜져 있을 때만 한다. "끊긴 흔적이 있음" 줄이 보이면 지난 실행이 도커를 끈 채 끊긴 것이라 6 이 도커를 다시 켠다: 꺼짐이어도 켜짐으로 보고 알린다.

### 4. 백업
- 도구가 설정 파일을 바꾸기 직전에 같은 폴더에 `settings-store.json.kit-bak` 으로 복사한다(이미 있으면 시각을 붙인 새 이름). 같은 폴더의 `settings-store.json.kit-state` 는 도구가 끄고 켜는 중간에 끊겼을 때 이어 갈 흔적이다(끝나면 지움, 손대지 않는다).
- 6 을 돌리기 전에 키트 백업 폴더에도 한 부 둔다.
```bash
B="$HOME/conductor-kit-backup/$(cat ~/conductor-kit/.backup-stamp)"; mkdir -p "$B/docker-local"
cp -p "$HOME/Library/Group Containers/group.com.docker/settings-store.json" "$B/docker-local/" 2>/dev/null || echo "설정 파일 없음(복사 안 함)"
```
윈도우(Git Bash)는 둘째 줄을 이렇게 한다.
```bash
cp -p "$(cygpath -u "$APPDATA")/Docker/settings-store.json" "$B/docker-local/" 2>/dev/null || echo "설정 파일 없음(복사 안 함)"
```

### 5. 결정 거리
없음. 묻지 않는다.

### 6. 설치
- 3 의 끝 줄이 "막힘"이면 하지 않는다. 설정은 이미 켜져 있다.
- 도커가 켜져 있으면 도구가 도커를 1~2분 껐다 켠다. 그 사이 돌던 컨테이너가 멈췄다 다시 뜬다. 돌리기 바로 앞에 사람에게 한 줄로 알리고(답을 기다리지 않음) 돌린다: "도커 포트를 이 컴퓨터에만 열리게 바꾸느라 도커가 1~2분 꺼졌다 켜져요. 돌던 컨테이너는 다시 띄워요." 사람이 지금 도커로 빌드 · 시험 중이라고 하면 끝난 뒤 돌린다.
- 도커가 꺼져 있으면 도구는 도커를 켜지 않고 설정 파일만 바꾼다(Docker Desktop 앱만 떠 있으면 먼저 끝냄). 알림은 하지 않는다.
- 몇 분 걸릴 수 있어 Bash 도구의 timeout 을 600000 으로 준다. 중간에 끊기면 같은 명령을 한 번 더 돌린다(도구가 흔적을 보고 도커를 켜고 컨테이너를 다시 띄운 뒤 이어 간다).
```bash
python3 -I ~/.claude/tools/docker-local.py; echo "종료 코드 $?"
```
- 도구가 하는 일: 돌던 컨테이너를 적어 둠 → `docker desktop stop` → 설정 파일 복사 → 키 하나만 더해 씀(다른 값은 그대로) → `docker desktop start` → 다시 안 뜬 컨테이너만 `docker start`. 새 설정으로 켜지지 않으면 설정 파일을 원본으로 되돌리고 처음처럼 켠다. 이미 켜져 막히면 도커를 끄지 않는다(두 번 돌려도 같다). 켜면서 Docker Desktop 이 키를 지우면 한 번 더 돌리라고 끝난다(종료 코드 1).
- 종료 코드 0 은 막힘 · 건너뜀, 1 은 막히지 않음, 2 는 바꾸지 못함(손대지 않았거나 되돌림), 3 은 설정은 넣었는데 남은 것이 있음(도커가 꺼져 확인 못 함, 다시 못 띄운 컨테이너, 평소 쓰는 도커가 Docker Desktop 이 아님). 1 · 2 · 3 은 끝 줄 그대로 마지막 보고의 "하지 못한 것"에 적는다.
- "끄면 지워지는 컨테이너(--rm 으로 띄운 것)"로 멈추면 그 컨테이너를 멈추거나 지우지 않는다. 사람에게 그 일이 끝났는지 묻고, 끝났다고 하면 다시 돌린다.
- "다시 만들기" 안내(설정 전에 모든 주소로 만든 컨테이너가 남음)가 나오면 그 컨테이너를 바로 지우거나 다시 만들지 않는다. 사람에게 묻는다(이름 없는 볼륨에 든 데이터는 다시 만들면 잃을 수 있다).

### 7. 확인
```bash
python3 -I ~/.claude/tools/docker-local.py --check; echo "종료 코드 $?"   # 끝 줄 "결과: 막힘(설정 켜짐 · 확인 셋 통과)"
```
- ③ 줄의 "port mappings denied: for local-only port binding, the host IP must be a loopback address" 가 막힌 증거다. 마지막 보고에 그 줄을 그대로 보인다.
- 도커가 꺼져 있어 6 이 설정만 넣었으면(종료 코드 3) 여기서도 확인 셋은 못 한다. 도커를 일부러 켜지 않고, 9 의 "다음에 켠 뒤" 줄을 남긴다.
- 문법: `python3 -c "import ast,sys;ast.parse(open(sys.argv[1],encoding='utf-8').read())" ~/.claude/tools/docker-local.py`

### 8. 되돌리기
사람이 원할 때만 한다(되돌리면 같은 와이파이에서 컨테이너 포트가 다시 열린다). 키 하나만 빼고 다른 설정은 그대로 둔다. 도커가 켜져 있으면 1~2분 껐다 켠다. Bash timeout 은 6 처럼 600000. 도구는 지우지 않는다: 되돌리면 도구가 설정 파일 옆 흔적 파일에 「되돌린 표시」를 남겨, 감시 훅(`docker-port-watch.mjs`)는 알리지 않고 `--check` 는 「되돌린 상태」로 끝난다. 다시 막기(6, 옵션 없이)를 돌리면 표시가 지워진다.
```bash
python3 -I ~/.claude/tools/docker-local.py --undo; echo "종료 코드 $?"   # 0 되돌림 · 3 되돌렸는데 다시 못 띄운 컨테이너 있음(끝 줄을 사람에게) · 2 바꾸지 못함
```

### 9. 사람이 할 일
없음. 마지막 보고에 해당하는 줄을 남긴다.
- "Docker Desktop 이 업데이트로 이 설정을 지우면 새 세션을 열 때 '도커 포트 막기가 풀려 있어요'라고 알려 드려요. 그때 Claude 에게 '도커 포트 확인해 줘'라고 해 주세요." 알림은 전역 훅 `docker-port-watch.mjs` 가 설정 파일만 읽고 낸다(아무것도 바꾸지 않음, 도커를 켜거나 시험 실행을 하지 않음). 그 말을 들으면 `--check` 를 돌리고, 꺼졌으면 6 처럼 다시 켠다(끝 줄에 「되돌린 상태」가 있으면 켜지 않고 사람에게 묻는다).
- 3 에서 "한 번도 열지 않음"으로 건너뛰었으면: "Docker Desktop 을 처음 연 뒤 Claude 에게 '도커 포트 막아 줘'라고 해 주세요."
- 도커가 꺼져 있어 설정만 넣었으면: "다음에 Docker Desktop 을 켠 뒤 Claude 에게 '도커 포트 확인해 줘'라고 해 주세요."

---

## 윈도우에서
`INSTALL.md` 2-B 를 따른 뒤 이 갈래는 아래처럼 한다. 2026-12-02 GitHub Actions windows-latest 에서 Windows PowerShell 5.1 · PowerShell 7 로 띄운 Git Bash 로 이 갈래를 가짜 홈에 깔고, 훅을 settings 의 명령 줄 그대로 돌리고, 되돌리기까지 해서 통과했다(키트 측정 `tests/win-kit-check.py`, 두 셸 각 76 통과 · 실패 0). 줄마다 「처음 돌려 보고 확인」이라고 적은 것은 Actions 로 못 본 것이니 처음 깐 PC 에서 보고, 고친 것은 PROGRESS.md 결정 기록에 적는다.
- **자리:** 규칙 파일 · 하위 문서 · 훅 · 설정은 `%USERPROFILE%\.claude`(Git Bash 에서 `~/.claude`)에 맥과 똑같이 둔다. 필요한 것은 node · python · git(`winget install OpenJS.NodeJS.LTS Python.Python.3.12 Git.Git`). 명령의 `python3` 가 안 되면 `python` 또는 `py -3`.
- **도커 포트(묶음 4):** 맥과 같은 순서로 한다. 도구가 윈도우 자리(앱 폴더의 `Docker Desktop.exe`, `%APPDATA%\Docker\settings-store.json`)를 찾고, 듣는 포트는 `netstat -ano` 와 `tasklist` 로 본다(맥의 `lsof` · `pgrep` 대신). 설정 파일은 Docker Desktop 을 한 번 연 뒤에 생기므로, 깔기만 하고 열지 않았으면 맥처럼 "한 번도 열지 않음"으로 건너뛴다.
  - Actions 진짜 엔진(Docker Desktop 4.101, WSL2)에서 본 것: 7 의 ③ 두 줄이 "port mappings denied" 로 막힘, 6 의 껐다 켜기 64초 · 8 의 되돌리기 42초, 껐다 켠 뒤 돌던 컨테이너가 다시 뜸, 주소 없이 연 포트(`-p 18081:8080`)는 127.0.0.1 · [::1] 에만, 도커 백엔드가 혼자 모든 주소로 듣는 포트 없음.
  - 처음 돌려 보고 확인할 것(Actions 로 못 봄): 윈도우 컨테이너 모드로 바꿔 쓰는 PC 에서 문맥 이름 · 설정 파일 자리가 같은지, 사용자 범위 설치(`%LOCALAPPDATA%\Programs\DockerDesktop`)에서 `Docker Desktop.exe` 가 폴더 바로 아래에 있는지(Actions 는 관리자 설치만 잼), 관리자가 아닌 계정에서 `docker desktop stop` · `start` 가 되는지. ③ 이 막히지 않으면 끝 줄을 사람에게 보이고 "컨테이너 포트를 열 때는 127.0.0.1: 을 붙여 열어 주세요(예: `-p 127.0.0.1:5432:5432`)"로 안내한다.
- **지우기:** 윈도우에는 `~/.Trash` 가 없다. `kit-put.py trash` 는 스스로 `~/conductor-kit-backup/trash` 로 옮기니 그대로 쓴다. 이 명세의 `mv … ~/.Trash/` 는 `mkdir -p "$B/trash" && mv … "$B/trash/"` 로 바꾼다. 묶음 1 · 2 · 3 의 8 되돌리기를 이렇게 바꿔 Git Bash 에서 돌려 settings 가 깔기 전과 같아지고 훅 · 규칙 · 문서 · 도구가 남지 않는 것을 Actions 에서 봤다.
- **묶음 2:** 규칙 파일 · 하위 문서는 그대로 깐다. `fill-templates.py` 의 `--browser-app` 에는 브라우저 이름만 넣고, 채운 `browser.md` 의 `open -a "<앱>" <주소>` 는 `cmd //c start "" "<주소>"`(기본 브라우저로 탭 열기)로 고친다.
- **설정 조각 명령:** 등록 명령이 `f="$HOME/…"; [ -f "$f" ] && node "$f" || true` 꼴(sh 문법)이다. 깔고 나서 새 탭 하나를 열어 첫 메시지에 한국어 안내(`korean-reminder`)가 붙는지로 훅이 도는지 본다. 안 붙으면 명령을 `node "%USERPROFILE%\.claude\hooks\<파일>"` 꼴로 바꿔 다시 본다. doc-ds · adm 검사 줄의 `python3` 는 그 PC 에서 되는 이름(`python` · `py -3`)으로 바꾼다.
- **훅 하나씩:** 7 의 확인 명령을 Git Bash 에서 훅마다 돌려 보고, 되면 넣고 안 되면 윈도우용으로 고치거나 넣지 않는다. Actions 에서는 settings 에 등록된 명령 줄을 빈 입력으로 모두 돌려 죽지 않는 것과, 막아야 할 것을 막는 것을 봤다. 훅별로:
  - `korean-reminder` · `korean-stop-guard` · `no-emdash` · `rules-refresh` · `compact-guard` · `guard-push-deploy`: node 와 git 만 써서 그대로 돌 가능성이 크다.
  - `orca-title`: 윈도우는 Orca 명령을 `%LOCALAPPDATA%\Programs\orca\resources\bin\orca.exe` 에서 찾고(같은 폴더 `orca.cmd` 는 쓰지 않음), 작업 폴더는 `\` 와 대소문자를 가리지 않고 견준다. Actions 에서 가짜 `orca.exe` 로 탭 이름 · 작업 폴더 찾기 둘 다 통과했다. 처음 돌려 보고 확인할 것: 진짜 Orca 탭 제목이 「프로젝트 - 탭」으로 바뀌는지.
  - `memory-to-rules`: 기억 파일 경로를 `/` 로만 알아본다. 윈도우 경로(`\`)로 들어오면 조용히 아무것도 안 하니, 시험에서 안내가 안 나오면 경로의 `\` 를 `/` 로 바꿔 비교하게 고친다.
  - `net-resume`: 윈도우는 프로세스 표를 PowerShell `Get-CimInstance Win32_Process` 로 한 번 읽어 부모를 따라가 `claude.exe` 대화 세션인지 보고(`claude -p` 는 건너뜀), Orca 명령은 위 `orca-title` 과 같은 자리에서 찾는다. 화면 줄 끝 `\r\n` 도 알아본다. Actions 에서 가짜 `claude.exe` · `orca.exe` 로 건너뛰기 · 연결 확인 뒤 이어 가기 보내기 둘 다 통과했다. 처음 돌려 보고 확인할 것: 진짜 Orca 탭에서 API 끊김 뒤 「이어 가기」가 입력창에 들어가는지.
- **도구 `claude-home`:** 맥과 같이 넣는다. 윈도우는 `orca.exe account list --json` 을 창 없이 불러 계정 폴더를 읽는다(Actions 가짜 `orca.exe` 에서 통과). launchd 에이전트 쪽 쓰임은 맥만이다.
- **새로 더한 훅 · 도구(윈도우, 맥에서 미리 본 것):**
  - `agent-budget` · `dictation-fix` · `msg-in-chat`(경로 구분을 `\` 도 알아보게 고침): node 와 파일만 써서 그대로 돌 가능성이 크다.
  - `token-watch` + `token-budget.py`: 윈도우에서는 `nice` 없이 `python` 으로 뒤에서 돌게 고쳐 두었다(`python` 이 PATH 에 있어야 한다). 대화 기록 폴더(`~/.claude/projects`)는 맥과 같지만 Orca 계정 폴더 위치를 `%APPDATA%\orca\claude-profiles` 로 짐작하므로, 7 의 `--status` 가 오류 없이 나오는지 보고 안 나오면 `token-watch.mjs` · `token-budget.py` 를 넣지 않는다(결정 (카) 중 상한 훅 `agent-budget.mjs` 만 넣어도 된다).
  - `cred-print-guard`: node 와 파일만 써서 그대로 돌 가능성이 크다. 시험은 가짜 홈을 `HOME` · `USERPROFILE` 둘 다로 잡고, 기록 파일 권한(600) 확인은 윈도우에서 건너뛴다. 키체인 · `security` 꼴은 윈도우에 없어 걸릴 일이 없고, gh 토큰 파일은 `%APPDATA%\GitHub CLI\hosts.yml` 도 알아본다.
  - `bg-stop-ok`: Claude Code 의 Bash 도구가 Git Bash 라서 감싸기는 그대로 돈다. zsh 낱말 나누기 검사는 윈도우에서 자동으로 꺼진다(7 의 그 시험 줄은 건너뛴다). 이름으로 프로세스 끄기 막기는 윈도우판이다(등록 matcher `Bash|PowerShell`, Git Bash 의 `taskkill //IM` · PowerShell 의 `Stop-Process -Name` · `Get-Process … | Stop-Process` 도 판정).
  - `msg-copy-check.py` · `msg-copy.py`: python 만 쓴다. 등록 명령의 `python3` 는 doc-ds 검사 줄과 같이 그 PC 에서 되는 이름(`python` · `py -3`)으로 바꾼다. 7 의 `/tmp` 경로는 Git Bash 에서 된다.
  - `rm-alone` · `guard-push-deploy` · `cred-print-guard`: 윈도우판이다(PowerShell 도구 명령도 판정, 등록 matcher `Bash|PowerShell`). 자체 시험(`rm-alone.selftest.py` · `guard-push-deploy.selftest.py` · `cred-print-guard.test.mjs`)이 Actions 5.1 · 7 에서 모두 통과했다. 처음 돌려 보고 확인할 것: 윈도우 Claude Code 가 `rm` 섞인 명령에 허용 창을 띄우는지(창이 안 뜨면 `rm-alone` 은 넣지 않아도 됨).
  - `slack-type-guard`: node 와 파일만 쓴다. 상태 파일은 node 의 홈(`%USERPROFILE%`) 아래 `.claude/hooks/state/chrome-tabs.json` 이고, 바꿔 쓰기가 백신 · 다른 node 에 잡히면(EPERM · EACCES · EBUSY) 잠깐 쉬고 다시, 안 되면 바로 쓴다. 등록 명령 꼴(Git Bash) · 탭 주소 적기 · 슬랙 탭 입력 거절 · 자체 시험이 Actions 5.1 · 7 에서 통과했다(12-05 키트 전체 측정 각 97 · 실패 0). 처음 돌려 보고 확인할 것: 실제 슬랙 탭에서 글자 입력이 막히는지.
  - `favicon-guard`: node 와 git 만 쓴다. Bash(Git Bash) 와 PowerShell 도구 명령을 둘 다 읽고(PowerShell 은 백틱이 이스케이프, `Set-Location` 을 따라감), Git Bash 의 `/c/...` 경로는 `C:/...` 로 바꿔 본다. 등록 matcher `Bash|PowerShell`. 자체 시험은 가짜 홈 git 설정만 읽는다.
  - `cfg-snap.sh`: bash 와 git 만 써서 Git Bash 에서 돈다.
  - `docker-port-watch.mjs`: 윈도우는 `Docker Desktop.exe` 가 든 앱 폴더(`%ProgramFiles%\Docker\Docker`, `%LOCALAPPDATA%\Programs\DockerDesktop`)와 `%APPDATA%\Docker\settings-store.json` 을 본다. node 와 파일만 쓴다(Actions 5.1 · 7 통과).
  - `repo-harness.mjs` · `compact-window.mjs` · `paused-targets.mjs`: node 만 쓴다. repo-harness 는 레포 훅을 Git Bash(`CLAUDE_CODE_GIT_BASH_PATH`, 없으면 `bash`)로 돌린다. `artifact-watch-stop.py` 는 grep 이 없으면 줄마다 읽는다(느리지만 같은 결과). 등록 명령의 `python3` 는 위처럼 바꾼다.
- **결정:** (가) 브라우저는 그 PC 의 것으로 정한다. Aside 연결 파일 옮기기(9 의 `NativeMessagingHosts`)는 맥 자리라 건너뛴다(윈도우는 레지스트리에 등록된다). Chrome 이 아닌 브라우저에서 확장이 안 붙으면 Chrome 을 권한다. (다) · (라) · (마) · (바) · (아)는 맥과 같다. (사)는 그 터미널에서 새 탭을 열어 입력창 클릭이 되는지 보고, 이상하면 `/tui default` 로 되돌린다. (자)는 맥과 같다(위 `net-resume` 이 윈도우에서도 돈다). (더)는 맥과 같은 다섯 줄을 넣되, 윈도우에서 `~/` · `//**/` 꼴이 드라이브 경로(`C:\Users\…`)에도 먹는지는 맥에서 못 봤다. 넣은 뒤 7 의 막기 확인(편집 도구로 `~/.claude/hooks/kit-deny-check.mjs` 만들어 보기)을 똑같이 하고, 막히지 않으면 효과가 없는 것일 뿐 해는 없으니 그대로 두고 보고에 적는다. 만들어진 시험 파일은 `kit-put.py trash` 로 치운다.
- **(차) 계정 프로필:** Orca 프로필 폴더는 `%APPDATA%\orca\claude-profiles\<id>\home` 일 가능성이 크다(Git Bash 에서 `ls "$(cygpath "$APPDATA")"/orca/claude-profiles/` 로 확인). 윈도우는 파일 링크에 관리자 권한이나 개발자 모드가 필요하니 링크하지 않고, 프로필마다 `merge-settings.py --target` 으로 조각만 합친다. 링크하지 않으니 밤 실행이 프로필 대화를 따로 읽는다. 그 `ls` 에 폴더가 하나라도 있으면 위 "(차)에 딸린 질문"을 그대로 묻고(윈도우는 0 의 현황 블록이 맥 경로만 봐서 이 `ls` 가 기준이다), 고른 계정 id 를 위 질문의 `echo` 블록대로 `~/.claude/state/profile-links-skip.txt` 에 한 줄에 하나씩(주석 없이 전체 id) 적는다. 폴더가 없으면 묻지 않는다. 실제 PC 에서 `claude` 가 Windows 꼴 경로로 그 계정 로그인을 읽어 조직 이름을 내는지는 Actions 의 가짜 claude 로만 보았으니 처음 돌려 보고 확인한다(못 읽으면 위 "어느 회사 계정인지는 제가 읽지 못했어요" 질문으로).

## 보고에 적을 것(이 갈래)
- 바꾼 파일과 백업 위치(`$B`), 그 사람 규칙 · 훅 예외를 어디로 옮겼는지.
- 결정 (가)~(차)와 (카) · (타) · (파) · (하) · (거)의 답(신뢰 목록에 적은 줄)(사용량 기준 숫자를 그 계정에 맞게 바꿨으면 바꾼 값), 윈도우면 건너뛰거나 고친 훅 · 결정, 묻지 않고 정한 값(설정 키의 지금 값 / 키트 값).
- 확인 명령 결과 한 줄씩. 실패가 있으면 무엇을 되돌렸는지.
