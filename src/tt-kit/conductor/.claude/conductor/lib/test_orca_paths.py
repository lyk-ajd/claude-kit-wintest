"""orca_paths 시험(맥 · 윈도우 공통). 이 플랫폼에서 세 함수가 실제로 있는 자리를 돌려주는지 본다.
  python test_orca_paths.py            Orca 가 안 깔린 곳이면 「건너뜀」으로 0 을 돌려준다
  python test_orca_paths.py --require  Orca 가 없으면 실패(세팅 키트의 윈도우 Actions 는 이것으로 돌림)
끝 코드: 0 통과 · 건너뜀, 1 실패. 「못 봄」 줄은 실패로 세지 않고 이유만 적는다."""
import os
import subprocess
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import orca_paths as op

for _s in (sys.stdout, sys.stderr):   # 윈도우에서 python -I 는 PYTHONUTF8 을 무시해 한글 출력이 cp1252 로 깨지거나 멈춘다(윈도우 시험)
    try:
        _s.reconfigure(encoding='utf-8')
    except Exception:
        pass

REQUIRE = '--require' in sys.argv[1:]
fails, notes = [], []


def check(label, ok, detail):
    print(('통과 ' if ok else '실패 ') + label + ': ' + detail)
    if not ok:
        fails.append(label)


win = op.is_windows()
print(f'플랫폼: {"윈도우" if win else "맥/유닉스"} (os.name={os.name})')
cli, app, data = op.orca_cli(), op.orca_app_exe(), op.orca_data_dir()

# 형식: 맥은 옛 스크립트가 적던 자리와 똑같아야 한다
if not win and sys.platform == 'darwin':
    home = os.path.expanduser('~')
    check('맥 데이터 자리', data == os.path.join(home, 'Library', 'Application Support', 'orca'), data)
    check('맥 앱 자리', app in ('/Applications/Orca.app/Contents/MacOS/Orca', os.path.join(home, 'Applications/Orca.app/Contents/MacOS/Orca')), app)
if win:
    check('윈도우 명령은 orca.exe(.cmd 아님)', cli.lower().endswith('orca.exe') or cli == 'orca', cli)
    check('윈도우 데이터 자리', os.path.basename(data).lower() == 'orca' and 'orca' in data.lower(), data)

installed = os.path.exists(app) or os.path.isdir(data) or os.path.exists(cli)
if not installed and not REQUIRE:
    print('건너뜀: 이 컴퓨터에 Orca 가 없음(앱 · 명령 · 데이터 폴더 모두 없음). 윈도우 시험은 --require 로 돌릴 것')
else:
    check('orca 명령이 있는 파일', os.path.isfile(cli), cli)
    check('Orca 앱 실행 파일이 있는 파일', os.path.isfile(app), app)
    check('Orca 데이터 폴더가 있는 폴더', os.path.isdir(data), data)
    if os.path.isfile(cli):
        try:
            r = subprocess.run([cli, '--help'], capture_output=True, text=True, timeout=30)
            check('orca --help 가 돎', r.returncode == 0 and bool(r.stdout.strip() or r.stderr.strip()), f'끝 코드 {r.returncode}')
        except Exception as e:
            check('orca --help 가 돎', False, type(e).__name__)

# 윈도우 갈래들(맥에서는 건너뜀: 이 갈래는 윈도우에서만 뜻이 있다)
if win:
    import shutil
    import tempfile
    cli_real = cli if os.path.isfile(cli) else None
    # 1) PATH 에 orca.cmd 감싸개만 있을 때 path_first 가 .cmd 를 건너뛰고 설치 자리 orca.exe 를 고르는지
    fake = tempfile.mkdtemp(prefix='fakecmd-')
    with open(os.path.join(fake, 'orca.cmd'), 'w') as fh:
        fh.write('@echo off\r\nexit /b 0\r\n')
    keep = [d for d in os.environ.get('PATH', '').split(os.pathsep) if d and not os.path.exists(os.path.join(d, 'orca.exe')) and not os.path.exists(os.path.join(d, 'orca.cmd'))]
    saved_path, saved_bin = os.environ.get('PATH'), os.environ.pop('ORCA_BIN', None)
    os.environ['PATH'] = os.pathsep.join([fake] + keep)
    try:
        got = op.orca_cli(path_first=True)
    finally:
        os.environ['PATH'] = saved_path
        if saved_bin is not None:
            os.environ['ORCA_BIN'] = saved_bin
    check('PATH 에 orca.cmd 만 있으면 건너뛰고 orca.exe', not got.lower().endswith(('.cmd', '.bat')) and (cli_real is None or os.path.normcase(got) == os.path.normcase(cli_real)), got)
    # 2) 고른 실행 파일로 orchestration 읽기 명령 하나(orca.cmd 는 orchestration send/reply 를 거부함, 진짜 orca.exe 는 거부 안 함)
    if cli_real:
        try:
            r = subprocess.run([cli_real, 'orchestration', 'run-list', '--json'], capture_output=True, text=True, encoding='utf-8', errors='replace', timeout=60)
            out = (r.stdout or '') + (r.stderr or '')
            if r.returncode == 0:
                check('orca.exe orchestration run-list(읽기)가 거부 없이 돎', True, out.strip()[:80])
            else:
                print('못 봄 orca.exe orchestration run-list: 끝 코드 ' + str(r.returncode) + ' ' + out.strip().replace('\n', ' / ')[:200])
        except Exception as e:
            check('orca.exe orchestration run-list 호출', False, type(e).__name__)
    # 3) Git Bash 에서 orca-paths.sh 값(C:/... 꼴, 네이티브 프로그램에 넘겨도 되는 꼴)
    bash = shutil.which('bash')
    for cand in (r'C:\Program Files\Git\bin\bash.exe', r'C:\Program Files (x86)\Git\bin\bash.exe'):
        if os.path.exists(cand):
            bash = cand
            break
    if bash:
        lib_sh = os.path.join(os.path.dirname(os.path.abspath(__file__)), 'orca-paths.sh').replace('\\', '/')
        r = subprocess.run([bash, '-c', '. $1; echo cli=$(orca_cli); echo data=$(orca_data_dir); echo app=$(orca_app_exe)', '_', lib_sh],
                           capture_output=True, text=True, encoding='utf-8', errors='replace', timeout=60)
        vals = dict(x.split('=', 1) for x in r.stdout.splitlines() if '=' in x)
        ok = (r.returncode == 0 and vals.get('cli', '').lower().endswith('orca.exe') and vals.get('app', '').lower().endswith('orca.exe')
              and vals.get('data', '').lower().endswith('/orca') and ':' in vals.get('data', '') and not vals.get('data', '').startswith('/'))
        check('Git Bash orca-paths.sh: orca_cli · orca_data_dir 가 C:/... 꼴', ok, r.stdout.strip().replace('\n', ' ') + (' ' + r.stderr.strip()[:100] if r.returncode else ''))
        if ok:
            check('orca-paths.sh 의 orca_data_dir 가 파이썬과 같은 폴더', os.path.normcase(os.path.normpath(vals['data'])) == os.path.normcase(os.path.normpath(data)), vals['data'])
    else:
        print('못 봄 Git Bash orca-paths.sh: bash 를 못 찾음')
    # 4) worktree-sweep 의 작업 스케줄러 읽기 한 번
    import importlib.util
    ws_path = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), 'worktree-sweep.py')
    saved_argv = sys.argv
    sys.argv = ['worktree-sweep.py']
    try:
        spec = importlib.util.spec_from_file_location('ws_check', ws_path)
        ws = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(ws)
        texts, err = ws._win_task_texts()
        check('worktree-sweep: 작업 스케줄러 읽기', err is None, err or f'{len(texts)}건')
    except Exception as e:
        check('worktree-sweep: 작업 스케줄러 읽기', False, type(e).__name__ + ' ' + str(e)[:100])
    finally:
        sys.argv = saved_argv
else:
    print('건너뜀: 윈도우 갈래(orca.cmd 건너뛰기 · orchestration 읽기 · Git Bash 값 · 작업 스케줄러 읽기)는 윈도우에서만 뜻이 있음')

# path_first: ORCA_BIN 이 있으면 그것을 먼저(시험에서 가짜로 둘 수 있게)
os.environ['ORCA_BIN'] = 'fake-orca'
check('ORCA_BIN 우선(path_first)', op.orca_cli(path_first=True) == 'fake-orca', op.orca_cli(path_first=True))
check('ORCA_BIN 은 path_first 아니면 무시', op.orca_cli() == cli, op.orca_cli())

print('실패 ' + ', '.join(fails) if fails else '모두 통과')
sys.exit(1 if fails else 0)
