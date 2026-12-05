"""윈도우 진짜 Orca 로 mem-care 의 재우기 한 번(Actions 전용).
켜 둔 Orca 에 지휘자 프로젝트 · 다른 프로젝트를 넣고, 다른 프로젝트에 워크트리 · 오래 도는 터미널을 만든 뒤
mem-care.sleep_one 으로 재워 터미널과 그 안 프로세스가 내려가는지 본다. 줄마다 「통과 | 이름 | 까닭」(실패 · 못 봄도 같은 꼴).
  python orca_sleep_check.py <지휘자 프로젝트 폴더> <다른 프로젝트 폴더>
"""
import importlib.util, json, os, subprocess, sys, time

for _s in (sys.stdout, sys.stderr):
    try:
        _s.reconfigure(encoding='utf-8', errors='replace')
    except Exception:
        pass

COND, OTHER = sys.argv[1], sys.argv[2]
HERE = os.path.join(COND, '.claude', 'conductor')
os.environ['MEMCARE_STATE'] = os.path.join(os.environ.get('RUNNER_TEMP') or os.environ.get('TEMP') or '.', 'mc-orca-state')
sp = importlib.util.spec_from_file_location('memcare', os.path.join(HERE, 'mem-care.py'))
mc = importlib.util.module_from_spec(sp)
sp.loader.exec_module(mc)
ORCA = mc.orca_paths.orca_cli()


def line(kind, name, why=''):
    print(f'{kind} | {name} | ' + str(why).replace('\n', ' ')[:600], flush=True)


def orca(*args, timeout=90):
    p = subprocess.run([ORCA, *args, '--json'], capture_output=True, text=True, encoding='utf8', errors='replace', timeout=timeout, stdin=subprocess.DEVNULL)
    try:
        d = json.loads(p.stdout)
    except Exception:
        d = None
    return p.returncode, d, (p.stdout or '')[-400:] + (p.stderr or '')[-400:]


def res(d):
    return d.get('result', d) if isinstance(d, dict) else d


def sleepers():
    return [r for r in mc.winproc.procs() if 'Start-Sleep -Seconds 911' in (r.get('cmdline') or '')]


# 1) Orca 가 받을 때까지
ok = False
for _ in range(60):
    rc, d, raw = orca('repo', 'list', timeout=30)
    if rc == 0 and isinstance(d, dict) and d.get('ok') is not False:
        ok = True
        break
    time.sleep(3)
line('통과' if ok else '실패', 'Orca 명령이 켜 둔 앱에 닿음', ORCA if ok else raw)
if not ok:
    sys.exit(0)

# 2) 프로젝트 둘 넣기
for p in (COND, OTHER):
    rc, d, raw = orca('repo', 'add', '--path', p)
    line('통과' if rc == 0 else '실패', 'repo add ' + os.path.basename(p), raw if rc else '')
own = mc.own_repo_ids()
line('통과' if own else '실패', '지휘자 프로젝트를 Orca 저장소 목록에서 찾음(대소문자 · 빗금 모양을 맞춰 비교)', own)

# 3) 다른 프로젝트에 워크트리와 오래 도는 터미널
rc, d, raw = orca('worktree', 'create', '--repo', 'path:' + OTHER, '--name', 'memtest', '--setup', 'skip', timeout=180)
line('통과' if rc == 0 else '실패', 'worktree create', raw if rc else '')
wid = None
rc, d, raw = orca('worktree', 'list')
for w in (res(d) or {}).get('worktrees', []) if isinstance(res(d), dict) else (res(d) or []):
    if isinstance(w, dict) and 'memtest' in json.dumps(w, ensure_ascii=False):
        wid = w.get('id') or w.get('worktreeId')
line('통과' if wid else '실패', '워크트리 id 찾기', wid or raw)
if not wid:
    sys.exit(0)
before = len(sleepers())
rc, d, raw = orca('terminal', 'create', '--worktree', 'id:' + wid, '--title', 'memtest',
                  '--command', 'powershell -NoProfile -Command Start-Sleep -Seconds 911', timeout=60)
line('통과' if rc == 0 else '실패', 'terminal create', raw if rc else '')


def live_terms():
    rc, d, raw = orca('terminal', 'list', '--worktree', 'id:' + wid)
    r = res(d)
    ts = r.get('terminals', []) if isinstance(r, dict) else (r or [])
    return [t for t in ts if isinstance(t, dict) and t.get('connected')], raw


t0 = time.time()
terms, raw = [], ''
while time.time() - t0 < 60:
    terms, raw = live_terms()
    if terms and len(sleepers()) > before:
        break
    time.sleep(2)
n_proc = len(sleepers())
line('통과' if terms and n_proc > before else '실패', '재우기 전: 터미널이 살아 있고 그 안 프로세스가 돎', f'터미널 {len(terms)} · 프로세스 {n_proc}(전 {before})' + ('' if terms else ' ' + raw))

# 4) 에이전트 목록에 보이는지(참고) · 재울 곳 고르기
try:
    ag = mc.agents()
    mine = [a for a in ag if a.get('worktreeId') == wid]
    line('통과' if True else '', 'agent list 읽기', f'전체 {len(ag)} · 이 워크트리 {len(mine)} · 상태 {[a.get("state") for a in mine]}')
except Exception as e:
    line('실패', 'agent list 읽기', e)

# 5) 재우기
arg = json.dumps({'worktree': f'id:{wid}', 'markChatsAsleep': True})
t1 = time.time()
okc = mc.sleep_one(wid)
line('통과' if okc else '실패', 'mem-care sleep_one(앱 안 Node 로 worktree.sleep)', f'{round(time.time() - t1, 1)}초')
t0 = time.time()
while time.time() - t0 < 60:
    terms, raw = live_terms()
    if not terms and len(sleepers()) <= before:
        break
    time.sleep(2)
n_after = len(sleepers())
line('통과' if not terms and n_after <= before else '실패', '재운 뒤: 터미널이 내려가고 그 안 프로세스가 끝남', f'터미널 {len(terms)} · 프로세스 {n_after}')
rc, d, raw = orca('worktree', 'show', '--worktree', 'id:' + wid)
line('통과' if rc == 0 else '못 봄', '재운 워크트리는 그대로 남음(지워지지 않음)', raw[-300:] if rc else json.dumps(res(d), ensure_ascii=False)[:300])

# 6) 다시 부르면 깨는지(Orca 가 깨우는 길): worktree activate
rc, d, raw = orca('worktree', 'activate', '--worktree', 'id:' + wid, timeout=90)
line('통과' if rc == 0 else '못 봄', '잠든 워크트리 다시 열기(activate) 명령이 받아짐', raw[-300:] if rc else '')
