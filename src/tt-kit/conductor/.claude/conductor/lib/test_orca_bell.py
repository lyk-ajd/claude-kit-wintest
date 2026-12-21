"""orca_bell.py 시험(맥 · 윈도우 공통). 진짜 Orca · 진짜 탭 · 진짜 설정에 닿지 않는다: 프로세스 표 · Orca 목록 · 설정 · 벨 쓰기를 모두 가짜로 준다.
  python3 -I -B test_orca_bell.py
끝 코드: 0 통과, 1 실패."""
import json, os, shutil, sys, tempfile, types
for _s in (sys.stdout, sys.stderr):
    try:
        _s.reconfigure(encoding='utf-8', errors='replace')
    except Exception:
        pass
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import orca_bell as b

ok = bad = 0


def check(name, c, extra=''):
    global ok, bad
    ok, bad = ok + bool(c), bad + (not c)
    print('통과' if c else '실패', name, '' if c else f': {extra}')


def never(*a, **k):
    raise SystemExit('시험에서 진짜 쪽을 부름')


CALLS, SET = [], {'enabled': True, 'terminalBell': True}
real_ring_win, real_call, real_run = b.ring_win, b._call, b.subprocess
b._sh = b._call = b.ring_win = never
b.subprocess = types.SimpleNamespace(run=never, DEVNULL=None)   # 가짜를 안 넘긴 호출(함수 기본값)도 진짜 쪽에 못 닿게
tmp = tempfile.mkdtemp(prefix='orca-bell-test-')
F = os.path.join(tmp, 'state', 'acct-bell.json')
PIDS = {'term_a': 100, 'term_b': 101}
WT = {'unread': False, 'isActive': False, 'agents': [dict(paneKey='Pterm_a:L', stateStartedAt=1, lastAssistantMessage='어제 답')]}
RANG, WAITS, SETS = [], [], []
LOST = []   # 워크트리 목록을 못 주는 횟수


def sh(*a, timeout=20):
    if a[1:3] == ('worktree', 'set'):
        SETS.append(a)
        return '{}'
    if a[1:3] == ('worktree', 'ps'):
        if LOST:
            LOST.pop()
            raise TimeoutError
        return json.dumps({'result': {'worktrees': [dict(WT, path='/wt/a'), dict(path='/wt/b', unread=True)]}})
    if a[1:3] == ('terminal', 'list'):
        return json.dumps({'result': {'terminals': [dict(handle='term_a', recordedPaneKey='Pterm_a:L'), dict(handle='term_b', tabId='Pterm_b', leafId='L')]}})
    if a[:2] == ('ps', '-axo'):
        return '\n'.join(f'{p} ttys{i:03d} /x/claude' for i, p in enumerate(PIDS.values())) + '\n999 ?? claude\n998 ttys009 zsh'
    return '\n'.join(f'{p} claude --resume x ORCA_TERMINAL_HANDLE={h} ORCA_PANE_KEY=P{h}:L HOME=/x' for h, p in PIDS.items())


def rings(result=True, mark=True):
    def f(where):
        RANG.append(where)
        if result and mark:
            WT['unread'] = True
        return result
    return f


def notify(h, pane=None, wt='/wt/a', now=1000.0, bell=None, on=lambda: True):
    return b.notify(h, pane, wt, now, F, sh, bell or rings(), on, WAITS.append)


def fresh():
    shutil.rmtree(os.path.dirname(F), ignore_errors=True)
    RANG.clear()
    WAITS.clear()
    SETS.clear()
    LOST.clear()
    WT.update(unread=False, isActive=False)
    PIDS.update(term_a=100, term_b=101)


# 1) 어디에 울릴지: 맥은 환경변수의 탭 번호나 자리 열쇠, 윈도우는 Orca 진단의 탭마다 맨 위 프로세스
_win, b.WIN = b.WIN, False
check('맥: 탭 번호로 찾음', b.find('term_b', None, sh) == (101, 'ttys001', 'Pterm_b:L'), b.find('term_b', None, sh))
check('맥: 번호가 바뀌어도 자리 열쇠로 찾음', b.find('term_새번호', 'Pterm_a:L', sh) == (100, 'ttys000', 'Pterm_a:L'))
check('맥: 없는 탭은 못 찾음(번호 · 열쇠를 둘 다 모를 때도)', b.find('term_없음', 'x:y', sh) is None and b.find(None, None, sh) is None and b.find('term_a', None, lambda *a: '') is None)
b.WIN = True
seen = []
_pc = b.winproc.pane_claudes
b.winproc.pane_claudes = lambda o, tab=None: seen.append(1) or {'Pterm_a:L': {'pid': 100}, 'Pterm_b:L': {'pid': 101}}
check('윈도우: 자리 열쇠로 찾음', b.find('term_a', 'Pterm_a:L', sh) == (100, 100, 'Pterm_a:L'))
check('윈도우: 열쇠를 안 주면 번호로 열쇠를 찾음', b.find('term_a', None, sh) == (100, 100, 'Pterm_a:L') and b.find('term_b', None, sh) == (101, 101, 'Pterm_b:L'))
check('윈도우: 없는 탭은 못 찾음', b.find('term_없음', None, sh) is None and b.find(None, None, sh) is None and b.find('x', 'x:y', sh) is None and b.find('term_a', None, lambda *a, **k: '') is None)
check('윈도우: 프로세스 목록은 20초 동안 한 번만 읽음', len(seen) == 1, seen)
b._PANES.update(v={'Pterm_b:L': {'pid': 101}}, at=b.time.monotonic() - 5)
check('윈도우: 기억해 둔 목록 뒤에 열린 탭은 다시 읽어 찾음', b.find('term_a', 'Pterm_a:L', sh) == (100, 100, 'Pterm_a:L') and len(seen) == 2, seen)
b._PANES.update(at=None)
b.winproc.pane_claudes = lambda o, tab=None: None
check('윈도우: 목록을 못 읽으면 못 찾음', b.find('term_a', 'Pterm_a:L', sh) is None)
b.winproc.pane_claudes = _pc
b.WIN = False

# 2) 울리기와 기록
fresh()
check('처음: 울리고 Orca 표시가 켜지면 띄운 것', notify('term_a') is True and RANG == ['ttys000'] and WAITS == [], (RANG, WAITS))
check('같은 창에는 다시 울리지 않음(번호가 바뀌어도, 감시를 다시 걸어도)', notify('term_a', now=2000.0) and notify('term_새번호', 'Pterm_a:L', now=3000.0) and len(RANG) == 1, RANG)
check('12시간 넘게 남으면 다시 한 번', notify('term_a', now=1000.0 + 13 * 3600) and len(RANG) == 2, RANG)
PIDS['term_a'] = 900
WT['unread'] = False
check('다시 열린 탭(새 프로세스)의 창은 새로 한 번', notify('term_a', now=1000.0 + 13 * 3600 + 5) and len(RANG) == 3, RANG)
if not _win:
    check('기록은 나만 읽음', os.stat(F).st_mode & 0o077 == 0 and os.stat(os.path.dirname(F)).st_mode & 0o077 == 0)
fresh()
check('벨은 썼는데 Orca 에 안 뜨면 못 띄운 것(3초까지 기다려 봄)', notify('term_a', bell=rings(mark=False)) is False and WAITS == [1, 1, 1] and len(RANG) == 1, (WAITS, RANG))
check('안 뜬 창에도 다시 울리지 않고, 계속 못 띄운 것으로 답함', notify('term_a', now=1050.0) is False and len(RANG) == 1, RANG)
fresh()
check('폴더를 모르면 떴는지 못 보니 못 띄운 것으로 봄(글로도 알리게)', notify('term_a', wt=None, bell=rings(mark=False)) is False and WAITS == [] and len(RANG) == 1)
# 표시로 못 가리는 곳(이미 읽지 않음 · 보고 있음): 이 컴퓨터에서 벨이 뜬 것을 본 적이 있어야 띄운 것
for name, st in (('이미 읽지 않음이던 곳', dict(unread=True)), ('지금 보고 있는 곳', dict(isActive=True)), ('보고 있고 읽지 않음인 곳', dict(unread=True, isActive=True))):
    fresh()
    WT.update(st)
    check(name + ': 뜬 것을 본 적이 없으면 울려도 못 띄운 것(글로도 알림)', notify('term_a', bell=rings(mark=False)) is False and len(RANG) == 1)
    fresh()
    notify('term_a')
    WT.update({'unread': False, **st})
    was = dict(WT)
    check(name + ': 본 적이 있으면 띄운 것이고, 읽지 않음 표시는 건드리지 않음', notify('term_b', now=1010.0, bell=rings(mark=False)) is True and len(RANG) == 2 and WT == was and SETS == [], (RANG, SETS))
    PIDS['term_b'] = 901
    check(name + ': 30일 넘은 기록은 치지 않음', notify('term_b', now=1000.0 + 31 * 86400, bell=rings(mark=False)) is False and len(RANG) == 3)
fresh()
notify('term_a')
WT['unread'] = False
check('본 적이 있어도, 안 보는 곳의 꺼진 표시가 안 켜지면 못 띄운 것', notify('term_b', bell=rings(mark=False)) is False)
for name, n in (('울리기 전', 1), ('읽은 답을 적을 때와 울리기 전', 2)):
    fresh()
    notify('term_a')
    WT['unread'] = True
    LOST[:] = [1] * 2 if n == 2 else [1]
    if n == 1:
        b.note_read, _nr = (lambda *a: None), b.note_read
    r = notify('term_b', bell=rings(mark=False))
    if n == 1:
        b.note_read = _nr
    check(f'{name} 워크트리 목록을 못 읽으면 못 띄운 것(원래 켜져 있던 표시를 벨 덕으로 보지 않음)', r is False and len(RANG) == 2, RANG)
fresh()
check('벨을 못 쓰면 못 띄운 것이고 기록도 안 남김', notify('term_a', bell=rings(False)) is False and b._load(F) == {})
check('다음에는 다시 울려 봄', notify('term_a') is True and len(RANG) == 2)
fresh()
open(os.path.join(tmp, '파일'), 'w').close()
check('기록을 못 쓰면 울리지 않음(바퀴마다 울리지 않게)', b.notify('term_a', None, None, 1.0, os.path.join(tmp, '파일', 'x.json'), sh, rings(), lambda: True) is False and RANG == [], RANG)
os.makedirs(os.path.dirname(F), exist_ok=True)
for s in ('{"Pterm_a:L": ["x", null, 1], "Pterm_b:L": 3}', '{', '[]', '{"Pterm_a:L": [100, 1000.0]}'):
    with open(F, 'w', encoding='utf-8') as f:
        f.write(s)
    RANG.clear()
    check('기록이 깨져도 멈추지 않고 울림: ' + s[:20], notify('term_a') is True and len(RANG) == 1)
fresh()
for name, on in (('꺼져 있으면', lambda: False), ('모르면', lambda: None)):
    check(f'벨 알림 설정이 {name} 울리지 않고 못 띄운 것(글로 알리게)', notify('term_a', on=on) is False and RANG == [] and b._load(F) == {})
check('없는 탭은 못 띄움', notify('term_없음', 'x:y') is False and RANG == [])

# 3) 벨 전에 읽혀 있던 답
fresh()
notify('term_a')
K = b.msg_key(WT['agents'][0])
check('울리기 전에 읽혀 있던 답을 적어 둠', b.read_before_bell(F) == {'/wt/a': {K}}, b.read_before_bell(F))
check('답의 열쇠: 탭 · 끝난 때 · 글이 다르면 다른 답', len({K, b.msg_key(dict(WT['agents'][0], paneKey='z')), b.msg_key(dict(WT['agents'][0], stateStartedAt=2)), b.msg_key(dict(WT['agents'][0], lastAssistantMessage='새 답')), b.msg_key({})}) == 5)
fresh()
WT['unread'] = True
notify('term_a')
check('읽지 않은 답이 있던 곳은 적지 않음(새 답으로 계속 봄)', b.read_before_bell(F) == {} and len(RANG) == 1, b.read_before_bell(F))
fresh()
notify('term_a')
b.note_read('/wt/a', F, 1000.0 + 30 * 86400, lambda *a, **k: json.dumps({'result': {'worktrees': []}}))
check('7일 지난 줄은 지움', b.read_before_bell(F) == {}, b.read_before_bell(F))
check('기록이 없으면 빈 것으로 읽고, 읽기만 할 때는 폴더도 안 만듦', b.read_before_bell(os.path.join(tmp, '없음', 'x')) == {} and not os.path.exists(os.path.join(tmp, '없음')))

# 4) 설정 읽기 · 켜기(가짜 Orca)
_env = os.environ.get('ORCA_BIN')
os.environ['ORCA_BIN'] = os.path.join(tmp, '없는-orca')
check('시험에서 막아 둔 자리면 앱 설정을 부르지 않음', real_call('settings.get') is None)
os.environ.pop('ORCA_BIN')
try:
    real_call('settings.get')
    check('막지 않은 채 진짜 앱을 부르면 시험이 바로 멈춤', False)
except SystemExit:
    check('막지 않은 채 진짜 앱을 부르면 시험이 바로 멈춤', True)
if _env is not None:
    os.environ['ORCA_BIN'] = _env
UPD = {'works': True}


def call(method, arg=None):
    CALLS.append((method, arg))
    if method == 'settings.update':
        if UPD['works']:
            SET.update(arg['hostNotifications'])
        return {}
    return {'settings': {'hostNotifications': dict(SET), 'secret': 'x'}} if SET else None


b._call = call
check('설정을 읽음', b.settings() == (True, True))
b._ON.update(at=None)
CALLS.clear()
check('켜져 있는지 5분 동안 기억', b.bell_on(0) is True and b.bell_on(299) is True and len(CALLS) == 1 and b.bell_on(301) is True and len(CALLS) == 2, CALLS)
SET['terminalBell'] = False
b._ON.update(at=None)
check('터미널 벨이 꺼져 있으면 False 와 까닭', b.bell_on(0) is False and '터미널 벨' in b.why_not())
SET.update(enabled=False, terminalBell=True)
b._ON.update(at=None)
check('알림이 통째로 꺼져 있어도 False', b.bell_on(0) is False)
r = b.switch(True)
check('켜기: 알림이 통째로 꺼져 있으면 건드리지 않음', r[0] is False and all(c[0] == 'settings.get' for c in CALLS), r)
SET.update(enabled=True, terminalBell=False)
check('켜기: 켜고 다시 읽어 확인', b.switch(True)[0] is True and SET['terminalBell'] is True
      and CALLS[-2:] == [('settings.update', {'hostNotifications': {'terminalBell': True}}), ('settings.get', None)], CALLS[-3:])
CALLS.clear()
check('켜기: 이미 켜져 있으면 바꾸지 않음', b.switch(True)[0] is True and CALLS == [('settings.get', None)], CALLS)
check('끄기', b.switch(False)[0] is True and SET['terminalBell'] is False)
UPD['works'] = False
r = b.switch(True)
check('켜기: 안 바뀌면 안 됐다고 하고 화면에서 켜는 자리를 알려 줌', r[0] is False and '설정 › 알림' in r[1], r)
SET.clear()
b._ON.update(at=None)
check('설정을 못 읽으면 모름(None)이고, 꺼져 있다고 말하지 않음', b.settings() is None and b.bell_on(0) is None and b.why_not() == '' and b.switch(True)[0] is False)

# 5) 벨 쓰기: 맥은 장치에 한 글자만(임시 파일로)
dev = os.path.join(tmp, 'dev') + os.sep
os.makedirs(dev)
open(dev + 'ttys042', 'w').close()
if not _win:
    check('맥: 벨 한 글자만 씀, 없는 장치는 실패', b.ring('ttys042', dev) and open(dev + 'ttys042', 'rb').read() == b'\x07' and not b.ring('ttys999', dev))
b.WIN = _win
if _win:
    b.ring_win, b.subprocess = real_ring_win, real_run
    check('윈도우: 없는 프로세스에 붙으려 하면 실패만 돌려줌', b.ring_win(4_000_000) is False)
shutil.rmtree(tmp, ignore_errors=True)
print(f'합계 통과 {ok} · 실패 {bad}')
sys.exit(bool(bad))
