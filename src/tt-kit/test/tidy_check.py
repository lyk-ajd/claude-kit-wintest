"""윈도우 진짜 Orca 로 새벽 탭 정리 확인(Actions 전용). 줄마다 「통과 | 이름 | 까닭」.
  python tidy_check.py <지휘자 프로젝트 폴더> <다른 프로젝트 폴더> <가짜 claude.exe>
가짜 claude 가 세션 기록과 화면을 진짜처럼 내고, 대화 파일은 여기서 만든다. 화면이 바뀐 지 1시간 · 연 지 하루 기준만 줄인다(나머지는 새벽에 도는 코드 그대로)."""
import datetime, importlib.util, json, os, subprocess, sys, time, uuid
for _s in (sys.stdout, sys.stderr):
    _s.reconfigure(encoding='utf-8', errors='replace')
COND, OTHER, STUB = sys.argv[1:4]
TAG = uuid.uuid4().hex[:6]
SRC = os.path.join(COND, '.claude', 'conductor')
STATE = os.path.join(os.environ['RUNNER_TEMP'], 'tidy-state-' + TAG)
sys.path.insert(0, os.path.join(SRC, 'lib'))
import orca_paths, winproc
O = orca_paths.orca_cli()
os.environ.update(MEMCARE_STATE=STATE, ORCA_BIN=O)
sp = importlib.util.spec_from_file_location('mc', os.path.join(SRC, 'mem-care.py'))
M = importlib.util.module_from_spec(sp)
sp.loader.exec_module(M)
T = M.tab_tidy
T.QUIET_S = 2
fails = 0


def ck(name, ok, why=''):
    global fails
    fails += not ok
    print(f"{'통과' if ok else '실패'} | 탭 정리: {name} | " + str(why).replace('\n', ' ')[:900], flush=True)
    return ok


def orca(*args, timeout=120):
    p = subprocess.run([O, *args, '--json'], capture_output=True, text=True, encoding='utf8', errors='replace', timeout=timeout, stdin=subprocess.DEVNULL)
    try:
        d = json.loads(p.stdout)
        return d.get('result', d) if p.returncode == 0 else None
    except Exception:
        print('orca', args[:2], (p.stdout or '')[-300:], (p.stderr or '')[-300:])
        return None


def wt(name):
    orca('worktree', 'create', '--repo', 'path:' + OTHER, '--name', name, '--setup', 'skip', timeout=180)
    return next(w for w in orca('worktree', 'list', '--limit', '1000')['worktrees'] if w['path'].replace('\\', '/').rstrip('/').endswith('/' + name))


def talk(days):
    """대화 파일 하나(마지막 말이 days 일 전). 대화 번호를 돌려줌"""
    sid = str(uuid.uuid4())
    d = os.path.join(os.path.expanduser('~'), '.claude', 'projects', 'tt')
    os.makedirs(d, exist_ok=True)
    at = datetime.datetime.now(datetime.timezone.utc) - datetime.timedelta(days=days)
    with open(os.path.join(d, sid + '.jsonl'), 'w', encoding='utf-8') as f:
        f.write(json.dumps(dict(type='user', timestamp=at.strftime('%Y-%m-%dT%H:%M:%S.000Z'), message=dict(role='user', content='한글 말')), ensure_ascii=False, separators=(',', ':')) + '\n')
    return sid


KEY = {}


def tab(w, name, days=None, flags='', sid=None, split=None):
    sid = sid or (talk(days) if days is not None else None)
    cmd = f'& "{STUB}" --vt --sid {sid} {flags}' if sid else 'Write-Output plain'
    before = {T.pane_of(t) for t in T._tabs()}
    if split:
        orca('terminal', 'split', '--terminal', split, '--direction', 'vertical', '--command', cmd)
    else:
        orca('terminal', 'create', '--worktree', 'id:' + w['id'], '--title', name, '--command', cmd)
    for _ in range(20):
        new = [t for t in T._tabs() if T.pane_of(t) not in before]
        if new:
            break
        time.sleep(1)
    KEY[name] = (T.pane_of(new[0]) if new else None, sid)
    return new[0]['handle'] if new else None


def left():
    now = {T.pane_of(t) for t in T._tabs()}
    return {n for n, (k, _) in KEY.items() if k in now}


def names(rows):
    by = {k: n for n, (k, _) in KEY.items()}
    return sorted(by.get(r['pane'], r['pane']) for r, _ in rows)


A, B, F = wt('tidya' + TAG), wt('tidyb' + TAG), wt('front' + TAG)
main = next((w for w in orca('worktree', 'list', '--limit', '1000')['worktrees'] if winproc.cfgn(w['path']) == winproc.cfgn(COND)), None)
ck('지휘자 프로젝트가 Orca 목록에 있음', bool(main))
tab(A, 'old', 10)
tab(A, 'draft', 10, '--draft')
tab(A, 'child', 10, '--child')
tab(A, 'dialog', 10, '--dialog')
tab(A, 'busy', 10, '--busy')
tab(A, 'recent', 1)
tab(A, 'plain')
h = tab(A, 'pair')                           # 나눈 탭: 옆 칸은 보통 셸
if h:
    tab(A, 'pane', 10, split=h)
tab(B, 'other', 10)
if main:
    tab(main, 'cond', 10)
tab(F, 'front')
time.sleep(8)
orca('terminal', 'switch', '--terminal', next(t['handle'] for t in T._tabs() if T.pane_of(t) == KEY['front'][0]))
time.sleep(5)
rows = T.facts()
for r in rows:
    print('사실:', {k: r[k] for k in ('title', 'repo', 'ws', 'own', 'looking', 'live', 'pid', 'busy', 'connected', 'twin', 'cwd')}, 'sid' if r['sid'] else '-', r['used'] and round((time.time() - r['used']) / 86400, 1))
by = {n: next((r for r in rows if r['pane'] == k), {}) for n, (k, _) in KEY.items()}
ck('탭마다 켜진 Claude 와 대화 번호를 맞게 찾음', all((by[n].get('sid') == s) and bool(by[n].get('live')) == bool(s) for n, (_, s) in KEY.items()), {n: (by[n].get('live'), by[n].get('sid') == s) for n, (_, s) in KEY.items()})
ck('방금 연 탭은 7일 넘게 안 쓴 대화라도 닫을 후보가 아님', T.plan() == [], names(T.plan()))
full = T.C
T.C = full._replace(lim=lambda: {**M.tidy_limits(), 'tidy_copy_h': 0})   # 여기서부터 하루 기준만 0 으로
want = ['child', 'dialog', 'draft', 'old', 'other', 'pane']
today, st = time.strftime('%Y-%m-%d'), {}
ck('닫을 후보: 7일 넘게 안 쓴 탭만(일하는 중 · 최근 · 셸 · 지휘자 프로젝트 빼고)', names(T.plan()) == want, names(T.plan()))
all0 = left()


def tidy():
    """새벽 한 번과, 글이 화면에 나온 뒤 적기까지"""
    global st
    M.tidy(st, today)
    M._save(M.ST, st)
    msg = (st.get('say') or {}).get('text')
    M.said()
    st = M._load(M.ST, {})
    return msg


msg = tidy() or ''
ck('첫날은 목록만 보여 주고 하나도 안 닫음', left() == all0 and '오늘은 닫지 않았어요' in msg and msg.count('\n- ') == len(want) and st.get('tidy_told') == today and os.path.exists(M.KEEP), msg)
st['tidy_told'] = '2000-01-01'
M._save(M.ST, st)
head = open(M.KEEP, encoding='utf-8').read()
repo, ws = by['old'].get('repo'), by['old'].get('ws')
for name, body in (('못 읽는 줄이 있으면', head + '읽을 수 없는 줄 |\n'), ('Orca 에 없는 프로젝트 이름이면', head + '없는 프로젝트|*\n')):
    open(M.KEEP, 'w', encoding='utf-8').write(body)
    msg = tidy() or ''
    ck(f'빼는 목록에 {name} 하나도 안 닫고 알림', left() == all0 and '하나도 닫지 않을게요' in msg, msg)
open(M.KEEP, 'w', encoding='utf-8').write('')
msg = tidy() or ''
ck('빼는 목록이 통째로 비면 하나도 안 닫고 알림', left() == all0 and '하나도 닫지 않을게요' in msg, msg)
os.remove(M.KEEP)
msg = tidy() or ''
ck('빼는 목록 파일이 없어지면 하나도 안 닫고 알림', left() == all0 and '하나도 닫지 않을게요' in msg, msg)
open(M.KEEP, 'w', encoding='utf-8').write(head)
open(M.LIM, 'w', encoding='utf-8').write('{"tidy": 1,')
msg = tidy() or ''
ck('기준 파일이 깨지면 하나도 안 닫고 알림', left() == all0 and '하나도 닫지 않을게요' in msg, msg)
os.remove(M.LIM)
open(M.KEEP, 'w', encoding='utf-8').write(head + f"{repo}|{by['other'].get('ws')}  # 남길 곳\n")
pid = by['old'].get('pid')
t0 = time.time()
msg = tidy()
log = [json.loads(l) for l in open(M.LOG, encoding='utf-8')][-1]
time.sleep(4)
ck('다음 날: 쉬는 탭만 닫고, 쓰다 만 글 · 뒤에서 도는 셸 · 선택 창 · 빼 둔 곳은 그대로', msg is None and all0 - left() == {'old', 'pane'} and log.get('closed') == 2 and len(log.get('held', [])) == 3, (sorted(all0 - left()), log, round(time.time() - t0, 1)))
ck('닫은 탭의 Claude 프로세스도 끝남', pid and not winproc.alive(pid), pid)
c = T.closed()
ck('기록에 대화 번호와 다시 여는 명령이 남음', {d['sid'] for d, _ in c} == {KEY['old'][1], KEY['pane'][1]} and all(cmd.startswith("Set-Location -LiteralPath '") and d['sid'] in cmd for d, cmd in c), c)
r = subprocess.run([sys.executable, '-I', os.path.join(SRC, 'mem-care.py'), '--tabs-closed'], capture_output=True, text=True, encoding='utf-8', errors='replace', env=dict(os.environ, PYTHONIOENCODING='utf-8'))
ck('--tabs-closed 로 보임', r.returncode == 0 and KEY['old'][1] in r.stdout, r.stdout[-300:] + r.stderr[-300:])
# 겹친 탭: 같은 대화를 두 탭에
s = talk(1)
tab(A, 'dup1', sid=s)
time.sleep(5)
tab(A, 'dup2', sid=s)
time.sleep(6)
orca('terminal', 'switch', '--terminal', next(t['handle'] for t in T._tabs() if T.pane_of(t) == KEY['front'][0]))
time.sleep(4)
was = left()
res = T.run()
time.sleep(3)
ck('같은 대화가 두 번 열려도 언제 썼는지 모르면(agent 목록에 없음) 둘 다 그대로', was == left(), (sorted(was - left()), res))
# 가짜 claude 는 Orca 의 agent 목록에 안 오른다(진짜는 훅이 알림). 그 줄만 채워 넣는다: 마지막 갱신은 연 때보다 앞
real_orca = T.C.orca


def with_agents(*a, **k):
    r = real_orca(*a, **k)
    if a[:2] == ('agent', 'list'):
        r = dict(r, agents=[dict(paneKey=k, state='done', updatedAt=1000) for k, _ in KEY.values() if k])
    return r


print('agent 목록:', len(real_orca('agent', 'list')['agents']), '줄')
T.C = T.C._replace(orca=with_agents)
res = T.run()
time.sleep(3)
ck('같은 대화가 두 번 열리면 먼저 연 탭만 닫음', was - left() == {'dup1'} and res['why'] == {'겹침': 1}, (sorted(was - left()), res))
# 재워진 탭: 프로세스가 없어도 적어 둔 대화 번호로 닫는다
was = left()
ok = M.sleep_one(A['id'])
time.sleep(12)
rows = T.facts()
by = {n: next((r for r in rows if r['pane'] == k), {}) for n, (k, _) in KEY.items() if n in was}
print('재운 뒤:', {n: (r.get('live'), r.get('connected'), bool(r.get('sid'))) for n, r in by.items()})
sids = T._load(T._sids(), {})
print('재운 뒤 마지막 화면 시각 - 번호 적은 시각(초):', {n: round(r['out'] - sids.get(r['pane'], {}).get('seen', 0)) for n, r in by.items() if r and r['pane'] in sids})
slept = {n for n in ('draft', 'child', 'dialog', 'busy', 'recent') if by.get(n) and not by[n].get('live') and not by[n].get('connected') and by[n].get('sid')}
if ck('재운 워크트리의 탭은 프로세스 없이 대화 번호만 남음', ok and len(slept) == 5, (ok, sorted(slept))):
    res = T.run()
    time.sleep(3)
    gone = was - left()
    ck('재워진 탭도 7일 넘게 안 쓴 것만 닫고 최근 것 · 빼 둔 곳은 그대로', {'draft', 'child', 'dialog'} <= gone and not gone & {'recent', 'dup2', 'other', 'cond', 'front', 'plain', 'pair'}, (sorted(gone), res))
print('끝, 실패', fails)
