"""매일 새벽 Orca 탭 정리(맥 · 윈도우, 토큰 0). mem-care.py 가 매일 04시 뒤 첫 확인 때 night() 를, 한 시간마다 record() 를 부른다.
손으로 볼 때도 mem-care.py 로 부른다: --tabs(닫을 목록만) · --tabs-now(지금 한 번) · --tabs-closed(닫은 탭과 다시 여는 명령).

닫는 것(대화 기록은 그대로 남고, 닫은 기록 state/closed-tabs.jsonl 의 번호로 다시 연다):
  겹침    같은 대화가 탭 둘 이상에 열림 → 마지막에 쓴 탭 하나만 남김(닫는 쪽은 하루 넘게 쉰 것만)
  복사본  계정을 바꾸거나 대화를 갈라 복사된 뒤 새 말이 없고, 원래 대화가 같은 폴더의 다른 탭에 열려 있음(하루 넘게 쉼)
  쉼      7일 넘게 말이 없음(재워진 탭 포함)
닫지 않는 것: 지휘자 프로젝트, state/sleep-keep.txt(재우기와 같은 목록), 일하는 중, 지금 보고 있는 워크트리, 하루 안에 열었거나 쓴 탭,
  한 시간 안에 화면이 바뀐 탭, 선택 창이 떠 있음, 입력하다 만 글이 있음, 뒤에서 도는 명령이 있음, 세션 예약(CronCreate)을 7일 안에 건 대화,
  대화 번호를 모르는 탭(번호를 적은 뒤에 또 쓰다 재워진 탭도), Claude 가 안 떠 있는 터미널, 남길 짝이 안 읽히거나 창에 걸린 겹친 탭.
  확신이 없으면 닫지 않는다. 고른 것을 닫기 직전에 하나씩 다시 확인한다. 하룻밤에 tidy_max 개 · MAX_S 초까지.
처음으로 닫을 것이 생긴 날은 닫지 않고 목록만 보여 준다. 목록이 실제로 화면에 나온 다음 날부터 말없이 닫고 기록만 남긴다. 기록을 먼저 적고 나서 닫는다.
빼는 목록 · 기준 파일을 못 읽으면(Stop) 그날은 하나도 닫지 않는다. 목록에 적은 프로젝트 이름이 Orca 에 없을 때도 같다(이름을 바꿨으면 빼 둔 곳이 풀린다).
"""
import calendar, collections, glob, json, os, re, shlex, subprocess, sys, time, unicodedata

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import orca_paths  # Orca 자리(맥 · 윈도우) 공용 함수
import winproc  # 윈도우 프로세스 공용 함수

WIN = orca_paths.is_windows()
MAX_S = 240                       # 부른 감시가 오래 멈추지 않게
QUIET_S = 3600                    # 이 안에 화면이 바뀐 탭은 쓰는 중으로 본다(보기만 해도 다시 그려짐)
UUID = r'[0-9a-f]{8}(?:-[0-9a-f]{4}){3}-[0-9a-f]{12}'
SHELLS = ('zsh', 'bash', 'sh', 'pwsh', 'powershell')
C = None                          # mem-care.py 가 use() 로 넣는 함수들(상태 폴더 · orca · 지휘자 저장소 · 빼는 목록 · 기준)
Care = collections.namedtuple('Care', 'state orca own keep lim')


class Stop(Exception):
    """설정을 못 읽어 하나도 닫지 않음. 사람이 고쳐야 풀리므로 부른 쪽이 글로 알린다"""


def nfc(s):
    return unicodedata.normalize('NFC', s or '')   # 맥 폴더 이름에서 온 한글은 자모가 풀려 있어, 손으로 적은 이름과 글자가 같아 보여도 다르다


def use(state, orca, own, keep, lim):
    """state 상태 폴더, orca(*a) orca 명령 결과, own() 지휘자 프로젝트의 저장소 id 들, keep() 빼는 목록, lim() 기준. keep · lim 은 못 읽으면 Stop"""
    global C
    C = Care(state, orca, own, keep, lim)


def _p(name):
    return os.path.join(C.state, name)


def _sids():
    return _p('tab-sids.json')     # 탭 → 대화 번호. 재워진 탭은 프로세스가 없어 켜져 있을 때 적어 둔 것을 쓴다


def _load(p, d):
    try:
        with open(p, encoding='utf-8') as f:
            return json.load(f)
    except Exception:
        return d


def _save(p, v):
    os.makedirs(C.state, exist_ok=True)
    tmp = f'{p}.{os.getpid()}'
    with os.fdopen(os.open(tmp, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600), 'w', encoding='utf-8') as f:
        json.dump(v, f, ensure_ascii=False, indent=0)
    os.replace(tmp, p)


def _sh(*a, timeout=20):
    return subprocess.run(list(a), capture_output=True, text=True, encoding='utf-8', errors='replace', timeout=timeout, stdin=subprocess.DEVNULL).stdout


def _homes():
    """Claude 설정 폴더들: 기본 폴더와 Orca 계정 프로필"""
    return [os.path.expanduser('~/.claude')] + glob.glob(os.path.join(orca_paths.orca_data_dir(), 'claude-profiles', '*', 'home'))


def reg(row):
    """그 프로세스의 세션 기록(sessions/<pid>.json). 프로세스 번호는 되쓰이므로 시작 시각이 맞는 것만. 없으면 {}"""
    for h in _homes():
        r = _load(os.path.join(h, 'sessions', f"{row['pid']}.json"), None)
        if isinstance(r, dict) and r.get('sessionId') and winproc.reg_matches(r, row):
            return r
    return {}


def _mac_claudes():
    """{탭 열쇠: 프로세스 줄}: claude 의 환경변수에 적힌 탭 열쇠로 찾는다"""
    now, rows = time.time(), {}
    for l in _sh('ps', '-axo', 'pid=,etime=,comm=').splitlines():
        p = l.split(None, 2)
        m = re.fullmatch(r'(?:(?:(\d+)-)?(\d+):)?(\d+):(\d+)', p[1]) if len(p) == 3 and os.path.basename(p[2].strip()) == 'claude' else None
        if m:
            d, h, mi, s = (int(x or 0) for x in m.groups())
            rows[p[0]] = dict(pid=int(p[0]), start=int((now - (d * 86400 + h * 3600 + mi * 60 + s)) * 1000))
    out, twice = {}, set()
    for l in _sh('ps', 'eww', '-o', 'pid=,command=', '-p', ','.join(rows)).splitlines() if rows else []:
        p = l.split(None, 1)
        k = re.search(r'\sORCA_PANE_KEY=(' + UUID + ':' + UUID + r')(?:\s|$)', p[1]) if len(p) == 2 and p[0] in rows else None
        r = reg(rows[p[0]]) if k else {}
        if not r:                  # 그 탭의 세션이 띄운 다른 claude 거나 아직 뜨는 중
            continue
        if k.group(1) in out:
            twice.add(k.group(1))
        out[k.group(1)] = dict(rows[p[0]], reg=r)
    return {k: v for k, v in out.items() if k not in twice}   # 한 탭에 둘이면 어느 쪽인지 모른다


def _win_claudes():
    """윈도우: 탭의 맨 위 프로세스 아래 claude. npm 설치본은 감싼 node 아래에 본체가 한 번 더 있을 수 있어 한 단계 아래까지 기록을 찾는다"""
    tab = winproc.table()
    top = winproc.pane_claudes(orca_paths.orca_cli(path_first=True), tab) if tab else None
    if top is None:
        raise RuntimeError('윈도우 프로세스 목록이나 orca diagnostics memory 를 못 읽음')
    out = {}
    for k, row in top.items():
        for q in [row] + [c for c in tab.values() if c['ppid'] == row['pid'] and winproc.is_claude(c)]:
            r = reg(q)
            if r:
                out[k] = dict(q, reg=r)
                break
    return out


def live():
    """켜진 Claude: 탭 열쇠(tabId:leafId) → pid · 시작 시각(ms) · 대화 번호 · 시작한 폴더 · 상태 · 원격 연결"""
    return {k: dict(pid=v['pid'], start=v['start'], sid=v['reg']['sessionId'], cwd=v['reg'].get('cwd'), status=v['reg'].get('status'),
                    remote=bool(v['reg'].get('bridgeSessionId')))
            for k, v in (_win_claudes() if WIN else _mac_claudes()).items()}


def tail_info(sid, now, size=4 << 20):
    """대화 파일 끝에서 (마지막 말 시각 초, 복사된 뒤 새 말이 없으면 원래 대화 번호, 7일 안에 세션 예약을 걸었는지). 모르면 (None, None, False)"""
    fs = [f for h in _homes() for f in glob.glob(os.path.join(glob.escape(h), 'projects', '*', sid + '.jsonl'))]
    best, cron = (None, None), False
    for f in {os.path.realpath(x) for x in fs}:
        with open(f, 'rb') as h:
            h.seek(max(0, os.path.getsize(f) - size))
            lines = h.read().decode('utf-8', 'replace').splitlines()
        last = None
        for l in reversed(lines):
            if '"type":"user"' not in l and '"type":"assistant"' not in l:
                continue
            try:
                o = json.loads(l)
                t = calendar.timegm(time.strptime(o['timestamp'][:19], '%Y-%m-%dT%H:%M:%S'))
            except Exception:
                continue
            if now - t < 7 * 86400 and '"CronCreate"' in l:   # 세션 예약은 7일 뒤 저절로 끝난다
                cron = True
            if last is None and o.get('type') in ('user', 'assistant') and not o.get('isMeta'):
                last = (t, (o.get('forkedFrom') or {}).get('sessionId'))
            if last and now - t >= 7 * 86400:
                break
        if last and (best[0] is None or last[0] > best[0]):
            best = last
    return best + (cron,)


def pane_of(t):
    return t.get('recordedPaneKey') or f"{t.get('tabId')}:{t.get('leafId')}"   # 화면에서 떨어진 칸은 tabId 자리에 다른 값이 오고 원래 열쇠가 따로 있다


def _tabs():
    return C.orca('terminal', 'list', '--limit', '1000')['terminals']


def _wts():
    return C.orca('worktree', 'ps', '--limit', '1000')['worktrees']


def keep_now(keep):
    """빼는 목록의 이름이 지금 Orca 에 있는지 맞춰 본다. 프로젝트 이름이 없으면 어디를 빼라는 것인지 몰라 Stop,
    워크트리 이름만 없으면(끝난 일이거나 이름을 바꿈) 그 프로젝트를 통째로 뺀다"""
    have = {(nfc(w.get('repo')), nfc(w.get('displayName'))) for w in _wts()} if keep else set()
    lost = sorted({a for a, _ in keep} - {a for a, _ in have})
    if lost:
        raise Stop(f"빼는 목록의 프로젝트 {' · '.join(f'「{a}」' for a in lost)} 이름이 Orca 에 없어요(이름을 바꿨으면 고치고, 없앤 프로젝트면 그 줄을 지우기: {_p('sleep-keep.txt')})")
    return set(keep) | {(a, '*') for a, b in keep if b != '*' and (a, b) not in have}


def facts(now=None):
    """탭마다 판단에 쓰는 사실 한 줄. 하나라도 못 읽으면 예외(그날은 정리하지 않는다)"""
    now = now or time.time()
    T = _tabs()
    a = C.orca('agent', 'list')
    A = {x.get('paneKey'): x for x in (a if isinstance(a, list) else a['agents'])}
    W = {w['worktreeId']: w for w in _wts()}
    own = C.own()
    if not own:
        raise RuntimeError('지휘자 프로젝트를 Orca 저장소 목록에서 못 찾음')
    L, S = live(), _load(_sids(), {})
    n = collections.Counter(map(pane_of, T))
    rows = []
    for t in T:
        k, wid = pane_of(t), t.get('worktreeId') or ''
        g, l, w, s = A.get(k) or {}, L.get(k), W.get(wid) or {}, S.get(k) or {}
        up, out = (g.get('updatedAt') or 0) / 1000, (t.get('lastOutputAt') or 0) / 1000
        # 재워진 탭은 적어 둔 대화 번호로 본다. 적은 뒤에도 그 탭에서 일했으면 다른 대화일 수 있어(/clear · 다른 프로그램) 모르는 것으로 둔다
        if not l and not 0 < (up or out) <= s.get('seen', 0):
            s = {}
        sid = (l or s).get('sid')
        used, src, cron = tail_info(sid, now) if sid else (None, None, False)
        rows.append(dict(pane=k, twin=n[k] > 1, wid=wid, cwd=(l or s).get('cwd') or t.get('worktreePath') or '',   # 다시 열려면 그 대화를 시작한 폴더여야 한다
                         title=t.get('title') or '', repo=w.get('repo'), ws=w.get('displayName'),   # 목록에 없는 워크트리는 이름을 모르는 것으로 두어 닫지 않는다
                         own=wid.partition('::')[0] in own, looking=bool(w.get('isActive')),
                         live=bool(l), pid=l and l['pid'], remote=bool(l and l['remote']), sid=sid, used=used, src=src, cron=cron,
                         busy=bool(l and l['status'] != 'idle') or g.get('state', 'done') != 'done', connected=bool(t.get('connected')),
                         out=out, since=s['since'] if s.get('since') and s.get('sid') == sid else opened(s, l, now) if l else 0,   # 그 대화를 연 때(record() 가 적음)
                         # 그 탭에서 마지막으로 일한 때. 다시 열린 세션은 열릴 때 대화 전체를 읽으므로 그 시각으로 본다. Orca 의 agent 목록에 없으면 모름(0)
                         at=max(up, l['start'] / 1000 if l else 0) if up else 0))
    return rows


def pick(rows, now, keep=frozenset(), lim=None):
    """닫을 탭 [(줄, 까닭)]. 켜져서 쉬는 Claude 탭과 재워진 탭만 고른다(Claude 가 끝나고 셸만 남은 탭은 다른 프로그램이 돌 수 있어 둔다).
    화면은 보지 않는다(닫기 직전 ok_to_close 가 본다)"""
    lim = lim or C.lim()
    old, day = lim['tidy_old_d'] * 86400, lim['tidy_copy_h'] * 3600

    def can(r):
        # 하루 안에 연 탭은 어느 까닭으로도 닫지 않는다(읽으려고 다시 연 옛 대화가 다음 새벽에 닫히지 않게)
        return bool(r['sid'] and r['repo'] and r['ws'] and (r['live'] or not r['connected']) and now - r['out'] >= QUIET_S and now - r['since'] >= day
                    and not (r['twin'] or r['own'] or r['busy'] or r['looking'] or r['cron'] or (nfc(r['repo']), nfc(r['ws'])) in keep or (nfc(r['repo']), '*') in keep))
    out, gone = [], set()

    def add(r, why, stay=None):
        out.append((dict(r, stay=stay and (stay['pane'], stay['sid'])), why))
        gone.add(r['pane'])
    by = collections.defaultdict(list)
    for r in rows:
        if r['sid']:
            by[r['sid']].append(r)
    for v in by.values():
        q = max(v, key=lambda r: (r['live'], r['at'], r['out']))   # 남길 탭: 켜져 있고 마지막에 쓴 것(다른 탭은 그 뒤 나눈 말을 모른다)
        for r in v if q['live'] else []:                           # 다 꺼져 있으면 어느 쪽이 쓰던 것인지 몰라 「쉼」에 맡긴다
            # 원격으로 이어진 탭은 남길 탭도 원격일 때만 닫는다(폰에서 보던 대화가 끊기지 않게)
            # 이 탭의 마지막 말은 이 탭이 마지막으로 움직인 때(at)보다도, 두 탭이 같이 쓰는 대화의 마지막 말(used)보다도 늦을 수 없다.
            # 모든 탭이 매일 새로 뜨고 그 대화를 매일 쓰는 곳에서는 이 탭에서 쓴 것인지 못 가려 남겨 둔다
            if r is not q and can(r) and r['at'] and r['at'] <= q['at'] and now - min(r['at'], r['used'] or r['at']) >= day and (q['remote'] or not r['remote']):
                add(r, '겹침', q)
    for r in rows:
        if r['pane'] not in gone and can(r) and r['used'] is not None and now - r['used'] >= old:
            add(r, '쉼')
    for r in rows:
        if r['pane'] not in gone and can(r) and r['src'] and r['used'] is not None and now - r['used'] >= day:
            q = next((q for q in rows if q['sid'] == r['src'] and q['wid'] == r['wid'] and q['live'] and q['pane'] not in gone), None)
            if q and (q['remote'] or not r['remote']):
                add(r, '복사본', q)
    order = {'겹침': 0, '복사본': 1, '쉼': 2}
    return sorted(out, key=lambda x: (order[x[1]], x[0]['used'] or x[0]['out']))


def screen(h):
    """그려진 화면 (줄, 입력 칸에 쓰다 만 글). 못 읽으면 (None, '')"""
    x = C.orca('terminal', 'read', '--terminal', h, '--screen').get('terminal') or {}
    if x.get('source') != 'screen':
        return None, ''
    return [l for l in x.get('tail') or [] if l.strip()], x.get('draft') or ''


def dialog(lines):
    """사용자가 골라야 하는 창이 떠 있는지"""
    return any(re.search(r'enter to confirm|esc to cancel|copy to .* and continue|belongs to another account', l, re.I) for l in lines[-14:])


def screen_ok(lines, draft=''):
    """화면으로 봐도 닫아도 되는지: 쓰다 만 글(Orca 가 draft 로 따로 줌)과 선택 창이 없고 빈 입력 칸이 보여야 한다"""
    if not lines or draft.strip() or dialog(lines):
        return False
    for l in reversed(lines):
        m = re.match(r'^[\s│┃|]*[❯>](.*)$', l)
        if m:
            return m.group(1).strip(' │┃|\u00a0') == ''
    return False       # 입력 칸이 안 보이면 모르는 화면


def shells(pid):
    """그 Claude 가 뒤에서 돌리는 명령이 있는지(개발 서버 · 감시 등). 모르면 있다고 본다"""
    if not WIN:
        ps = [l.split(None, 1) for l in _sh('ps', '-axo', 'ppid=,comm=').splitlines()]
        return not ps or any(len(p) == 2 and p[0] == str(pid) and os.path.basename(p[1].strip()).lstrip('-') in SHELLS for p in ps)
    tab = winproc.table()
    me = tab.get(pid)
    if not me:
        return True
    for c in tab.values():
        base = re.sub(r'\.exe$', '', (c['name'] or '').lower())
        if c['ppid'] != pid or not c['start'] or c['start'] < me['start']:
            continue
        # cmd 는 MCP 서버를 띄울 때도 쓴다(cmd /c npx …): Claude 가 뜨고 1분 안에 생긴 것만 그쪽으로 본다
        if base in SHELLS or (base == 'cmd' and c['start'] - me['start'] > 60000):
            return True
    return False


def ok_to_close(r):
    """닫아도 되면 (그 탭의 지금 번호, 탭에 칸이 하나인지), 아니면 None. 목록을 부를 때마다 번호가 새로 나오는 칸이 있어 자리 열쇠로 다시 찾는다"""
    T, L, tabs = _tabs(), live(), collections.defaultdict(list)
    for t in T:
        tabs[pane_of(t)].append(t)
    if len(tabs[r['pane']]) != 1:  # 없어졌거나, 같은 자리에 둘이라 어느 쪽인지 모른다
        return None
    t = tabs[r['pane']][0]
    w = next((w for w in _wts() if w['worktreeId'] == r['wid']), None)
    if not w or w.get('isActive') or (t.get('lastOutputAt') or 0) / 1000 > r['out']:   # 고른 뒤에 사용자가 그곳을 열었거나 화면이 바뀜
        return None
    if r.get('stay'):              # 남길 탭이 안 읽히거나 창에 걸렸거나 그새 대화가 끝났으면 이 탭이 하나뿐인 쓸 수 있는 탭일 수 있다
        q = tabs[r['stay'][0]]
        if len(q) != 1 or (L.get(r['stay'][0]) or {}).get('sid') != r['stay'][1]:
            return None
        seen = screen(q[0]['handle'])[0]
        if not seen or dialog(seen):
            return None
    if not r['live']:              # 재워진 탭: 그새 깨어나지 않았는지 다시 본다
        ok = not t.get('connected') and r['pane'] not in L
    else:
        l = L.get(r['pane']) or {}
        ok = l.get('pid') == r['pid'] and l.get('sid') == r['sid'] and l.get('status') == 'idle' and not shells(r['pid']) and screen_ok(*screen(t['handle']))
    tab = lambda x: pane_of(x).split(':')[0]   # 화면에서 떨어진 칸도 원래 탭의 칸으로 센다
    return (t['handle'], not t.get('recordedPaneKey') and sum(tab(x) == tab(t) for x in T) == 1) if ok else None


def opened(s, l, now):
    """이 탭의 대화를 연 때를 처음 적을 값. 탭은 그대로인데 대화 번호만 바뀌었으면(/clear · /resume) 프로세스가 뜬 때가 아니라 지금으로 본다"""
    return now if s and s.get('sid') != l['sid'] else l['start'] / 1000


def record():
    """켜진 탭의 대화 번호 · 시작한 폴더 · 그 대화를 연 때(since)를 적어 둔다(30일 안 보인 탭은 뺌).
    계정을 바꾸거나 PC 를 껐다 켜면 모든 탭이 새로 떠서 프로세스가 뜬 때로는 언제 열었는지 모른다. 바로 앞에 적을 때도 켜져 있던 대화면 연 때를 잇는다"""
    if not C.lim()['tidy']:
        return
    old, L, now = _load(_sids(), {}), live(), int(time.time())
    last = max((v.get('seen', 0) for v in old.values()), default=0)
    new = dict(old)
    for k, l in L.items():
        # 같은 탭, 아니면 지금은 없는 탭에서 옮겨 온 것(그 탭이 아직 켜져 있으면 사용자가 하나 더 연 것이라 잇지 않는다)
        was = next((v for p, v in [(k, old.get(k) or {}), *old.items()] if v.get('sid') == l['sid'] and v.get('seen') == last and (p == k or p not in L)), {})
        new[k] = dict(sid=l['sid'], cwd=l['cwd'], seen=now, since=was.get('since') or opened(old.get(k), l, now))
    _save(_sids(), {k: v for k, v in new.items() if now - v.get('seen', 0) < 30 * 86400})


def forget(pane):
    """닫은 탭의 줄을 지운다. 사용자가 바로 다시 열면 새로 연 것으로 보게"""
    s = _load(_sids(), {})
    if s.pop(pane, None):
        _save(_sids(), s)


def note(r, why):
    fd = os.open(_p('closed-tabs.jsonl'), os.O_WRONLY | os.O_CREAT | os.O_APPEND, 0o600)
    with os.fdopen(fd, 'a', encoding='utf-8') as f:
        f.write(json.dumps(dict(at=time.strftime('%Y-%m-%d %H:%M'), name=f"{r['repo']} › {r['ws']}", why=why, title=r['title'][:80], cwd=r['cwd'], sid=r['sid'],
                                used=r['used'] and time.strftime('%Y-%m-%d', time.localtime(r['used']))), ensure_ascii=False) + '\n')


def plan():
    """지금 닫을 수 있는 탭 [(줄, 까닭)](아무것도 안 닫음)"""
    now, keep, lim = time.time(), keep_now(C.keep()), C.lim()   # 설정부터: 못 읽으면 여기서 끝난다
    return pick(facts(now), now, keep, lim)


def lines(p, top=None):
    """닫을 목록을 사람이 읽는 줄로"""
    out = [f"{r['repo']} › {r['ws']}{' 「' + r['title'][:40] + '」' if r['title'] else ''}: {NAMES[w].format(d=C.lim()['tidy_old_d'])}, "
           f"마지막 말 {time.strftime('%m-%d', time.localtime(r['used'])) if r['used'] else '모름'}" for r, w in p]
    return out if top is None or len(out) <= top else out[:top] + [f'그 밖에 {len(out) - top}개(mem-care.py --tabs 로 모두 보기)']


def run():
    """닫을 탭을 고르고 하나씩 다시 확인해 닫는다. {closed, why, held(닫기 직전 확인에서 남긴 탭), left(한도로 다음 날로 넘긴 수)}"""
    t0, limit = time.monotonic(), C.lim()['tidy_max']
    record()
    done, held, left = [], [], 0
    for r, why in plan():
        if len(done) >= limit or time.monotonic() - t0 > MAX_S:
            left += 1
            continue
        name = f"{r['repo']} › {r['ws']}"
        try:
            h = ok_to_close(r)
        except Exception as e:
            held.append(f'{name}({str(e)[:60]})')
            continue
        if not h:
            held.append(name)
            continue
        note(r, why)               # 먼저 적는다: 닫기가 시간 초과로 끝나도 번호가 남게
        try:
            C.orca('terminal', 'close', '--terminal', h[0], *(['--tab'] if h[1] else []))
            done.append(why)
            forget(r['pane'])
        except Exception as e:
            note(r, '닫기 실패, 열려 있을 수 있음')
            held.append(f'{name}({str(e)[:60]})')
    return dict(closed=len(done), why=dict(collections.Counter(done)), held=held, left=left)


NAMES = {'겹침': '같은 대화가 두 번 열린 탭', '복사본': '복사만 되고 안 쓴 탭', '쉼': '{d}일 넘게 안 쓴 탭'}


def night(told, today):
    """새벽 한 번. (알릴 글 또는 None, 기록할 결과). told 는 목록을 처음 보여 준 날(아직이면 None): 보여 준 다음 날부터 닫고, 그 전에는 목록만 만든다"""
    lim = C.lim()
    if not lim['tidy']:
        return None, {'off': True}
    if told and told != today:
        return None, run()
    record()
    p = plan()
    if not p or told:
        return None, {'closed': 0}
    return ('\n- '.join([f'[탭 정리] 안 쓰는 Orca 탭 {len(p)}개를 내일 새벽부터 알아서 닫을게요. 오늘은 닫지 않았어요. 닫아도 대화 기록은 남아서 다시 열 수 있어요. '
                          '남겨 둘 곳이 있거나 정리를 끄려면 지휘자에게 말해 주세요'] + lines(p, 20)), {'closed': 0, 'told': len(p)})


def reopen(d, win=None):
    """닫은 기록 한 줄을 다시 여는 명령"""
    if WIN if win is None else win:   # Windows PowerShell 5.1 에는 && 가 없다
        return f"Set-Location -LiteralPath '{d['cwd'].replace(chr(39), chr(39) * 2)}'; claude --resume {d['sid']}"
    return f"cd {shlex.quote(d['cwd'])} && claude --resume {d['sid']}"


def closed():
    """[(닫은 기록, 다시 여는 명령)] 오래된 것부터"""
    out = []
    try:
        with open(_p('closed-tabs.jsonl'), encoding='utf-8') as f:
            for l in f:
                try:
                    d = json.loads(l)
                    out.append((d, reopen(d)))
                except Exception:
                    continue
    except FileNotFoundError:
        pass
    return out
