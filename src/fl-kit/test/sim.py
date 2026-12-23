"""가짜 홈 시험 도구(2026-12-06, 맥에서): 밤 실행 · 알림판 보내기 · 실행기 한 바퀴를 가짜 홈과 가짜 claude 로 돌린다. 윈도우 갈래 흉내도 한다.

막이(12-06 지휘자: 윈도우 갈래 흉내가 -X utf8 없이 불려 맥 갈래로 다시 돌았고, 진짜 Orca 알림 탭에 시험 줄이 들어감):
  - 홈이 진짜 홈이거나 그 위 폴더면 시작하지 않는다(끝 코드 9). 설치 사본 · 상태는 늘 <홈>/Agents/feedback-loop.
  - ORCA_BIN 이 가짜 홈 밖의 실제 파일(진짜 Orca)을 가리키면 시작하지 않는다. 없는 경로나 가짜 홈 안의 가짜 orca 만 받는다.
    ORCA_BIN 을 비워 앱 자리 찾기를 시험할 때는 FEEDBACK_LOOP_SYS_APPS(맥 시스템 앱 폴더, 기본 /Applications)가 가짜 홈 안이어야 하고,
    부르는 쪽 PATH · run.sh PATH 에 가짜 홈 밖 orca 가 있으면 시작하지 않는다(이 맥 /Applications 와 PATH 에 진짜 Orca 가 있음, 12-06).
    자식 PATH 에서는 가짜 홈 밖 orca 가 든 폴더를 빼고, 윈도우 ProgramFiles · ProgramFiles(x86) 는 가짜 홈 안으로 잡는다.
  - 부를 claude 가 가짜 홈 안의 가짜가 아니면 시작하지 않는다(진짜 모델 호출 · 진짜 기록 섞임을 막음). CLAUDE_CONFIG_DIR 는 늘 뺀다.
  - -X utf8 · -I 없이 불리면 스스로 붙여 다시 돈다(윈도우 갈래 첫 줄 utf8_or_rerun 이 C.WIN 을 잃은 맥 갈래로 다시 돌지 않게).

쓰는 법(ORCA_BIN 은 부르는 쪽이 정한다: Orca 없는 PC 는 없는 경로, Orca 있는 PC 맞대기는 setup --orca 뒤 <홈>/.local/bin/orca):
  python3 test/sim.py setup <홈> <날짜> [--src <코드 폴더>] [--orca | --orca-app | --orca-pf]
      가짜 홈(기록 · 설치 사본 · 가짜 claude · osascript · powershell.exe · orca). 가짜 orca 자리: --orca 는 .local/bin(PATH),
      --orca-app 은 ~/Applications/Orca.app 안, --orca-pf 는 ProgramFiles\\Orca\\resources\\bin\\orca.exe(둘 다 ORCA_BIN 을 비우고 돌림)
  python3 test/sim.py run <홈> [nightly 인자]                          맥 run.sh 한 바퀴
  python3 test/sim.py winrun <홈> [nightly 인자]                       run.ps1 과 같은 순서를 윈도우 갈래(C.WIN)로
  python3 test/sim.py board <홈> [--win] [board-send 인자]             알림판 보내기 한 번(--done · --notify 시험)
  FEEDBACK_LOOP_FAKE_FAIL=login 이면 가짜 claude 가 로그인 없는 claude 처럼 실패한다.
"""
import os
import pwd
import runpy
import shutil
import subprocess
import sys
import time

HERE = os.path.dirname(os.path.abspath(__file__))
REPO = os.path.dirname(HERE)
STOP = 9


def ensure_utf8():
    if not (sys.flags.utf8_mode and sys.flags.isolated):
        os.execv(sys.executable, [sys.executable, '-X', 'utf8', '-I', os.path.abspath(__file__), *sys.argv[1:]])


def die(msg):
    print(f'[sim 막이] {msg} → 시작하지 않음', file=sys.stderr)
    sys.exit(STOP)


def under(p, root):
    p, root = os.path.realpath(p), os.path.realpath(root)
    return p == root or p.startswith(root + os.sep)


INSIDE = ('.claude', '.local', 'Library', 'AppData', 'Applications', 'ProgramFiles', 'ProgramFiles (x86)')
RUN_SH_PATH = '{h}/.local/bin:/opt/homebrew/bin:/usr/local/bin:/usr/bin:/bin:/usr/sbin:/sbin'  # run.sh 8줄과 같게


def inside_only(h):
    """가짜 홈의 .claude · .local · Library · AppData 가 바깥(진짜 ~/.claude 등)으로 이어져 있으면 멈춤(12-06 작업 끝 검토):
    이어져 있으면 setup 이 그곳에 가짜 규칙 · 기록을 쓰고, run 이 진짜 대화를 가짜 claude 입력에 옮김."""
    for d in INSIDE:
        p = os.path.join(h, d)
        if os.path.lexists(p) and not under(p, h):
            die(f'{p} 가 가짜 홈 밖으로 이어져 있음')


def guard(home, need_setup=True, mac=False):
    """막이 셋. 걸리면 끝 코드 9 로 멈춘다."""
    real = os.path.realpath(pwd.getpwuid(os.getuid()).pw_dir)
    h = os.path.realpath(home)
    if h == real or real.startswith(h + os.sep):
        die(f'홈 {home} 이 진짜 홈(또는 그 위 폴더)')
    inside_only(h)
    ob = os.environ.get('ORCA_BIN')
    if not ob:  # 앱 자리 찾기 시험: 진짜 /Applications · PATH 의 진짜 Orca 에 닿을 길을 모두 막았을 때만
        sa = os.environ.get('FEEDBACK_LOOP_SYS_APPS')
        if not sa or not under(sa, h):
            die('ORCA_BIN 을 비우려면 FEEDBACK_LOOP_SYS_APPS 를 가짜 홈 안으로(진짜 /Applications 의 Orca 에 닿지 않게)')
        for path in (child_env(h)[0]['PATH'], RUN_SH_PATH.format(h=h)):
            for name in ('orca', 'orca.exe'):
                w = shutil.which(name, path=path)
                if w and not under(w, h):
                    die(f'PATH 에 가짜 홈 밖 {name} 가 있음({w})')
        # 맥 갈래인데 가짜 홈에 깐 코드가 FEEDBACK_LOOP_SYS_APPS 를 모르면(12-06 이전 코드) 진짜 /Applications 를 봄
        # 앱 자리 후보(board-send.orca_candidates 와 같은 자리)가 링크로 가짜 홈 밖 진짜 Orca 를 가리키면 멈춤(12-06 작업 끝 검토)
        spots = [os.path.join(d, 'resources', 'bin', 'orca.exe') for d in (os.path.join(h, 'AppData', 'Local', 'Programs', 'orca'),
                 os.path.join(h, 'ProgramFiles', 'Orca'), os.path.join(h, 'ProgramFiles (x86)', 'Orca'))]
        spots += [os.path.join(d, 'Orca.app', 'Contents', 'Resources', 'bin', 'orca') for d in (sa, os.path.join(h, 'Applications'))]
        for c in spots:
            if os.path.exists(c) and not under(c, h):
                die(f'Orca 자리 {c} 가 가짜 홈 밖으로 이어져 있음')
        bs = os.path.join(h, 'Agents', 'feedback-loop', 'tools', 'board-send.py')
        if mac and os.path.isfile(bs) and 'FEEDBACK_LOOP_SYS_APPS' not in open(bs, encoding='utf-8', errors='replace').read():
            die('가짜 홈에 깐 board-send.py 가 FEEDBACK_LOOP_SYS_APPS 를 모름(옛 코드): 맥 갈래에서 ORCA_BIN 을 비우면 진짜 /Applications 의 Orca 에 닿음')
    found = ob if not ob or os.path.isabs(ob) else shutil.which(ob)
    if found and os.path.exists(found) and not under(found, h):
        die(f'ORCA_BIN {ob} 이 가짜 홈 밖의 실제 파일(진짜 Orca 일 수 있음)')
    if need_setup:
        fc = os.path.join(h, '.local', 'bin', 'claude')
        if not os.path.isfile(fc):
            die(f'가짜 claude 없음({fc}), setup 을 먼저')
        # 다시 쓰는 홈의 claude 가 진짜로 이어진 링크이거나 가짜를 부르지 않으면 멈춤(12-06 작업 끝 검토)
        try:
            fake = under(fc, h) and 'fake_claude.py' in open(fc, encoding='utf-8', errors='replace').read(4096)
        except OSError:
            fake = False
        if not fake:
            die(f'{fc} 가 가짜 claude 가 아님(실제 경로가 가짜 홈 밖이거나 fake_claude.py 를 부르지 않음)')
        env_c = os.environ.get('FEEDBACK_LOOP_CLAUDE')
        if env_c and not under(env_c, h):
            die(f'FEEDBACK_LOOP_CLAUDE {env_c} 가 가짜 홈 밖')
    return h


def child_env(h):
    ah = os.path.join(h, 'Agents', 'feedback-loop')
    env = {k: v for k, v in os.environ.items() if k not in ('CLAUDE_CONFIG_DIR', 'CLAUDECODE', 'FEEDBACK_LOOP_CLAUDE')}
    # 가짜 홈 밖 orca 가 든 PATH 폴더는 뺀다(Orca 앱이 자기 bin 을 PATH 에 넣어 둠)
    keep = [d for d in env.get('PATH', '').split(os.pathsep) if d and not any(
        os.path.isfile(os.path.join(d, n)) and not under(os.path.join(d, n), h) for n in ('orca', 'orca.exe'))]
    env.update(HOME=h, AGENT_HOME=ah, LOCALAPPDATA=os.path.join(h, 'AppData', 'Local'), APPDATA=os.path.join(h, 'AppData', 'Roaming'),
               ProgramFiles=os.path.join(h, 'ProgramFiles'), ProgramW6432=os.path.join(h, 'ProgramFiles'), **{'ProgramFiles(x86)': os.path.join(h, 'ProgramFiles (x86)')},
               FAKE_PS_LOG=os.path.join(h, 'ps.log'), FEEDBACK_LOOP_FAKE_DIR=os.path.join(h, 'fake'),
               FAKE_ORCA_LOG=env.get('FAKE_ORCA_LOG') or os.path.join(h, 'sent.log'),
               PATH=os.pathsep.join([os.path.join(h, '.local', 'bin')] + keep))
    return env, ah


def write_exec(path, text):
    if os.path.lexists(path):  # 링크를 따라가 진짜 실행 파일을 덮지 않게, 이미 있으면 쓰지 않고 멈춤(12-06 작업 끝 검토)
        die(f'{path} 가 이미 있음(새 홈으로)')
    with open(path, 'w', encoding='utf-8') as f:
        f.write(text)
    os.chmod(path, 0o755)


def setup(home, day, src, orca):
    h = os.path.realpath(home) if os.path.exists(home) else os.path.abspath(home)
    real = os.path.realpath(pwd.getpwuid(os.getuid()).pw_dir)
    if h == real or real.startswith(h + os.sep):
        die(f'홈 {home} 이 진짜 홈(또는 그 위 폴더)')
    if os.path.lexists(h) and (not os.path.isdir(h) or os.listdir(h)):  # 무엇이든 쓰기 전에(가짜 기록 만들기가 .claude 에 먼저 씀)
        die(f'홈 {home} 이 비어 있지 않음(새 홈으로)')
    ah = os.path.join(h, 'Agents', 'feedback-loop')
    fb = os.path.join(h, '.local', 'bin')
    for d in (ah, fb, os.path.join(h, 'AppData', 'Local'), os.path.join(h, 'AppData', 'Roaming')):
        os.makedirs(d, exist_ok=True)
    subprocess.run([sys.executable, '-X', 'utf8', '-I', os.path.join(HERE, 'make_fixture.py'), h, day], check=True, stdout=subprocess.DEVNULL)
    for x in ('tools', 'prompts', *(['config'] if os.path.isdir(os.path.join(src, 'config')) else [])):  # config 는 12-24 부터
        shutil.copytree(os.path.join(src, x), os.path.join(ah, x), ignore=shutil.ignore_patterns('__pycache__', *(() if os.environ.get('FL_SIM_LOCAL') else ('local.json',))))
    shutil.copy2(os.path.join(src, 'run.sh'), ah)
    if os.path.exists(os.path.join(ah, 'tools', 'selfimp.py')):  # 설치기처럼 잠금 만들기(12-24)
        subprocess.run([sys.executable, '-X', 'utf8', '-I', os.path.join(ah, 'tools', 'selfimp.py'), 'lock'], check=True, stdout=subprocess.DEVNULL, env={**os.environ, 'AGENT_HOME': ah, 'HOME': h})
    py = sys.executable
    write_exec(os.path.join(fb, 'claude'), f'#!/bin/sh\nexec "{py}" -X utf8 -I "{os.path.join(HERE, "fake_claude.py")}" "$@"\n')
    write_exec(os.path.join(fb, 'osascript'), '#!/bin/sh\nprintf "%s\\n" "$*" >> "$HOME/osascript.log"\n')
    # 윈도우 알림 흉내: 탐침이면 ready 2, FL_NOTE_NO_WINRT 면 3, 아니면 FAKE_PS_RC(기본 4 = WinRT 토스트 띄움)
    write_exec(os.path.join(fb, 'powershell.exe'),
               '#!/bin/sh\necho "T=$FL_NOTE_T|B=$FL_NOTE_B|NOWINRT=$FL_NOTE_NO_WINRT" >> "$FAKE_PS_LOG"\n'
               'case "$*" in *"\'ready \'"*) echo "ready 2"; exit 0;; esac\n'
               '[ -n "$FL_NOTE_NO_WINRT" ] && exit 3\nexit ${FAKE_PS_RC:-4}\n')
    if orca:
        at = {'path': os.path.join(fb, 'orca'), 'app': os.path.join(h, 'Applications', 'Orca.app', 'Contents', 'Resources', 'bin', 'orca'),
              'pf': os.path.join(h, 'ProgramFiles', 'Orca', 'resources', 'bin', 'orca.exe')}[orca]
        os.makedirs(os.path.dirname(at), exist_ok=True)
        write_exec(at, f'#!/bin/sh\nexec "{py}" -X utf8 -I "{os.path.join(HERE, "fake_orca.py")}" "$@"\n')
    print(f'가짜 홈 {h} (코드 {src}' + (f', 가짜 orca {orca}' if orca else '') + ')')
    return 0


def run_mac(h, args):
    env, ah = child_env(h)
    return subprocess.run(['zsh', os.path.join(ah, 'run.sh'), *args], env=env).returncode


def win_child(h, script, args, log=None):
    """윈도우 갈래(C.WIN) 자식 하나: 이 도구의 _win 으로 다시 불러 막이를 다시 지난다."""
    env, ah = child_env(h)
    env['FEEDBACK_LOOP_CLAUDE'] = os.path.join(h, '.local', 'bin', 'claude')
    cmd = [sys.executable, '-X', 'utf8', '-I', os.path.abspath(__file__), '_win', h, script, *args]
    if log:
        with open(log, 'a', encoding='utf-8') as f:
            return subprocess.run(cmd, env=env, stdout=f, stderr=subprocess.STDOUT).returncode
    return subprocess.run(cmd, env=env).returncode


def ask_fail(h, stamp, log, r2):
    """run.ps1 Send-AskFail: 결정 요청 보내기가 0(보냄) · 4(Orca 없는 PC 라 파일에만)가 아니면 위험 한 줄."""
    if r2 not in (0, 4):
        win_child(h, 'board-send.py', ['--line', f'[알림판] 위험 | 피드백 루프 | {stamp} 규칙 고칠 안 결정 요청을 지휘자 탭에 못 보냄'
                                       '(state/board-pending-지휘자.txt 에 남아 다음 밤에 다시 보냄) | 추천: 지휘자가 그 파일 줄과 state/board-send.log 보고 안 정하기 | 답 전할 곳: 지휘자'], log)


def run_win(h, args):
    """run.ps1 Invoke-Night 와 같은 세 갈래(이번에 새로 쓴 알림판 줄 · 실패 · 남은 줄만). 파이썬 · claude 찾기, 잠금 · 2시간 상한은 빼고."""
    _, ah = child_env(h)
    st = os.path.join(ah, 'state')
    os.makedirs(st, exist_ok=True)
    log = os.path.join(st, 'run.log')
    test = '--dry' in args or '--plan' in args
    os.environ['FEEDBACK_LOOP_RUN_ID'] = time.strftime('%Y%m%d-%H%M%S') + f'-{os.getpid()}'  # run.ps1 과 같게
    start = time.time() - 1
    rc = win_child(h, 'nightly.py', args, log)
    board = os.path.join(st, 'board-line.txt')
    with open(log, 'a', encoding='utf-8') as f:
        f.write(time.strftime('%F %T') + f' 끝 rc={rc}\n')
    stamp = time.strftime('%m-%d %H:%M')
    if test:
        pass
    elif rc in (0, 3) and os.path.isfile(board) and os.path.getmtime(board) >= start:
        win_child(h, 'board-send.py', [], log)
        ask_fail(h, stamp, log, win_child(h, 'board-send.py', ['--ask', '--src', os.path.join(st, 'ask-line.txt')], log))
    elif rc != 0:
        win_child(h, 'board-send.py', ['--line', f'[알림판] 위험 | 피드백 루프 | {stamp} 저녁 일괄 실패(rc {rc}), 오늘 아침 보고 없음'
                                       ' | 추천: 지휘자가 state/run.log · state/nightly.log 보고 손으로 다시 돌리기 | 답 전할 곳: 지휘자'], log)
    else:
        win_child(h, 'board-send.py', ['--pending-only'], log)
        ask_fail(h, stamp, log, win_child(h, 'board-send.py', ['--ask', '--pending-only'], log))
    if not test:
        win_child(h, 'board-send.py', ['--notify'], log)
    return rc


def in_win(h, script, args):
    """_win: 이 프로세스 안에서 C.WIN 을 켜고 그 스크립트를 돌린다(-X utf8 이라 utf8_or_rerun 이 다시 돌지 않음)."""
    tools = os.path.join(h, 'Agents', 'feedback-loop', 'tools')
    sys.path.insert(0, tools)
    import common as C
    C.WIN = True
    sys.argv = [os.path.join(tools, script), *args]
    runpy.run_path(sys.argv[0], run_name='__main__')
    return 0


def main():
    ensure_utf8()
    a = sys.argv[1:]
    if len(a) < 2:
        print(__doc__)
        return 2
    mode, home, rest = a[0], a[1], a[2:]
    if mode == 'setup':
        src = rest[rest.index('--src') + 1] if '--src' in rest else REPO
        orca = next((v for k, v in (('--orca', 'path'), ('--orca-app', 'app'), ('--orca-pf', 'pf')) if k in rest), None)
        return setup(home, rest[0], os.path.abspath(src), orca)
    h = guard(home, mac=mode == 'run' or (mode == 'board' and '--win' not in rest))
    if mode == 'run':
        return run_mac(h, rest)
    if mode == 'winrun':
        return run_win(h, rest)
    if mode == 'board':
        if '--win' in rest:
            return win_child(h, 'board-send.py', [x for x in rest if x != '--win'])
        env, ah = child_env(h)
        return subprocess.run([sys.executable, '-I', os.path.join(ah, 'tools', 'board-send.py'), *rest], env=env).returncode
    if mode == '_win':
        if os.environ.get('HOME') != h:
            die('_win 은 sim.py 가 가짜 홈 환경으로만 부름')
        return in_win(h, rest[0], rest[1:])
    print(__doc__)
    return 2


if __name__ == '__main__':
    sys.exit(main())
