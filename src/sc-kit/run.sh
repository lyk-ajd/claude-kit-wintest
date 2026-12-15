#!/bin/zsh
# 슬랙 지휘 봇 워커 실행(launchd KeepAlive 가 부름)
#   run.sh           워커 켜기(꺼지면 launchd 가 30초 뒤 다시 켬)
#   run.sh --check   점검만(토큰 · 채널 읽기 · Orca 탭 목록, 슬랙에 글을 올리지 않음)
#   run.sh --setup   봇이 들어간 「사람 한 명 + 봇」 채널을 찾아 config.json 쓰기
#   run.sh --title <제목>  config.json 의 지휘자 탭 제목만 바꿈(지휘자 폴더에 탭이 여럿일 때)
H=${0:A:h}
export SC_HOME=${SC_HOME:-$H}
export PATH=/opt/homebrew/bin:/usr/local/bin:/usr/bin:/bin:$PATH
# 설치 때 쓴 node(nvm · volta 처럼 셸 PATH 에만 있는 node 도 launchd 에서 찾게, install.sh 가 적음). 없거나 지워졌거나 22 아래가 됐으면 PATH 에서
nodever() { "$1" -p 'process.versions.node.split(".")[0]' 2>/dev/null }
NODE=$(cat "$SC_HOME/state/node-path" 2>/dev/null)
v=0
[[ -n $NODE && -x $NODE ]] && v=$(nodever "$NODE")
if (( ${v:-0} < 22 )); then
  NODE=$(command -v node) || { print "node 가 없음(brew install node, nvm · volta 면 zsh install.sh 다시)" >&2; exit 1; }
  v=$(nodever "$NODE")
fi
(( ${v:-0} >= 22 )) || { print "node 22 이상이 필요함(지금 ${v:-모름}, $NODE). node 를 바꿨으면 zsh install.sh 다시($SC_HOME/state/node-path 를 새로 적음)" >&2; exit 1; }
# 설치 때 찾은 Orca 명령(launchd 의 짧은 PATH 로는 못 찾는 곳일 수 있어, install.sh 가 적음). SC_ORCA_BIN 을 따로 줬으면 그것
if [[ -z ${SC_ORCA_BIN:-} ]]; then
  O=$(cat "$SC_HOME/state/orca-path" 2>/dev/null)
  [[ -n $O && -x $O ]] && export SC_ORCA_BIN=$O
fi
mkdir -p "$SC_HOME/state" && chmod 700 "$SC_HOME/state"

if [[ -z $1 ]]; then
  # 자꾸 다시 켜지면(10분에 5번 넘게) 한 시간에 한 번 맥 알림. 조용히 죽어 있는 봇을 막는다(보류 봇 run.sh 꼴).
  ST=$SC_HOME/state
  now=$(date +%s)
  print -r -- $now >> "$ST/starts"
  tail -n 20 "$ST/starts" > "$ST/starts.tmp" && mv "$ST/starts.tmp" "$ST/starts"
  recent=$(awk -v n=$now '$1 > n - 600' "$ST/starts" | wc -l | tr -d ' ')
  last=$(cat "$ST/restart-noted" 2>/dev/null || print 0)
  if (( recent > 5 && now - last > 3600 )); then
    print -r -- $now > "$ST/restart-noted"
    /usr/bin/osascript -e 'display notification "10분에 5번 넘게 다시 켜짐: ~/Agents/slack-conductor/state/launchd.err 확인" with title "슬랙 지휘 봇"' 2>/dev/null
  fi
fi
exec $NODE "$SC_HOME/bot/worker.mjs" "$@"
