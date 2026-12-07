#!/bin/zsh
# 맥 앱 빌드: src/*.swift → <출력 폴더>/업무 비서.app  (Xcode 프로젝트 없이 swiftc 로)
#   zsh build.sh [출력 폴더] [빌드 표시 파일]   기본값: ~/Applications · 에이전트 state/.app-build.sha
# 소스가 바뀌지 않았으면 다시 빌드하지 않는다. 앱 위치가 늘 같아야 Dock 고정·스포트라이트가 안 깨진다.
set -e
HERE=${0:A:h}
OUT=${1:-$HOME/Applications}
STAMP=${2:-${HERE:h}/state/.app-build.sha}
APP="$OUT/업무 비서.app"   # 보이는 이름(2026-11-06 보이스 아카이브 → 업무 비서). 실행 파일 이름 VoiceArchive 는 속 이름이라 그대로
BIN="$APP/Contents/MacOS/VoiceArchive"
mkdir -p "$OUT" "${STAMP:h}"
sum=$(cat "$HERE"/src/*.swift "$HERE"/Info.plist "$HERE"/icon/make_icon.swift | shasum -a 256 | cut -d' ' -f1)
if [[ -x $BIN && $(cat "$STAMP" 2>/dev/null) == $sum ]]; then
  exit 0
fi
echo "빌드 중… ($APP)"
tmp=$(mktemp -d)
mkdir -p "$tmp/a.app/Contents/MacOS" "$tmp/a.app/Contents/Resources"
cp "$HERE/Info.plist" "$tmp/a.app/Contents/Info.plist"
# 아이콘: icon/make_icon.swift 로 그려서 넣는다(그림 파일을 저장소에 두지 않음)
/usr/bin/swiftc -O -o "$tmp/mkicon" "$HERE/icon/make_icon.swift" && "$tmp/mkicon" "$tmp" >/dev/null \
  && mv "$tmp/AppIcon.icns" "$tmp/a.app/Contents/Resources/AppIcon.icns" || echo "아이콘 만들기 실패 (앱은 기본 아이콘으로)"
rm -f "$tmp/mkicon"
/usr/bin/swiftc -O -swift-version 5 -parse-as-library -target arm64-apple-macos15.0 \
  -framework AppKit -framework SwiftUI -framework AVFoundation \
  -o "$tmp/a.app/Contents/MacOS/VoiceArchive" "$HERE"/src/*.swift
codesign -s - -f "$tmp/a.app" >/dev/null 2>&1
rm -rf "$APP"
mv "$tmp/a.app" "$APP"
rm -rf "$tmp"
touch "$APP"    # Dock·Finder 가 새 아이콘을 다시 읽게
echo $sum > "$STAMP"
echo "빌드 완료: $APP"
