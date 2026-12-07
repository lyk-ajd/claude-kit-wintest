#!/bin/zsh
# 아이폰 음성 메모 → 지식 저장소 inbox/memo. run.sh process 가 1분마다 부른다(권한 없이 돈다).
#   음성 메모 폴더는 이 스크립트가 읽지 않는다. 전용 실행 파일 bin/voice-archive-vmcopy(launchd voicememo 예약,
#   전체 디스크 접근 권한은 그 파일에만)가 state/vm-stage 로 복사해 두면, 여기서는 확인 · 바꾸기(.qta) · 옮기기만 한다.
#   fetch-voicememos.sh       실제 처리
#   fetch-voicememos.sh -n    미리보기 (옮기거나 지우지 않음)
export PATH="/opt/homebrew/bin:/usr/local/bin:/usr/bin:/bin"
KB=${VA_KB:-$HOME/VoiceArchive}
AH=${AGENT_HOME:-${0:A:h:h}}
ST=$AH/state; STAGE=$ST/vm-stage; BAD=$ST/vm-bad
LOG=${VA_VM_LOG:-$ST/voicememos.log}
DRY=0; [[ $1 == -n ]] && DRY=1
TRIES=5       # 소리를 못 읽는 복사본은 이만큼(분) 다시 본 뒤 vm-bad 로 빼고, 원본이 바뀌면 다시 복사하라는 표시(vm-recopy)를 남긴다
MARGIN=43200  # start_after 보다 12시간 앞까지는 받는다(파일 이름 시각의 시간대가 확실하지 않아 새 녹음을 놓치지 않게)

say() { (( DRY )) && { print -r -- "$*"; return; }; print -r -- "$(date '+%F %T') $*" >> "$LOG"; }
once() {   # 같은 알림은 하루 한 줄만
  local key=$1; shift; local mark=$ST/.vm-$key-$(date +%F)
  [[ -e $mark ]] && return; (( DRY )) || { rm -f "$ST"/.vm-$key-*(N); touch "$mark"; }; say "$*"
}

# 복사 파일이 남긴 상태 한 줄(state/vm-status: "<시각> ok|nodir|noperm|err …")
now=$(date +%s)
if [[ -r $ST/vm-status ]]; then
  read -r t s rest < "$ST/vm-status"
  case $s in
    noperm) once noperm "음성 메모 폴더를 못 읽음: 시스템 설정 > 개인정보 보호 및 보안 > 전체 디스크 접근 권한 에 $AH/bin/voice-archive-vmcopy 를 더하고 켜기" ;;
    nodir)  once nodir "음성 메모 폴더가 아직 없음: 이 맥에서 음성 메모 앱을 한 번 열고, 설정에서 iCloud 음성 메모를 켜기" ;;
    err)    once err "음성 메모 복사 오류: $s $rest" ;;
  esac
  # 10분 넘게 그대로인 것을 두 번 잇달아 볼 때만(잠자기에서 깨면 이 예약이 복사 예약보다 먼저 돌 수 있음)
  if (( now - ${t:-0} > 600 )); then
    [[ $(cat "$ST/.vm-stale-seen" 2>/dev/null) == "${t:-0}" ]] && once stale "음성 메모 복사가 10분 넘게 안 돎: launchctl print gui/$(id -u)/com.user.agents.voice-archive.voicememo 로 확인, 안 되면 zsh install.sh 다시"
    (( DRY )) || print -r -- "${t:-0}" > "$ST/.vm-stale-seen"
  else
    (( DRY )) || rm -f -- "$ST/.vm-stale-seen"
  fi
else
  once nostatus "음성 메모 복사가 아직 한 번도 안 돎: 전용 실행 파일 · voicememo 예약을 확인(zsh install.sh 다시)"
fi

[[ -d $STAGE ]] || exit 0
files=("$STAGE"/[^.]*.(m4a|qta|M4A|QTA)(N.))
(( ${#files} )) || exit 0
command -v ffprobe >/dev/null || { once noffprobe "ffprobe 가 없어 음성 메모를 옮기지 못함: brew install ffmpeg"; exit 0; }
(( DRY )) || mkdir -p "$KB/inbox/memo"

start=$(python3 -I -c 'import json,sys; print(json.load(open(sys.argv[1])).get("start_after") or "")' "$KB/settings.json" 2>/dev/null)
lim=0
if [[ -n $start ]]; then lim=$(date -j -f '%Y-%m-%d %H:%M' "$start" +%s 2>/dev/null) || lim=0; (( lim )) && (( lim -= MARGIN )); fi

old=0
for f in $files; do
  name=${f:t}
  # 녹음 시각: 복사 파일이 DB 에서 읽어 둔 것(.when-), 없으면 이름 앞 "YYYYMMDD HHMMSS", 없으면 파일 시각
  side=$STAGE/.when-$name; ts=
  [[ -f $side && ! -L $side ]] && ts=$(head -c 20 "$side" | tr -cd '0-9')
  if [[ -z $ts && $name =~ '^([0-9]{8})[ _-]?([0-9]{6})' ]]; then ts=$(date -j -f '%Y%m%d%H%M%S' "${match[1]}${match[2]}" +%s 2>/dev/null); fi
  [[ -z $ts ]] && ts=$(stat -f %m "$f")
  stamp=$(date -r "$ts" +%y%m%d_%H%M%S)

  if (( lim && ts < lim )); then   # 맥에서 iCloud 음성 메모를 처음 켜면 예전 녹음이 한꺼번에 내려온다
    (( DRY )) || rm -f -- "$f" "$side"; (( old++ )); continue
  fi
  # 소리가 읽히는지(덜 받은 파일 등)
  if ! ffprobe -v error -show_entries format=duration -of csv=p=0 "$f" >/dev/null 2>&1; then
    (( DRY )) && { say "아직 못 읽음: $name"; continue; }
    tf=$ST/.vm-try-${name:r}; n=$(( $(cat "$tf" 2>/dev/null || echo 0) + 1 )); echo $n > "$tf"
    if (( n >= TRIES )); then
      mt=$(stat -f %m "$f")   # 복사본 시각 = 복사할 때 원본 시각
      mkdir -p "$BAD" "$ST/vm-recopy"; mv -f -- "$f" "$BAD/"; rm -f -- "$tf" "$side"
      print -r -- "$mt" > "$ST/vm-recopy/$name"
      say "소리를 못 읽어 빼 둠: $name → state/vm-bad (원본이 바뀌면, 곧 녹음이 이어지거나 다 받으면 다시 복사)"
    fi
    continue
  fi

  out="$KB/inbox/memo/음성 메모 $stamp.m4a"
  [[ -e $out ]] && out="$KB/inbox/memo/음성 메모 ${stamp}_${name:r}.m4a"
  (( DRY )) && { say "옮길 것: $name → ${out:t}"; continue; }
  if [[ ${name:e:l} == m4a ]]; then
    mv -f -- "$f" "$out" || continue
  else   # .qta(새 음성 메모 형식): 첫 소리 트랙만 m4a 로. 그대로 옮기기가 안 되면 다시 인코딩
    tmp=$ST/.vm-conv.m4a; rm -f -- "$tmp"
    ffmpeg -nostdin -v error -y -i "$f" -map 0:a:0 -c:a copy -f mp4 "$tmp" 2>/dev/null \
      || ffmpeg -nostdin -v error -y -i "$f" -map 0:a:0 -c:a aac -b:a 128k -f mp4 "$tmp" 2>/dev/null \
      || afconvert -f m4af -d aac "$f" "$tmp" 2>/dev/null \
      || { once "conv-${name:r}" "바꾸기 실패: $name(다음 주기에 다시 봄)"; rm -f -- "$tmp"; continue; }
    touch -r "$f" "$tmp" 2>/dev/null
    mv -f -- "$tmp" "$out" || continue
    rm -f -- "$f"
  fi
  rm -f -- "$side" "$ST/.vm-try-${name:r}"
  say "옮김: $name → ${out:t}"
done
(( old && ! DRY )) && say "설치 전 녹음 $old 개는 처리하지 않음(start_after $start 보다 12시간 넘게 앞)"
(( old && DRY )) && say "설치 전 녹음 $old 개는 처리하지 않을 예정"
exit 0
