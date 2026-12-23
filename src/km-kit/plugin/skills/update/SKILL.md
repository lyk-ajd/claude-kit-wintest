---
name: update
description: 이 컴퓨터에 깔린 Claude 활용 키트를 새 버전으로 올린다. 사용자가 「키트 업데이트해 줘」 · 「키트 새 버전 깔아 줘」 · 「세팅 업데이트」라고 하거나, 새 버전 알림을 보고 「그래 해 줘」라고 할 때만 쓴다. 사용자가 말하지 않았는데 스스로 시작하지 않는다. Claude Code 자체 업데이트, 다른 프로그램 업데이트에는 쓰지 않는다.
---

# 키트 업데이트

사용자에게 하는 말은 처음부터 끝까지 한국어로, 쉬운 말로 한다. 새 버전 꾸러미는 이 플러그인 안에 이미 받아져 있어 인터넷에서 다시 받지 않는다.

1. `~/conductor-kit/PROGRESS.md` 를 본다. 아래 꾸러미의 SHA-256 앞 12자리가 새 버전 값으로 적혀 있고 업데이트가 안 끝났으면 이어서 하는 중이다. 2~3번은 건너뛰고 그 파일의 "다음 할 일"부터 한다.
2. 꾸러미가 온전한지 본다. 다르면 풀지 말고 멈춘 뒤 "받은 파일이 온전하지 않아요. 플러그인을 다시 받아 주세요"라고 알린다.
   ```bash
   cd "${CLAUDE_PLUGIN_ROOT}/kit" && { shasum -a 256 -c SHA256 2>/dev/null || sha256sum -c SHA256; } && cat SHA256
   ```
3. 옛 키트를 옮기고 푼다(`/` 로 시작하거나 `..` 이 든 경로가 있으면 풀지 않고 멈춘다).
   ```bash
   P="${CLAUDE_PLUGIN_ROOT}/kit/setup-kit.tar.gz"
   if tar -tzf "$P" | grep -Eq '^/|(^|/)\.\.(/|$)'; then echo "멈춤: 이상한 경로"; else
     B="$HOME/conductor-kit-backup/$(date +%Y%m%d-%H%M)"
     if [ -d "$HOME/conductor-kit" ]; then mkdir -p "$B" && mv "$HOME/conductor-kit" "$B/conductor-kit-이전판"; fi
     mkdir -p "$HOME/conductor-kit" && tar -xzf "$P" -C "$HOME/conductor-kit" --strip-components 1 && ls "$HOME/conductor-kit/INSTALL.md"
   fi
   ```
4. 여기가 지휘자 프로젝트의 main 탭(`~/.claude/conductor-project` 첫 줄의 폴더)이 아니면 `~/conductor-kit/INSTALL.md` 2절 0번(자리 잡기)부터 한다.
5. `~/conductor-kit/INSTALL.md` 6절(새 버전을 받았을 때)대로 끝까지 한다. 컴퓨터 종류, 깔린 버전, 바뀐 것은 스스로 찾는다.
   - 깔린 것은 묻지 않고 올리고, 바꾸기 전에 백업한다.
   - 묻는 것은 넷뿐이다: 사용자가 고친 곳과 겹치는 것(항목마다 추천 먼저), 새로 생긴 앱 · 프로그램, 사용자 규칙 가운데 어긋나거나 낡은 것(마음대로 고치지 않음), 처음에 골랐는데 못 깐 것.
   - 끝나면 설치 기록을 남기고 찾은 버전 · 넣은 것 · 물어서 정한 것 · 안 깐 것 · 백업 위치를 표로 보인다.
6. 끊기면 `~/conductor-kit/PROGRESS.md` 부터 잇는다.
