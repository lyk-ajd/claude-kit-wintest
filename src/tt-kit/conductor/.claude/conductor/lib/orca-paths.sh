# Orca 명령 · 앱 · 데이터 자리를 찾는 공용 함수(파이썬판 orca_paths.py 와 같은 뜻). source 해서 쓴다. bash 3.2 호환.
#   . "$here/lib/orca-paths.sh"; orca=$(orca_cli); data=$(orca_data_dir); app=$(orca_app_exe)
# 맥은 예전에 적어 두던 자리를 그대로 돌려준다. 윈도우(Git Bash: uname 이 MINGW · MSYS · CYGWIN)는 %LOCALAPPDATA% 아래 공식 설치 자리를 쓴다.
# Git Bash 에서 %LOCALAPPDATA% 같은 값은 C:\... 꼴이다. 네이티브 파이썬 · 노드에 넘겨도 깨지지 않게 C:/... 꼴(cygpath -m)로 맞춘다
# (cygpath -u 의 /c/... 꼴은 MSYS_NO_PATHCONV=1 일 때 네이티브 프로그램이 못 읽는다).
orca_is_windows() {
  case "$(uname -s 2>/dev/null)" in MINGW*|MSYS*|CYGWIN*) return 0 ;; esac
  return 1
}
_orca_native() {
  if command -v cygpath >/dev/null 2>&1; then cygpath -m "$1" 2>/dev/null || printf '%s' "${1//\\//}"; else printf '%s' "${1//\\//}"; fi
}
_orca_win_install() {
  local l=${LOCALAPPDATA:-}
  [ -n "$l" ] || l="$HOME/AppData/Local"
  printf '%s/Programs/orca' "$(_orca_native "$l")"
}
orca_cli() {
  if orca_is_windows; then
    # ORCA_BIN 이 있으면 그것(파이썬판과 같게). 다음은 진짜 실행 파일: 사용자 범위 설치 → 모든 사용자 설치(Program Files).
    # PATH 의 orca 가 orca.cmd 감싸개면 쓰지 않는다
    if [ -n "${ORCA_BIN:-}" ]; then printf '%s' "$(_orca_native "$ORCA_BIN")"; return 0; fi
    local d p pf; d=$(_orca_win_install)
    if [ -x "$d/resources/bin/orca.exe" ]; then printf '%s' "$d/resources/bin/orca.exe"; return 0; fi
    pf=${ProgramFiles:-${PROGRAMFILES:-}}
    if [ -n "$pf" ] && [ -x "$(_orca_native "$pf")/Orca/resources/bin/orca.exe" ]; then printf '%s' "$(_orca_native "$pf")/Orca/resources/bin/orca.exe"; return 0; fi
    p=$(command -v orca 2>/dev/null)
    case "$p" in ''|*.cmd|*.bat) ;; *) printf '%s' "$(_orca_native "$p")"; return 0 ;; esac
    printf '%s' "$d/resources/bin/orca.exe"
  else
    command -v orca 2>/dev/null || echo /Applications/Orca.app/Contents/Resources/bin/orca
  fi
}
orca_app_exe() {
  if orca_is_windows; then printf '%s' "$(_orca_win_install)/Orca.exe"; else echo /Applications/Orca.app/Contents/MacOS/Orca; fi
}
orca_data_dir() {
  if orca_is_windows; then
    local a=${APPDATA:-}
    [ -n "$a" ] || a="$HOME/AppData/Roaming"
    printf '%s/orca' "$(_orca_native "$a")"
  else
    printf '%s' "$HOME/Library/Application Support/orca"
  fi
}
