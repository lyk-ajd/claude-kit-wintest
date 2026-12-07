#!/bin/sh
# 공개 윈도우 시험 저장소 사본 준비(맥): 작성자를 중립 kit-test 로, pre-push 지킴이를 사본에 깐다.
#   sh wintest-guard/setup.sh <사본 폴더>
# 사본의 워크트리들은 설정 · hooks 를 같이 쓰므로 한 번이면 된다. core.hooksPath 가 잡혀 있으면 그 폴더에 깐다.
set -eu
d=${1:?사본 폴더를 주세요}
here=$(cd "$(dirname "$0")" && pwd)
git -C "$d" rev-parse --git-dir >/dev/null
git -C "$d" config user.name kit-test
git -C "$d" config user.email kit-test@users.noreply.github.com
hp=$(git -C "$d" config --get core.hooksPath || true)
if [ -n "$hp" ]; then
  case "$hp" in /*) hooks=$hp ;; *) hooks=$(cd "$d" && pwd)/$hp ;; esac
else
  cd_common=$(git -C "$d" rev-parse --git-common-dir)
  case "$cd_common" in /*) hooks=$cd_common/hooks ;; *) hooks=$(cd "$d" && pwd)/$cd_common/hooks ;; esac
fi
mkdir -p "$hooks"
cp "$here/pre-push" "$hooks/pre-push"
chmod +x "$hooks/pre-push"
echo "준비함: $d (작성자 kit-test, 지킴이 $hooks/pre-push)"
