"""윈도우용 프로세스 · 세션 자리 찾기 공용 함수.

맥은 ps · lsof 로 프로세스 목록 · 환경변수 · 작업 폴더를 읽는다. 윈도우에는 그 도구가 없고, 남의 프로세스의 환경변수 ·
작업 폴더는 표준으로 읽을 수 없다. 그래서 윈도우 갈래는 이렇게 대신한다(맥 갈래는 호출하는 스크립트에 그대로 있고 이 파일을 쓰지 않는다).
  프로세스 목록 · 명령줄 · 부모 PID  PowerShell Get-CimInstance Win32_Process (출력 UTF-8 고정)
  살아 있나                          Get-Process -Id
  끄기                               taskkill /PID n /T (먼저 /F 없이, 남으면 /F)
  작업 폴더 · 대화 ID · 계정 폴더     claude 가 스스로 적는 sessions/<pid>.json (기본 ~/.claude 아래면 기본 계정, Orca 프로필 아래면 그 프로필)
  터미널 핸들 · 탭 키                 orca terminal list 의 (워크트리 경로, 제목)과 세션의 (작업 폴더, 이름)을 맞춤. 하나로 못 좁히면 None
  탭 키 → claude 프로세스             orca diagnostics memory 가 주는 탭마다의 맨 위 프로세스와 부모 PID 로 이음(pane_claudes, 제목을 안 써 정확함)
쓰는 법: 스크립트가 `python3 -I` 로 돌아도 되게 자기 폴더를 sys.path 에 넣고 부른다.
  sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), 'lib')); import winproc
"""
import glob
import json
import os
import re
import shutil
import subprocess
import sys


def is_windows():
    return os.name == 'nt'


def utf8_open():
    """윈도우 파이썬은 open() 기본 인코딩이 cp949 · cp1252 라 한글 JSON · 로그를 읽고 쓰다 멈춘다(python -I 는 PYTHONUTF8 도 무시).
    이 프로세스의 open() 기본을 UTF-8 로 맞춘다. 맥은 이미 UTF-8 이라 아무것도 하지 않는다."""
    if os.name != 'nt':
        return
    import builtins
    for _s in (sys.stdin, sys.stdout, sys.stderr):   # 표준 입출력도 같이 UTF-8 로(python -I 는 PYTHONUTF8 · PYTHONIOENCODING 을 무시)
        try:
            _s.reconfigure(encoding='utf-8', errors='replace')
        except Exception:
            pass
    if getattr(builtins.open, '_winproc_utf8', False):
        return
    _orig = builtins.open

    def _open(file, mode='r', buffering=-1, encoding=None, *a, **k):
        if encoding is None and 'b' not in mode:
            encoding = 'utf-8'
            if mode.startswith('r') and '+' not in mode and not a and 'errors' not in k:
                k['errors'] = 'replace'   # 읽다가 깨진 바이트를 만나도 죽지 않고 대체 글자로
        return _orig(file, mode, buffering, encoding, *a, **k)
    _open._winproc_utf8 = True
    builtins.open = _open


def ps(script, timeout=90):
    """PowerShell 한 줄 실행 결과(UTF-8 글자). 파워셸이 없거나 실패 · 시간 초과면 None(성공했는데 출력이 빈 것은 '')."""
    exe = shutil.which('powershell') or shutil.which('pwsh')
    if not exe:
        return None
    pre = "[Console]::OutputEncoding = New-Object System.Text.UTF8Encoding $false; $ProgressPreference = 'SilentlyContinue'; "
    try:
        r = subprocess.run([exe, '-NoProfile', '-NonInteractive', '-Command', pre + script], capture_output=True, timeout=timeout, stdin=subprocess.DEVNULL)
        if r.returncode != 0:
            return None
        return r.stdout.decode('utf-8-sig', 'replace')
    except Exception:
        return None


# 프로세스가 만들어진 시각(1970 년부터 밀리초). PID 는 윈도우에서 빨리 재사용돼서 PID 숫자만으로는 같은 프로세스인지 알 수 없다
_START = 'Start = $(if ($_.CreationDate) { ([DateTimeOffset]$_.CreationDate).ToUnixTimeMilliseconds() } else { 0 })'
START_TOL = 2000   # 같은 프로세스의 시작 시각을 두 번 읽을 때 허용하는 어긋남(ms: 세션 기록의 startedAt 과 CIM 시작 시각 사이 등)


def procs():
    """모든 프로세스: [{pid, ppid, name, cmdline, start(ms)}]. 못 읽으면 빈 목록."""
    out = ps('ConvertTo-Json -Compress -InputObject @(Get-CimInstance Win32_Process | ForEach-Object { [pscustomobject]@{ ProcessId = $_.ProcessId; '
             'ParentProcessId = $_.ParentProcessId; Name = $_.Name; CommandLine = $_.CommandLine; ' + _START + ' } })')
    try:
        rows = json.loads(out)
    except Exception:
        return []
    rows = [rows] if isinstance(rows, dict) else (rows or [])
    return [dict(pid=int(r['ProcessId']), ppid=int(r.get('ParentProcessId') or 0), name=r.get('Name') or '', cmdline=r.get('CommandLine') or '',
                 start=int(r.get('Start') or 0))
            for r in rows if r.get('ProcessId') is not None]


def table():
    """{pid: {pid, ppid, name, cmdline}}"""
    return {p['pid']: p for p in procs()}


def alive(pid, start=None):
    """True 살아 있음 · False 죽음(또는 같은 PID 를 다른 프로세스가 씀) · None 모름(파워셸 실패 · 시간 초과 · 이상한 출력).
    start(ms)를 주면 그 시각에 시작한 같은 프로세스일 때만 True. 모름을 죽음으로 치면 옛 프로세스가 살아 있는데 같은 대화를 또 열게 된다."""
    # 시작 시각을 procs() · info() 와 같은 길(CIM CreationDate)로 읽는다. Get-Process StartTime 과 섞으면 시간대가 어긋나는 PC 에서 산 프로세스를 죽음으로 본다
    out = ps('$r = Get-CimInstance Win32_Process -Filter \'ProcessId=' + str(int(pid)) + '\'; if (-not $r) { \'0\' } else { \'1 \' + '
             + _START.replace('$_', '$r').replace('Start = ', '') + ' }')
    t = (out or '').strip()
    if t == '0':
        return False
    if t.startswith('1 '):
        try:
            s = int(t[2:])
        except ValueError:
            return None
        if start and s and abs(s - start) > START_TOL:
            return False
        return True
    return None


def info(pid):
    """('ok', 행) · ('gone', None) · ('unknown', None). 끄기 직전에 같은 프로세스인지 다시 보려고 쓴다."""
    out = ps('$r = Get-CimInstance Win32_Process -Filter \'ProcessId=' + str(int(pid)) + '\'; if ($r) { ConvertTo-Json -Compress -InputObject '
             '([pscustomobject]@{ ProcessId = $r.ProcessId; ParentProcessId = $r.ParentProcessId; Name = $r.Name; CommandLine = $r.CommandLine; '
             + _START.replace('$_', '$r') + ' }) } else { \'-\' }')
    t = (out or '').strip()
    if t == '-':
        return 'gone', None
    try:
        r = json.loads(t)
        return 'ok', dict(pid=int(r['ProcessId']), ppid=int(r.get('ParentProcessId') or 0), name=r.get('Name') or '',
                          cmdline=r.get('CommandLine') or '', start=int(r.get('Start') or 0))
    except Exception:
        return 'unknown', None


def kill(pid, force=False, start=None):
    """taskkill /PID n /T (force 면 /F 도). 자식까지 끈다. PID 를 다른 프로세스가 물려받았을 수 있어 끄기 직전에
    같은 프로세스(시작 시각 · claude 인지)인지 다시 보고, 아니거나 모르면 끄지 않는다.
    돌려주는 값: 'sent'(보냄) · 'gone'(이미 없음) · 'other'(다른 프로세스라 안 끔) · 'unknown'(확인 못 해 안 끔)"""
    state, row = info(pid)
    if state != 'ok':
        return state
    if (start and row['start'] and abs(row['start'] - start) > START_TOL) or not is_claude(row):
        return 'other'
    subprocess.run(['taskkill', '/PID', str(pid), '/T'] + (['/F'] if force else []), capture_output=True)
    return 'sent'


def ancestors(pid, tab=None):
    """pid 의 부모 · 조부모 ... PID 집합(자기 자신은 뺌)."""
    tab = tab if tab is not None else table()
    out, p = set(), pid
    for _ in range(30):
        row = tab.get(p)
        if not row:
            break
        p = row['ppid']
        if p <= 1 or p in out:
            break
        out.add(p)
    return out


def in_orca(pid, tab):
    """pid 의 조상에 Orca 앱이 있나(Orca 터미널 · 채팅이 띄운 것). 가는 길에 다른 claude 를 먼저 만나면 그 세션이 띄운 것이라 False.
    윈도우 터미널 · VS Code · Claude 데스크톱 같은 바깥에서 띄운 claude 를 Orca 탭 세션으로 착각하지 않으려는 검사다."""
    p, seen = pid, set()
    for _ in range(30):
        row = tab.get(p)
        if not row:
            return False
        p = row['ppid']
        if p <= 1 or p in seen:
            return False
        seen.add(p)
        up = tab.get(p)
        if not up:
            return False
        uc = (up['cmdline'] or '').lower().replace('/', '\\')
        if exe_base(up['cmdline'] or up['name']) == 'orca' or 'orca-provider-exec' in uc or '\\programs\\orca\\' in uc:
            return True
        if is_claude(up):
            return False
    return False


def reg_matches(r, row):
    """세션 기록(sessions/<pid>.json)이 이 프로세스의 것인가: 기록의 startedAt(ms)과 프로세스 시작 시각이 2분 안이어야 한다.
    PID 가 재사용되면 옛 프로세스의 기록이 남아 있을 수 있다. 어느 쪽 값이 없으면 확인할 수 없어 통과."""
    sa, st = r.get('startedAt'), row.get('start')
    if not isinstance(sa, (int, float)) or not st:
        return True
    return abs(sa - st) < 120000


def exe_base(cmdline):
    """명령줄 첫 낱말의 파일 이름(소문자, .exe · .cmd · .bat 뗌)."""
    c = (cmdline or '').strip()
    tok = c[1:c.find('"', 1)] if c.startswith('"') and c.find('"', 1) > 0 else (c.split(None, 1) or [''])[0]
    return re.sub(r'\.(exe|cmd|bat)$', '', os.path.basename(tok.replace('\\', '/')).lower())


def is_claude(row):
    """claude 본체(claude.exe, 또는 npm 설치의 node ...\\@anthropic-ai\\claude-code\\...)인가. 크롬 연결 도우미는 뺀다."""
    c = row.get('cmdline') or ''
    if '--chrome-native-host' in c or re.search(r'\s--type=[\w-]+(\s|$)', c):   # 크롬 연결 도우미 · Electron 자식(--type=renderer 등, Claude 데스크톱)
        return False
    b = exe_base(c)
    return b == 'claude' or (b == 'node' and re.search(r'[\\/]@anthropic-ai[\\/]claude-code[\\/]', c) is not None)


def cfgn(p):
    """폴더 비교용: 대소문자 · 슬래시 모양을 맞춘다. 빈 값은 빈 값."""
    return os.path.normcase(os.path.normpath(p)) if p else ''


def under(cwd, base):
    """cwd 가 base 폴더이거나 그 아래인가(윈도우는 대소문자 · 슬래시 모양을 맞춰 본다)."""
    a, b = cfgn(cwd), cfgn(base)
    return bool(a and b) and (a == b or a.startswith(b.rstrip('\\/') + os.sep))


def session_reg(pid, def_dir, data_dir):
    """(세션 기록, 계정 폴더). 기본 폴더(def_dir)에 있으면 계정 폴더는 '' (= 기본 로그인), Orca 프로필 아래면 그 home. 없으면 ({}, '')."""
    base = os.path.join(def_dir, 'sessions')
    for d in [base] + glob.glob(os.path.join(data_dir, 'claude-profiles', '*', 'home', 'sessions')):
        f = os.path.join(d, f'{pid}.json')
        if os.path.isfile(f):
            try:
                with open(f, encoding='utf-8') as fh:
                    r = json.load(fh)
            except Exception:
                continue
            return r, ('' if cfgn(d) == cfgn(base) else os.path.dirname(d))
    return {}, ''


def terminals(orca_bin):
    """Orca 가 아는 터미널들: [{handle, path(워크트리), title, pane(탭키 tabId:leafId)}]. 못 읽으면 빈 목록."""
    try:
        r = subprocess.run([orca_bin, 'terminal', 'list', '--json'], capture_output=True, text=True, encoding='utf-8', errors='replace', timeout=30)
        d = json.loads(r.stdout)
        return [dict(handle=x.get('handle'), path=x.get('worktreePath'), title=x.get('title') or '',
                     pane=(f"{x['tabId']}:{x['leafId']}" if x.get('tabId') and x.get('leafId') else None))
                for x in d.get('result', d).get('terminals', []) if x.get('handle') and x.get('worktreePath')]
    except Exception:
        return []


def pane_claudes(orca_bin, tab=None):
    """{탭 키(tabId:leafId): 그 탭에서 도는 claude 의 프로세스 줄}. orca diagnostics memory 가 탭마다 맨 위 프로세스 번호를 준다.
    claude 마다 부모를 따라 올라가 처음 닿는 탭을 고르고, 가는 길에 다른 claude 를 만나면(세션이 띄운 claude) 뺀다.
    부모가 자식보다 늦게 태어났으면 번호를 물려받은 남이라 거기서 멈춘다. 한 탭에 claude 가 둘이면 모르는 탭으로 보고 뺀다. 못 읽으면 None."""
    try:
        r = subprocess.run([orca_bin, 'diagnostics', 'memory', '--json'], capture_output=True, text=True, encoding='utf-8', errors='replace',
                           timeout=60, stdin=subprocess.DEVNULL, creationflags=0x08000000 if os.name == 'nt' else 0)
        d = json.loads(r.stdout)
        roots = {int(s['pid']): s['paneKey'] for w in d.get('result', d)['worktrees'] for s in w.get('sessions') or []
                 if s.get('pid') and s.get('paneKey')}
    except Exception:
        return None
    tab = tab if tab is not None else table()
    if not tab:
        return None
    out, twice = {}, set()
    for row in tab.values():
        if not is_claude(row):
            continue
        cur, seen = row, set()
        while cur and cur['pid'] not in roots:
            seen.add(cur['pid'])
            up = tab.get(cur['ppid'])
            if not up or up['pid'] <= 1 or up['pid'] in seen or is_claude(up) or (up['start'] and cur['start'] and up['start'] > cur['start'] + START_TOL):
                up = None
            cur = up
        if not cur:
            continue
        k = roots[cur['pid']]
        if k in out:
            twice.add(k)
        out[k] = row
    return {k: v for k, v in out.items() if k not in twice}


def terms_at(cwd, terms):
    """세션 폴더가 든 워크트리의 터미널들(가장 긴 워크트리 경로 하나만)."""
    hits = [x for x in terms if under(cwd, x['path'])]
    if not hits:
        return []
    best = max(len(cfgn(x['path'])) for x in hits)
    return [x for x in hits if len(cfgn(x['path'])) == best]


def norm_title(t):
    """터미널 제목 · 세션 이름 비교용: 앞뒤 공백과 장식(✳ ◑ 같은 기호 · 점 · 점자 진행 표시)을 뗀다. claude 는 일하는 동안 제목 앞에 이런 글자를 붙인다."""
    import unicodedata
    s = str(t or '').strip()
    deco = lambda c: c.isspace() or unicodedata.category(c)[0] in 'SZ' or c in '·•*'
    i, j = 0, len(s)
    while i < j and deco(s[i]):
        i += 1
    while j > i and deco(s[j - 1]):
        j -= 1
    return s[i:j]


def pick(cwd, name, terms, agent_panes=None):
    """세션이 어느 터미널인가. 그 워크트리 터미널 중 제목이 세션 이름과 같은 하나만 고른다(앞뒤 장식 ✳ · 진행 표시는 떼고 비교.
    터미널이 하나뿐이어도 제목이 달라 개발 서버 탭일 수 있어 안 고름). 못 좁히면 None.
    agent_panes(Orca 가 에이전트 탭으로 아는 탭 키 모음)를 주면 그 워크트리의 에이전트 탭이 하나뿐일 때 제목이 달라도(claude 가 제목을
    바꿨거나 새 탭 제목이 아직 안 맞아도) 그것을 고르고, 여럿이면 그 안에서 제목으로, 하나도 없으면 모든 탭에서 제목으로 본다."""
    here = terms_at(cwd, terms)
    if agent_panes:   # 목록을 못 읽어 비었으면 제목 비교만(전부 못 고르게 되지 않도록)
        ag = [x for x in here if x.get('pane') in agent_panes]
        if len(ag) == 1:
            return ag[0]
        if ag:
            here = ag   # 에이전트 탭이 여럿이면 그 안에서 제목으로
        # 에이전트 탭으로 안 잡힌 워크트리면 모든 탭에서 제목으로(Orca 목록이 덜 찼을 때도 제목이 같은 탭은 찾는다)
    nn = norm_title(name)
    same = [x for x in here if nn and norm_title(x['title']) == nn]
    return same[0] if len(same) == 1 else None
