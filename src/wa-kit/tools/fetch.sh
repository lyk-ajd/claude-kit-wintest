#!/bin/zsh
# 개인 구글 드라이브 voice-inbox/{memo,call} → 지식 저장소 inbox/ 로 옮긴다.
# rclone move 는 받은 뒤 크기·해시를 확인하고 나서 드라이브 원본을 지운다(--drive-use-trash=false: 휴지통 거치지 않음 = "바로 지움").
#   fetch.sh       실제 이동
#   fetch.sh -n    미리보기 (아무것도 옮기거나 지우지 않음)
export PATH="/opt/homebrew/bin:/usr/local/bin:/usr/bin:/bin"
REMOTE=${VA_REMOTE:-gdrive}; KB=${VA_KB:-$HOME/VoiceArchive}
if ! rclone listremotes 2>/dev/null | grep -qx "$REMOTE:"; then   # 아이폰(드라이브 안 씀)이면 늘 이 길이라 하루 한 줄만
  M=${0:A:h:h}/state/.no-remote-$(date +%F); [[ -e $M ]] && exit 0
  mkdir -p "${M:h}"; rm -f "${M:h}"/.no-remote-*(N); touch "$M"
  echo "$(date '+%F %T') rclone 원격 '$REMOTE' 없음 → 받기 건너뜀(오늘은 더 적지 않음)"; exit 0
fi
FLAGS=(--min-age 20s --drive-use-trash=false --retries 3 --log-level NOTICE
       --include '*.{m4a,mp3,wav,aac,amr,3gp,ogg,opus,flac,mp4,M4A,MP3,WAV,AAC,AMR,MP4}')
[[ $1 == -n ]] && FLAGS+=(--dry-run)
mkdir -p "$KB/inbox"
# 공용 client_id 경고는 1분마다 찍히므로 하루 한 줄만 남긴다 (개인 키 전환 단계는 PHONE.md)
ST=${0:A:h:h}/state; mkdir -p "$ST"; MARK=$ST/.client-id-notice-$(date +%F)
rclone move "$REMOTE:voice-inbox" "$KB/inbox" $FLAGS 2>&1 | while IFS= read -r line; do
  if [[ $line == *"shared Google Drive client_id"* ]]; then
    [[ -e $MARK ]] && continue
    rm -f "$ST"/.client-id-notice-*(N); touch "$MARK"
  fi
  print -r -- "$(date '+%F %T') rclone: $line"
done
