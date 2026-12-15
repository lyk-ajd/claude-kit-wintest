#!/bin/zsh
# 클립보드에 복사한 슬랙 지휘 봇 앱 토큰을 ~/.slack-conductor.env 에 저장한다(권한 600).
#   xoxb- 로 시작하면 SLACK_BOT_TOKEN(OAuth & Permissions 의 Bot User OAuth Token)
#   xapp- 로 시작하면 SLACK_APP_TOKEN(Basic Information 의 App-Level Token, connections:write)
# 값은 화면에 찍지 않고, 저장 뒤 클립보드를 비운다. 해당 줄만 바꾸고 나머지 줄은 남긴다(보류 봇 token-save.sh 와 같은 꼴).
F=${SC_TOKEN_FILE:-$HOME/.slack-conductor.env}
T=$(pbpaste | tr -d '[:space:]')
case $T in
  xoxb-*) K=SLACK_BOT_TOKEN ;;
  xapp-*) K=SLACK_APP_TOKEN ;;
  *) print "클립보드에 xoxb- 나 xapp- 로 시작하는 토큰이 없음(저장 안 함)"; exit 1 ;;
esac
umask 077
TMP=$F.tmp.$$
if [[ -f $F ]]; then grep -v "^$K=" $F > $TMP; else print "# 슬랙 지휘 봇 토큰. 값은 열거나 출력하지 않는다." > $TMP; fi
print -r -- "$K=$T" >> $TMP
mv -f $TMP $F
chmod 600 $F
print -n '' | pbcopy
print "저장함: $K → $F (길이 ${#T}, 클립보드 비움)"
