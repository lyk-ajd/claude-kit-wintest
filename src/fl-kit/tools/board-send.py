"""알림판 보내기: 밤 실행이 낸 한 줄을 지휘자의 알림 탭(이름이 "알림" 으로 끝나는 Orca 탭)으로 보낸다(폰 원격으로 알림판만 보는 사람도 받게).
  알림 탭(조수 세션)을 만들지 않았으면 맥 알림만 띄우고 줄을 남긴다. 지휘자는 그대로 하루 첫 대화에서 state/board-line.txt 를 본다.

  python3 -I tools/board-send.py                 남은 줄(board-pending.txt) 먼저, 그다음 state/board-line.txt
  python3 -I tools/board-send.py --pending-only  남은 줄만
  python3 -I tools/board-send.py --line "<줄>"   이 줄을 보냄(밤 실행 실패 알림 등)
  python3 -I tools/board-send.py --tab "<이름>"  받을 탭 이름(기본: 이름이 "알림" 으로 끝나는 탭, 시험용)
  python3 -I tools/board-send.py --tab 지휘자 --src state/ask-line.txt
                                                 안의 [결정 요청] 줄을 지휘자 탭으로(~/.claude/conductor-project 가 가리키는 폴더의 Claude 탭)

- 방법은 지휘자 .claude/conductor/duty-watch.py 와 같은 orca CLI: terminal list 에서 탭을 찾고 terminal send --enter.
  탭은 title 이 이름과 같은 것, 없으면 화면 끝 `─ 이름 ─` 줄로 찾는다(duty-watch 의 이름 찾기).
  --tab 지휘자 는 이름이 아니라 ~/.claude/conductor-project 첫 줄의 폴더(지휘자 main)에서 연 Claude 탭으로 찾는다
  (받는 맥마다 지휘자 탭 이름이 달라서). 그 파일이 없으면 title 이 "지휘자" 인 탭만 본다.
- 보내기 전에 화면 맨 아래가 그 이름의 Claude 입력 상자(`─ 이름 ─` 밑에 빈 `❯`)이고 허용 · 선택 창이 없는지 본다.
  셸이면 글자가 명령으로 실행되고, 창이 열려 있으면 줄 속 숫자가 선택지를 누르고, 치다 만 글이 있으면 이어 붙어서다.
  창 열림 · 입력 중처럼 화면 사정이면 1분 간격으로 3번 다시 본다.
- 못 보내면(탭 없음 · 창 열림 · orca 오류 · Orca 꺼짐) 화면 알림(맥 osascript, 윈도우 BurntToast 있을 때만)을 띄우고 줄을 state/board-pending.txt 에 남긴다
  (알림 탭이 아니면 board-pending-<탭 이름>.txt, 받을 탭마다 따로 남겨 다른 탭으로 새지 않게).
  다음 실행이 그 줄부터 보낸다. 끝 코드: 다 보냄 0, 하나라도 못 보냄 1.
"""
import argparse
import json
import os
import re
import shutil
import subprocess
import sys
import time

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import common as C  # noqa: E402

TAB = '알림'  # 기본은 끝말 맞추기(지휘자 docs/inbox.md: 이름이 "알림" 으로 끝나는 탭). --tab 으로 주면 이름 그대로
CONDUCTOR = '지휘자'  # 이 이름은 폴더로 찾는다(conductor_path)
LINE = os.path.join(C.STATE, 'board-line.txt')
PENDING = os.path.join(C.STATE, 'board-pending.txt')
LOG = os.path.join(C.STATE, 'board-send.log')
KEEP = 14  # 남은 줄은 두 주치까지만
# 허용 · 선택 창(duty-watch PROMPT 와 같은 꼴에 질문 창 하나 더)
PROMPT = re.compile(r'Do you want to (proceed|make this edit|create|allow)|❯ 1\. Yes|Esc to cancel · Tab to amend'
                    r'|Would you like to proceed|Is this a project you created or one you trust|Enter to select')


def orca_bin():
    """orca 명령. 맥: PATH 의 orca → 앱 안 orca. 윈도우: PATH 의 orca.exe → 공식 설치본
    %LOCALAPPDATA%\\Programs\\orca\\resources\\bin\\orca.exe(PATH 에 안 들어감). 같은 폴더 orca.cmd 는
    orchestration send/reply 를 거부해서 쓰지 않는다(세팅 키트가 Actions 에서 v1.4.286 을 깔아 봄, 12-02 지휘자).
    없으면 없는 경로를 돌려 orca() 가 「orca 실행 못 함」으로 끝나고 줄은 남은 줄로 간다."""
    if os.environ.get('ORCA_BIN'):
        return os.environ['ORCA_BIN']
    if C.WIN:
        return shutil.which('orca.exe') or os.path.join(os.environ.get('LOCALAPPDATA') or C.HOME, 'Programs', 'orca', 'resources', 'bin', 'orca.exe')
    return shutil.which('orca') or '/Applications/Orca.app/Contents/Resources/bin/orca'


def orca(*a, timeout=30):
    """(성공 여부, result 또는 오류 글)."""
    try:
        p = subprocess.run([orca_bin(), *a, '--json'], capture_output=True, text=True, encoding='utf-8', errors='replace', timeout=timeout)
    except Exception as e:
        return False, f'orca 실행 못 함: {e}'
    try:
        d = json.loads(p.stdout)
    except Exception:
        d = None
    if p.returncode != 0 or not isinstance(d, dict) or d.get('ok') is False or d.get('error'):
        err = d.get('error', d) if isinstance(d, dict) else (p.stderr or p.stdout).strip()
        return False, f'orca 오류(rc {p.returncode}): {json.dumps(err, ensure_ascii=False)[:160]}'
    return True, d.get('result', d)


def screen(h):
    ok, r = orca('terminal', 'read', '--terminal', h)
    if not ok:
        return []

    def find(o):
        if isinstance(o, dict):
            for v in o.values():
                if isinstance(v, list) and v and all(isinstance(x, str) for x in v):
                    return v
                x = find(v)
                if x:
                    return x
        return None
    return find(r) or []


BOX = re.compile(r'─ (.+?) ─\s*$')


def box_state(lines, name):
    """화면 맨 아래 Claude 입력 상자를 본다: 'ok' · 'other'(다른 이름 · 상자 없음 · 셸) · 'typed'(입력 줄에 글 있음).
    duty-watch 처럼 마지막 `─ 이름 ─` 줄만 본다. 그 바로 밑이 `❯` 이고, 상자 닫는 줄(─ 만) 뒤에는 들여 쓴 상태 줄만 3줄까지.
    위쪽에 옛 상자가 남은 셸 화면(셸 줄은 들여 쓰지 않음)이나, 알림 탭 이름을 출력해 둔 다른 세션 화면을 잡지 않으려는 것."""
    while lines and not lines[-1].strip():
        lines = lines[:-1]
    idx = [i for i, x in enumerate(lines) if BOX.search(x)]
    if not idx or (name is not None and not same(BOX.search(lines[idx[-1]]).group(1).strip(), name)):
        return 'other'
    i = idx[-1]
    j = next((k for k in range(i + 2, min(i + 10, len(lines))) if re.fullmatch(r'─{10,}', lines[k].strip())), None)
    if j is None or not lines[i + 1].strip().startswith('❯'):
        return 'other'
    tail = [x for x in lines[j + 1:] if x.strip()]
    if len(tail) > 3 or any(not x[:1].isspace() for x in tail):
        return 'other'
    typed = lines[i + 1].strip() != '❯' or any(x.strip() for x in lines[i + 2:j])
    return 'typed' if typed else 'ok'


def conductor_path():
    """~/.claude/conductor-project 첫 줄(빈 줄 · # 줄 빼고, ~/ · $HOME 허용)의 실제 경로. 없으면 ''."""
    try:
        with open(os.path.join(C.HOME, '.claude', 'conductor-project'), errors='ignore') as f:
            for x in f:
                x = x.strip()
                if x and not x.startswith('#'):
                    x = x.replace('$HOME', C.HOME)
                    return os.path.realpath(os.path.expanduser(x))
    except OSError:
        pass
    return ''


def same(title, name):
    """기본(TAB)은 끝말이 '알림' 인 이름, --tab 으로 준 이름은 그대로 같아야."""
    return title.endswith(name) if name == TAB else title == name


def find_tab(name):
    """(핸들, None, 다시 볼 만한가) 또는 (None, 못 찾은 이유, 다시 볼 만한가)."""
    ok, r = orca('terminal', 'list')
    if not ok:
        return None, r, False
    ts = [t for t in (r.get('terminals', []) if isinstance(r, dict) else r or [])
          if isinstance(t.get('handle'), str) and t['handle'].startswith('term_') and t.get('connected', True)]
    ts.sort(key=lambda t: t.get('lastOutputAt') or 0, reverse=True)
    box = name
    if name == CONDUCTOR:
        # 지휘자 main 폴더의 터미널 중 Claude 입력 상자가 보이는 것(셸 탭은 상자가 없어 빠짐). 못 찾으면 다른 탭으로 넘기지 않는다
        # 폴더 정보가 없는 탭은 맞추지 않는다(realpath('') 는 지금 폴더라, 지휘자 폴더에서 손으로 돌리면 아무 탭이나 맞음)
        cp = conductor_path()
        titled = [t for t in ts if t.get('worktreePath') and os.path.realpath(str(t['worktreePath'])) == cp] if cp else \
            [t for t in ts if (t.get('title') or '') == name]
        box = None if cp else name
        if not titled:
            return None, ('지휘자 폴더에 열린 탭 없음' if cp else '~/.claude/conductor-project 없음, 이름 "지휘자" 탭도 없음'), False
    else:
        titled = [t for t in ts if same(t.get('title') or '', name)]
    why = []
    for t in titled or ts:  # title 이 없으면 duty-watch 처럼 화면 이름으로 모든 탭을 본다
        lines = screen(t['handle'])
        if PROMPT.search('\n'.join(lines[-18:])) and (titled or box_state(lines, box) != 'other'):
            why.append('허용 · 선택 창이 열려 있음')
            continue
        st = box_state(lines, box)
        if st == 'other':
            if titled:
                why.append('탭은 있는데 화면 맨 아래에 그 이름의 Claude 입력 상자가 없음' if box else '탭은 있는데 화면 맨 아래에 Claude 입력 상자가 없음')
            continue
        if st == 'typed':
            why.append('입력 줄에 치다 만 글이 있음')
            continue
        if t.get('writable') is False:
            why.append('탭에 쓸 수 없음')
            continue
        return t['handle'], None, False
    why.sort(key=lambda w: '입력 상자가 없음' in w)  # 같은 폴더의 셸 탭보다 창 열림 · 치다 만 글을 이유로 먼저 보인다
    return None, (why[0] if why else f'탭 "{name}" 없음(터미널 {len(ts)}개)'), bool(why)


def send(h, line):
    ok, r = orca('terminal', 'send', '--terminal', h, '--text', line, '--enter')
    if not ok:
        return False, r
    if not (isinstance(r, dict) and isinstance(r.get('send'), dict) and r['send'].get('accepted') is True):
        return False, f'orca 가 받지 않음: {json.dumps(r, ensure_ascii=False)[:160]}'
    return True, json.dumps(r, ensure_ascii=False)[:200]


def read_lines(path):
    try:
        with open(path) as f:
            return [x.strip() for x in f if x.strip()]
    except FileNotFoundError:
        return []


def pending_path(tab):
    return PENDING if tab == TAB else os.path.join(C.STATE, 'board-pending-' + re.sub(r'[^\w]+', '-', tab).strip('-') + '.txt')


def write_pending(lines, path=PENDING):
    if not lines:
        if os.path.exists(path):
            os.remove(path)
        return
    tmp = path + '.tmp'
    with open(tmp, 'w') as f:
        f.write('\n'.join(lines[-KEEP:]) + '\n')
    os.replace(tmp, path)


def mac_notify(title, body):
    body = body.replace('"', '').replace('\\', '')[:180]
    try:
        p = subprocess.run(['osascript', '-e', f'display notification "{body}" with title "{title}"'],
                           capture_output=True, text=True, encoding='utf-8', errors='replace', timeout=15)
        return f'맥 알림 rc {p.returncode}' + (f' {p.stderr.strip()[:80]}' if p.returncode else '')
    except Exception as e:
        return f'맥 알림 못 띄움: {e}'


# 윈도우 알림: BurntToast 모듈이 있으면 그것으로, 없으면 Windows PowerShell 5.1 의 WinRT 토스트(ToastNotificationManager)로,
# 둘 다 안 되면 기록만(대기 파일은 따로 남음). 12-06 지휘자 F3: 모듈 없는 PC 에서도 뜨게.
# WinRT 길은 BurntToast 가 안에서 부르는 것과 같은 API 이고, 앱 ID 는 PowerShell 의 것(AutomatedLabNotifications · Intune-ToastNotifications 와 같은 꼴).
# pwsh 7 은 WinRT 형식을 못 불러 늘 powershell.exe(5.1)로 부른다. 제목 · 본문은 환경 변수로 넘겨 따옴표 · 한글이 명령줄 해석을 타지 않게 하고,
# 지시문(스크립트)은 ASCII 만. 끝 코드: 0 BurntToast 띄움, 4 WinRT 띄움, 3 둘 다 못 함(5 는 WinRT 오류, 표준 오류에 HRESULT 와 까닭.
# 한국어 윈도우는 까닭 글이 시스템 코드 페이지라 UTF-8 로 바꿔 쓰고, 깨져도 읽히게 HRESULT 를 ASCII 로 앞에)
WIN_NOTIFY = ("$ErrorActionPreference='Stop'; "
              "if (Get-Module -ListAvailable -Name BurntToast) { try { Import-Module BurntToast; "
              "New-BurntToastNotification -Text $env:FL_NOTE_T, $env:FL_NOTE_B | Out-Null; exit 0 } catch { } }; "
              "if ($env:FL_NOTE_NO_WINRT) { exit 3 }; "
              "try { "
              "$null = [Windows.UI.Notifications.ToastNotificationManager, Windows.UI.Notifications, ContentType = WindowsRuntime]; "
              "$x = [Windows.UI.Notifications.ToastNotificationManager]::GetTemplateContent([Windows.UI.Notifications.ToastTemplateType]::ToastText02); "
              "$n = $x.GetElementsByTagName('text'); "
              "$null = $n.Item(0).AppendChild($x.CreateTextNode($env:FL_NOTE_T)); "
              "$null = $n.Item(1).AppendChild($x.CreateTextNode($env:FL_NOTE_B)); "
              "$id = '{1AC14E77-02E7-4E5D-B744-2EB1AE5198B7}\\WindowsPowerShell\\v1.0\\powershell.exe'; "
              "[Windows.UI.Notifications.ToastNotificationManager]::CreateToastNotifier($id).Show([Windows.UI.Notifications.ToastNotification]::new($x)); "
              "exit 4 } catch { try { [Console]::OutputEncoding = [Text.Encoding]::UTF8 } catch { }; "
              "[Console]::Error.WriteLine(('0x{0:X8} ' -f $_.Exception.HResult) + $_.Exception.Message); exit 5 }")


def win_notify(title, body):
    if os.environ.get('WINCOMMON_NO_NOTIFY'):  # 시험용(세팅 키트 win-common Send-Notice 와 같은 변수)
        return '윈도우 알림 끔(시험)'
    env = dict(os.environ, FL_NOTE_T=title, FL_NOTE_B=body[:180])
    try:
        p = subprocess.run(['powershell.exe', '-NoProfile', '-NonInteractive', '-ExecutionPolicy', 'Bypass', '-Command', WIN_NOTIFY],
                           capture_output=True, text=True, encoding='utf-8', errors='replace', timeout=60, env=env)
    except Exception as e:
        return f'윈도우 알림 못 띄움: {e}'
    if p.returncode == 0:
        return '윈도우 알림 띄움(BurntToast)'
    if p.returncode == 4:
        return '윈도우 알림 띄움(WinRT 토스트)'
    if p.returncode == 3:
        return '윈도우 알림 없음(BurntToast · WinRT 둘 다 못 씀, 기록만)'
    return f'윈도우 알림 못 띄움 rc {p.returncode}(기록만)' + (f' {p.stderr.strip()[:120]}' if p.stderr.strip() else '')


def notify(title, body):
    return win_notify(title, body) if C.WIN else mac_notify(title, body)


def log(s):
    os.makedirs(C.STATE, exist_ok=True)
    with open(LOG, 'a') as f:
        f.write(time.strftime('%F %T ') + s + '\n')


def main():
    C.utf8_or_rerun()  # 윈도우에서 -X utf8 없이 불렸으면 붙여 다시(맥은 그대로)
    ap = argparse.ArgumentParser()
    ap.add_argument('--tab', default=TAB)
    ap.add_argument('--line')
    ap.add_argument('--src', default=LINE, help='보낼 줄이 든 파일(첫 줄만)')
    ap.add_argument('--pending-only', action='store_true')
    ap.add_argument('--retries', type=int, default=3, help='창 열림 · 입력 중처럼 화면 사정이면 1분 간격으로 다시 볼 횟수')
    a = ap.parse_args()
    pend = pending_path(a.tab)
    queue = read_lines(pend)
    new = [] if a.pending_only else ([a.line] if a.line else read_lines(a.src)[:1])
    queue += [C.strip_dashes(' '.join(x.split())) for x in new]
    queue = list(dict.fromkeys(queue))  # 같은 줄은 한 번만
    if not queue:
        log('보낼 줄 없음')
        return 0
    h, why, again = find_tab(a.tab)
    for k in range(a.retries):
        if h or not again:
            break
        log(f'다시 볼 것({why}), 60초 뒤 {k + 1}/{a.retries}')
        time.sleep(60)
        h, why, again = find_tab(a.tab)
    sent = 0
    for i, line in enumerate(queue):
        if h is None:
            break
        ok, r = send(h, line)
        if not ok:
            why = r
            break
        log(f'보냄 → {a.tab} ({h[:13]}): {line[:120]} | {r}')
        sent += 1
        if i + 1 < len(queue):
            time.sleep(3)  # 받는 세션이 앞 줄을 받아 차례에 넣을 틈
    left = queue[sent:]
    write_pending(left, pend)
    if left:
        note = notify(f'피드백 루프 ({a.tab} 탭에 못 보냄)', f'{why}. {left[-1]}')
        log(f'못 보냄 {len(left)}줄 → {os.path.basename(pend)} ({why}) · {note}')
        print(f'못 보냄 {len(left)}줄: {why}')
        return 1
    print(f'보냄 {sent}줄 → {a.tab}')
    return 0


if __name__ == '__main__':
    sys.exit(main())
