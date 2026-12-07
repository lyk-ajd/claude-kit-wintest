"""업무 비서(속 이름 voice-archive) 윈도우 실행기: 맥의 run.sh · fetch.sh · 맥 앱 실행 자리를 한 파일로.
  pythonw -X utf8 -I tools\\va_win.py process      드라이브에서 받기 → 받아쓰기 · 화자 구분 → Claude 정리 (작업 스케줄러가 1분마다)
  … nightly | morning | weekly                     맥 run.sh 와 같음
  … app                                            할 일 · 기록 화면(로컬 웹, tools/va/web.py). 작업 스케줄러가 로그인할 때 띄움
  … open                                           화면을 브라우저로 연다(시작 메뉴 바로가기). 안 떠 있으면 먼저 띄운다
  … stop-app                                       화면 서버를 끈다(설치 · 지우기가 부름)
  … bg <명령> …                                    창 없이 떼어 내 돌린다(긴 reprocess)
  … process --dry                                  시험: 드라이브는 미리보기만, 결과는 state\\dry-kb 에만
  … 그 밖의 명령(regress · reprocess · share · flow-setup …)은 그대로 넘긴다

왜 PowerShell 이 아니라 파이썬인가: 1분마다 도는 작업을 powershell.exe 로 걸면 매번 검은 창이 번쩍인다(-WindowStyle Hidden 도 창이 먼저 뜸).
pythonw.exe 는 콘솔을 만들지 않고, 여기서 부르는 자식(whisper · ffmpeg · rclone · claude)에도 CREATE_NO_WINDOW 를 준다.
맥에서는 쓰지 않는다(맥은 run.sh). 시험(web 화면)만 맥에서도 돌 수 있게 윈도우 전용 부분을 갈라 둔다."""
import os
import sys

IS_WIN = os.name == 'nt'
HERE = os.path.dirname(os.path.abspath(__file__))
AGENT = os.path.dirname(HERE)

if not sys.flags.utf8_mode:          # 윈도우 기본 글자표(cp949)로는 기록 · 설정 파일을 못 읽는다 → UTF-8 모드로 다시 돌린다
    import subprocess as _sp
    _kw = {'creationflags': _sp.CREATE_NO_WINDOW} if IS_WIN and sys.stdout is None else {}
    sys.exit(_sp.call([sys.executable, '-X', 'utf8', '-I', os.path.abspath(__file__), *sys.argv[1:]], **_kw))

import json
import subprocess
import time
from datetime import datetime
from pathlib import Path

NO_WINDOW = getattr(subprocess, 'CREATE_NO_WINDOW', 0)
TASK_DIR = '\\voice-archive\\'
LONG_WAIT = 3 * 3600          # 하루 · 주 작업이 앞 처리를 기다리는 시간(초)
JOBS = ('process', 'nightly', 'morning', 'weekly')          # 드라이브 로그인 전이면 쉬고, 기록은 run.log 로
AUDIO_GLOB = '*.{m4a,mp3,wav,aac,amr,3gp,ogg,opus,flac,mp4,M4A,MP3,WAV,AAC,AMR,MP4}'


def setup_env():
    """설치 폴더 · 저장소 위치를 환경에 채운다. 작업 스케줄러는 환경 변수를 못 주므로 설치할 때 쓴 win.json 을 읽는다."""
    os.environ.setdefault('VA_HOME', AGENT)
    cfg = {}
    try:
        cfg = json.loads(Path(AGENT, 'win.json').read_text(encoding='utf-8'))
    except (OSError, ValueError):
        pass
    for key, name in (('kb', 'VA_KB'), ('remote', 'VA_REMOTE')):
        if isinstance(cfg, dict) and cfg.get(key):
            os.environ.setdefault(name, str(cfg[key]))
    os.environ.setdefault('VA_REMOTE', 'gdrive')
    home = os.environ.get('USERPROFILE') or os.path.expanduser('~')
    os.environ['PATH'] = os.pathsep.join([os.path.join(home, '.local', 'bin'), os.environ.get('PATH', '')])
    os.environ.pop('CLAUDECODE', None)        # Claude Code 안에서 손으로 돌려도 헤드리스 claude 가 안쪽 실행으로 막히지 않게
    os.environ['PYTHONUTF8'] = '1'            # 자식 파이썬도 UTF-8


def quiet_children():
    """자식 프로세스가 콘솔 창을 띄우지 않게: 따로 정하지 않은 Popen 은 모두 CREATE_NO_WINDOW."""
    if not IS_WIN:
        return
    base = subprocess.Popen

    class Quiet(base):
        def __init__(self, *a, creationflags=0, **kw):
            if not creationflags & (subprocess.DETACHED_PROCESS | subprocess.CREATE_NEW_CONSOLE):
                creationflags |= NO_WINDOW
            super().__init__(*a, creationflags=creationflags, **kw)
    subprocess.Popen = Quiet


def state():
    d = Path(os.environ.get('VA_STATE') or Path(AGENT, 'state'))
    d.mkdir(parents=True, exist_ok=True)
    return d


def stdio_utf8():
    for st in (sys.stdout, sys.stderr):
        if st is not None:
            try:
                st.reconfigure(encoding='utf-8', errors='replace')
            except (AttributeError, ValueError):
                pass


def stdio_to_log(path):
    """표준 출력 · 오류를 로그 파일로(콘솔 없는 pythonw, run.sh 의 >> run.log 자리). 자식이 물려받는 번호 1 · 2 도 같이."""
    f = open(path, 'a', encoding='utf-8', errors='replace', buffering=1)
    sys.stdout = sys.stderr = f
    for n in (1, 2):
        try:
            os.dup2(f.fileno(), n)
        except OSError:
            pass


def log(msg):
    with open(state() / 'run.log', 'a', encoding='utf-8') as f:
        f.write(f'{datetime.now():%Y-%m-%d %H:%M:%S} {msg}\n')


class Lock:
    """처리 · 화면의 쓰기가 겹치지 않게 하는 잠금. 파일을 아무와도 나눠 쓰지 않게 열어 쥔다(win-common Enter-Lock 과 같음).
    쥔 프로세스가 죽으면 윈도우가 핸들을 닫아 저절로 풀린다(맥처럼 3시간짜리 남은 잠금이 없음)."""

    def __init__(self, path=None):
        self.path = Path(path or state() / 'run.lock'); self.h = None

    def take(self, wait=0.0, step=0.2):
        end = time.time() + wait
        while True:
            if self._try():
                return True
            if time.time() >= end:
                return False
            time.sleep(step)

    def _try(self):
        self.path.parent.mkdir(parents=True, exist_ok=True)
        if IS_WIN:
            import ctypes
            from ctypes import wintypes
            k = ctypes.WinDLL('kernel32', use_last_error=True)
            k.CreateFileW.restype = wintypes.HANDLE
            k.CreateFileW.argtypes = [wintypes.LPCWSTR, wintypes.DWORD, wintypes.DWORD, ctypes.c_void_p, wintypes.DWORD, wintypes.DWORD, wintypes.HANDLE]
            h = k.CreateFileW(str(self.path), 0xC0000000, 0, None, 4, 0x80, None)      # 읽기 · 쓰기, 나눠 쓰기 없음, 없으면 만듦
            if h is None or h == wintypes.HANDLE(-1).value:
                err = ctypes.get_last_error()
                if err in (32, 33):        # 남이 쥐고 있음
                    return False
                raise OSError(f'잠금 파일을 열지 못함(오류 {err}): {self.path}')
            self.h = h
            return True
        import fcntl                       # 맥 시험용
        f = open(self.path, 'a')
        try:
            fcntl.flock(f, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except OSError:
            f.close(); return False
        self.h = f
        return True

    def free(self):
        if self.h is None:
            return
        if IS_WIN:
            import ctypes
            from ctypes import wintypes
            k = ctypes.WinDLL('kernel32')
            k.CloseHandle.argtypes = [wintypes.HANDLE]
            k.CloseHandle(self.h)
        else:
            self.h.close()
        self.h = None

    def __enter__(self):
        return self

    def __exit__(self, *a):
        self.free()


def keep_awake(on):
    """처리하는 동안 PC 가 잠들지 않게(화면은 꺼져도 됨). 켠 프로세스가 끝나면 저절로 풀린다."""
    if IS_WIN:
        import ctypes
        ctypes.windll.kernel32.SetThreadExecutionState(0x80000001 if on else 0x80000000)


# ── 드라이브에서 받기 (fetch.sh 자리) ────────────────────────
def rclone(*args, timeout=3600):
    from va import core
    return subprocess.run([core.tool('rclone'), *args], capture_output=True, text=True, encoding='utf-8', errors='replace',
                          stdin=subprocess.DEVNULL, timeout=timeout)


def has_remote():
    try:
        r = rclone('listremotes', timeout=60)
    except (OSError, subprocess.SubprocessError):
        return False
    return f"{os.environ['VA_REMOTE']}:" in r.stdout.split()


def once_a_day(name, msg):
    """같은 안내는 하루 한 줄만(1분마다 돌므로)."""
    st = state(); mark = st / f'.{name}-{datetime.now():%Y-%m-%d}'
    if mark.exists():
        return
    for old in st.glob(f'.{name}-*'):
        old.unlink(missing_ok=True)
    mark.touch(); log(msg)


def fetch(dry=False):
    """개인 구글 드라이브 voice-inbox → 저장소 inbox. 받은 뒤 크기 · 해시를 확인하고 드라이브 원본을 지운다(휴지통 안 거침, 맥 fetch.sh 와 같음)."""
    from va import core
    if not IS_WIN and os.environ['VA_REMOTE'] == 'gdrive':     # 맥에서 시험하다 진짜 드라이브의 녹음을 옮기고 지우지 않게(맥은 fetch.sh)
        raise SystemExit('맥에서는 va_win 으로 드라이브를 받지 않는다')
    inbox = core.KB / 'inbox'; inbox.mkdir(parents=True, exist_ok=True)
    cmd = ['move', f"{os.environ['VA_REMOTE']}:voice-inbox", str(inbox), '--min-age', '20s', '--drive-use-trash=false', '--retries', '3',
           '--log-level', 'NOTICE', '--include', AUDIO_GLOB] + (['--dry-run'] if dry else [])
    try:
        r = rclone(*cmd)
    except (OSError, subprocess.SubprocessError) as e:
        log(f'rclone: 받기 실패 {type(e).__name__}: {str(e)[:200]}'); return
    for line in (r.stdout + r.stderr).splitlines():
        if 'shared Google Drive client_id' in line:        # 1분마다 찍히므로 하루 한 줄
            once_a_day('client-id-notice', f'rclone: {line}')
        elif line.strip():
            log(f'rclone: {line}')


# ── 명령 ─────────────────────────────────────────────────────
def va(cmd, args):
    from va import main
    sys.argv = ['va', cmd, *args]
    main.cli()


def job(cmd, args, dry):
    """예약 작업 하나. 동시에 두 번 돌지 않게 잠그고(화면이 쓰는 중이면 잠깐 기다림), 도는 동안 표시 파일을 둔다."""
    st = state()
    trim_log(st / 'run.log')
    if sys.stdout is None or not sys.stdout.isatty():
        stdio_to_log(st / 'run.log')
    try:
        return run_job(st, cmd, args, dry)
    except SystemExit:
        raise
    except BaseException as e:          # 파이썬 부품을 못 불러옴 · 잠금 파일을 못 엶까지
        if not dry:
            crashed(cmd, e)
        else:
            import traceback
            log(f'{cmd} 실행 실패\n{traceback.format_exc()[-3000:]}')
        return 1


def run_job(st, cmd, args, dry):
    if not dry and not has_remote():
        once_a_day('no-remote', f"rclone 원격 '{os.environ['VA_REMOTE']}' 없음 → 아무것도 안 함 (win\\README.md 의 드라이브 로그인 한 줄)")
        return 0
    with Lock() as lock:
        # process 는 1분 뒤 또 오니 바로 비킨다. 하루 · 주 작업은 놓치면 그날 · 그 주가 빠지므로 녹음 처리가 끝날 때까지 기다린다
        # (아침에 PC 를 켜면 밀린 것이 한꺼번에 시작한다: 밤 정리 → 리포트 → 주간 순서로 조금씩 늦게 잡는다)
        first, wait, step = {'nightly': (0, LONG_WAIT, 0.3), 'morning': (3, LONG_WAIT, 1.5), 'weekly': (6, LONG_WAIT, 3)}.get(cmd, (0, 3, 0.2))
        time.sleep(0 if dry else first)
        if not lock.take(wait=3 if dry else wait, step=step):
            if wait > 3 and not dry:
                log(f'{cmd}: {wait // 3600}시간을 기다려도 앞 처리가 안 끝나 이번은 건너뜀'); return 1
            return 0
        run = st / 'running.json'
        run.write_text(json.dumps({'pid': os.getpid(), 'cmd': cmd, 'at': time.time()}), encoding='utf-8')
        try:
            if cmd == 'process':
                if not dry or has_remote():
                    fetch(dry)
                if not dry:
                    (st / 'last-check').write_text(str(int(time.time())), encoding='utf-8')
            if cmd != 'process' or waiting():          # 할 일이 있을 때만(1분마다 켜면 PC 가 스스로 잠들지 못한다)
                keep_awake(True)
            va(cmd, args)
            if not dry:
                recovered(cmd)
        finally:
            keep_awake(False)
            run.unlink(missing_ok=True)
    return 0


def waiting():
    """처리를 기다리는 녹음이 있나."""
    from va import core
    return any(p.is_file() and not p.name.startswith('.') for d in ('memo', 'call', 'meeting') for p in (core.KB / 'inbox' / d).glob('*'))


def crashed(cmd, e):
    """처리가 통째로 터진 것: 화면 상태 줄(state/job-error.json)과 알림으로 보인다. 1분마다 되풀이되므로 같은 오류는 하루 한 번만 길게 적는다."""
    import traceback
    st = state(); p = st / 'job-error.json'
    err = f'{type(e).__name__}: {str(e)[:200]}'
    try:
        old = json.loads(p.read_text(encoding='utf-8'))
    except (OSError, ValueError):
        old = {}
    today = f'{datetime.now():%Y-%m-%d}'
    same = old.get('cmd') == cmd and old.get('err') == err and old.get('day') == today
    n = old.get('n', 0) + 1 if same else 1
    p.write_text(json.dumps({'cmd': cmd, 'err': err, 'day': today, 'n': n, 'at': f'{datetime.now():%m-%d %H:%M}'}, ensure_ascii=False), encoding='utf-8')
    log(f'{cmd} 실행 실패 ({n}번째, 같은 오류): {err}' if same else f'{cmd} 실행 실패\n{traceback.format_exc()[-3000:]}')
    if not same:
        toast('업무 비서 처리가 멈췄어요', f'{cmd}: {err[:80]}')


def toast(title, text):
    """알림. va 를 못 불러올 때도 떠야 해서 여기서 바로 부른다(main.notify 와 같은 notify.ps1)."""
    if os.environ.get('VA_QUIET') or not IS_WIN:
        log(f'(알림 생략) {title}: {text}'); return
    ps = Path(__file__).resolve().parents[1] / 'win' / 'notify.ps1'
    try:
        subprocess.run(['powershell.exe', '-NoProfile', '-NonInteractive', '-ExecutionPolicy', 'Bypass', '-WindowStyle', 'Hidden', '-File', str(ps)],
                       env=dict(os.environ, VA_NOTE_TITLE=title, VA_NOTE_TEXT=text), capture_output=True, timeout=30, creationflags=NO_WINDOW)
    except Exception as e:
        log(f'(알림 못 띄움: {type(e).__name__})')


def recovered(cmd):
    p = state() / 'job-error.json'
    try:
        if json.loads(p.read_text(encoding='utf-8')).get('cmd') != cmd:
            return
    except (OSError, ValueError):
        return
    p.unlink(missing_ok=True); log(f'{cmd}: 다시 잘 돎')


def trim_log(path, limit=5_000_000):
    """기록이 커지면 하나만 옛것으로 남긴다. 다른 프로세스가 열고 있으면 다음에."""
    try:
        if path.stat().st_size > limit:
            os.replace(path, path.with_name(path.name + '.old'))
    except OSError:
        pass


def detach(args):
    """떼어 낸 프로세스로(이 프로세스 · 터미널이 닫혀도 계속). 출력은 로그 파일로 이어 오류가 남게."""
    py = Path(sys.executable)
    w = py.with_name('pythonw.exe')
    exe = str(w if IS_WIN and w.exists() else py)
    cmd = [exe, '-X', 'utf8', '-I', os.path.abspath(__file__), *args]
    kw = {'creationflags': subprocess.DETACHED_PROCESS | subprocess.CREATE_NEW_PROCESS_GROUP} if IS_WIN else {'start_new_session': True}
    with open(state() / ('app.log' if args[:1] == ['app'] else 'run.log'), 'ab') as f:
        subprocess.Popen(cmd, stdin=subprocess.DEVNULL, stdout=f, stderr=f, close_fds=True, **kw)


def start_task(name):
    """작업 스케줄러 작업을 지금 한 번. 안 되면 거짓(등록 안 됨 · 회사 정책)."""
    if not IS_WIN:
        return False
    try:
        return subprocess.run(['schtasks', '/Run', '/TN', TASK_DIR + name], capture_output=True, timeout=30).returncode == 0
    except (OSError, subprocess.SubprocessError):
        return False


def app(args):
    from va import web
    if sys.stdout is None:
        stdio_to_log(state() / 'app.log')
    return web.serve(sys.modules[__name__], open_browser='--open' in args)


def open_app():
    """화면을 브라우저로. 서버가 안 떠 있으면 띄우고 기다린다(작업이 있으면 작업으로, 없으면 직접)."""
    import webbrowser
    from va import web
    if not web.alive():
        if not start_task('app'):
            detach(['app'])
        for _ in range(60):
            time.sleep(0.5)
            if web.alive():
                break
    url = web.open_url()
    if not url:
        log('화면 서버를 띄우지 못함(state\\app.log 확인)'); return 1
    if IS_WIN:
        os.startfile(url)
    else:
        webbrowser.open(url)
    return 0


def main(argv):
    setup_env(); quiet_children(); stdio_utf8()
    sys.path.insert(0, HERE)
    dry = '--dry' in argv
    argv = [a for a in argv if a != '--dry']
    cmd, args = (argv[0] if argv else 'process'), argv[1:]
    if dry and cmd != 'bg':          # 어떤 명령이든 --dry 는 시험 자리(state\\dry-kb)에만 쓴다
        os.environ.update(VA_DRY='1', VA_KB=str(state() / 'dry-kb'), VA_QUIET='1')
    if cmd == 'bg':
        detach(args + (['--dry'] if dry else [])); print('떼어 내서 시작:', ' '.join(args), '(진행은 state\\run.log)'); return 0
    if cmd in JOBS:
        return job(cmd, args, dry)
    if cmd == 'fetch':
        fetch(dry); return 0
    if cmd == 'app':
        return app(args)
    if cmd == 'open':
        return open_app()
    if cmd == 'stop-app':
        from va import web
        print('화면 서버 끔' if web.stop() else '화면 서버가 떠 있지 않음'); return 0
    if cmd == 'demo':
        os.environ.update(VA_DRY='1', VA_KB=str(state() / 'dry-kb'), VA_QUIET='1')
    if sys.stdout is None:
        stdio_to_log(state() / 'run.log')
    readonly = cmd in ('init', 'engines', 'share', 'regress', 'eval', 'demo', 'engine-setup', 'flow-setup')
    with Lock() as lock:
        if not readonly and not lock.take(wait=5):
            print('지금 다른 처리가 돌고 있어요. 끝난 뒤 다시 실행하세요.'); return 1
        keep_awake(not readonly)      # 긴 reprocess 도중 잠들지 않게
        va(cmd, args)
    return 0


if __name__ == '__main__':
    sys.exit(main(sys.argv[1:]))
