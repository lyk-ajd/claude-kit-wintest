"""Orca 의 명령 · 앱 · 데이터 자리를 플랫폼별로 찾는 공용 함수.

맥은 예전 스크립트가 적어 두던 자리를 그대로 돌려준다(동작 변화 없음). 윈도우는 공식 v1.4.286 설치본을 잰 자리를 쓴다:
  앱      %LOCALAPPDATA%\\Programs\\orca\\Orca.exe
  명령    %LOCALAPPDATA%\\Programs\\orca\\resources\\bin\\orca.exe  (같은 폴더 orca.cmd 는 orchestration send/reply 를 거부해 쓰지 않음)
  데이터  %APPDATA%\\orca  (agent-hooks\\last-status.db, claude-profiles, orchestration.db 등 안쪽 이름은 맥과 같음)
쓰는 법: 스크립트가 `python3 -I` 로 돌아도 되게 자기 폴더를 sys.path 에 넣고 부른다.
  sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), 'lib')); import orca_paths
"""
import os
import shutil

MAC_APP = '/Applications/Orca.app'


def is_windows():
    return os.name == 'nt'


def _home():
    return os.path.expanduser('~')


def _win_install_dirs():
    """윈도우 Orca 설치 폴더 후보(사용자 범위 설치가 기본)."""
    out = []
    local = os.environ.get('LOCALAPPDATA') or os.path.join(_home(), 'AppData', 'Local')
    out.append(os.path.join(local, 'Programs', 'orca'))
    # 32비트 파이썬은 ProgramFiles 를 "Program Files (x86)" 로 받으므로 64비트 자리(ProgramW6432)를 먼저 본다.
    for key in ('ProgramW6432', 'ProgramFiles'):
        pf = os.environ.get(key)
        if pf:
            d = os.path.join(pf, 'Orca')
            if d not in out:
                out.append(d)
    return out


def orca_cli_candidates():
    """이 플랫폼에서 orca 명령이 앱 안에 있는 자리 후보(있든 없든 순서대로)."""
    if is_windows():
        return [os.path.join(d, 'resources', 'bin', 'orca.exe') for d in _win_install_dirs()]
    return [MAC_APP + '/Contents/Resources/bin/orca', os.path.join(_home(), 'Applications/Orca.app/Contents/Resources/bin/orca')]


def orca_cli(path_first=False):
    """orca 명령 실행 파일 경로(없으면 'orca' 글자 그대로).
    path_first=False(기본): 앱 안 자리 → 'orca'. 맥의 옛 account-switch 와 같다.
    path_first=True: ORCA_BIN → PATH → 앱 안 자리 → 'orca'. 맥의 옛 name-sync · worktree-sweep 과 같다
    (시험에서 ORCA_BIN · PATH 를 가짜로 두면 실제 Orca 에 닿지 않게 앱 자리를 나중에 본다).
    윈도우는 PATH 에서 찾은 것이 orca.cmd · .bat 감싸개면 건너뛴다(그것은 orchestration send/reply 를 거부함)."""
    if path_first:
        env = os.environ.get('ORCA_BIN')
        if env:
            return env
        w = shutil.which('orca')
        if w and not (is_windows() and w.lower().endswith(('.cmd', '.bat'))):
            return w
    found = next((p for p in orca_cli_candidates() if os.path.exists(p)), None)
    return found or 'orca'


def orca_app_exe():
    """Orca 앱 실행 파일(ELECTRON_RUN_AS_NODE=1 로 Node 처럼 부를 때). 없으면 첫 후보를 돌려준다."""
    if is_windows():
        cands = [os.path.join(d, 'Orca.exe') for d in _win_install_dirs()]
    else:
        cands = [MAC_APP + '/Contents/MacOS/Orca', os.path.join(_home(), 'Applications/Orca.app/Contents/MacOS/Orca')]
    return next((p for p in cands if os.path.exists(p)), cands[0])


def orca_data_dir():
    """Orca 데이터 폴더(claude-profiles, agent-hooks 등이 든 곳). 이 플랫폼의 정해진 자리를 돌려준다(없어도)."""
    if is_windows():
        roaming = os.environ.get('APPDATA') or os.path.join(_home(), 'AppData', 'Roaming')
        return os.path.join(roaming, 'orca')
    return os.path.join(_home(), 'Library', 'Application Support', 'orca')
