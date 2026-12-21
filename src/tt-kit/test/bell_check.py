"""윈도우 진짜 Orca 로 벨 알림 확인(Actions 전용). 줄마다 「통과 | 이름 | 까닭」.
  python bell_check.py <지휘자 프로젝트 폴더> <다른 프로젝트 폴더> <가짜 claude.exe> [진짜 claude 명령]"""
import json, os, subprocess, sys, time, uuid
for _s in (sys.stdout, sys.stderr):
    _s.reconfigure(encoding='utf-8', errors='replace')
COND, OTHER, STUB = sys.argv[1:4]
REAL = sys.argv[4] if len(sys.argv) > 4 else ''
LIB = os.path.join(COND, '.claude', 'conductor', 'lib')
sys.path.insert(0, LIB)
import orca_bell as b, winproc
O = b.orca_paths.orca_cli()
b.ORCA = O
fails = 0
TAG = uuid.uuid4().hex[:6]   # 두 번째 셸 시험이 앞 시험의 워크트리와 섞이지 않게


def line(kind, name, why=''):
    global fails
    fails += kind == '실패'
    print(f'{kind} | {name} | ' + str(why).replace('\n', ' ')[:700], flush=True)


def ck(name, ok, why=''):
    line('통과' if ok else '실패', name, why)
    return ok


def orca(*args, timeout=90):
    p = subprocess.run([O, *args, '--json'], capture_output=True, text=True, encoding='utf8', errors='replace', timeout=timeout, stdin=subprocess.DEVNULL)
    try:
        d = json.loads(p.stdout)
    except Exception:
        return p.returncode or 1, None, (p.stdout or '')[-300:] + (p.stderr or '')[-300:]
    return p.returncode, d.get('result', d), (p.stdout or '')[-300:]


for _ in range(60):
    rc, d, raw = orca('repo', 'list', timeout=30)
    if rc == 0:
        break
    time.sleep(3)
if not ck('Orca 명령이 켜 둔 앱에 닿음', rc == 0, raw if rc else O):
    sys.exit(0)
for p in (COND, OTHER):
    rc, d, raw = orca('repo', 'add', '--path', p)
    ck('repo add ' + os.path.basename(p), rc == 0, raw if rc else '')


def wt(name):
    rc, d, raw = orca('worktree', 'create', '--repo', 'path:' + OTHER, '--name', name, '--setup', 'skip', timeout=180)
    rc2, d2, _ = orca('worktree', 'list', '--limit', '1000')
    w = next((w for w in d2['worktrees'] if w['path'].replace('\\', '/').rstrip('/').endswith('/' + name)), None)
    ck('worktree create ' + name, bool(w), '' if w else raw)
    return w


def unread(path):
    rc, d, raw = orca('worktree', 'ps')
    w = next((w for w in (d or {}).get('worktrees', []) if winproc.cfgn(w['path']) == winproc.cfgn(path)), {})
    return w.get('unread')


def term(w, title, cmd):
    rc, d, raw = orca('terminal', 'create', '--worktree', 'id:' + w['id'], '--title', title, '--command', cmd, timeout=60)
    ck('terminal create ' + title, rc == 0, raw if rc else '')


def tabs(w):
    rc, d, raw = orca('terminal', 'list', '--limit', '1000')
    return [t for t in d['terminals'] if winproc.cfgn(t['worktreePath']) == winproc.cfgn(w['path']) and t.get('connected')]


key = lambda t: t.get('recordedPaneKey') or t['tabId'] + ':' + t['leafId']
s0 = b.settings()
ck('Orca 알림 설정을 읽음(기본값은 터미널 벨 꺼짐)', s0 is not None and s0[0], s0)
b._ON.update(at=None)
A = wt('bella' + TAG)
B = wt('bellb' + TAG)
term(A, 'novt', f'& "{STUB}"')
time.sleep(6)
P = winproc.pane_claudes(O)
T = tabs(A)
hit = [t for t in T if key(t) in (P or {})]
ck('탭 자리 → claude 프로세스를 찾음(orca diagnostics memory)', len(hit) == 1, dict(tabs=[(key(t), t.get('title')) for t in T], panes=P if P is None else {k: (v['pid'], v['cmdline'][-60:]) for k, v in P.items()}))
if not hit:
    rc, d, raw = orca('diagnostics', 'memory')
    line('못 봄', '진단 출력', json.dumps(d, ensure_ascii=False)[:600] if d else raw)
    for t in T:
        print(json.dumps(orca('terminal', 'read', '--terminal', t['handle'])[1], ensure_ascii=False)[:800])
    sys.exit(0)
st = os.path.join(os.environ['RUNNER_TEMP'], f'bell-{os.getpid()}.json')
off = b.notify(hit[0]['handle'], key(hit[0]), A['path'], path=st)
ck('설정이 꺼져 있으면 울리지 않고 False(글로 알리게)', off is False and not os.path.exists(st) and b.why_not(), [off, b.why_not()])
def host():
    r = b._call('settings.get')
    n = dict(r.get('settings', r)['hostNotifications'])
    n.pop('terminalBell', None)
    return n


h0 = host()
ok, msg = b.switch(True)
ck('--on: 터미널 벨을 켜고 다시 읽어 확인', ok and b.settings() == (True, True), msg)
ck('--on: 다른 알림 설정은 그대로', len(h0) > 2 and host() == h0, (sorted(h0), sorted(host())))
b._ON.update(at=None)


def try_ring(w, name, again=False):
    P = winproc.pane_claudes(O) or {}
    hit = [t for t in tabs(w) if key(t) in P]
    if not ck(name + ': 탭을 찾음', bool(hit), [(key(t), t.get('title')) for t in tabs(w)]):
        return
    t = hit[0]
    before = json.dumps(orca('terminal', 'read', '--terminal', t['handle'], '--screen')[1], ensure_ascii=False)
    orca('terminal', 'switch', '--terminal', next((x['handle'] for x in tabs(B)), t['handle']))
    orca('worktree', 'set', '--worktree', 'id:' + w['id'], '--read')
    time.sleep(3)
    u0 = unread(w['path'])
    for f in (st, st + '.ok'):   # 이 창에서 정말 떴는지만 보게 앞 기록을 지움
        if os.path.exists(f):
            os.remove(f)
    t0 = time.time()
    r = b.notify(t['handle'], key(t), w['path'], path=st)
    took = round(time.time() - t0, 1)
    u1 = None
    for _ in range(15):
        u1 = unread(w['path'])
        if u1:
            break
        time.sleep(1)
    ck(name + ': 벨이 Orca 읽지 않음 표시를 켬', r is True and u0 is False and u1 is True, f'notify={r} 전={u0} 뒤={u1} {took}초')
    t2 = next((x for x in tabs(w) if key(x) == key(t)), t)
    after = orca('terminal', 'read', '--terminal', t2['handle'], '--screen')[1]
    x, y = (json.loads(before) or {}).get('terminal') or {}, (after or {}).get('terminal') or {}
    ck(name + ': 화면 글은 그대로(키 입력 없음)', x.get('tail') == y.get('tail') and x.get('draft') == y.get('draft'), [x.get('tail'), y.get('tail')] if x.get('tail') != y.get('tail') else len(y.get('tail') or []))
    n0 = os.path.getmtime(st) if os.path.exists(st) else 0
    ck(name + ': 같은 창에는 다시 울리지 않음', b.notify(t['handle'], key(t), w['path'], path=st) is True and os.path.getmtime(st) == n0)
    if not again:
        return
    for seen in (True, False):
        orca('worktree', 'set', '--worktree', 'id:' + w['id'], '--unread')
        time.sleep(2)
        u0 = unread(w['path'])
        os.remove(st)
        if not seen:
            os.remove(st + '.ok')
        r = b.notify(t['handle'], key(t), w['path'], path=st)
        time.sleep(1)
        ck(f"{name}: 이미 읽지 않음이던 곳은 이 컴퓨터에서 뜬 것을 본 적이 {'있으면 띄운 것' if seen else '없으면 글로도 알림'}, 표시는 그대로", u0 is True and r is seen and unread(w['path']) is True, (u0, r, unread(w['path'])))


term(B, 'front', 'Write-Output front')
time.sleep(4)
try_ring(A, 'VT 끈 가짜 claude')
C = wt('bellc' + TAG)
term(C, 'vt', f'& "{STUB}" --vt')
time.sleep(6)
try_ring(C, 'VT 켠 가짜 claude')
if REAL:
    D = wt('belld' + TAG)
    term(D, 'real', REAL)
    time.sleep(15)
    try_ring(D, '진짜 Claude Code 첫 화면', again=True)
    for t in tabs(D):
        print('화면:', json.dumps(orca('terminal', 'read', '--terminal', t['handle'], '--screen')[1], ensure_ascii=False)[:900])
rc, d, raw = orca('terminal', 'list', '--limit', '1000')
print('탭 칸:', json.dumps((d or {}).get('terminals', [])[:2], ensure_ascii=False)[:1500])
ok, msg = b.switch(False)
ck('--off: 되돌림', ok and b.settings() == (True, False), msg)
print('끝, 실패', fails)
