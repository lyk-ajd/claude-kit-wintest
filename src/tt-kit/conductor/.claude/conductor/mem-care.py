#!/usr/bin/env python3
"""PC 메모리 돌보기 · 탭 정리 (맥 · 윈도우, 토큰 0, 모델 호출 없음).

쉬는 Claude 세션도 메모리를 쥐고 있어서 작업 탭이 쌓이면 PC 가 느려진다. 재시작하지 않아도 비워지게 이 스크립트가 세 가지를 한다.
1) 매일 04시 뒤 첫 확인 때 한 번: 24시간 넘게 쉰 워크트리를 Orca 의 worktree.sleep 으로 재운다(쉬는 Claude 프로세스가 메모리를 돌려줌).
   잠든 탭은 Orca 에서 누르면 다시 깨어나 이어 간다. 재운 뒤 그 워크트리에 새 움직임이 없으면 다시 부르지 않는다.
   늘 빼는 곳: 지휘자 프로젝트(이 스크립트가 든 저장소)의 모든 워크트리, 세션이 하나라도 done 이 아닌 워크트리.
   따로 뺄 곳: state/sleep-keep.txt 에 한 줄씩 `프로젝트|워크트리  # 까닭`(프로젝트 전체는 `프로젝트|*`).
   사용자와 이어서 이야기할 세션 · 바깥 신호를 기다리는 세션을 맡기면 그날 적고, 일이 끝나면 지운다. 프로젝트 · 워크트리 이름은 Orca 에 보이는 이름.
2) 매일 04시 뒤 첫 확인 때, 재우기 앞에: 같은 대화가 두 번 열린 탭 · 복사만 되고 안 쓴 탭 · 7일 넘게 안 쓴 탭을 닫는다(lib/tab_tidy.py, 자세한 기준은 그 파일 머리).
   처음으로 닫을 것이 생긴 날은 닫지 않고 목록만 보여 주고, 그다음 날부터 닫는다. 대화 기록은 남고 --tabs-closed 의 명령으로 다시 연다. 빼는 곳은 1) 과 같다.
   sleep-keep.txt 가 없어졌거나 못 읽는 줄이 있거나 기준 파일이 깨졌으면 그날은 하나도 닫지 않고 한 번 알린다(빼 둔 곳을 모르는 채로 닫지 않는다).
3) 한 시간마다: 메모리를 재서 state/mem-care.jsonl 에 남기고, 손을 써야 할 때만 알림 한 줄을 돌려준다(같은 알림은 하루 한 번).
   맥     메모리 여유(memory_pressure) 20% 밑이 두 번 이어짐 · 스왑 20GB 넘음 · fseventsd 12GB 넘음 → 재시작 권유
   윈도우 사용 가능 메모리 10% 밑이 두 번 이어짐 · 커밋 사용 90% 넘음 → 재시작 권유
          WSL · 도커 가상 머신(vmmem)이 메모리의 25% 넘음 → `wsl --shutdown`(도커를 쓰면 도커 다시 켜기) 권유, 재시작 없이 풀림
   기준을 고른 근거는 키트 parts/conductor.md "메모리 돌보기". 바꾸려면 state/mem-care-limits.json 에 {"free_min": 15} 처럼
   아래 DEFAULTS 이름으로 적는다(이 파일은 git 에 안 들어감).

  python3 -I .claude/conductor/mem-care.py --quiet      당번이 10분마다 부른다. 알릴 것이 있으면 한 줄 찍고 끝 코드 2, 없으면 아무것도 안 찍음
  python3 -I .claude/conductor/mem-care.py --dry        재울 곳 목록과 지금 측정만 보여 줌(아무것도 안 바꿈)
  python3 -I .claude/conductor/mem-care.py --sleep-now  지금 바로 재우기 한 번
  python3 -I .claude/conductor/mem-care.py --tabs       닫을 탭 목록만 보여 줌(아무것도 안 닫음). --tabs-now 지금 한 번 닫기 · --tabs-closed 닫은 탭과 다시 여는 명령
OS 일정(launchd · 작업 스케줄러)에는 걸지 않는다. 당번 세션이 백그라운드 명령으로 건다(docs/duty.md 8절).
"""
import json, os, re, subprocess, sys, time

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, 'lib'))
import orca_paths  # Orca 자리(맥 · 윈도우) 공용 함수
import tab_tidy  # 새벽 탭 정리
import winproc  # 윈도우 공용 함수(맥에서는 아무것도 하지 않음)
winproc.utf8_open()
for _s in (sys.stdout, sys.stderr):   # 윈도우에서 python -I 는 PYTHONUTF8 을 무시해 한글 출력이 깨진다
    try:
        _s.reconfigure(encoding='utf-8', errors='replace')
    except Exception:
        pass


def main_checkout():
    # 지휘자 프로젝트의 기본 체크아웃(git worktree list 첫 줄). 당번은 자기 워크트리에서 돌기 때문에, 이 파일 자리로 정하면
    # Orca 저장소 목록과 안 맞고 지휘자가 main 에 적은 목록(state/)도 못 본다. 못 찾으면 이 파일 기준 두 단계 위
    try:
        top = subprocess.run(['git', '-C', HERE, 'worktree', 'list', '--porcelain'], capture_output=True, text=True,
                             encoding='utf8', errors='replace', timeout=10, stdin=subprocess.DEVNULL,
                             creationflags=0x08000000 if os.name == 'nt' else 0).stdout.split('\n')[0]
        if top.startswith('worktree '):
            return os.path.normpath(top.split(' ', 1)[1].strip())
    except Exception:
        pass
    return os.path.dirname(os.path.dirname(HERE))


REPO = main_checkout()
STATE = os.environ.get('MEMCARE_STATE') or os.path.join(REPO, '.claude', 'conductor', 'state')   # 시험은 임시 폴더를 준다
KEEP = os.path.join(STATE, 'sleep-keep.txt')
LOG = os.path.join(STATE, 'mem-care.jsonl')
ST = os.path.join(STATE, 'mem-care.json')
LIM = os.path.join(STATE, 'mem-care-limits.json')
TEST = bool(os.environ.get('MEMCARE_STATE'))   # 시험은 상태 폴더를 임시 자리로 바꿔 돈다
WIN = orca_paths.is_windows()
GB = 1024 ** 3
DEFAULTS = {
    'idle_h': 24, 'sleep_hour': 4, 'measure_s': 3600,
    'free_min': 20, 'swap_max_gb': 20, 'fse_max_gb': 12,          # 맥
    'avail_min': 10, 'commit_max': 90, 'vmmem_max_pct': 25,       # 윈도우
    'tidy': 1, 'tidy_old_d': 7, 'tidy_copy_h': 24, 'tidy_max': 30,   # 탭 정리: 0 이면 끔 · 안 쓴 날 수 · 겹친 탭과 복사된 탭이 쉰 시간 · 하룻밤에 닫는 수
}
NOWIN = {'creationflags': 0x08000000} if WIN else {}   # 윈도우: 부를 때마다 콘솔 창이 번쩍이지 않게(CREATE_NO_WINDOW)


def _load(p, d):
    try:
        with open(p, encoding='utf8') as f:
            return json.load(f)
    except Exception:
        return d


def _save(p, v):
    os.makedirs(STATE, exist_ok=True)
    tmp = p + '.tmp'
    with open(tmp, 'w', encoding='utf8') as f:
        json.dump(v, f, ensure_ascii=False, indent=1)
    os.replace(tmp, p)


def _log(row):
    os.makedirs(STATE, exist_ok=True)
    row = {'at': time.strftime('%Y-%m-%d %H:%M'), **row}
    with open(LOG, 'a', encoding='utf8') as f:
        f.write(json.dumps(row, ensure_ascii=False) + '\n')


def limits():
    d = dict(DEFAULTS)
    got = _load(LIM, {})
    if isinstance(got, dict):
        d.update({k: v for k, v in got.items() if k in DEFAULTS and isinstance(v, (int, float)) and not isinstance(v, bool)})
    return d


KEEP_HEAD = """# 재우지도 닫지도 않을 곳. 한 줄에 하나씩 적는다: 프로젝트|워크트리  # 까닭 (프로젝트 전체는 프로젝트|*). 이름은 Orca 에 보이는 이름
# 비워 두는 것은 되지만 지우지는 않는다: 이 파일이 없거나 못 읽는 줄이 있으면 새벽 탭 정리는 그날 하나도 닫지 않는다
"""


def _keep_rows():
    """(빼는 곳 (프로젝트, 워크트리) 들, 못 읽는 줄 번호들). 파일이 없으면 FileNotFoundError"""
    out, bad = set(), []
    with open(KEEP, encoding='utf-8-sig') as f:
        for i, line in enumerate(f, 1):
            a, bar, b = (x.strip() for x in tab_tidy.nfc(line.split('#', 1)[0]).partition('|'))
            if a and b:
                out.add((a, b))
            elif a or bar:
                bad.append(i)
    return out, bad


def keep_list():
    try:
        return _keep_rows()[0]
    except FileNotFoundError:
        return set()


def keep_strict():
    """탭 정리가 쓰는 빼는 목록. 못 읽으면 Stop: 목록이 빈 것과 목록을 못 읽은 것을 가려, 빼 둔 곳을 모르는 채로 닫지 않는다"""
    try:
        out, bad = _keep_rows()
    except FileNotFoundError:
        if not _load(ST, {}).get('tidy_told'):   # 아직 아무것도 닫은 적이 없는 처음(목록만 보여 주는 날). 그날 파일을 만들어 둔다
            return set()
        raise tab_tidy.Stop(f'빼는 목록 파일이 없어졌어요({KEEP})')
    except (OSError, ValueError) as e:
        raise tab_tidy.Stop(f'빼는 목록 파일을 못 읽었어요({KEEP}, {type(e).__name__})')
    if not out and not bad and not os.path.getsize(KEEP) and _load(ST, {}).get('tidy_told'):   # 머리글까지 사라짐: 누가 비운 것인지 깨진 것인지 모른다
        raise tab_tidy.Stop(f'빼는 목록 파일이 통째로 비었어요(뺄 곳이 없으면 「# 없음」 한 줄, {KEEP})')
    if bad:
        raise tab_tidy.Stop(f"빼는 목록 {', '.join(map(str, bad))}번째 줄을 못 읽었어요(프로젝트|워크트리 로 적기, {KEEP})")
    return out


def keep_ready():
    """목록을 처음 보여 준 날 빼는 목록 파일을 만들어 둔다. 그 뒤로는 이 파일이 있어야 닫는다(못 만들면 예외: 알린 것으로 치지 않아 내일 다시 알린다)"""
    if not (os.path.exists(KEEP) and os.path.getsize(KEEP)):
        os.makedirs(STATE, exist_ok=True)
        with open(KEEP, 'w', encoding='utf-8') as f:
            f.write(KEEP_HEAD)


def tidy_limits():
    """탭 정리가 쓰는 기준. 기준 파일이 깨졌으면 Stop: 꺼 둔 것(tidy 0)이나 늘린 날 수를 모르는 채로 닫지 않는다"""
    d = {k: v for k, v in DEFAULTS.items() if k.startswith('tidy')}
    try:
        with open(LIM, encoding='utf-8-sig') as f:
            got = json.load(f)
    except FileNotFoundError:
        return d
    except (OSError, ValueError) as e:
        raise tab_tidy.Stop(f'기준 파일을 못 읽었어요({LIM}, {type(e).__name__})')
    if not isinstance(got, dict):
        raise tab_tidy.Stop(f'기준 파일을 못 읽었어요({LIM}, 이름과 값으로 적기)')
    low = {'tidy': 0, 'tidy_old_d': 1, 'tidy_copy_h': 1, 'tidy_max': 0}
    for k, v in got.items():
        if not k.startswith('tidy'):
            continue
        if k not in low or not isinstance(v, (int, float)) or not v >= low[k] or (isinstance(v, bool) and k != 'tidy'):
            raise tab_tidy.Stop(f'기준 파일의 {k} 값을 못 읽었어요({LIM})')
        d[k] = v
    return d


def _orca(*args, timeout=60):
    # 시험(임시 상태 폴더)인데 어느 Orca 인지 안 준 때는 바로 끝낸다. 시험을 돌리다 진짜 탭이 닫힌 적이 있다(except Exception 에 안 걸리게 SystemExit)
    if TEST and not os.environ.get('ORCA_BIN'):
        raise SystemExit('시험 중에 진짜 Orca 를 부름(ORCA_BIN 이 없음): ' + ' '.join(args))
    p = subprocess.run([orca_paths.orca_cli(path_first=True), *args, '--json'], capture_output=True, text=True,
                       encoding='utf8', errors='replace', timeout=timeout, stdin=subprocess.DEVNULL, **NOWIN)
    try:
        d = json.loads(p.stdout or 'null')
    except ValueError:
        d = None
    if p.returncode != 0 or d is None or (isinstance(d, dict) and d.get('ok') is False):
        raise RuntimeError('orca ' + ' '.join(args) + ' 실패')
    return d.get('result', d) if isinstance(d, dict) else d


def agents():
    r = _orca('agent', 'list')
    return r if isinstance(r, list) else (r.get('agents') or [])


def _same_dir(a, b):
    n = lambda p: os.path.normcase(os.path.normpath(p)).rstrip('\\/')
    return bool(a and b) and n(a) == n(b)


def own_repo_ids():
    """지휘자 프로젝트(이 스크립트가 든 저장소)의 Orca 저장소 id. 못 찾으면 빈 집합(그때는 아무것도 재우지 않는다)."""
    r = _orca('repo', 'list')
    rs = r if isinstance(r, list) else (r.get('repos') or [])
    return {x.get('id') for x in rs if isinstance(x, dict) and x.get('id') and _same_dir(x.get('path'), REPO)}


tab_tidy.use(STATE, lambda *a: _orca(*a), lambda: own_repo_ids(), keep_strict, tidy_limits)


def tidy(st, today):
    """새벽 탭 정리 한 번. 알릴 글은 st['say'] 에 두고, 화면에 나온 뒤 said() 가 알린 것으로 적는다(그 전에 꺼지면 다음에 다시 알리게).
    실패해도 재우기 · 측정은 그대로 간다"""
    try:
        msg, res = tab_tidy.night(st.get('tidy_told'), today)
        st.pop('tidy_stop', None)
        st.pop('say', None)
        if msg:
            keep_ready()
            st['say'] = {'text': msg, 'told': True}
        _log({'kind': 'tabs', **res})
    except tab_tidy.Stop as e:   # 사람이 고쳐야 풀리는 것: 같은 까닭은 한 번만 알린다
        _log({'kind': 'tabs', 'error': str(e)[:200]})
        st.pop('say', None)
        if st.get('tidy_stop') != str(e):
            st['say'] = {'text': f'[탭 정리] {e}. 고칠 때까지 탭을 하나도 닫지 않을게요', 'stop': str(e)}
    except Exception as e:
        _log({'kind': 'tabs', 'error': str(e)[:200]})


def said(today=None):
    """poll() 이 준 탭 정리 글이 화면에 나온 뒤에 부른다"""
    st = _load(ST, {})
    s = st.pop('say', None)
    if s:
        if s.get('told'):
            st['tidy_told'] = today or time.strftime('%Y-%m-%d')
        if s.get('stop'):
            st['tidy_stop'] = s['stop']
        _save(ST, st)


def candidates(now_ms=None, slept=None, lim=None):
    """재울 워크트리 [(worktreeId, '프로젝트 › 워크트리', 쉰 시간, 마지막 갱신 ms)].
    잠든 워크트리도 agent list 에 done 으로 남아서, 이미 재운 뒤 갱신이 없으면 다시 부르지 않는다."""
    now_ms = now_ms or time.time() * 1000
    slept = slept or {}
    lim = lim or limits()
    own = own_repo_ids()
    if not own:
        raise RuntimeError('지휘자 프로젝트를 Orca 저장소 목록에서 못 찾음(재우지 않음): ' + REPO)
    keep = keep_list()
    groups = {}
    for a in agents():
        w = a.get('worktreeId')
        if w:
            groups.setdefault(w, []).append(a)
    out = []
    for w, ss in groups.items():
        repo, ws = ss[0].get('repo'), ss[0].get('workspace')
        rid, _, wpath = w.partition('::')
        if rid in own or _same_dir(wpath, REPO) or (tab_tidy.nfc(repo), tab_tidy.nfc(ws)) in keep or (tab_tidy.nfc(repo), '*') in keep:
            continue
        if any(s.get('state') != 'done' for s in ss):
            continue
        last = max((s.get('updatedAt') or 0) for s in ss)
        idle_h = (now_ms - last) / 3600000
        if idle_h < lim['idle_h'] or slept.get(w) == last:
            continue
        out.append((w, f'{repo} › {ws}', round(idle_h), last))
    return out


def sleep_one(w):
    """Orca 앱 안 Node 로 worktree.sleep 한 번(orca 명령에는 이 호출이 없다). 성공이면 True."""
    if TEST and not os.path.isfile(os.environ.get('ORCA_BIN', '')):   # 이 길은 ORCA_BIN 이 아니라 앱을 바로 부른다
        raise SystemExit('시험 중에 진짜 워크트리를 재우려 함: ' + str(w))
    arg = json.dumps({'worktree': f'id:{w}', 'markChatsAsleep': True}, ensure_ascii=False)
    env = dict(os.environ, ELECTRON_RUN_AS_NODE='1')
    try:
        p = subprocess.run([orca_paths.orca_app_exe(), os.path.join(HERE, 'orca-call.cjs'), 'worktree.sleep', arg],
                           capture_output=True, text=True, encoding='utf8', errors='replace', timeout=120, cwd=REPO, env=env,
                           stdin=subprocess.DEVNULL, **NOWIN)
    except Exception:
        return False
    return p.returncode == 0 and '"failure"' not in (p.stdout or '')


def claude_gb():
    """떠 있는 Claude Code 프로세스들이 쥔 메모리(GB). 맥은 RSS, 윈도우는 작업 집합."""
    if WIN:
        return _win_procs().get('claude_gb')
    p = subprocess.run(['ps', '-axo', 'rss=,comm='], capture_output=True, text=True, timeout=20)
    n = 0
    for l in p.stdout.splitlines():
        parts = l.split(None, 1)
        if len(parts) == 2 and os.path.basename(parts[1].strip()) == 'claude':
            n += int(parts[0])
    return round(n * 1024 / GB, 1)


def run_sleep(dry=False):
    st = _load(ST, {})
    try:
        c = candidates(slept=st.get('slept'))
    except Exception as e:
        _log({'kind': 'sleep', 'error': str(e)[:200]})
        return None
    if dry:
        return c
    try:
        before = claude_gb()
    except Exception:
        before = None
    ok, bad = [], []
    slept = st.get('slept') or {}
    for w, name, h, last in c:
        if sleep_one(w):
            ok.append(name)
            slept[w] = last
        else:
            bad.append(name)
    st = _load(ST, {})
    st['slept'] = slept
    _save(ST, st)
    if ok:
        time.sleep(20)   # 프로세스가 내려갈 시간
    try:
        after = claude_gb()
    except Exception:
        after = None
    _log({'kind': 'sleep', 'slept': len(ok), 'failed': bad, 'names': ok, 'claude_gb': [before, after]})
    return ok, bad


def _win_mem():
    """윈도우 GlobalMemoryStatusEx: (전체 GB, 사용 가능 %, 커밋 사용 %)."""
    import ctypes

    class MS(ctypes.Structure):
        _fields_ = [('dwLength', ctypes.c_ulong), ('dwMemoryLoad', ctypes.c_ulong), ('ullTotalPhys', ctypes.c_ulonglong),
                    ('ullAvailPhys', ctypes.c_ulonglong), ('ullTotalPageFile', ctypes.c_ulonglong), ('ullAvailPageFile', ctypes.c_ulonglong),
                    ('ullTotalVirtual', ctypes.c_ulonglong), ('ullAvailVirtual', ctypes.c_ulonglong), ('ullAvailExtendedVirtual', ctypes.c_ulonglong)]
    m = MS()
    m.dwLength = ctypes.sizeof(MS)
    if not ctypes.windll.kernel32.GlobalMemoryStatusEx(ctypes.byref(m)):
        raise OSError('GlobalMemoryStatusEx 실패')
    total = m.ullTotalPhys
    # ullTotalPageFile 은 커밋 한도(실제 메모리 + 페이지 파일), ullAvailPageFile 은 그중 남은 것
    commit = (m.ullTotalPageFile - m.ullAvailPageFile) * 100 / m.ullTotalPageFile if m.ullTotalPageFile else None
    return round(total / GB, 1), round(m.ullAvailPhys * 100 / total) if total else None, round(commit) if commit is not None else None


def _win_procs():
    """윈도우: Claude 프로세스 작업 집합 합(GB)과 vmmem(WSL · 도커 가상 머신) 작업 집합(GB). PowerShell 한 번."""
    out = winproc.ps(
        "$c = @(Get-CimInstance Win32_Process -Filter \"Name='claude.exe' OR Name='node.exe'\" | ForEach-Object { "
        "[pscustomobject]@{ cmdline = $_.CommandLine; ws = [int64]$_.WorkingSetSize } }); "
        "$v = [int64](Get-Process -Name vmmem,vmmemWSL -ErrorAction SilentlyContinue | Measure-Object WorkingSet64 -Sum).Sum; "
        "ConvertTo-Json -Compress -Depth 3 -InputObject @{ claude = $c; vmmem = $v }")
    try:
        d = json.loads(out)
    except Exception:
        return {}
    rows = d.get('claude') or []
    rows = [rows] if isinstance(rows, dict) else rows
    n = sum(int(r.get('ws') or 0) for r in rows if winproc.is_claude({'cmdline': r.get('cmdline') or ''}))
    return {'claude_gb': round(n / GB, 1), 'vmmem_gb': round(int(d.get('vmmem') or 0) / GB, 1)}


def measure():
    m = {}
    if WIN:
        try:
            m['total_gb'], m['avail_pct'], m['commit_pct'] = _win_mem()
        except Exception:
            pass
        try:
            m.update(_win_procs())
        except Exception:
            pass
        return m
    try:
        t = subprocess.run(['memory_pressure', '-Q'], capture_output=True, text=True, timeout=30).stdout
        m['free_pct'] = int(re.search(r'free percentage:\s*(\d+)%', t).group(1))
    except Exception:
        pass
    try:
        t = subprocess.run(['sysctl', '-n', 'vm.swapusage'], capture_output=True, text=True, timeout=10).stdout
        m['swap_gb'] = round(float(re.search(r'used = ([\d.]+)M', t).group(1)) / 1024, 1)
    except Exception:
        pass
    try:
        t = subprocess.run(['ps', '-axo', 'rss=,comm='], capture_output=True, text=True, timeout=20).stdout
        m['fseventsd_gb'] = round(sum(int(l.split(None, 1)[0]) for l in t.splitlines() if l.rstrip().endswith('/fseventsd')) * 1024 / GB, 1)
    except Exception:
        pass
    try:
        m['claude_gb'] = claude_gb()
    except Exception:
        pass
    return m


def judge(m, st, lim, win=None):
    """측정 하나로 (재시작 까닭들, WSL 끄기 까닭들)을 고르고 st['low_run'] 을 갱신한다."""
    win = WIN if win is None else win
    key, floor = ('avail_pct', lim['avail_min']) if win else ('free_pct', lim['free_min'])
    low = m.get(key) is not None and m[key] < floor
    st['low_run'] = st.get('low_run', 0) + 1 if low else 0
    restart, wsl = [], []
    if st['low_run'] >= 2:
        restart.append(f"{'사용 가능 메모리' if win else '메모리 여유'} {m[key]}%(두 시간 넘게 {floor}% 밑)")
    if win:
        if (m.get('commit_pct') or 0) > lim['commit_max']:
            restart.append(f"커밋 {m['commit_pct']}%({lim['commit_max']}% 넘음, 프로그램이 메모리를 못 받아 멈출 수 있음)")
        tot = m.get('total_gb') or 0
        if tot and (m.get('vmmem_gb') or 0) * 100 / tot > lim['vmmem_max_pct']:
            wsl.append(f"WSL · 도커 가상 머신(vmmem) {m['vmmem_gb']}GB(메모리의 {lim['vmmem_max_pct']}% 넘음)")
    else:
        if (m.get('fseventsd_gb') or 0) > lim['fse_max_gb']:
            restart.append(f"fseventsd {m['fseventsd_gb']}GB({lim['fse_max_gb']}GB 넘음)")
        if (m.get('swap_gb') or 0) > lim['swap_max_gb']:
            restart.append(f"스왑 {m['swap_gb']}GB({lim['swap_max_gb']}GB 넘음)")
    return restart, wsl


def poll(now=None):
    """당번이 10분마다 부른다. 사용자에게 알릴 것이 있으면 한 줄 문자열, 없으면 None."""
    lim = limits()
    st = _load(ST, {})
    now = now or time.time()
    lt = time.localtime(now)
    today = time.strftime('%Y-%m-%d', lt)
    if lt.tm_hour >= lim['sleep_hour'] and st.get('slept_on') != today:   # 04시에 PC 가 꺼져 있었으면 그날 첫 확인 때
        st['slept_on'] = today
        _save(ST, st)
        tidy(st, today)   # 재우기 앞에: 닫을 탭까지 재우고 나면 화면을 다시 확인할 수 없다
        _save(ST, st)
        run_sleep()
        st = _load(ST, {})
    note = (st.get('say') or {}).get('text')
    if now - st.get('measured', 0) < lim['measure_s']:
        return note
    try:
        tab_tidy.record()
    except Exception as e:
        _log({'kind': 'tabs', 'error': str(e)[:200]})
    m = measure()
    st['measured'] = now
    restart, wsl = judge(m, st, lim)
    _log({'kind': 'measure', **m})
    msg = None
    if (restart or wsl) and st.get('alerted_on') != today:
        st['alerted_on'] = today
        stamp = time.strftime('%m-%d %H:%M', lt)
        if restart:
            how = '재시작하면 풀려요' + (' (FileVault 를 켠 맥은 맥 앞에서 암호를 넣어야 다시 켜져요)' if not WIN else '')
            msg = f"[PC 메모리] 재시작이 필요해 보여요 {stamp}: " + ', '.join(restart + wsl) + f". {how}"
        else:
            msg = (f"[PC 메모리] {stamp}: " + ', '.join(wsl) + ". 쓰는 중이 아니면 wsl --shutdown 으로 재시작 없이 풀려요"
                   "(도커 데스크톱을 쓰면 도커를 다시 켜기)")
        msg += ' (기록 .claude/conductor/state/mem-care.jsonl)'
    _save(ST, st)
    return '\n'.join(x for x in (note, msg) if x) or None


if __name__ == '__main__':
    if '--dry' in sys.argv:
        print('지금 측정:', json.dumps(measure(), ensure_ascii=False))
        c = run_sleep(dry=True)
        if c is None:
            print('재울 곳을 못 셈(Orca 가 꺼져 있거나 지휘자 프로젝트를 못 찾음, 자세한 것은 state/mem-care.jsonl)')
        else:
            print(f'재울 곳 {len(c)}곳({limits()["idle_h"]}시간 넘게 쉼, 빼는 곳 제외):')
            for w, name, h, last in c:
                print(f'  {name}  {h}시간')
    elif '--sleep-now' in sys.argv:
        print(run_sleep())
    elif '--tabs' in sys.argv or '--tabs-now' in sys.argv:
        try:
            st, lim = _load(ST, {}), tidy_limits()
            if '--tabs-now' in sys.argv and st.get('tidy_told'):
                print(json.dumps(tab_tidy.run(), ensure_ascii=False))
                sys.exit(0)
            p = tab_tidy.plan()
        except tab_tidy.Stop as e:
            sys.exit(f'탭을 하나도 닫지 않음: {e}')
        first = '--tabs-now' in sys.argv and p   # 처음 쓰는 컴퓨터: 목록을 먼저 보여 준다
        if first:
            keep_ready()
            print('처음이라 닫지 않고 목록만 보여 줌. 남길 곳을 state/sleep-keep.txt 에 적은 뒤 다시 부르면 닫음')
        print(f"닫을 탭 {len(p)}개(하룻밤에 {lim['tidy_max']}개까지, 닫기 직전에 화면을 한 번 더 확인함)" + ('' if lim['tidy'] else ' · 지금은 정리가 꺼져 있음'))
        for l in tab_tidy.lines(p):
            print('  ' + l)
        if first:
            sys.stdout.flush()
            _save(ST, {**_load(ST, {}), 'say': {'told': True}})
            said()
    elif '--tabs-closed' in sys.argv:
        for d, cmd in tab_tidy.closed():
            print(f"{d['at']}  {d['name']}  {d['why']}  {d['title'][:40]}\n    {cmd}")
    else:
        out = poll()
        if out:
            print(out, flush=True)
            said()
            sys.exit(2)
        if '--quiet' not in sys.argv:
            print('알릴 것 없음')
