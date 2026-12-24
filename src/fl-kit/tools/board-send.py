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
- 못 보내면(탭 없음 · 창 열림 · orca 오류 · Orca 꺼짐) 화면 알림(맥 osascript, 윈도우 BurntToast → WinRT 토스트)을 띄우고 줄을 state/board-pending.txt 에 남긴다
  (알림 탭이 아니면 board-pending-<탭 이름>.txt, 받을 탭마다 따로 남겨 다른 탭으로 새지 않게).
  다음 실행이 그 줄부터 보낸다. 끝 코드: 다 보냄 0, 하나라도 못 보냄 1, Orca 없는 PC 라 파일에만 남김 4.
- Orca 없는 PC(회사 PC 처럼 Orca CLI 가 아예 없음, 키트 Orca 없는 맥 시험):
  보내려 하지 않고 줄을 남은 줄 파일에만 둔다(위험으로 올리지 않음, 남은 줄도 다시 보내지 않음). 그 밤에 새로 남긴 줄은
  run.sh · run.ps1 끝의 --notify 가 쉬운 말 화면 알림 하나로 모아 실행 한 번에 하나만 띄운다(FEEDBACK_LOOP_RUN_ID). 기술 글은 board-send.log 에만.
  남은 줄 파일 첫 줄(# 로 시작, 보내지 않음)에 비우는 명령을 적어 두고, 아침 지휘자가 사용자에게 알린 뒤 --done 으로 비운다.
- 옛 줄: 탭으로 보낼 때 줄마다 만든 때(board-pending-at.json)를 봐서 STALE_H 시간 넘은 줄은 보내지 않고
  그 밤 보고서에 「못 보낸 옛 줄 N개」로만 묶는다(결정 요청이면 「다시 확인 필요」). 며칠 지난 결정 요청이 지금 일처럼 들어가
  받은 세션이 끝난 일을 다시 하거나 낡은 결정대로 움직이고, 한꺼번에 쉬던 세션을 깨우지 않게. 남은 줄 파일 꼴은 그대로(키트 지휘자가 한 줄씩 읽음).

  python3 -I tools/board-send.py --notify        이번 실행에 새로 남긴 줄을 화면 알림 하나로(Orca 없는 PC 만, 실행 한 번에 하나)
  python3 -I tools/board-send.py --done          남은 줄(board-pending*.txt)을 사용자에게 알렸으면 비움(board-pending-handled.log 로 옮김)
"""
import argparse
import glob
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
NEW = os.path.join(C.STATE, 'board-new.txt')  # Orca 없는 PC: 이번 실행에 새로 남긴 줄(탭\t줄), --notify 가 알림 하나로 모으고 지움
NOTIFIED = os.path.join(C.STATE, 'board-notify-run.txt')  # Orca 없는 PC: 화면 알림을 띄운 실행 번호(실행 한 번에 하나)
HANDLED = os.path.join(C.STATE, 'board-pending-handled.log')  # --done 이 옮긴 줄
AT = os.path.join(C.STATE, 'board-pending-at.json')  # 남은 줄마다 만든 때 {탭: {줄: epoch 또는 null(모름)}}
STALE_LOG = os.path.join(C.STATE, 'board-pending-stale.log')  # 옛 줄이라 보내지 않고 보고서로 돌린 줄
REPORT_RUN = os.path.join(C.STATE, 'report-run.txt')  # nightly 가 적는 「실행 번호 \t 이 실행 보고서」
# 옛 줄 기준: 지휘자는 24시간을 말했지만 밤 실행은 22:30 에 시작해 끝나는 때가 매번 달라(최대 2시간) 어젯밤 못 보낸 줄을
# 오늘 밤 다시 보낼 때 나이가 24시간 앞뒤 몇 분으로 갈림. 원래 흐름(못 보내면 다음 밤에 다시)을 한 번은 살리고 이틀 지난 줄은 자르게 30시간
STALE_H = 30
# 허용 · 선택 창(duty-watch PROMPT 와 같은 꼴에 질문 창 하나 더)
# 신뢰 창은 Claude Code 2.1.353 부터 「Quick safety check: is this a project you created or one you trust?」로 소문자이고
# 머리 「Accessing workspace」도 없다. 옛 대문자 문구와 둘 다 잡게 그 부분만 대소문자를 가리지 않는다
PROMPT = re.compile(r'Do you want to (proceed|make this edit|create|allow)|❯ 1\. Yes|Esc to cancel · Tab to amend'
                    r'|Would you like to proceed|(?i:is this a project you created or one you trust)|Enter to select')


def orca_candidates():
    """앱 안 orca 자리 후보(있든 없든 순서대로). 지휘자 공용 lib/orca_paths.py · 봇 orca.mjs 와 같은 순서(키트 작업 끝 검토):
    맥 /Applications → ~/Applications, 윈도우 %LOCALAPPDATA%\\Programs\\orca(사용자 범위, 기본) → %ProgramFiles%\\Orca →
    %ProgramFiles(x86)%\\Orca(모든 사용자 설치), 각각 resources\\bin\\orca.exe. run.sh 가 PATH 를 새로 정해 앱 안 bin 이 PATH 에 없으니
    여기서 못 찾으면 ~/Applications 에 깐 맥 · 모든 사용자 설치 윈도우가 「Orca 없는 PC」로 잡혀 줄이 탭에 안 감.
    32비트 파이썬에서는 %ProgramFiles% 가 x86 폴더라 64비트 Program Files 는 %ProgramW6432% 로 먼저 봄(64비트에서는 같은 폴더라 한 번만).
    FEEDBACK_LOOP_SYS_APPS 는 시험용(기본 /Applications): 진짜 Orca 가 깔린 맥에서 가짜 홈 시험이 진짜 /Applications 를 안 보게."""
    if C.WIN:
        local = os.environ.get('LOCALAPPDATA') or os.path.join(C.HOME, 'AppData', 'Local')
        dirs = [os.path.join(local, 'Programs', 'orca')]
        for k in ('ProgramW6432', 'ProgramFiles', 'ProgramFiles(x86)'):
            d = os.environ.get(k) and os.path.join(os.environ[k], 'Orca')
            if d and os.path.normcase(d) not in map(os.path.normcase, dirs):
                dirs.append(d)
        return [os.path.join(d, 'resources', 'bin', 'orca.exe') for d in dirs]
    apps = [os.environ.get('FEEDBACK_LOOP_SYS_APPS') or '/Applications', os.path.join(C.HOME, 'Applications')]
    return [os.path.join(d, 'Orca.app', 'Contents', 'Resources', 'bin', 'orca') for d in apps]


def orca_bin():
    """orca 명령: ORCA_BIN → PATH 의 orca(윈도우는 orca.exe) → 앱 안 자리 후보 중 있는 것. 윈도우 같은 폴더 orca.cmd 는
    orchestration send/reply 를 거부해서 쓰지 않는다(세팅 키트가 Actions 에서 v1.4.286 을 깔아 봄).
    없으면 첫 후보(없는 경로)를 돌려 orca() 가 「orca 실행 못 함」으로 끝나고 줄은 남은 줄로 간다."""
    if os.environ.get('ORCA_BIN'):
        return os.environ['ORCA_BIN']
    w = shutil.which('orca.exe' if C.WIN else 'orca')
    if w:
        return w
    cands = orca_candidates()
    return next((p for p in cands if os.path.isfile(p)), cands[0])


def orca_missing():
    """이 PC 에 Orca CLI 가 아예 없는가(Orca 를 안 쓰는 PC). Orca 는 있는데 꺼졌거나 탭이 없는 것은 여기 들지 않고 예전처럼 다시 보낸다."""
    b = orca_bin()
    return not (os.path.isfile(b) or shutil.which(b))


def done_cmd():
    """남은 줄을 비우는 이 PC 의 명령. 결정 기록 명령(nightly DECIDE)과 같은 꼴: 맥은 python3 · ~ 경로(brew 판 번호가 박힌
    실제 경로는 업그레이드하면 깨짐), 윈도우는 python3 · ~ 가 없어 이 PC 의 파이썬과 설치 경로를 / 꼴로(지휘자 Bash 도구가 Git Bash)."""
    me = os.path.abspath(__file__)
    if C.WIN:
        return '"{}" -X utf8 -I "{}" --done'.format(sys.executable.replace('\\', '/'), me.replace('\\', '/'))
    home = os.path.expanduser('~')
    return f'python3 -I ~{me[len(home):]} --done' if me.startswith(home + os.sep) else f'python3 -I "{me}" --done'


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
        return False, f'orca 오류(rc {p.returncode}): {C.clip(json.dumps(err, ensure_ascii=False), 160)}'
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
        return False, f'orca 가 받지 않음: {C.clip(json.dumps(r, ensure_ascii=False), 160)}'
    return True, C.clip(json.dumps(r, ensure_ascii=False), 200)


def read_lines(path):
    try:
        with open(path) as f:
            return [x.strip() for x in f if x.strip() and not x.lstrip().startswith('#')]  # # 줄은 안내(보내지 않음)
    except FileNotFoundError:
        return []


def pending_path(tab):
    return PENDING if tab == TAB else os.path.join(C.STATE, 'board-pending-' + re.sub(r'[^\w]+', '-', tab).strip('-') + '.txt')


def write_pending(lines, path=PENDING, header=False):
    if not lines:
        if os.path.exists(path):
            os.remove(path)
        return
    tmp = path + '.tmp'
    head = [f'# Orca 가 없어 못 보낸 줄(아래). 아침 지휘자가 사용자에게 알린 뒤 비우기: {done_cmd()}'] if header else []
    with open(tmp, 'w') as f:
        f.write('\n'.join(head + lines[-KEEP:]) + '\n')
    os.replace(tmp, path)


def load_at():
    try:
        with open(AT, encoding='utf-8') as f:
            d = json.load(f)
        return {t: v for t, v in d.items() if isinstance(v, dict)} if isinstance(d, dict) else {}
    except (OSError, ValueError):
        return {}


def save_at(d):
    d = {t: v for t, v in d.items() if v}
    if not d:
        if os.path.exists(AT):
            os.remove(AT)
        return
    with open(AT + '.tmp', 'w', encoding='utf-8') as f:
        json.dump(d, f, ensure_ascii=False, indent=1)
    os.replace(AT + '.tmp', AT)


def keep_at(tab, lines, tat):
    """남은 줄 파일에 실제로 남은 줄(뒤 KEEP 줄)만 만든 때를 남긴다."""
    d = load_at()
    d[tab] = {x: tat.get(x) for x in lines[-KEEP:]}
    save_at(d)


def legacy_at(line):
    """이 판 전에 남은 줄(만든 때 기록 없음): 줄 안 날짜로 짐작. YYYY-MM-DD 는 그날 밤 끝(23:59), MM-DD HH:MM 은 그때
    (올해, 앞날이면 작년). 날짜가 없으면 None(만든 때 모름 → 옛 줄로 봄)."""
    m = re.search(r'(?<!\d)(20\d\d)-(\d\d)-(\d\d)(?!\d)', line)
    try:
        if m:
            return time.mktime((int(m[1]), int(m[2]), int(m[3]), 23, 59, 59, 0, 0, -1))
        m = re.search(r'(?<![\d-])(\d\d)-(\d\d) (\d\d):(\d\d)(?!\d)', line)
        if m:
            y = time.localtime().tm_year
            t = time.mktime((y, int(m[1]), int(m[2]), int(m[3]), int(m[4]), 0, 0, 0, -1))
            return t if t <= time.time() + 3600 else time.mktime((y - 1, int(m[1]), int(m[2]), int(m[3]), int(m[4]), 0, 0, 0, -1))
    except (OverflowError, ValueError):
        pass
    return None


def report_target():
    """이 실행 보고서(nightly 가 같은 실행 번호로 적은 것). 없으면(밤 실행 실패 · 손으로 부름) reports/<오늘>-old-lines.md."""
    run = os.environ.get('FEEDBACK_LOOP_RUN_ID') or ''
    try:
        with open(REPORT_RUN, encoding='utf-8') as f:
            rid, path = (f.read().strip().split('\t', 1) + [''])[:2]
        if run and rid == run and os.path.isfile(path):
            return path
    except OSError:
        pass
    return os.path.join(C.REPORTS, time.strftime('%F') + '-old-lines.md')


def put_stale(tab, lines, tat):
    """옛 줄을 보내지 않고 그 밤 보고서에 묶고 board-pending-stale.log 에 남긴다."""
    when = lambda x: time.strftime('%m-%d %H:%M', time.localtime(tat[x])) if tat.get(x) else '만든 때 모름'
    asks = [x for x in lines if x.startswith('[결정 요청]')]
    path = report_target()
    os.makedirs(os.path.dirname(path), exist_ok=True)
    head = '' if os.path.exists(path) else '# 못 보낸 옛 줄\n'
    body = (f'\n## 못 보낸 옛 줄 {len(lines)}개({tab} 탭, 만든 지 {STALE_H}시간 넘어 탭으로 보내지 않음)\n\n'
            + (f'결정 요청 {len(asks)}개는 다시 확인 필요: 그 안이 아직 안 정해졌을 수 있으니 보고서 · 결정 기록을 보고 정할 것.\n\n' if asks else '')
            + ''.join(f'- {when(x)} · ' + ('다시 확인 필요 · ' if x in asks else '') + x + '\n' for x in lines))
    with open(path, 'a', encoding='utf-8') as f:
        f.write(head + C.strip_dashes(body))
    stamp = time.strftime('%F %T')
    with open(STALE_LOG, 'a', encoding='utf-8') as f:
        f.writelines(f'{stamp} {tab} | {when(x)} | {x}\n' for x in lines)
    log(f'옛 줄 {len(lines)}개(만든 지 {STALE_H}시간 넘음, 결정 요청 {len(asks)}) 보내지 않고 {os.path.basename(path)} 에 묶음')
    return path


def done(tab=None):
    """사용자에게 알린 남은 줄을 board-pending-handled.log 로 옮기고 남은 줄 파일을 지운다."""
    paths = [pending_path(tab)] if tab else sorted(glob.glob(os.path.join(C.STATE, 'board-pending*.txt')))
    n, stamp = 0, time.strftime('%F %T')
    for p in paths:
        ls = read_lines(p)
        if ls:
            with open(HANDLED, 'a') as f:
                f.writelines(f'{stamp} {os.path.basename(p)} | {x}\n' for x in ls)
            n += len(ls)
        if os.path.exists(p):
            os.remove(p)
    if not tab and os.path.exists(NEW):
        os.remove(NEW)
    d = load_at()
    save_at({t: v for t, v in d.items() if tab and pending_path(t) not in paths})
    log(f'처리한 남은 줄 {n}줄 비움 → {os.path.basename(HANDLED)}')
    print(f'비움 {n}줄')
    return 0


def plain(line):
    """알림판 위험 줄을 화면 알림용 쉬운 말 한 마디로. 요약 칸 앞부분만 자르면 일부 실패 밤은
    「정정 · 불만 3건」만 떠 왜 위험인지 모르고, 실행기 실패 줄은 「rc 142」 같은 기술 글이 떠서(작업 끝 검토)
    이 저장소가 내는 위험 줄 꼴(nightly 요약 · run.sh · run.ps1 의 실패 줄)마다 정한 말로 바꾼다. 모르는 꼴은 요약 첫 문장."""
    parts = [x.strip() for x in line.split(' | ')]
    t = parts[2] if len(parts) > 2 else line
    t = re.sub(r'^(\d{4}-)?\d{2}-\d{2}( \d{2}:\d{2})? ', '', t)
    out = []
    m = re.search(r'판정 못 함.*?\(모델 부르기 실패: [^)]*\)', t)
    w = re.search(r'저녁 일괄 실패\(([^)]*)\)', t)
    if m:
        out.append(m.group(0))
    elif w:
        out.append('어젯밤 되짚기가 끝까지 못 돌았어요' + ('' if re.fullmatch(r'rc \d+', w.group(1)) else f'({w.group(1)})'))
    elif re.match(r'정정 · 불만 \d+건', t):
        out.append('어젯밤 되짚기가 메시지 일부를 못 봤어요(다음 밤에 다시 봐요)')
    if '따로 두기로 하신 계정' in t:
        out.append('따로 두기로 하신 계정의 대화를 밤 되짚기가 읽고 있어요')
    if '맞는 계정이 없는 줄' in t:
        out.append('따로 두기 목록에 맞는 계정이 없는 줄이 있어요')
    if '결정 요청을 지휘자 탭에 못 보냄' in t:
        out.append('고칠 안을 전하지 못했어요')
    if out:
        return ', '.join(out)
    first = C._head(t.split('. ')[0], 80)  # 모르는 꼴: 그 사람에게 없는 낱말 · 파일 이름이 섞였으면 일반 말로
    return '어젯밤 되짚기에서 살펴볼 일이 생겼어요' if re.search(r'지휘자|알림판|Orca|orca|state/|\.txt|\.log|rc \d', first) else first


def notice_body(asks, risks):
    """Orca 없는 PC 의 화면 알림 한 줄(기술 글 없이). 그 사람에게는 지휘자 탭 · 알림판 · Orca 가 없고
    키트 마무리 보고가 「데스크톱 앱 Code 탭에서 지휘자 폴더(일을 맡기는 폴더)를 골라 시작」으로 안내하니 그 말로."""
    n = sum(int(m) for x in asks for m in re.findall(r'(?:고칠 안|아니오였던 안) (\d+)개', x))
    if asks and not risks and not n:
        return '여쭐 것이 있어요. 일을 맡기는 폴더에서 Claude 를 열고 첫 말을 하면 물어볼게요'
    if asks and not risks:
        return f'고칠 안 {n}개, 일을 맡기는 폴더에서 Claude 를 열고 첫 말을 하면 물어볼게요'  # 지휘자는 하루 첫 메시지 때 묻는다(키트 지휘자 절)
    gs = []
    for r in risks:
        g = plain(r)
        if g not in gs:
            gs.append(g)
    g = ', '.join(gs)
    if asks and n:
        return f'고칠 안 {n}개가 있고, {g}. 일을 맡기는 폴더에서 Claude 를 열고 첫 말을 하면 자세히 알려 드려요'
    return g + '. 일을 맡기는 폴더에서 Claude 를 열고 첫 말을 하면 자세히 알려 드려요'


def notify_new():
    """Orca 없는 PC: 이번 실행에 새로 남긴 줄을 화면 알림 하나로(실행 한 번에 하나). 남긴 줄이 없으면 아무것도 안 함(기록도 안 남김).
    실행 번호는 run.sh · run.ps1 이 FEEDBACK_LOOP_RUN_ID 로 준다. 예전에는 달력 날짜로 세어 낮에 손으로 돌린 날은 그날 밤
    새 줄 알림이 「오늘은 이미 띄움」으로 사라졌다(키트 작업 끝 검토). 번호 없이 손으로 부른 --notify 는 늘 띄운다."""
    try:
        with open(NEW) as f:
            rows = [x.rstrip('\n').split('\t', 1) for x in f if '\t' in x]
    except FileNotFoundError:
        return 0
    os.remove(NEW)
    if not rows:
        return 0
    asks = [x for _, x in rows if x.startswith('[결정 요청]')]
    risks = [x for _, x in rows if not x.startswith('[결정 요청]')]
    body = notice_body(asks, risks)
    run = os.environ.get('FEEDBACK_LOOP_RUN_ID') or ''
    try:
        with open(NOTIFIED) as f:
            last = f.read().strip()
    except FileNotFoundError:
        last = ''
    if run and last == run:
        log(f'Orca 없음: 이번 실행 화면 알림은 이미 띄움, 이번 것은 남은 줄에만({body})')
        print('Orca 없음: 이번 실행 알림은 이미 띄움')
        return 0
    note = notify('피드백 루프', body)
    with open(NOTIFIED, 'w') as f:
        f.write((run or '손 실행 ' + time.strftime('%F %T')) + '\n')
    log(f'Orca 없음: 화면 알림 하나(새 줄 {len(rows)}): {body} · {note}')
    print(f'Orca 없음: 화면 알림 하나(새 줄 {len(rows)})')
    return 0


def mac_notify(title, body):
    body = C.clip(body.replace('"', '').replace('\\', ''), 180)
    try:
        p = subprocess.run(['osascript', '-e', f'display notification "{body}" with title "{title}"'],
                           capture_output=True, text=True, encoding='utf-8', errors='replace', timeout=15)
        return f'맥 알림 rc {p.returncode}' + (f' {C.clip(p.stderr.strip(), 80)}' if p.returncode else '')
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
    env = dict(os.environ, FL_NOTE_T=title, FL_NOTE_B=C.clip(body, 180))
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
    return f'윈도우 알림 못 띄움 rc {p.returncode}(기록만)' + (f' {C.clip(p.stderr.strip(), 120)}' if p.stderr.strip() else '')


def notify(title, body):
    return win_notify(title, body) if C.WIN else mac_notify(title, body)


def log(s):
    os.makedirs(C.STATE, exist_ok=True)
    with open(LOG, 'a') as f:
        f.write(time.strftime('%F %T ') + s + '\n')


def main():
    C.utf8_or_rerun()  # 윈도우에서 -X utf8 없이 불렸으면 붙여 다시(맥은 그대로)
    ap = argparse.ArgumentParser()
    ap.add_argument('--tab')
    ap.add_argument('--line')
    ap.add_argument('--src', default=LINE, help='보낼 줄이 든 파일(첫 줄만)')
    ap.add_argument('--pending-only', action='store_true')
    ap.add_argument('--ask', action='store_true', help='안을 정하는 탭으로(config 의 ask_tab, 비어 있으면 알림 탭)')
    ap.add_argument('--retries', type=int, default=3, help='창 열림 · 입력 중처럼 화면 사정이면 1분 간격으로 다시 볼 횟수')
    ap.add_argument('--done', action='store_true', help='남은 줄을 사용자에게 알렸으면 비움(--tab 이 없으면 모든 탭 몫)')
    ap.add_argument('--notify', action='store_true', help='Orca 없는 PC: 이번 실행에 새로 남긴 줄을 화면 알림 하나로(실행 한 번에 하나)')
    a = ap.parse_args()
    if a.done:
        return done(a.tab)
    if a.notify:
        return notify_new()
    if a.ask:  # 안의 예 · 아니오를 정하는 탭: 이 PC 설정(config/local.json 의 ask_tab), 없으면 알림 탭
        a.tab = C.conf().get('ask_tab', '지휘자') or TAB
    a.tab = a.tab or TAB
    pend = pending_path(a.tab)
    old = read_lines(pend)
    queue = list(old)
    new = [] if a.pending_only else ([a.line] if a.line else read_lines(a.src)[:1])
    new = [C.safe(' '.join(x.split())) for x in new]  # 사람이나 세션이 --line 으로 적은 줄도 가림
    queue = list(dict.fromkeys(queue + new))  # 같은 줄은 한 번만
    if not queue:
        log('보낼 줄 없음')
        return 0
    now = time.time()
    tat = {k: (v if isinstance(v, (int, float)) else None) for k, v in load_at().get(a.tab, {}).items()}  # 깨진 값은 모름
    for x in old:
        if x not in tat:
            tat[x] = legacy_at(x)
    for x in new:
        tat[x] = now  # 같은 줄이 오늘 다시 나왔으면 지금 일
    if orca_missing():
        # 보낼 수 없는 PC: 다시 보내지 않고 파일에만. 새 줄은 --notify 가 알림 하나로 모은다
        fresh = [x for x in queue if x not in old]
        write_pending(queue, pend, header=True)
        keep_at(a.tab, queue, tat)  # 보내지 않는 PC 도 만든 때는 남김(뒤에 Orca 를 깔면 옛 줄을 가리게)
        if fresh:
            with open(NEW, 'a') as f:
                f.writelines(f'{a.tab}\t{x}\n' for x in fresh)
        log(f'Orca 없음({orca_bin()}): 보내지 않고 {os.path.basename(pend)} 에 남김(새 줄 {len(fresh)} · 모두 {min(len(queue), KEEP)}줄)')
        print(f'Orca 없음: {os.path.basename(pend)} 에 남김(새 줄 {len(fresh)})')
        return 4
    stale = [x for x in queue if tat.get(x) is None or now - tat[x] > STALE_H * 3600]
    if stale:
        put_stale(a.tab, stale, tat)
        queue = [x for x in queue if x not in stale]
        write_pending(queue, pend)
        keep_at(a.tab, queue, tat)
        if not queue:
            print(f'옛 줄 {len(stale)}개는 보고서로, 보낼 줄 없음')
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
        log(f'보냄 → {a.tab} ({h[:13]}): {C.clip(line, 120)} | {r}')
        sent += 1
        if i + 1 < len(queue):
            time.sleep(3)  # 받는 세션이 앞 줄을 받아 차례에 넣을 틈
    left = queue[sent:]
    write_pending(left, pend)
    keep_at(a.tab, left, tat)
    if left:
        note = notify(f'피드백 루프 ({a.tab} 탭에 못 보냄)', f'{why}. {left[-1]}')
        log(f'못 보냄 {len(left)}줄 → {os.path.basename(pend)} ({why}) · {note}')
        print(f'못 보냄 {len(left)}줄: {why}')
        return 1
    print(f'보냄 {sent}줄 → {a.tab}')
    return 0


if __name__ == '__main__':
    sys.exit(main())
