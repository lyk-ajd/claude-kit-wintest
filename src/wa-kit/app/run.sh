#!/bin/zsh
# 맥 앱 실행: 필요하면 빌드하고 띄운다. launchd(로그인)는 --login 으로 부른다 → 창 없이 Dock·메뉴 막대에만.
#   zsh app/run.sh                      평소 (앱 위치 ~/Applications/업무 비서.app)
#   zsh app/run.sh --kb <저장소> --state <상태 폴더>   시험 저장소로
HERE=${0:A:h}
# 빌드가 실패해도 실패 종료하지 않는다 → launchd(KeepAlive: 실패 때만 다시)가 30초마다 swiftc 를 다시 돌리지 않게
if ! zsh "$HERE/build.sh"; then echo "$(date '+%F %T') 앱 빌드 실패, 위 오류 확인. 앱은 띄우지 않음"; exit 0; fi
exec "$HOME/Applications/업무 비서.app/Contents/MacOS/VoiceArchive" "$@"
