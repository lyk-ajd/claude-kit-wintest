#!/usr/bin/env python3
"""탭 하나를 Orca 알림에 띄우기(맥 · 윈도우, 토큰 0). 그 탭의 터미널 출력에 벨 글자(BEL) 하나를 쓰면 Orca 가
「Bell in <워크트리>」 알림과 읽지 않음 표시를 그 탭에 띄운다. 알림을 누르면 그 탭이 열린다.
사용자가 그 탭에서 직접 골라야 하는 창(계정 복사 확인 창)에 쓴다. 숫자나 목록으로 알리면 어느 탭인지 찾아가야 하기 때문이다.

키 입력이 아니라 출력 쪽에 쓰는 것이라 떠 있는 창의 선택지를 누르지 않는다.
  맥      그 탭의 터미널 장치(/dev/ttysNNN)에 쓴다
  윈도우  그 탭의 claude 가 쓰는 콘솔에 잠깐 붙어(AttachConsole) 화면 쪽(CONOUT$)에 쓴다. 붙었다 떼는 일은 따로 띄운 짧은 프로세스가 한다
Orca 설정 › 알림 의 「터미널 벨」이 켜져 있어야 알림이 뜬다(Orca 기본값은 꺼짐). 꺼져 있거나 못 읽으면 울리지 않고 False 를 돌려주니
부른 쪽이 글로 알린다. 켜기 · 끄기 · 보기: python3 -I .claude/conductor/lib/orca_bell.py --on | --off | --check

당번 감시(duty-watch.py)와 계정 전환(account-switch.py)이 같은 창에 두 번 울리지 않게 알린 기록(state/acct-bell.json)을 같이 쓴다.
계정 복사 창은 claude 가 뜰 때 한 번 나오므로 같은 탭 · 같은 프로세스면 같은 창으로 본다(감시가 쉬었다 다시 돌아도 또 울리지 않음).
12시간 넘게 남으면 다시 한 번.
"""
import hashlib, json, os, re, subprocess, sys, time

LIB = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, LIB)
import orca_paths  # Orca 자리(맥 · 윈도우) 공용 함수
import winproc  # 윈도우 프로세스 공용 함수(맥에서는 폴더 비교만 씀)

AGAIN = 12 * 3600
ORCA = orca_paths.orca_cli(path_first=True)
HERE = os.path.dirname(LIB)
WIN = orca_paths.is_windows()
NOWIN = {'creationflags': 0x08000000} if WIN else {}   # 윈도우: 부를 때마다 콘솔 창이 번쩍이지 않게(CREATE_NO_WINDOW)
_ON = {'at': None, 'v': None}   # 벨 알림이 켜져 있는지 5분 동안 기억(감시가 45초마다 부름)
_PANES = {'at': None, 'v': None}   # 윈도우: 탭마다의 claude 를 20초 동안 기억(창이 여러 탭에 한꺼번에 뜸, 한 번 읽는 데 몇 초)
OFF_HINT = 'Orca 설정 › 알림 › 「터미널 벨」이 꺼져 있음'


def _sh(*a, timeout=20):
    try:
        return subprocess.run(list(a), capture_output=True, text=True, encoding='utf-8', errors='replace', timeout=timeout, stdin=subprocess.DEVNULL, **NOWIN).stdout
    except Exception:
        return ''


def state_path():
    # 당번 워크트리와 main 이 같은 기록을 보게 main 체크아웃의 state 를 쓴다(git 저장소가 아니면 이 폴더 옆 state)
    g = _sh('git', '-C', HERE, 'rev-parse', '--path-format=absolute', '--git-common-dir').strip()
    main = os.path.join(os.path.dirname(g), '.claude', 'conductor') if g else ''
    return os.path.join(main if os.path.isdir(main) else HERE, 'state', 'acct-bell.json')


def _load(path):
    try:
        with open(path, encoding='utf-8') as f:
            d = json.load(f)
        return {k: v for k, v in d.items() if isinstance(v, list) and len(v) == 3 and all(isinstance(x, (int, float)) for x in v)}   # [pid, 울린 시각, Orca 에 떴는지]
    except Exception:
        return {}


def _save(path, d):
    tmp = f'{path}.{os.getpid()}'
    try:
        os.makedirs(os.path.dirname(path), mode=0o700, exist_ok=True)
        with os.fdopen(os.open(tmp, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600), 'w', encoding='utf-8') as f:
            json.dump(d, f)
        os.replace(tmp, path)
        return True
    except OSError:
        try:
            os.remove(tmp)
        except OSError:
            pass
        return False


# 벨은 그 워크트리를 「읽지 않음」으로도 바꾼다. 울리기 직전에 이미 읽혀 있던 마지막 답을 적어 두어, 당번 감시가 그 답을 새 답으로 보지 않게 한다.
# 그 뒤에 온 새 답은 여기 없으니 예전처럼 깨운다
def msg_key(a):   # 어느 탭의 · 언제 끝난 · 무슨 답인지. 답 글이 비거나 같은 새 답이 많아 글만으로는 못 가린다
    return hashlib.sha1(json.dumps([a.get('paneKey'), a.get('stateStartedAt'), a.get('lastAssistantMessage') or '']).encode()).hexdigest()


def _notes(path):
    try:
        with open(path + '.read', encoding='utf-8') as f:
            return {k: v for k, v in json.load(f).items() if isinstance(v, dict)}
    except Exception:
        return {}


def read_before_bell(path=None):
    """{워크트리 경로: {벨이 울리기 전에 읽혀 있던 답의 열쇠, …}}"""
    return {k: set(v) for k, v in _notes(path or state_path()).items()}


def _wts(wt, sh=_sh):
    """Orca 목록에서 그 폴더의 워크트리 줄들. 없으면 [], 목록을 못 읽으면 None"""
    try:
        ws = json.loads(sh(ORCA, 'worktree', 'ps', '--limit', '1000', '--json'))['result']['worktrees']
        return [w for w in ws if winproc.cfgn(w.get('path')) == winproc.cfgn(wt)]
    except Exception:
        return None


def shown(wt, before, path, now, sh=_sh, wait=time.sleep):
    """벨 뒤에 정말 떴는지. before 는 울리기 전 워크트리 줄들. 꺼져 있던 읽지 않음이 켜지면 뜬 것이고, 그 사실을 path + '.ok' 에 적어 둔다.
    이미 읽지 않음이던 곳(막 다시 연 탭은 대개 그렇다)과 지금 보고 있는 곳은 표시로 못 가려, 30일 안에 이 컴퓨터에서 뜬 것을 본 적이 있을 때만 뜬 것으로 본다.
    표시를 껐다 켜 보지는 않는다: 읽음으로 바꾸면 그 워크트리의 다른 탭에 와 있던 알림까지 지워진다"""
    if not before:
        return False
    try:
        with open(path + '.ok', encoding='utf-8') as f:
            proved = 0 <= now - json.load(f)['at'] < 30 * 86400
    except Exception:
        proved = False
    if any(w.get('unread') for w in before):
        return proved
    for i in range(4):
        ws = _wts(wt, sh) or []
        if any(w.get('unread') for w in ws):
            _save(path + '.ok', {'at': now})
            return True
        if i < 3:
            wait(1)
    return proved and any(w.get('isActive') for w in ws)


def note_read(wt, path, now, sh=_sh):
    d = _notes(path)
    for w in _wts(wt, sh) or []:
        if not w.get('unread'):
            d.setdefault(w['path'], {}).update({msg_key(a): now for a in w.get('agents') or []})
    d = {k: {m: t for m, t in v.items() if isinstance(t, (int, float)) and now - t < 7 * 86400} for k, v in d.items()}
    _save(path + '.read', {k: v for k, v in d.items() if v})


def _call(method, arg=None):
    """Orca 앱 안 Node 로 내부 호출 한 번(orca 명령에 알림 설정 보기 · 바꾸기가 없다). 설정에는 비밀 값이 있을 수 있어 돌려받은 것을 찍지 않는다"""
    if os.environ.get('ORCA_BIN') and not os.path.isfile(os.environ['ORCA_BIN']):   # 시험에서 막아 둔 자리: 진짜 앱 설정에 닿지 않게
        return None
    try:
        p = subprocess.run([orca_paths.orca_app_exe(), os.path.join(HERE, 'orca-call.cjs'), method] + ([json.dumps(arg)] if arg is not None else []),
                           capture_output=True, text=True, encoding='utf-8', errors='replace', timeout=40, stdin=subprocess.DEVNULL,
                           env=dict(os.environ, ELECTRON_RUN_AS_NODE='1'), **NOWIN)
        d = json.loads(p.stdout) if p.returncode == 0 else None
        return d.get('result', d) if isinstance(d, dict) else None
    except Exception:
        return None


def settings():
    """(알림 전체 켜짐, 터미널 벨 켜짐). 못 읽으면 None"""
    r = _call('settings.get')
    s = r.get('settings', r) if isinstance(r, dict) else None
    n = s.get('hostNotifications') if isinstance(s, dict) else None
    return (n.get('enabled') is True, n.get('terminalBell') is True) if isinstance(n, dict) else None


def bell_on(now=None):
    """벨 알림이 켜져 있으면 True, 꺼져 있으면 False, 못 읽으면 None"""
    now = time.monotonic() if now is None else now
    if _ON['at'] is None or now - _ON['at'] >= 300:
        s = settings()
        _ON.update(at=now, v=None if s is None else all(s))
    return _ON['v']


def why_not():
    """글로 알릴 때 붙일 까닭 한 마디(꺼져 있을 때만). 켜는 것은 사용자가 정한다"""
    return OFF_HINT if _ON['v'] is False else ''


def find(handle, pane=None, sh=_sh):
    """그 탭에서 도는 claude 의 (pid, 벨을 쓸 곳, 탭 자리 열쇠). 못 찾으면 None.
    탭 번호는 Orca 가 바꿀 때가 있어 자리 열쇠(tabId:leafId, 목록의 recordedPaneKey)로도 맞춘다"""
    if WIN:
        return find_win(handle, pane, sh)
    ttys = {}
    for line in sh('ps', '-axo', 'pid=,tty=,comm=').splitlines():
        p = line.split(None, 2)
        if len(p) == 3 and os.path.basename(p[2].strip()) == 'claude' and re.fullmatch(r'ttys\d+', p[1]):
            ttys[p[0]] = p[1]
    if not ttys:
        return None
    for line in sh('ps', 'eww', '-o', 'pid=,command=', '-p', ','.join(ttys)).splitlines():
        p = line.split(None, 1)
        if len(p) != 2 or p[0] not in ttys:
            continue
        e = {k: (re.findall(r'\s' + k + r'=(\S+)', p[1]) or [None])[-1] for k in ('ORCA_TERMINAL_HANDLE', 'ORCA_PANE_KEY')}
        if (handle and e['ORCA_TERMINAL_HANDLE'] == handle) or (pane and e['ORCA_PANE_KEY'] == pane):
            return int(p[0]), ttys[p[0]], e['ORCA_PANE_KEY'] or handle
    return None


def _pane_claudes(old=20):
    if _PANES['at'] is None or time.monotonic() - _PANES['at'] >= old:
        _PANES.update(v=winproc.pane_claudes(ORCA) or {}, at=time.monotonic())
    return _PANES['v']


def find_win(handle, pane=None, sh=_sh):
    """윈도우: 남의 프로세스 환경변수를 못 읽어, Orca 가 주는 탭마다의 맨 위 프로세스에서 claude 를 찾는다"""
    if not pane:
        try:
            ts = json.loads(sh(ORCA, 'terminal', 'list', '--limit', '1000', '--json'))['result']['terminals']
        except Exception:
            return None
        t = next((t for t in ts if handle and t.get('handle') == handle), None)
        pane = t and (t.get('recordedPaneKey') or f"{t.get('tabId')}:{t.get('leafId')}")
    row = pane and (_pane_claudes().get(pane) or _pane_claudes(3).get(pane))   # 기억해 둔 목록 뒤에 열린 탭이면 다시 읽는다
    return (row['pid'], row['pid'], pane) if row else None


def ring(where, dev='/dev/'):
    if WIN:
        return ring_win(where)
    try:
        fd = os.open(dev + where, os.O_WRONLY | os.O_NOCTTY | os.O_NONBLOCK)
        try:
            os.write(fd, b'\x07')
        finally:
            os.close(fd)
        return True
    except OSError:
        return False


def ring_win(pid):
    # 이 프로세스의 콘솔을 떼면 부른 감시의 출력이 끊길 수 있어, 붙었다 떼는 일은 짧은 새 프로세스에 맡긴다
    try:
        return subprocess.run([sys.executable, '-I', '-B', os.path.abspath(__file__), '--ring', str(int(pid))], capture_output=True, timeout=20,
                              stdin=subprocess.DEVNULL, **NOWIN).returncode == 0
    except Exception:
        return False


def _attach_ring(pid):
    import ctypes
    from ctypes import wintypes as w
    k = ctypes.WinDLL('kernel32', use_last_error=True)
    k.CreateFileW.restype = w.HANDLE
    k.CreateFileW.argtypes = [w.LPCWSTR, w.DWORD, w.DWORD, w.LPVOID, w.DWORD, w.DWORD, w.HANDLE]
    k.WriteConsoleW.argtypes = [w.HANDLE, w.LPCWSTR, w.DWORD, ctypes.POINTER(w.DWORD), w.LPVOID]
    k.CloseHandle.argtypes = [w.HANDLE]
    k.AttachConsole.argtypes = [w.DWORD]
    k.SetConsoleCtrlHandler(None, True)   # 붙어 있는 짧은 사이에 그 탭에서 Ctrl+C 를 눌러도 이쪽 일이 섞이지 않게
    k.FreeConsole()
    if not k.AttachConsole(pid):
        return False
    try:
        h = k.CreateFileW('CONOUT$', 0xC0000000, 3, None, 3, 0, None)   # 읽기 · 쓰기, 같이 쓰기, 있는 것 열기
        if not h or h == w.HANDLE(-1).value:
            return False
        try:
            n = w.DWORD(0)
            return bool(k.WriteConsoleW(h, '\x07', 1, ctypes.byref(n), None)) and n.value == 1
        finally:
            k.CloseHandle(h)
    finally:
        k.FreeConsole()


def notify(handle, pane=None, wt=None, now=None, path=None, sh=_sh, bell=ring, on=bell_on, wait=time.sleep):
    """그 탭이 Orca 알림에 떴으면(이미 띄웠거나 지금 띄움) True, 못 띄웠거나 떴는지 모르면 False. 같은 창에는 뜨지 않았어도 다시 울리지 않는다"""
    if on() is False:      # 꺼져 있으면 탭을 찾을 것도 없다
        return False
    p = find(handle, pane, sh)
    if not p:
        return False
    pid, where, key = p
    now, path = now or time.time(), path or state_path()
    r = _load(path).get(key)
    if r and r[0] == pid and now - r[1] < AGAIN:
        return bool(r[2])
    if on() is not True:   # 알림이 안 뜨는데 떴다고 하면 사용자가 창을 놓친다
        return False
    d = {k: v for k, v in _load(path).items() if now - v[1] < 7 * 86400}
    if not _save(path, {**d, key: [pid, now, 0]}):   # 적지 못하면 바퀴마다 울리게 되니 울리지 않고 글로 알리게 한다
        return False
    if wt:
        note_read(wt, path, now, sh)
    before = _wts(wt, sh) if wt else None
    if not bell(where):
        _save(path, {k: v for k, v in _load(path).items() if k != key})
        return False
    if not shown(wt, before, path, now, sh, wait):   # 벨은 썼는데 Orca 에 떴는지 못 봤다: 떴다고 하면 사용자가 창을 놓치니 글로도 알리게 한다
        return False
    _save(path, {**_load(path), key: [pid, now, 1]})
    return True


def switch(want):
    """설정 › 알림 › 「터미널 벨」을 켜거나 끄고 다시 읽어 확인한다. (됐는지, 한 줄)"""
    s = settings()
    how = f'Orca 설정 › 알림 › 「터미널 벨」을 {"켜면" if want else "끄면"} 돼요'
    if s is None:
        return False, f'건너뜀: Orca 가 꺼져 있거나 이 버전에서 알림 설정을 못 읽음. {how}'
    if want and not s[0]:
        return False, 'Orca 알림이 통째로 꺼져 있어 건드리지 않음. Orca 설정 › 알림 에서 먼저 켜야 해요'
    if s[1] == want:
        return True, f'이미 {"켜져" if want else "꺼져"} 있음(바꿀 것 없음)'
    _call('settings.update', {'hostNotifications': {'terminalBell': want}})   # 보낸 칸만 바뀌고 다른 알림 설정은 그대로 남는다(Orca 가 합침)
    s = settings()
    if s and s[1] == want:
        return True, f'{"켬" if want else "끔"}, 다시 읽어 확인함' + ('. 되돌리기: orca_bell.py --off' if want else '')
    return False, f'바꾸지 못함. {how}'


if __name__ == '__main__':
    winproc.utf8_open()
    for _s in (sys.stdout, sys.stderr):   # 맥에서도 한글 출력이 깨지지 않게(python -I)
        try:
            _s.reconfigure(encoding='utf-8', errors='replace')
        except Exception:
            pass
    a = sys.argv[1:]
    if a[:1] == ['--ring'] and WIN and len(a) == 2 and a[1].isdigit():
        sys.exit(0 if _attach_ring(int(a[1])) else 1)
    elif a in (['--on'], ['--off']):
        ok, msg = switch(a == ['--on'])
        print(msg)
        sys.exit(0 if ok else 1)
    elif a == ['--check']:
        print({True: '벨 알림이 켜져 있음', False: OFF_HINT, None: '못 읽음(Orca 가 꺼져 있거나 이 버전에 그 설정이 없음)'}[bell_on()])
    else:
        print(__doc__)
