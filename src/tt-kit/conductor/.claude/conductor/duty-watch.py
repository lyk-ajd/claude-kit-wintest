# 지휘자 당번 감시 (토큰 0, 쉬는 세션을 깨우지 않음).
# 45초마다 Orca 가 이미 계산해 둔 세션 상태와 탭 화면 끝만 읽는다. 아래 중 하나가 생기면 내용을 찍고 끝나서 당번 세션을 깨운다.
#   허용: 어느 탭에 허용 창 · 선택 창이 떴다(지휘자 프로젝트 탭 제외)
#   결정: 턴을 마친 세션의 새 마지막 답이 결정 · 승인 · 의견을 묻는다(감시를 시작할 때 이미 있던 답은 셈하지 않음)
#   오류: 턴을 마친 세션의 마지막 답이 API 오류로 10분 넘게 멈춰 있다
#   확인: 턴을 마치고 안 읽음으로 2분 넘게 남은 세션(결과를 기다리는 뒤 작업이 있으면 뺌). 끝 보고 · 뒤 작업 대기를 아무도
#         판단하지 않은 채 남은 것이다. 처리한 뒤 읽음으로 바꾼다: orca worktree set --worktree path:<경로> --read
#   멈춤: 목표 장부(지휘자 프로젝트 기본 체크아웃 docs/goals.md) 상태가 작업 · 검토인 세션이 읽음인 채 40분(기다림은 6시간)
#         넘게 쉬고 뒤 작업도 없다. 같은 멈춤은 3시간(기다림은 6시간)마다 한 번만. 확인 규칙은 안 읽음만 봐서, 한 번 읽힌
#         세션은 목표가 남아도 아무도 깨우지 않는 빈틈이 있어 이 규칙이 막는다.
#   세션 없음: 장부 상태가 작업 · 검토 · 기다림인데 그 워크트리에 세션이 없다(닫힘). 3시간마다 한 번.
#   맞추기: 30분마다 rules-check.sh --detail 의 "뒤처진 워크트리" · "안 합친 기록" 줄. 워크트리마다 한 번만. 쉬는 세션은
#         맞추기만으로 깨우지 않고 확인 · 멈춤 깸 끝에 "맞추기 붙이기" 로 달아 보낸다(쉬는 세션 안 합친 기록만 30분에 하나 혼자 깸).
#   토큰: ~/.claude/hooks/state/token-anomalies.jsonl 에 새 줄이 생겼다(전역 토큰 훅이 있는 맥에서만. 없으면 이 규칙은 조용히 넘어감).
#   한도: 어느 탭 화면 끝에 사용량 한도 멈춤이 보인다. 지휘자가 지금 계정으로 옮겨 이어 가게 한다.
#   에이전트: 설치된 에이전트의 열린 문제 파일(~/Agents/<에이전트>/state/watch.json 의 open · 실패 녹음 · 같은 폴더 stalled ·
#         갱신 멈춤)을 5분마다 보고 새로 열리면 '에이전트', 알림판에 올린 것이 풀리면 '에이전트 풀림'. 에이전트의 컴퓨터 알림은
#         폰 원격으로 안 보여서 당번이 알림판으로 올린다. 그 파일을 쓰는 에이전트가 없으면 이 규칙은 조용히 넘어감.
# 깬 쪽(당번)은 처리한 뒤 다시 건다. 손대지 않기로 한 탭은 이름을 넘겨 건너뛴다.
# 누르지 못해 알림판에 올린 허용 창, 사용자 몫이라 알림판에 올리고 일부러 안 읽음으로 둔 결정 · 확인은 찍힌 "열쇠"를
# state/duty-posted.txt 에 한 줄 더하면 같은 것으로 다시 깨우지 않는다.
#
# 쓰는 법: python3 -I duty-watch.py [최대 분, 기본 240] [건너뛸 탭 이름 ...] [--scope a,b] [--check]
#   --scope a,b  이름에 a 나 b 가 든 세션만 본다(토큰 규칙은 늘 전체)
#   --allow-all  허용 창만은 --scope 와 상관없이 모든 탭을 본다(사용자가 원격이라 아무 탭의 허용 창도 놓치면 안 될 때).
#                당번은 허용 창을 누르지 않고 알림판에 올린다(docs/duty.md 3절 허용). 결정 · 확인 · 멈춤은 계속 --scope 만 본다.
#   --check      지금 무엇을 잡을지만 찍고 끝낸다(아무것도 보내지 않음, 손으로 점검할 때)
#   --trust <핸들>  그 탭의 폴더 신뢰 창에서 예를 고르고, 이어 뜨는 auto mode 창 · auto 설정 소개 창은 아니오만 고르고 끝(bypass 로 바꾸는 창은 아무것도 안 보냄)(누를지는 당번이 먼저 정함, docs/duty.md 3절 허용)
#   --deny <핸들> <열쇠> [--hook-ok]  감시가 깨운 그 허용 창(열쇠가 감시 기록 · 지금 화면의 창과 같음)에 Esc 하나만 보내 거절하고 끝. 번호는 안 보냄,
#                신뢰 · auto · 모드 전환 · 계정 복사 창과 스스로 막히는 창에는 안 보냄. 훅이 표시한 창(flagged by a hook)은 사용자가 거절하라고 했을 때만
#                --hook-ok 를 붙여 보냄(docs/duty.md 3절 허용)
#   --opened     orca terminal create ... --json 의 출력을 받아(파이프) 그 핸들을 "지휘자가 연 탭"으로 적고 출력을 그대로 다시 찍는다.
#                --trust 는 여기 적힌 지 120초 안의 핸들에만 보낸다(오래 돈 세션 화면에 찍힌 가짜 창 글로 Enter 가 눌리지 않게)
# Orca 명령은 환경 변수 ORCA_BIN, PATH 의 orca(윈도우는 orca.cmd 감싸개 건너뜀), 그다음 앱 안 자리(맥 · 윈도우, lib/orca_paths.py) 순으로 찾는다. 스크립트 안에 사용자 경로를 적지 않는다.
#
# 작성자 기본값: 감시 간격 45초, 확인 2분, 멈춤 40분(기다림 6시간), 다시 깨움 3시간(기다림 6시간), 맞추기 30분.
# 허용 창의 「예」는 누르지 않는다(읽고 알리고, 2분 넘게 남은 지휘 세션 탭의 창만 --deny 로 Esc 거절). 탭 화면 글은 그 탭이 읽은 웹 · 파일에 영향받을 수 있어,
# 화면을 읽고 대신 누르면 그 글이 시키는 명령이 돌 수 있기 때문이다. 자주 뜨는 안전한 명령은 그 프로젝트의
# Claude Code 허용 목록(.claude/settings.json 의 permissions.allow)에 사람이 넣는다.
# 예외 하나: --trust 는 지휘자가 직접 만든 폴더의 신뢰 창에서만, 탭을 연 지휘자가 120초 안에 예를 고른다(감시가 깨운 신뢰 창은 사람 몫).
#   좁힘(보안검토): 지휘자가 --opened 로 적은 지 120초 안의 탭만, 창이 화면 맨 아래에 있고(아래로는 창 바닥 줄 · 테두리만)
#   창 머리가 있으며 세션 출력 표시(⏺ · ⎿ · esc to interrupt)가 없을 때만 보낸다. 폴더를 믿으면 그 폴더의 프로젝트 훅이 돈다.
import datetime, hashlib, json, os, re, shutil, subprocess, sys, time
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), 'lib'))
import orca_paths  # Orca 자리(맥 · 윈도우) 공용 함수
import winproc  # 윈도우 공용 함수(맥에서는 아무것도 하지 않음)
import orca_bell  # 탭 하나를 Orca 알림에 띄움
winproc.utf8_open()   # 윈도우 open() 기본 인코딩을 UTF-8 로(한글 기록 · 목표 장부)
_ENC = dict(encoding='utf-8', errors='replace')
for _s in (sys.stdin, sys.stdout, sys.stderr):   # 윈도우 콘솔 · 파이프에서 한글이 깨지거나 멈추지 않게(python -I 는 PYTHONUTF8 을 무시함)
    try:
        _s.reconfigure(encoding='utf-8', errors='replace')
    except Exception:
        pass
HERE = os.path.dirname(os.path.abspath(__file__))
H = os.path.expanduser('~')
O = orca_paths.orca_cli(path_first=True)
_ARGS = sys.argv[1:]
SCOPE = None
if '--scope' in _ARGS:
    _i = _ARGS.index('--scope')
    SCOPE = [x for x in (_ARGS[_i + 1] if _i + 1 < len(_ARGS) else '').split(',') if x] or None
    del _ARGS[_i:_i + 2]
# --trust <핸들>: 그 탭의 폴더 신뢰 창에서 예를 고르고 끝(아래 trust_yes). 핸들이 최대 분 자리로 읽히지 않게 먼저 뺀다
TRUST_H = None
if '--trust' in _ARGS:
    _i = _ARGS.index('--trust')
    TRUST_H = _ARGS[_i + 1] if _i + 1 < len(_ARGS) else ''
    del _ARGS[_i:_i + 2]
# --deny <핸들> <열쇠>: 감시가 깨운 그 허용 창을 Esc 하나로 거절하고 끝(아래 deny_prompt). 열쇠는 감시 알림에 적힌 것
DENY_H = None
DENY_KEY = ''
if '--deny' in _ARGS:
    _i = _ARGS.index('--deny')
    DENY_H = _ARGS[_i + 1] if _i + 1 < len(_ARGS) else ''
    DENY_KEY = _ARGS[_i + 2] if _i + 2 < len(_ARGS) and re.fullmatch(r'[0-9a-f]{16}', _ARGS[_i + 2]) else ''
    del _ARGS[_i:_i + (3 if DENY_KEY else 2)]
HOOK_OK = '--hook-ok' in _ARGS   # 훅이 표시한 창도 거절(사용자가 거절하라고 했을 때만, 위치 인자가 아님)
OPENED_MODE = '--opened' in _ARGS
if OPENED_MODE:
    _ARGS.remove('--opened')
ALLOW_ALL = '--allow-all' in _ARGS
_POS = [a for a in _ARGS if not a.startswith('--')]
try:
    LIMIT = float(_POS[0]) if _POS else 240
    _SKIPNAMES = _POS[1:]
except ValueError:
    LIMIT, _SKIPNAMES = 240, _POS


def main_checkout():
    # 지휘자 프로젝트의 기본 체크아웃(git worktree list 첫 줄). 못 찾으면 이 파일 기준 두 단계 위
    try:
        top = subprocess.run(['git', '-C', HERE, 'worktree', 'list', '--porcelain'], capture_output=True, text=True,
                             encoding='utf8', timeout=10).stdout.split('\n')[0]
        if top.startswith('worktree '):
            return top.split(' ', 1)[1].strip()
    except Exception:
        pass
    return os.path.abspath(os.path.join(HERE, '..', '..'))


MAIN = main_checkout()
# 지휘자 프로젝트에 속한 탭(지휘자 · 알림 · 당번 · 조수)은 모두 건너뛴다. Orca 프로젝트 이름은 보통 폴더 이름이다.
CONDUCTOR_NAMES = {'지휘자', os.path.basename(MAIN)} | set(filter(None, os.environ.get('CONDUCTOR_NAMES', '').split(',')))
SKIP = set(_SKIPNAMES) | CONDUCTOR_NAMES


def out_of_scope(name):
    return bool(SCOPE) and not any(s in (name or '') for s in SCOPE)


STATE = os.path.join(HERE, 'state')
os.umask(0o077)   # 이 도구가 만드는 상태 · 로그 파일은 그 사람만 읽게(600)
os.makedirs(STATE, exist_ok=True)
try:
    os.chmod(STATE, 0o700)   # 앞 판이 755 로 만든 폴더도
except OSError:
    pass
LOG = os.path.join(STATE, 'duty-watch.log')
for _f in os.listdir(STATE):   # 앞 판이 644 로 만든 파일도 600 으로
    try:
        os.chmod(os.path.join(STATE, _f), 0o600)
    except OSError:
        pass
POSTED = os.path.join(STATE, 'duty-posted.txt')
SYNC_LAST = os.path.join(STATE, 'duty-sync-last.txt')    # 혼자 보낸 맞추기 마지막 시각(감시를 다시 걸어도 유지)
SYNC_BASE = os.path.join(STATE, 'duty-sync-base.json')    # 안 합친 기록: 워크트리별 그날 깬 때의 건수
ANOM = os.path.expanduser('~/.claude/hooks/state/token-anomalies.jsonl')
ANOM_OFF = os.path.join(STATE, 'duty-anom-offset.txt')
# 결정 · 확인 깸 미루기: 사용자가 그 탭에서 직접 같이 쓰는 대화의 질문 · 보고는 사용자가 보고 있어 당번을 바로 깨우면 헛깸이 된다
# (작성자 맥 사흘 동안 15번, 모두 끼어들지 않음으로 끝남). 질문 앞 HUMAN_RECENT_MIN 분 안에 사람이 그 탭에 직접 썼으면
# 질문 뒤 HUMAN_WAIT_MIN 분 기다리고, 그때도 답이 없으면 깬다(사용자가 그 탭에 있어도 지휘자가 정할 수 있는 것은 정하게). 0 이면 미루지 않음.
PROMPT_STATE = os.path.join(STATE, 'duty-prompt-seen.json')   # 보통 허용 창: 핸들 → [창 모양 열쇠, 처음 본 시각](감시를 다시 걸어도 2분 시계 유지)
DEFER = os.path.join(STATE, 'duty-defer.json')   # 미룬 질문 열쇠 → 처음 미룬 시각(감시를 다시 걸어도 유지)
HUMAN_RECENT_MIN = 30
HUMAN_WAIT_MIN = 10
CHECK_MIN = 2
# 조용한 줄: 목표 장부 줄에 이 글이 있으면 그 세션의 결정 · 확인으로는 깨우지 않는다. 사용자가 그 탭에서 한 단계씩 같이 보는 대화처럼
#   질문이 다 사용자에게 가는 세션은 미룬 뒤에 깨워도 당번이 기록만 하고 끝나기 때문. 장부 이름 칸 뒤 괄호는 떼고 세션 이름과 맞춘다. 허용 · 오류는 그대로 본다
QUIET_MARK = '당번 안 깨움'
NORESP = re.compile(r'No response requested\.?\s*$')
IDLE_MIN = {'작업': 40, '검토': 40, '기다림': 360}   # 장부 상태별로 읽음인 채 이만큼 쉬면 멈춤으로 본다
REWAKE_H = {'작업': 3, '검토': 3, '기다림': 6}       # 같은 멈춤을 다시 깨우는 간격
SYNC_MIN = 30
LIMIT_SCREEN = re.compile(r"You've hit your [a-z ]*limit|Stop and wait for limit")
PROMPT = re.compile(r'Do you want to (proceed|make this edit|create|allow)|❯ 1\. Yes|Esc to cancel · Tab to amend|(?i:tab to amend · ctrl\+x r)|Would you like to proceed')   # 2.1.345 바닥 줄은 소문자(12-11 14:06 작성자 맥 당번 실화면)
# 신뢰 창 · auto mode 창: 글귀만으로 깨우지 않고 그려진 화면에서 선택지 모양(dialog_kind)을 확인한 뒤에만(대화 글 · 지난 출력의 글귀로 헛깨지 않게)
# 허용 창은 당번이 누르지 않는다(docs/duty.md 3절): 사용자가 막 그 탭에 썼으면 결정처럼 미룬다(hold_prompt, 직접 누르는 중일 수 있음)
SPECIAL = re.compile(r'(?i:is this a project you created or one you trust)|Yes, I trust this folder|Make auto mode your default|set auto mode as my default'
                     r'|Switch to bypass permissions|Auto mode can learn your environment|Use bypass permissions for|Always start in bypass permissions'
                     r'|Teach auto mode about your environment')
ASK = re.compile(r'[가-힣]까요\s*\??\s*(\(|$)|[가-힣]까요\s*\?|괜찮을까요|어떻게 할지|어느 것으로|의견(을|이)? ?(주|필요)|알려 주시면|정해 주세요|골라 주세요|결정(이|을)? ?(필요|해 주)|승인(이|을)? ?(필요|해 주)'
                 r'|허락(이|을)? ?(필요|해 주)|진행해도 될|예 · 아니오|예/아니오|\[결정 요청\]|선택해 주세요|어느 쪽으로')
ERR = re.compile(r'API Error|Request timed out|overloaded_error|Internal server error')
LIMITED = re.compile(r'usage limit|limit reached|resets? at|한도')
def shared_projects():
    # projects.txt 에서 shared 로 적힌 프로젝트(팀 공용 저장소)는 맞추기에서 뺀다(rules-check.sh 와 같음)
    out = []
    try:
        for line in open(os.path.join(HERE, 'projects.txt'), encoding='utf8'):
            p = line.split('#', 1)[0].split()
            if len(p) >= 2 and p[1] == 'shared':
                out.append(p[0])
    except Exception:
        pass
    return tuple(out)


SHARED = shared_projects()
RESEARCH = ('research:',)  # 리서치 주제 워크트리는 주제 세션이 일을 시작할 때 스스로 main 을 받는다(리서치 CLAUDE.md). 맞추기 넛지로 깨우지 않는다


def run(*a):
    try:
        return subprocess.run([O, *a], capture_output=True, text=True, encoding='utf8', errors='replace',
                              timeout=30).stdout
    except Exception:
        return ''


def js(*a):
    try:
        d = json.loads(run(*a, '--json'))
        return d.get('result', d)
    except Exception:
        return {}


INPUT_TAIL = ('⏵⏵', '⏸', 'bypass permissions on', 'shift+tab to cycle', '? for shortcuts')


def at_input(lines):
    # 그려진 화면 끝이 입력 칸이면 창이 떠 있지 않다: 창은 입력 칸을 가린다. 화면 위쪽의 대화 글 · diff 본문 · 지시 글 속 「❯ 1. Yes」 같은
    # 글귀로 깨지 않게(12-11 작성자 맥 헛깸). 맨 아래 3줄에 창 바닥 줄 표시(to confirm · Esc to · to navigate · 2.1.345 소문자 esc to cancel 등,
    # FOOTER)가 있으면 창이다(모드 전환 창 바닥 줄에도 「shift+tab to cycle」가 있음). 그 밖에 입력 칸으로 보는 것:
    #   (1) 맨 아래 3줄에 입력 칸 꼬리(⏵⏵ · ⏸ · bypass permissions on · shift+tab to cycle · ? for shortcuts)
    #   (2) 끝 14줄을 아래에서 위로 올라가며 처음 만나는 ❯ · > 줄이 빈 입력 줄 · 슬래시 명령(/…), 또는 번호 줄이 아니고 그 아래에 창 바닥 줄
    #       표시 없이 입력 칸 꼬리가 있음(모드 줄 아래에 /rc · 백그라운드 작업 · 업데이트 알림 줄이 더 붙은 실측 쉬는 화면, 입력 칸의 초안 글).
    #       창의 ❯ 는 선택지 줄(❯ 1. Yes · ❯ Yes, set auto mode …)에 있고 그 아래는 다른 선택지 · 바닥 줄이라 입력 칸으로 보지 않는다
    #       (모드 전환 창 바닥 줄이 테두리 · 꺾임으로 넷째 줄 위로 밀려도, 키트 작업 끝 검토 둘째 바퀴). 들여쓴 > 줄(꺾인 선택지 둘째 줄)은 입력 줄이 아니다.
    #       계정 전환 도구의 dialog_up 과 같은 규칙이다
    # 모드 전환 창의 「Use bypass permissions for …」 줄과 겹치지 않게 꼬리는 「… on」 으로만 본다.
    # 윈도우는 줄 끝 \r · 입력 줄 > · 선택 줄 > 1. 로 와도 같게 본다(strip)
    raw = [x.rstrip() for x in lines or [] if isinstance(x, str) and x.strip()][-14:]
    rows = [x.strip().strip('│┃').strip() for x in raw]
    if any(FOOTER.search(x) for x in rows[-3:]):
        return False
    if any(k in x for x in rows[-3:] for k in INPUT_TAIL):
        return True
    for i in range(len(rows) - 1, -1, -1):
        x, r = rows[i], raw[i].lstrip()[1:] if raw[i].lstrip()[:1] in ('│', '┃') else raw[i]
        if not (x.startswith('❯') or (x.startswith('>') and len(r) - len(r.lstrip()) <= 3)):
            continue
        y = x[1:].lstrip()
        if re.match(r'\d+\.', y):
            return False
        if y == '' or y.startswith('/'):
            return True
        if any(FOOTER.search(b) for b in rows[i + 1:]):
            return False
        return any(k in b for b in rows[i + 1:] for k in INPUT_TAIL)
    return False

def screen(h):
    j = js('terminal', 'read', '--terminal', h)

    def find(o):
        if isinstance(o, dict):
            for v in o.values():
                if isinstance(v, list) and v and all(isinstance(x, str) for x in v):
                    return v
                x = find(v)
                if x:
                    return x
        return None
    return find(j) or []


# 폴더 신뢰 창. 좁은 탭에서는 긴 질문 글귀가 두 줄로 갈리므로 짧은 선택지 글귀로 알아본다
TRUST = re.compile(r'Yes, I trust this folder')
TRUST_NO = re.compile(r'No, exit')
TRUST_FAIL = re.compile(r"isn't trusted|not trusted")


def screen_now(h):
    # --screen: 지금 그려진 화면. 기본 읽기(stream)는 다시 그린 줄이 겹쳐 ❯ 위치를 믿을 수 없다(orca terminal read --help).
    # 읽기 실패 · 그려진 화면이 아님(screen-unavailable)이면 None. 그때는 아무것도 보내지 않는다
    try:
        d = json.loads(run('terminal', 'read', '--terminal', h, '--screen', '--json'))
        t = (d.get('result') or d).get('terminal') or {}
        if t.get('source') != 'screen':
            return None
        return [x for x in t.get('tail') or [] if isinstance(x, str)]
    except Exception:
        return None


# 신뢰 창 다음에 뜨는 "auto mode 를 기본 권한 모드로" 창(작성자 맥 실제 시험). Yes 가 미리 골라져 있어 Enter 하나면 사용자의
# 기본 권한 설정이 바뀐다. 바꾸는 것은 사용자 몫이라 아니오 줄만 고른다
AUTO = re.compile(r'set auto mode as my default')
AUTO_NO = re.compile(r'No, keep ')
AUTO_WAIT = 10   # 신뢰 창 예 뒤 auto mode 창을 기다리는 초
# 권한 모드 전환 창(Claude Code 2.1.332, 한 창에 제목 두 갈래): "Switch to bypass permissions?" 또는 설정 소개 판 "Auto mode can learn your environment: set it up?".
#   선택지는 번호 없이 (설정) · 다른 모드로 바꾸기 · "Stay in <지금 모드>"(기본 줄, Esc 와 같은 아니오) · "Use bypass permissions for ..." · ("Always start in bypass permissions ...").
#   bypass 제목 창은 도구가 예 · 아니오 다 보내지 않는다(권한 확인을 끄는 줄이 기본 줄 바로 아래라 화살표 하나로 바뀜): 알림판 할 일로(사람이 그 탭에서 고름).
#   설정 소개 창은 auto mode 창처럼 Stay in 줄만 고르고, 그 줄을 못 찾거나 bypass 제목이 같이 보이면 아무것도 안 보낸다
BYPASS = re.compile(r'Switch to bypass permissions\?')
SETUP = re.compile(r'Auto mode can learn your environment')
# auto mode 학습 창: 세션 기록 · 셸 기록 · 다른 저장소를 읽어 auto mode 를 맞추는 창(떠 있으면 그 탭이 멈춤). 켜지 않고, 2분 뒤 깨워 알림판 할 일로
TEACH = re.compile(r'Teach auto mode about your environment')
MODE_BYPASS = re.compile(r'Use bypass permissions for|Always start in bypass permissions')
MODE_STAY = re.compile(r'Stay in \S')
# 창 두 가지: (이름, 선택지 갑, 선택지 을, 고를 것). 갑 · 을 두 줄이 두 줄 안에 붙어 있고 ❯ 가 그 둘 중 하나에 있어야 창으로 본다
# (대화 글에 같은 글귀가 있거나 입력 줄 ❯ 가 보여도 창으로 잡지 않음)
DIALOGS = (('신뢰', TRUST_NO, TRUST, TRUST), ('auto', AUTO, AUTO_NO, AUTO_NO), ('모드', MODE_BYPASS, MODE_STAY, MODE_STAY))


def opt_rows(lines, target):
    # (❯ 줄, 고를 줄) 번호. target 이 든 창의 두 선택지 줄 가운데 ❯ 가 있는 줄. 창 모양이 아니면 (None, None)
    for _, a_re, b_re, t_re in DIALOGS:
        if t_re is not target:
            continue
        for b in range(len(lines) - 1, -1, -1):
            if not b_re.search(lines[b]):
                continue
            pair = [a for a in range(max(0, b - 2), min(len(lines), b + 3)) if a != b and a_re.search(lines[a])]
            if not pair:
                continue
            a = min(pair, key=lambda r: (abs(r - b), r))
            opts = sorted({a, b})
            y = b if t_re is b_re else a
            cur = [k for k in opts if '❯' in lines[k]]
            return (cur[0] if len(cur) == 1 else None), y
    return None, None


# 누르기 전 좁힘(보안검토): 창이 화면 맨 아래(아래로는 바닥 줄 · 테두리만)이고, 위에 창 머리가 있고, 세션 출력 표시가 없어야 한다.
#   오래 돈 세션이 찍은 글(웹 · 파일에서 온 가짜 창 글)은 그 아래에 입력 칸이 그려져 맨 아래가 아니게 된다
# 2.1.345 권한 창 바닥 줄은 소문자 「tab to amend · ctrl+x r to report unwanted prompt · esc to cancel」(12-11 14:06 작성자 맥 당번 실화면, 60자가 넘어
#   바닥 줄로 안 보면 --deny 가 「No 줄 아래 다른 글」로 보고 거절을 못 함). 「esc to interrupt」(세션이 일하는 중)는 바닥 줄이 아니라 소문자는 cancel · amend 만
FOOTER = re.compile(r'to confirm|Esc to |again to exit|to select|to navigate|(?i:esc to cancel|tab to amend)')
BORDER = re.compile(r'^[\s│┃|╭╮╰╯─━┌┐└┘╔╗╚╝═║]*$')
# 입력 칸 · 창 아래 테두리에 세션 이름이 박힌 줄(「──── 작업 세션 - main 2 ─」, 실화면은 약 100자). 글이 길어도 테두리로 본다
#   (60자 넘는 줄을 「No 줄 아래 다른 글」로 보면 실화면에서 거절을 못 함, 12-21 원본 438d1e9 고침)
NAME_RULE = re.compile(r'^\s*[─━]{3,}\s.*\S\s[─━]+\s*$')
# Claude Code 2.1.353 신뢰 창은 머리 「Accessing workspace」가 없고 질문이 소문자 「Quick safety check: is this a project …」(12-21 실행 파일 대조)
HEAD = {TRUST: re.compile(r'Accessing workspace|(?i:is this a project you created or one you trust)'),
        AUTO_NO: re.compile(r'Make auto mode|auto mode your default|default permission mode'),
        MODE_STAY: SETUP}
SESSION_MARK = re.compile(r'⏺|⎿|esc to interrupt', re.I)
# 신뢰 창이 그 폴더 설정을 경고하는 줄(Claude Code 2.1.332 TrustDialog: 훅, 미리 허용한 도구, 작업 폴더 더함, 헤더 만드는 명령,
#   밖 파일 가져옴). 하나라도 보이면 누르지 않는다. ls -A 로 본 뒤 Enter 를 누르기 전에 파일이 생기는 틈도 닫는다(보안검토).
#   창 머리 · 선택지는 소문자 this folder 라 대문자로 시작하는 경고 줄만 걸린다
TRUST_WARN = re.compile(r'\bThis (folder|project)\b|These will apply|without asking|External imports|imports files|headersHelper|apiKeyHelper|MCP')
TRUST_WINDOW = 120   # --opened 로 적은 뒤 --trust 를 받는 초
OPENED = os.path.join(STATE, 'opened-tabs.json')


def opt_rows_strict(lines, target):
    c, y = opt_rows(lines, target)
    if y is None:
        return None, None
    rows = [k for k in range(len(lines)) if any(r.search(lines[k]) for _, a, b, t in DIALOGS if t is target for r in (a, b))]
    k = len(lines) - 1
    while k >= 0 and (BORDER.match(lines[k]) or FOOTER.search(lines[k])):
        k -= 1
    near = [r for r in rows if r >= k - 1]
    if k < 0 or k not in near or len(near) < 2:
        return None, None
    if any(SESSION_MARK.search(x) for x in lines):
        return None, None
    if not any(HEAD[target].search(x) for x in lines[:min(near)]):
        return None, None
    if target is TRUST and any(TRUST_WARN.search(x) for x in lines):
        return None, None
    if target is MODE_STAY and any(BYPASS.search(x) for x in lines):   # bypass 제목 창은 어떤 줄도 고르지 않음
        return None, None
    return c, y


def opened_record(text):
    # orca terminal create --json 출력에서 핸들을 찾아 적는다(하루 지난 줄은 지움). 적은 핸들 목록을 돌려준다
    try:
        d = json.loads(text)
    except Exception:
        return []
    hs = []

    def walk(o):
        if isinstance(o, dict):
            for k, v in o.items():
                if k == 'handle' and isinstance(v, str) and v.startswith('term_'):
                    hs.append(v)
                else:
                    walk(v)
        elif isinstance(o, list):
            for v in o:
                walk(v)
    walk(d)
    if not hs:
        return []
    now = time.time()
    try:
        cur = json.load(open(OPENED, encoding='utf-8'))
    except Exception:
        cur = {}
    cur = {h: t for h, t in cur.items() if isinstance(t, (int, float)) and now - t < 86400}
    for h in hs:
        cur[h] = now
    fd = os.open(OPENED, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
    with os.fdopen(fd, 'w', encoding='utf-8') as f:
        json.dump(cur, f)
    try:
        os.chmod(OPENED, 0o600)   # 이미 있던 파일은 os.open 의 모드가 먹지 않음
    except OSError:
        pass
    return hs


def opened_recently(h):
    try:
        t = json.load(open(OPENED, encoding='utf-8')).get(h)
    except Exception:
        return False
    return isinstance(t, (int, float)) and 0 <= time.time() - t <= TRUST_WINDOW


def dialog_kind(lines):
    # 그려진 화면에 신뢰 창 · auto mode 창 모양(두 선택지가 붙고 ❯ 가 그 둘 중 하나)이 있으면 그 이름.
    # ❯ 까지 봐야 문서 글이 접혀 두 글귀가 붙어 보이는 화면을 창으로 잡지 않는다
    # 모드 창은 제목으로 가른다: 설정 소개 제목만 보이면 'auto 설정', 그 밖(bypass 제목 · 제목 못 찾음 · 둘 다)은 '모드 전환'(누르지 않음)
    for name, _, _, t_re in DIALOGS:
        if lines and None not in opt_rows(lines, t_re):
            if name == '모드':
                return 'auto 설정' if any(SETUP.search(x) for x in lines) and not any(BYPASS.search(x) for x in lines) else '모드 전환'
            return name
    return None


def pick(h, target, tries=4, wait=6):
    # ❯ 를 target 줄로 옮겨 Enter. 목록은 끝에서 처음으로 돌아가므로 화살표는 한 번에 하나만 보내고,
    # ❯ 가 움직인 것을 본 뒤에야 다음을 보낸다. Enter 는 ❯ 가 target 에 있는 화면을 0.8초 간격으로 두 번 같게 읽었을 때만.
    # 돌려줌: ('보냄', Enter 4초 뒤 화면 또는 None) 또는 (보내지 않은 까닭, None). 까닭에는 이미 보낸 화살표 수를 붙인다
    sent = 0

    def why(x):
        return x + ('(아무것도 안 보냄)' if not sent else f'(화살표 {sent}번 보냄, Enter 안 보냄)')
    for _ in range(tries + 1):
        lines = screen_now(h)
        if lines is None:
            return why('화면 못 읽음'), None
        c, y = opt_rows_strict(lines, target)
        if y is None:
            return why('고를 줄 없음'), None
        if c is None:
            return why('❯ 줄을 하나로 못 찾음'), None
        if c == y:
            time.sleep(0.8)
            again = screen_now(h)
            if again is None or opt_rows_strict(again, target) != (c, y):
                continue
            run('terminal', 'send', '--terminal', h, '--text', '\r')
            time.sleep(4)
            return '보냄', screen_now(h)
        run('terminal', 'send', '--terminal', h, '--text', '\x1b[B' if y > c else '\x1b[A')
        sent += 1
        t0 = time.time()
        while time.time() - t0 < wait:   # ❯ 가 움직일 때까지 읽기만
            time.sleep(0.5)
            now = screen_now(h)
            if now is None or opt_rows_strict(now, target)[0] != c:
                break
        else:
            return why('화살표 뒤 ❯ 가 안 움직임'), None
    return why('❯ 가 고를 줄에 오지 않음'), None


MODE_NOPRESS = '권한 모드 전환 창(bypass 로 바꾸는 창): 도구는 누르지 않음(예 · 아니오 다 안 보냄, 알림판 할 일로)'


def decline_auto(h):
    # auto mode 창이면 No, keep · auto 설정 소개 창이면 Stay in 줄을 고른다. bypass 로 바꾸는 창은 아무것도 안 보낸다. 창이 없으면 None
    lines = screen_now(h)
    if lines is None:
        return None
    if any(BYPASS.search(x) for x in lines) or (any(MODE_BYPASS.search(x) for x in lines) and not any(SETUP.search(x) or AUTO.search(x) for x in lines)):
        return MODE_NOPRESS
    for title, target, label in ((AUTO, AUTO_NO, 'auto mode'), (SETUP, MODE_STAY, 'auto 설정')):
        if not any(title.search(x) for x in lines):
            continue
        if opt_rows_strict(lines, target)[1] is None:
            return f'{label} 창 남음(아니오 줄 못 찾음, 아무것도 안 보냄)'
        r, after = pick(h, target)
        if r != '보냄':
            return f'{label} 창 남음 · ' + r
        if after is None:
            return f'{label} 아니오 보냄, 뒤 화면 못 읽음(확인 못 함)'
        return f'{label} 창 남음(Enter 뒤에도)' if opt_rows_strict(after, target)[1] is not None else f'{label} 아니오 고름'
    return None


def trust_yes(h):
    # 폴더 신뢰 창에서 예를 고르고, 이어서 auto mode 창이 뜨면 아니오를 고른다. 신뢰 창 없이 auto mode 창만 남은 탭도 아니오.
    # 누를지는 당번이 먼저 정한다(지휘자가 만든 폴더이고 ls -A 로 우리 파일뿐일 때, docs/conductor.md).
    # Claude Code 2.1.331 무렵부터 번호 없이 "No, exit" 가 위 · "Yes, I trust this folder" 가 아래이고 숫자 키가 먹지 않는다
    # ("1" 을 보내면 "folder isn't trusted" 로 꺼짐, 작성자 맥에서 새 탭이 꺼짐).
    if not opened_recently(h):   # 신뢰 「예」만 막는다. auto mode 「아니오」는 어느 탭이든 고름(계정 전환으로 다시 연 탭 등)
        return decline_auto(h) or f'지휘자가 --opened 로 적은 지 {TRUST_WINDOW}초 안의 탭이 아님(아무것도 안 보냄)'
    lines = screen_now(h)
    if lines is None:
        return '화면 못 읽음(아무것도 안 보냄)'
    if opt_rows(lines, TRUST)[1] is not None and any(TRUST_WARN.search(x) for x in lines):
        return '창에 이 폴더 설정 경고(훅 · 미리 허용 · 폴더 더함 · 헤더 명령 · 밖 파일)가 보임(아무것도 안 보냄)'
    if opt_rows_strict(lines, TRUST)[1] is None:
        return decline_auto(h) or '신뢰 창 없음(아무것도 안 보냄)'
    r, after = pick(h, TRUST)
    if r != '보냄':
        return r.replace('고를 줄', 'Yes 줄')
    if after is None:
        return 'Enter 보냄, 뒤 화면 못 읽음(확인 못 함)'
    if any(TRUST_FAIL.search(x) for x in after):
        return '실패: 폴더를 믿지 않음으로 꺼짐'
    if opt_rows_strict(after, TRUST)[1] is not None:
        return '신뢰 창이 Enter 뒤에도 남음'
    t0 = time.time()
    while True:
        a = decline_auto(h)
        if a:
            return '예 고름 · ' + a
        if time.time() - t0 >= AUTO_WAIT:
            return '예 고름'
        time.sleep(1)


# 허용 창 거절(--deny, 12-10): 당번은 「예」를 누르지 않고, 2분 넘게 남은 허용 창은 Esc 하나로 거절해 그 탭이 멈춰 있지 않게 한다.
#   허용 창에서 Esc 는 늘 아니오(아니오 줄 끝 "(esc)")라 화면 글이 무엇이든 예가 될 수 없다. 번호는 보내지 않는다:
#   Claude Code 2.1.341 세 줄 창은 2 가 "Yes, and don't ask again" · "Yes, allow all edits" 라 예 + 규칙 저장이 된다.
#   신뢰 창(Esc 가 "No, exit" 라 Claude 가 꺼짐) · auto mode 창 · 권한 모드 전환 창에는 Esc 도 보내지 않는다.
#   감시가 깨운 그 창에만 보낸다: 깨울 때 적은 열쇠(occ_key, 창 모양 + 처음 본 시각)를 받아, 감시 기록 · 지금 화면의 창 모양이 같을 때만
#   (그새 사람이 누르고 다른 창이 떴거나 창이 닫혔다 다시 떴으면 안 보냄).
#   보내는 때(오래 돈 세션이 찍은 가짜 창 글에 헛보내지 않게): 화면 끝 18줄에 번호 붙은 선택지(1. 부터)가 있고 ❯ 가 그중 하나에만 있으며,
#   1. 줄 바로 위 네 줄 안에 창 머리(Do you want to … / Would you like to proceed)가 있고, 마지막 선택지가 No 줄(No, exit 는 뺌)이며
#   그 아래로는 바닥 줄 · 테두리 · 세션 이름이 박힌 테두리 · 이어진 짧은 줄 둘까지만(입력 칸 ❯ · > · "? for shortcuts" · 세션 출력 표시가 없음)일 때.
#   감시도 이 모양으로 허용 창을 가른다(diff 본문 · 지시 글 속 「❯ 1. Yes」는 이 모양이 아님)
# 선택 표시는 ❯, 윈도우는 「> 1.」로도 온다(at_input · 계정 전환 도구 dialog_up 과 같음). 입력 칸의 > 와는 번호로 가른다
DENY_OPT = re.compile(r'^[\s│┃|]*([❯>]\s*)?(\d+)\.\s+\S')
DENY_NO = re.compile(r'^[\s│┃|]*(?:[❯>]\s*)?\d+\.\s+No\b')
PROMPT_HEAD = re.compile(r'Do you want to (proceed|make this edit|create|allow)|Would you like to proceed')
INPUT_MARK = re.compile(r'❯|^[\s│┃|]*>(\s|$)|\? for shortcuts')
DENY_WAIT = 3   # Esc 뒤 창이 사라졌는지 다시 읽기까지 초
# 훅이 표시한 창(「↑ 39 more lines · flagged by a hook」): 훅이 사람 확인을 걸어 둔 명령이라 Esc 없이 알림판 할 일로.
#   사용자가 거절하라고 했을 때만 --hook-ok 로 보낸다(12-21 원본 438d1e9, 원본의 작성자 규칙 번호 글귀는 뺌)
HOOK_FLAG = re.compile(r'flagged by a hook')
# 「⚠ Claude Code will automatically block this request in 1:39」: 스스로 막히는 창이라 기다리고 기록만(docs/duty.md 3절)
AUTO_BLOCK = re.compile(r'automatically block this request in')
# 계정 복사 확인 창(Claude Code 2.1.340~): 창1 「This session belongs to another account」(기본 Exit · Change login ·
#   Copy to … and continue), 창2 「Copy this session to …?」(Continue / 기본 Go Back). 고르는 것이 대화 기록을 다른 계정으로 넘기는
#   동의라 사용자 몫이다. 감시 · 당번은 어떤 키도 보내지 않고(Esc 도 안 보냄: 창1 기본값이 Exit) 알림판에 한 줄.
#   판정은 계정 전환 도구 gate_state 와 같다: 맨 아래가 선택 창일 때만(대화에 이 문구가 글로 남은 탭은 맨 아래가 입력 칸이라 아님)
ACCT1, ACCT2 = 'belongs to another account', 'Copy this session to'
ACCT = re.compile(ACCT1 + '|' + ACCT2)
ACCT_OPT = ('Exit Claude Code', 'Change login', 'Copy to', 'Continue', 'Go Back')


def _flat(lines):
    # 좁은 탭에서 꺾인 줄을 이어 붙인 글(창 문구 · 긴 계정 이름이 두 줄로 갈림)
    return ' '.join(' '.join(x.strip().strip('│┃').split()) for x in lines)


def acct_gate(lines):
    # 계정 복사 확인 창: 0 없음, 1 창1(belongs to another account), 2 창2(Copy this session to)
    tail = [x for x in lines or [] if isinstance(x, str) and x.strip()][-14:]
    s = _flat(tail)
    if ACCT1 not in s and ACCT2 not in s:
        return 0
    if any('Enter to confirm' in x for x in tail[-3:]):
        return 2 if ACCT2 in s else 1
    if any(k in x for x in tail[-3:] for k in INPUT_TAIL):
        return 0
    raw = [x.rstrip() for x in tail]
    rows = [x.strip().strip('│┃').strip() for x in tail]

    def picked(j):   # 고른 줄: ❯, 윈도우는 > 로 올 수 있다(들여쓴 > 줄은 꺾인 선택지 둘째 줄이라 아님, at_input 과 같은 규칙. 키트 작업 끝 검토 12-21)
        r = raw[j].lstrip()[1:] if raw[j].lstrip()[:1] in ('│', '┃') else raw[j]
        return rows[j].startswith('❯') or (rows[j].startswith('>') and len(r) - len(r.lstrip()) <= 3)
    i = next((j for j in range(len(rows) - 1, -1, -1) if picked(j)), None)
    if i is None or rows[i][1:].lstrip().startswith('/') or not any(k in rows[i] for k in ACCT_OPT):   # ❯ /… · > /… 는 슬래시 목록에서 고른 줄
        return 0
    if any(x == '>' or x.startswith('> ') for x in rows[i + 1:]):   # 고른 줄 아래 입력 줄: 대화에 남은 창 글
        return 0
    return 2 if ACCT2 in s else 1


def drop_monitor(lines):
    # Monitor 알림(「⏺ Monitor event: [A] Do you want to proceed? …」)은 다른 화면을 옮긴 글이라 뺀다(12-10 이 줄로 헛깸이 되풀이됨).
    # 길어서 꺾인 뒷줄도 빈 줄 · 테두리 · 다음 ⏺ 줄 앞까지(넷까지) 같이 뺀다
    out, skip = [], 0
    for x in lines:
        if 'Monitor event:' in x:
            skip = 4
            continue
        if skip and (not x.strip() or BORDER.match(x) or '⏺' in x):
            skip = 0
        if skip:
            skip -= 1
            continue
        out.append(x)
    return out


def prompt_tail(lines):
    # 허용 창을 찾는 화면 끝: Monitor 알림을 빼고 끝 빈 줄을 뗀 뒤 18줄(새 탭 · /clear 뒤 아래쪽 빈 줄에 창이 밀려나지 않게)
    body = drop_monitor([x for x in lines or [] if isinstance(x, str)])
    while body and not body[-1].strip():
        body.pop()
    return body[-18:]


def prompt_shape(h, tail):
    # 창 모양 열쇠: 핸들 + 창 덩어리(마지막 세션 출력 줄(⏺ · ⎿ · esc to interrupt) 아래부터 끝까지).
    # 명령 · 설명 · diff 가 들어 다른 명령의 창은 다른 열쇠가 되고, 위쪽 진행 줄(⎿ +N more tool uses)이 바뀌어도 같은 창은 같은 열쇠.
    # 「automatically block this request in 1:52」 남은 시각은 # 로(1분마다 새 창으로 보지 않게)
    k = max((i for i, x in enumerate(tail) if SESSION_MARK.search(x)), default=-1)
    body = re.sub(r'(automatically block this request in )\d+:\d+', r'\1#', ''.join(x.strip(' │┃|\r') for x in tail[k + 1:]))
    return hashlib.sha1((h + '|' + body).encode('utf8')).hexdigest()[:16]


def occ_key(rec):
    # 뜬 창 한 번의 열쇠(알림판 열쇠 · --deny 열쇠): 창 모양 + 처음 본 시각. 같은 창이 닫혔다 다시 뜨면 새 열쇠라 다시 깬다
    return hashlib.sha1(('%s|%d' % (rec[0], int(rec[1]))).encode('utf8')).hexdigest()[:16]


def prompt_seen():
    try:
        d = json.load(open(PROMPT_STATE, encoding='utf8'))
        return {h: r for h, r in d.items() if isinstance(r, list) and len(r) == 2}
    except Exception:
        return {}


def save_prompt_seen(d):
    try:
        with open(PROMPT_STATE, 'w', encoding='utf8') as f:
            json.dump(d, f)
    except Exception:
        pass


def deny_row(lines):
    # 거절할 허용 창 모양이면 No 줄의 글(끝 18줄 안), 아니면 None
    if not lines:
        return None
    tail = prompt_tail(lines)
    if dialog_kind(lines) or any(SPECIAL.search(x) for x in tail):
        return None
    n = max((k for k, x in enumerate(tail) if DENY_NO.search(x)), default=None)
    if n is None or re.search(r'\bNo,\s*exit\b', tail[n]):
        return None
    extra = 0
    for x in tail[n + 1:]:
        if BORDER.match(x) or NAME_RULE.match(x) or FOOTER.search(x):
            continue
        if INPUT_MARK.search(x) or SESSION_MARK.search(x) or DENY_OPT.search(x) or len(x.strip(' │┃|\r')) > 60:
            return None
        extra += 1
    if extra > 2:
        return None
    num = {k: DENY_OPT.search(tail[k]) for k in range(n + 1)}
    first = max((k for k, m in num.items() if m and m.group(2) == '1'), default=None)
    if first is None:
        return None
    cur = [k for k in range(first, n + 1) if '❯' in tail[k] or (num[k] and num[k].group(1))]
    if len(cur) != 1 or not (num[cur[0]] and num[cur[0]].group(1)):   # 선택 표시(❯ · >)는 선택지 줄 머리 하나에만
        return None
    if not any(PROMPT_HEAD.search(x) for x in tail[max(0, first - 4):first]):   # 창 머리가 1. 줄 바로 위에
        # 머리 줄과 선택지 사이에 상자가 낀 창: 세션 출력 줄 아래 여덟 줄 안, 상자(│) 밖에 「…?」로 끝나는 머리 줄
        # (Artifact 읽기 창 「"…" was made by someone else. Let Claude read it?」, 12-21 원본 실화면)
        above = tail[max(0, first - 8):first]
        k = max((i for i, x in enumerate(above) if SESSION_MARK.search(x)), default=-1)
        if not any(re.search(r'\?\s*$', x) and not x.lstrip().startswith(('│', '┃', '|')) for x in above[k + 1:]):
            return None
    return tail[n].strip(' │┃|\r')


def deny_prompt(h, key=None, hook_ok=False):
    # 감시가 깨운 그 허용 창이면 Esc 하나를 보내 거절한다. 돌려줌: 한 줄 결과(보냈는지 · 왜 안 보냈는지)
    if not key:
        return '열쇠를 주세요: --deny <핸들> <열쇠>(감시 알림에 적힌 그대로, 아무것도 안 보냄)'
    try:
        st = screen(h)
    except Exception:
        st = None
    if not st:
        return '화면 못 읽음(아무것도 안 보냄)'
    rec = prompt_seen().get(h)
    if not rec or occ_key(rec) != key:
        return '깨운 그 창이 아님(감시 기록과 다름: 닫혔다 다시 떴거나 다른 창, 아무것도 안 보냄)'
    if prompt_shape(h, prompt_tail(st)) != rec[0]:
        return '깨운 그 창이 아님(바뀌었거나 닫힘, 아무것도 안 보냄)'
    lines = screen_now(h)
    if lines is None:
        return '화면 못 읽음(아무것도 안 보냄)'
    kind = dialog_kind(lines)
    pt = prompt_tail(lines)
    if kind or any(SPECIAL.search(x) for x in pt):
        return f'{kind or "신뢰 · auto mode · 권한 모드"} 창이라 Esc 도 안 보냄(알림판 할 일로)'
    if acct_gate(lines):
        return '계정 복사 창이라 아무것도 안 보냄(사용자 몫, 알림판 한 줄)'
    if any(AUTO_BLOCK.search(x) for x in pt):
        return '스스로 막히는 창(남은 시각 표시)이라 안 보냄(기다리고 기록만)'
    if not hook_ok and any(HOOK_FLAG.search(x) for x in pt):
        return '훅이 표시한 창이라 안 보냄(알림판 할 일로, 사용자가 거절하라고 하면 --hook-ok)'
    row = deny_row(lines)
    if row is None:
        return '거절할 허용 창 모양이 아님(아무것도 안 보냄)'
    run('terminal', 'send', '--terminal', h, '--text', '\x1b')
    time.sleep(DENY_WAIT)
    after = screen_now(h)
    if after is not None and deny_row(after) == row:
        return '창 남음(Esc 뒤에도, 알림판 할 일로)'
    # Esc 가 간 창의 시계를 지운다: 감시가 한 바퀴 돌기 전에 같은 명령의 창이 다시 뜨면 옛 처음 본 시각(= 이미 올린 열쇠)을 이어 써
    # 다시 깨지 않는다(같은 창은 모양이 같음). 뒤 화면을 못 읽었을 때도 지운다: 창이 남았으면 2분 뒤 한 번 더 깰 뿐이라 덜 위험
    d = prompt_seen()
    if d.pop(h, None) is not None:
        save_prompt_seen(d)
    return 'Esc 보냄, 뒤 화면 못 읽음(확인 못 함)' if after is None else '거절함(Esc)'


def done(a):
    # 턴을 마치고 사용자 차례인가(sessions.sh label() 에서 셸 일 판정만 뺀 것)
    if a.get('state') in ('blocked', 'waiting'):
        return False
    main = a.get('mainAgent') or {}
    if a.get('state') == 'working':
        if main.get('state') != 'done' and (a.get('workingMode') or main.get('workingMode')) != 'monitoring':
            return False
        if a.get('subagentObservation') == 'live' and any((s or {}).get('state') == 'working' for s in a.get('subagents') or []):
            return False
        if (a.get('programStatus') or {}).get('state') == 'working' and (a.get('workingMode') or main.get('workingMode')) != 'monitoring':
            return False
    return True


# 계정 복사 창은 그 탭이 Orca 알림에 바로 뜨게 한다(사용자가 그 탭에서 직접 골라야 하는 창이라, 몇 곳이라고 글로 알리면 어느 탭인지 찾아가야 한다).
#   모든 탭(건너뛸 이름 · --scope 밖 포함)에서 보고, 같은 창에 한 번만 울리는 것은 orca_bell 이 맡는다
def acct_bell(t):
    try:
        return orca_bell.notify(t.get('handle'), t.get('recordedPaneKey') or '%s:%s' % (t.get('tabId'), t.get('leafId')), t.get('worktreePath'))
    except Exception:
        return False   # 못 띄우면 글로 알리는 길로


def agents():
    out, seen = [], orca_bell.read_before_bell()   # Orca 알림에 띄우느라 켜진 「읽지 않음」은 읽음으로 본다
    for w in (js('worktree', 'ps').get('worktrees') or []):
        if w.get('isArchived'):
            continue
        for a in w.get('agents') or []:
            repo = w.get('repo') or '?'
            name = f"{repo} - {w.get('displayName') or '?'}"
            if repo in CONDUCTOR_NAMES:
                name = '지휘자'
            msg = str(a.get('lastAssistantMessage') or '')
            out.append({'name': name, 'path': w.get('path'), 'a': a, 'msg': msg,
                        'unread': bool(w.get('unread')) and orca_bell.msg_key(a) not in seen.get(w.get('path'), ()),
                        'key': hashlib.sha1((name + msg).encode()).hexdigest(),
                        'when': w.get('lastOutputAt') or w.get('lastActivityAt') or 0})
    return out


# 결과를 기다리는 뒤 작업이 있으면 끝나서 세션이 스스로 깨므로 확인으로 깨우지 않는다(sessions.sh 와 같은 판정).
# 추적기(orca-monitor)가 없는 컴퓨터에서는 뒤 작업을 0 으로 본다.
TRACKER = os.path.expanduser("~/Agents/orca-monitor/bin/OrcaMonitorCli.exe" if os.name == "nt"   # 윈도우는 창 없는 명령
                             else "~/Agents/orca-monitor/state/OrcaMonitor.app/Contents/MacOS/OrcaMonitor")
_transcripts = None
_transcripts_at = 0


def status_db():
    app = os.environ.get('APPDATA') or ''
    for p in (os.path.join(H, 'Library', 'Application Support', 'orca', 'agent-hooks', 'last-status.db'),
              os.path.join(app, 'orca', 'agent-hooks', 'last-status.db') if app else '',
              os.path.join(H, '.config', 'orca', 'agent-hooks', 'last-status.db')):
        if p and os.path.exists(p):
            return p
    return ''


def transcripts(refresh=False):
    # Orca 훅 기록(last-status.db)에서 패널 → 대화 기록 경로. 읽기 전용. 없으면 빈 표.
    global _transcripts, _transcripts_at
    if _transcripts is None or refresh:
        new = {}
        db = status_db()
        try:
            if not db:
                raise OSError('no db')
            import sqlite3
            con = sqlite3.connect(f"file:{db}?mode=ro", uri=True, timeout=0.2)
            for (v,) in con.execute("SELECT value FROM rows"):
                try:
                    o = json.loads(v if isinstance(v, str) else v.decode())
                except Exception:
                    continue
                for e in o if isinstance(o, list) else [o]:
                    if isinstance(e, dict) and e.get("paneKey") and e.get("hookEventName"):
                        t = (e.get("providerSession") or {}).get("transcriptPath")
                        if t:
                            new[e["paneKey"]] = t
            con.close()
            _transcripts, _transcripts_at = new, time.time()   # 읽기가 끝났을 때만 바꿈(잠겨 실패하면 옛 표를 둠)
        except Exception:
            if _transcripts is None:
                _transcripts = {}
    return _transcripts


def pending_jobs(pane, folder=None):
    # 뒤 하위 에이전트를 기다리는 세션을 '확인' 으로 깨우지 않게(작성자 맥에서 14분에 헛깸 4번). 뿌리 둘:
    # ① 추적기 --jobs 는 뒤 셸만 세고 뒤 Agent 는 안 셈 ② Orca 터미널이 없는 세션은 paneKey 가 비어 기록을 못 찾음.
    # 그래서 paneKey 가 없으면 폴더로 가장 최근 기록을 찾되(마지막 쓰기 10분 안일 때만), 뒤 Agent 중 알림이 아직 없는 것도 더한다.
    path = transcripts().get(pane or "")
    if not path or not os.path.exists(path):
        path = transcript_by_folder(folder)
    if not path or not os.path.exists(path):
        return 0
    n = 0
    if os.access(TRACKER, os.X_OK):
        try:
            out = subprocess.run([TRACKER, "--jobs", path], capture_output=True, text=True, encoding='utf8',
                                 timeout=10).stdout
            m = re.search(r"지금 셀 것 (\d+)개", out.splitlines()[0] if out else "")
            n = int(m.group(1)) if m else 0
        except Exception:
            n = 0
    return n + bg_agents_waiting(path)


PROJECT_ROOTS = [os.path.join(H, 'Library', 'Application Support', 'orca', 'claude-profiles', '*', 'home', 'projects'),
                 os.path.join(os.environ.get('APPDATA') or os.path.join(H, 'AppData', 'Roaming'), 'orca', 'claude-profiles', '*', 'home', 'projects'),
                 os.path.join(H, '.config', 'orca', 'claude-profiles', '*', 'home', 'projects'),
                 os.path.join(H, '.claude', 'projects')]
FOLDER_FRESH_MIN = 10   # 폴더로 찾은 기록은 마지막 쓰기가 이 안일 때만 씀(한 폴더의 옛 세션 기록을 남의 기다림으로 잘못 보지 않게)
BG_AGENT_MIN = 60       # 뒤 Agent 를 띄운 지 이만큼 지나면 기다림으로 세지 않음(알림 꼴이 달라 짝을 못 찾는 옛 띄움이 끝없이 남지 않게)
_TOOL_ID = re.compile(r'<tool-use-id>(toolu_[A-Za-z0-9_-]+)</tool-use-id>')


def transcript_by_folder(folder, now=None):
    if not folder:
        return None
    import glob
    dash = re.sub(r'[^A-Za-z0-9]', '-', str(folder).rstrip('/'))
    files = []
    for root in PROJECT_ROOTS:
        files += glob.glob(os.path.join(root, dash, '*.jsonl'))
    if not files:
        return None
    best = max(files, key=lambda p: os.path.getmtime(p))
    if (now or time.time()) - os.path.getmtime(best) > FOLDER_FRESH_MIN * 60:
        return None
    return best


def bg_agents_waiting(path, now=None, tail_bytes=8 << 20):
    # 지난 BG_AGENT_MIN 분 안에 뒤로 띄운 Agent(결과가 'Async agent launched') 가운데 같은 tool_use_id 의 task-notification 이 아직 없는 수.
    # now 를 주면 그 시각 뒤의 줄은 보지 않는다(지난 기록 다시 돌리기 시험용).
    now = now or time.time()
    try:
        size = os.path.getsize(path)
        with open(path, 'rb') as fh:
            fh.seek(max(0, size - tail_bytes))
            data = fh.read().decode('utf8', 'replace')
    except Exception:
        return 0
    lines = data.splitlines()
    if size > tail_bytes and lines:
        lines = lines[1:]   # 잘린 첫 줄
    agent_ts, launched, notified = {}, set(), set()
    for l in lines:
        try:
            d = json.loads(l)
        except Exception:
            continue
        try:
            ts = datetime.datetime.fromisoformat(str(d.get('timestamp', '')).replace('Z', '+00:00')).timestamp()
        except Exception:
            ts = None
        if ts is not None and ts > now:
            break
        c = (d.get('message') or {}).get('content')
        if d.get('type') == 'assistant' and isinstance(c, list):
            for x in c:
                if isinstance(x, dict) and x.get('type') == 'tool_use' and x.get('name') in ('Agent', 'Task') and ts:
                    agent_ts[x.get('id')] = ts
        elif d.get('type') == 'user' and isinstance(c, list):
            for x in c:
                if isinstance(x, dict) and x.get('type') == 'tool_result' and x.get('tool_use_id') in agent_ts:
                    t = x.get('content')
                    t = t if isinstance(t, str) else ' '.join(y.get('text', '') for y in t or [] if isinstance(y, dict))
                    if 'Async agent launched' in t:
                        launched.add(x.get('tool_use_id'))
        notified.update(_TOOL_ID.findall(l))
    return sum(1 for k in launched if k not in notified and now - agent_ts[k] < BG_AGENT_MIN * 60)


def handle_of(path, pane=None):
    # 같은 폴더에 셸 터미널이 같이 있으면 폴더로만 찾을 때 셸이 나온다. 세션의 paneKey(탭 id:칸 id)로 Claude 탭을 먼저 고른다.
    listed = js('terminal', 'list')
    ts = listed.get('terminals', listed if isinstance(listed, list) else [])
    if pane:
        for t in ts:
            if '%s:%s' % (t.get('tabId'), t.get('leafId')) == pane:
                return t.get('handle')
    same = [t for t in ts if t.get('worktreePath') == path]
    return same[0].get('handle') if len(same) == 1 else '?(폴더에 터미널 %d개, 목록에서 이름으로 확인)' % len(same)


def goal_rows():
    # 목표 장부는 기본 체크아웃 것을 읽는다(당번 워크트리 사본은 뒤처질 수 있음). 이름 칸에 " - " 가 있고 6칸 이상인 줄만.
    try:
        t = open(os.path.join(MAIN, 'docs', 'goals.md'), encoding='utf8').read()
    except Exception:
        return {}
    out = {}
    for line in t.split('\n'):
        cells = [c.strip() for c in line.strip().strip('|').split('|')] if line.startswith('| ') else []
        if len(cells) < 6 or ' - ' not in cells[0] or cells[0] == '세션':
            continue
        out[cells[0]] = {'state': cells[-1], 'end': cells[2], 'next': cells[3], 'line': line}
    return out


def closed_worktrees():
    # 세션이 하나도 없는 워크트리: 이름 → 경로
    out = {}
    for w in (js('worktree', 'ps').get('worktrees') or []):
        if not w.get('isArchived') and not (w.get('agents') or []):
            out[f"{w.get('repo') or '?'} - {w.get('displayName') or '?'}"] = w.get('path')
    return out


def sync_lines():
    bash = shutil.which('bash')
    if not bash:
        return []
    try:
        out = subprocess.run([bash, os.path.join(HERE, 'rules-check.sh'), '--detail'], capture_output=True, text=True,
                             encoding='utf8', errors='replace', timeout=120).stdout
    except Exception:
        return []
    return [x for x in out.split('\n') if ('뒤처진 워크트리' in x or '안 합친 기록' in x) and not x.startswith('합계')
            and not (SHARED and x.startswith(SHARED)) and not x.startswith(RESEARCH)]


LAG = {}  # 쉬는 세션 워크트리 경로 → 맞추기 줄. 깨우지 않고 그 세션의 다음 넛지(확인 · 멈춤) 끝에 붙인다
UM_BASE = {}  # 이번 회차 열쇠 → (워크트리 자리, 기준 기록). 깨울 때만 SYNC_BASE 에 적는다


def sync_base():
    try:
        return json.load(open(SYNC_BASE, encoding='utf8'))
    except Exception:
        return {}


def um_key(proj, wt, x, day=None, base=None):
    """안 합친 기록 줄의 열쇠(커밋마다 다시 깨우지 않게, 작성자 맥에서 한 워크트리를 하루 아홉 번 깨움).
    건수는 열쇠에서 빼고 프로젝트 · 워크트리 · 첫 기록 날짜 · 오늘 날짜 · 충돌 여부 · 그날 깬 때의 건수로 만든다.
    같은 날엔 한 번만 깨우고, 건수가 그날 깬 때의 두 배를 넘거나 날짜 · 첫 기록 날짜 · 충돌 여부가 바뀌면 한 번 더.
    돌려주는 것: (열쇠, 자리, 기준 기록). 줄 꼴이 다르면 열쇠 None."""
    m = re.search(r'안 합친 기록 \S+ (\d+)건\(([^)]*)부터\)', x)
    if not m:
        return None, None, None
    n, since, cf = int(m.group(1)), m.group(2), ', 합치면 충돌:' in x
    day = day or time.strftime('%Y-%m-%d')
    slot = f'{proj}|{wt}'
    b = (sync_base() if base is None else base).get(slot) or {}
    keep = b.get('n') if (b.get('day'), b.get('since'), b.get('cf')) == (day, since, cf) else None
    first = n if keep is None or n > 2 * keep else keep
    key = hashlib.sha1(f'um|{proj}|{wt}|{since}|{day}|{int(cf)}|{first}'.encode()).hexdigest()[:16]
    return key, slot, {'day': day, 'since': since, 'cf': cf, 'n': first}


def save_um_base(ykey):
    if ykey not in UM_BASE:
        return
    slot, rec = UM_BASE[ykey]
    allb = sync_base()
    allb[slot] = rec
    try:
        with open(SYNC_BASE, 'w', encoding='utf8') as f:
            json.dump(allb, f, ensure_ascii=False)
    except Exception:
        pass


def working(a):
    # 지금 턴을 도는 중(허용 창 · 질문 대기는 아님: 그때 글을 보내면 창에 들어감)
    return a.get('state') == 'working' and not done(a)


def sync_plan():
    """맞추기 줄을 워크트리 단위로 나눠 처리 방법을 정한다. 돌려주는 것: [(방법, 줄, 프로젝트, 경로, 설명, 열쇠)].
    방법은 바로(일하는 세션 · 세션 없음) · 혼자(쉬는 세션의 안 합친 기록). 쉬는 세션의 뒤처짐은 LAG 에만 적는다."""
    idx = {}
    for w in (js('worktree', 'ps').get('worktrees') or []):
        p = w.get('path') or ''
        if p and not w.get('isArchived'):
            idx[(os.path.basename(os.path.dirname(p)), os.path.basename(p))] = w
    LAG.clear()
    UM_BASE.clear()
    plan = []
    for x in sync_lines():
        proj = x.split(':', 1)[0].strip()
        if '뒤처진 워크트리' in x:
            items = [(wt.strip(), False) for wt in x.rsplit(':', 1)[1].split(',') if wt.strip()]
        else:
            m = re.search(r'안 합친 기록 (\S+) \d+건', x)
            items = [(m.group(1), True)] if m else []
        for wt, um in items:
            w = idx.get((proj, wt)) or next((v for (_, b), v in idx.items() if b == wt), None)
            ykey = hashlib.sha1((x + '|' + wt).encode()).hexdigest()[:16]
            if um:
                k, slot, rec = um_key(proj, wt, x)
                if k:
                    ykey = k
                    UM_BASE[k] = (slot, rec)
            ags = (w or {}).get('agents') or []
            path = str((w or {}).get('path') or '-')
            if not ags or any(working(a) for a in ags):
                plan.append(('바로', x, proj, path, wt + (' (세션 없음)' if not ags else ' (일하는 중)'), ykey))
            else:
                LAG[path] = x
                if um:
                    plan.append(('혼자', x, proj, path, wt + ' (쉬는 세션, 안 합친 기록이 하루 넘음)', ykey))
    return plan


def sync_note(path):
    return ('\n맞추기 붙이기(넛지를 보낼 때만 맨 끝에): ' + LAG[path]) if path in LAG else ''


def sync_last():
    try:
        return float(open(SYNC_LAST).read().strip() or 0)
    except Exception:
        return 0.0


def posted():
    try:
        return set(open(POSTED, encoding='utf8', errors='replace').read().split())   # 한 줄이 다른 인코딩(윈도우 PowerShell 5.1 의 cp949)이어도 나머지 열쇠는 살림
    except Exception:
        return set()


def new_anomalies():
    # 전역 토큰 훅이 적는 이상 사용 줄(새 줄만). 파일이 없으면 아무 일도 하지 않는다.
    try:
        size = os.path.getsize(ANOM)
    except OSError:
        return []
    try:
        off = int(open(ANOM_OFF).read().strip() or 0)
    except Exception:
        off = -1
    if off < 0 or off > size:  # 처음이면 지금 끝부터 본다(지난 것은 깨우지 않음)
        open(ANOM_OFF, 'w').write(str(size))
        return []
    with open(ANOM, 'rb') as fh:
        fh.seek(off)
        data = fh.read()
    open(ANOM_OFF, 'w').write(str(off + len(data)))
    out = []
    for l in data.decode('utf8', 'replace').splitlines():
        try:
            o = json.loads(l)
            if isinstance(o, dict):
                out.append(o)
        except Exception:
            pass
    return group_anomalies(out)


# 같은 세션의 '하위 에이전트 과다' 와 '세션 과다' 가 몇 분 사이로 따로 찍혀 당번이 두 번씩 깨던 것(작성자 맥 20분에 8번, 뒤 4번은 원인이 앞과 같음).
# 이 두 종류만 같은 sid 가 60분 안에 이미 깨웠으면 넘기고, 넘긴 줄은 기록에 '토큰 묶음' 으로 남긴다(주간 검토 건수용).
# 맥락 과다 · 캐시 다시 쓰기 · 계정 속도 · 동시 과다(sid '-')는 따로 깨운다.
ANOM_GROUP = ('하위 에이전트 과다', '세션 과다')
ANOM_GROUP_SEC = 3600
ANOM_LAST = os.path.join(STATE, 'duty-anom-last.json')


def group_anomalies(an, last_path=None, log_path=None):
    last_path = last_path or ANOM_LAST
    log_path = log_path or LOG
    try:
        last = json.load(open(last_path, encoding='utf8'))
    except Exception:
        last = {}
    keep, skipped = [], []
    for a in an:
        sid = str(a.get('sid') or '-')
        if a.get('kind') not in ANOM_GROUP or sid == '-':
            keep.append(a)
            continue
        t = a.get('ts') or time.time()
        prev = last.get(sid)
        if prev is not None and 0 <= t - prev < ANOM_GROUP_SEC:
            skipped.append((a, prev))
            continue
        last[sid] = t
        keep.append(a)
    newest = max([v for v in last.values()] + [time.time()])
    last = {k: v for k, v in last.items() if newest - v < 2 * ANOM_GROUP_SEC}
    try:
        with open(last_path, 'w', encoding='utf8') as f:
            json.dump(last, f)
    except Exception:
        pass
    if skipped:
        with open(log_path, 'a', encoding='utf8') as f:
            for a, prev in skipped:
                f.write(time.strftime('%m-%d %H:%M', time.localtime(a.get('ts') or time.time()))
                        + f" · 토큰 묶음(안 깨움) · {a.get('kind')} · {a.get('who')} · {a.get('value')}(기준 {a.get('limit')})"
                        + f" · 같은 세션이 {time.strftime('%H:%M', time.localtime(prev))} 에 이미 깨움\n")
    return keep


AUTO_TAG = re.compile(r'\[(?!Image #)[^\]\n]{1,40}\]')   # [지휘자] · [당번] · [알림판] · [자동 이어하기] · [계정 전환 자동 이어하기] 같은 자동 입력 꼬리표


def _human_at(line, cutoff):
    # 한 줄이 사람 입력이면 그 시각(ms), cutoff 보다 오래된 줄이면 0(그만 찾음), 아니면 None
    try:
        o = json.loads(line)
    except Exception:
        return None
    if o.get('isMeta') or o.get('isCompactSummary') or o.get('isVisibleInTranscriptOnly') or o.get('isSidechain'):
        return None   # 요약 줄은 옛 시각을 달고 사람 입력보다 뒤에 적혀 아래 멈춤 판정을 앞당기므로 먼저 건너뜀
    try:
        ms = datetime.datetime.fromisoformat(str(o.get('timestamp')).replace('Z', '+00:00')).timestamp() * 1000
    except Exception:
        return None
    if ms < cutoff:
        return 0
    if o.get('type') != 'user':
        return None
    c = (o.get('message') or {}).get('content')
    if isinstance(c, list):
        if any(isinstance(x, dict) and x.get('type') == 'tool_result' for x in c):
            return None
        c = ' '.join(str(x.get('text', '')) for x in c if isinstance(x, dict))
    if not isinstance(c, str):
        return None
    org = o.get('origin') if isinstance(o.get('origin'), dict) else {}
    if org.get('kind') in ('peer', 'system', 'agent', 'sdk', 'task-notification') or o.get('promptSource') in ('sdk', 'system'):
        return None
    c = c.lstrip()
    if (c.startswith('<') and not c.startswith('<pasted_content')) or AUTO_TAG.match(c):
        return None
    return ms


def last_human_ms(pane, cutoff):
    # 그 탭 대화 기록에서 cutoff(ms) 뒤의 마지막 사람 입력 시각. 다른 세션 메시지 · 시스템 · 도구 결과 · 요약 ·
    # 터미널로 넣은 자동 입력(typed 로 찍혀도 꼬리표로 거름)은 뺀다. 기록은 뒤에서부터 조각씩 읽고 cutoff 보다 오래된 줄에서 멈춘다.
    # 못 찾으면 0(예전처럼 바로 깸). 새 탭 · 다시 열린 탭은 표에 없거나 옛 파일이라 5분 넘은 표면 다시 읽는다
    if not pane:
        return 0
    t = transcripts().get(pane)
    if not t or time.time() - _transcripts_at > 300:
        t = transcripts(refresh=True).get(pane)
    if not t:
        return 0
    try:
        with open(t, 'rb') as f:
            pos = f.seek(0, 2)
            rest = b''
            while pos > 0:
                n = min(512 * 1024, pos)
                pos -= n
                f.seek(pos)
                lines = (f.read(n) + rest).split(b'\n')
                rest = lines.pop(0) if pos > 0 else b''
                for line in reversed(lines):
                    if line.strip():
                        v = _human_at(line, cutoff)
                        if v is not None:
                            return v
    except Exception:
        return 0
    return 0


def deferred():
    try:
        return json.load(open(DEFER, encoding='utf8'))
    except Exception:
        return {}


def save_deferred(d):
    try:
        with open(DEFER, 'w', encoding='utf8') as f:
            json.dump(d, f)
    except Exception:
        pass


def hold_decision(r, now, kind='결정'):
    # 결정 · 확인 깸을 미룰지. 처음 볼 때 답(턴이 끝난 시각) 앞 HUMAN_RECENT_MIN 분 안에 사람이 그 탭에 직접 썼으면 미루고 처음 본 시각을 적는다.
    # 적힌 것은 그 시각 + HUMAN_WAIT_MIN 분까지 미룬다(마지막 출력 시각은 입력 칸 초안 · 다시 그리기로도 움직여 쓰지 않음).
    # 기한이 지나 깰 때는 지우지 않고 음수(이미 깸)로 바꿔, 같은 답을 확인 깸 · 다시 건 감시가 또 미루거나 다시 깨지 않게 한다
    d = deferred()
    k = r['key']
    if k in d:
        if d[k] < 0:
            return False
        if now - d[k] < HUMAN_WAIT_MIN * 60000:
            return True
        d[k] = -d[k]
        save_deferred(d)
        return False
    if HUMAN_WAIT_MIN <= 0:
        return False
    m = r['a'].get('mainAgent') or {}
    q = max(m.get('stateStartedAt') or 0, r['a'].get('stateStartedAt') or 0) or now   # 뒤 작업 중이면 바깥 시각은 며칠 전일 수 있어 본 에이전트 시각과 늦은 쪽
    hm = last_human_ms(r['a'].get('paneKey'), q - HUMAN_RECENT_MIN * 60000)
    if not hm:
        return False
    d[k] = now
    save_deferred(d)
    with open(LOG, 'a', encoding='utf8') as f:
        f.write(time.strftime('%m-%d %H:%M ') + r['name'] + f" {kind} 미룸(사용자 {max(0, int((q - hm) / 60000))}분 전 그 탭에 씀, {HUMAN_WAIT_MIN}분 뒤 다시 봄)\n")
    return True


def hold_prompt(key, pane, name):
    # 허용 창은 미룬다(사용자가 1~3분 전 "pr 올려" 뒤 직접 누르는데 당번이 헛깨던 것, 작성자 맥 하루 세 번).
    # 처음 본 시각 앞 HUMAN_RECENT_MIN 분 안에 사람이 그 탭에 썼으면 HUMAN_WAIT_MIN 분 기다리고, 그때도 창이 남았을 때만 깬다.
    # 열쇠는 결정 미룸과 같은 파일에 'p:' 를 붙여 둔다(감시를 다시 걸어도 처음 본 시각이 유지돼 미룸이 늘어나지 않음)
    if HUMAN_WAIT_MIN <= 0:
        return False
    d = deferred()
    k = 'p:' + key
    now = time.time() * 1000
    if k in d:
        if d[k] < 0:
            return False
        if now - d[k] < HUMAN_WAIT_MIN * 60000:
            return True
        d[k] = -d[k]
        save_deferred(d)
        return False
    hm = last_human_ms(pane, now - HUMAN_RECENT_MIN * 60000)
    if not hm:
        return False
    d[k] = now
    save_deferred(d)
    with open(LOG, 'a') as f:
        f.write(time.strftime('%m-%d %H:%M ') + name + f" 허용 창 미룸(사용자 {max(0, int((now - hm) / 60000))}분 전 그 탭에 씀, {HUMAN_WAIT_MIN}분 뒤 다시 봄)\n")
    return True


# 설치된 에이전트의 열린 문제. 에이전트가 ~/Agents/<에이전트>/state/watch.json 에 적는 열린 문제(open: {종류: {since, text}}),
# 같은 폴더 stalled 파일(1분 처리 멈춤), 갱신 멈춤(updated 가 AGENT_STALE_MIN 넘게 낡음)을 읽어 새로 열리면 '에이전트',
# 알림판에 올린 것이 풀리면 '에이전트 풀림' 으로 깨운다. 당번이 알림판에 올린다(docs/duty.md 3절 에이전트).
# 맥 · 윈도우 같음: 경로는 expanduser · glob 이라 윈도우에서는 %USERPROFILE%\Agents\*\state\watch.json 을 본다. 시험은 DUTY_AGENT_GLOB 로 자리를 바꾼다.
AGENT_GLOB = os.environ.get('DUTY_AGENT_GLOB') or os.path.expanduser('~/Agents/*/state/watch.json')
AGENT_OPEN = os.environ.get('DUTY_AGENT_OPEN') or os.path.join(os.path.dirname(LOG), 'duty-agent-open.json')
AGENT_STALE_MIN = 60   # 1분 처리는 판마다 watch.json 을 고친다. 컴퓨터가 깨어 있는 동안 60분 넘게 그대로면 처리 자체가 안 도는 것
AGENT_AWAKE_MIN = 20   # 잠자기에서 깬 뒤 이만큼은 갱신 멈춤을 보지 않음(깬 직전 낡은 값으로 잘못 깨우지 않게)

AGENT_DESC = {'account': '계정 문제(구독 · 결제 · 로그인)로 정리가 멈춤, 사용자 몫', 'stuck': '정리가 1시간 넘게 밀림',
              'failed': '실패 폴더에 새 녹음', 'stalled': '1분 처리가 멈춤(앱이 본 것)', 'stale': '감시 파일이 안 바뀜(처리 자체가 안 돎)',
              'job': '미룬 정기 실행(밤 정리 · 아침 · 주간)을 세 번 다 해 보고 포기함'}
WOKE = 0   # 감시 루프 한 바퀴가 3분 넘게 걸린 때(잠들었다 깸), 아래 루프가 적음
MAC = sys.platform == 'darwin'
START_AWAKE = 0   # 윈도우 · 그 밖: 이 감시가 쓰는 깬 시각의 시작(루프 앞에서 정함, 0 이면 감시를 건 시각)
AGENT_AWAKE = os.path.splitext(AGENT_OPEN)[0] + '-awake.json'   # 윈도우: 바퀴마다 (마지막 바퀴, 깬 시각)을 적어 다시 건 감시가 이어 씀
AGENT_REARM_S = 1800   # 앞 감시의 마지막 바퀴가 30분 안이면 그사이 잠들었어도 1분마다 고치는 감시 파일이 60분 낡을 수 없음
AGENT_OK = 'ok-'   # 풀림 열쇠 머리. ASCII 라 어느 셸 · 인코딩으로 적어도 같은 글자


def _h(*parts):
    return hashlib.sha1('|'.join(str(x) for x in parts).encode('utf8')).hexdigest()[:16]


def agent_problems(now=None, awake_since=0):
    """({열쇠: (에이전트, 종류, 부터, 설명)}, {에이전트: updated 글, 못 읽었으면 None}).
    파일의 글 칸(text)과 실패 녹음 이름은 옮기지 않는다: 녹음 이름에 사람 이름이 들 수 있고 알림판(슬랙)으로 간다.
    실패는 녹음마다 열쇠라 한 건이 실패 폴더에 남아 있어도 새 실패를 놓치지 않는다."""
    import glob
    now = now or time.time()
    out, meta = {}, {}
    for path in sorted(glob.glob(AGENT_GLOB)):
        st = os.path.dirname(path)
        agent = os.path.basename(os.path.dirname(st))
        mine = {}
        try:
            with open(path, encoding='utf-8-sig') as f:   # 윈도우에서 BOM 붙여 쓴 파일도 읽게
                w = json.load(f)
            if not isinstance(w, dict):
                raise ValueError('꼴이 다름')
            op = w.get('open') if isinstance(w.get('open'), dict) else {}
            for kind, v in op.items():
                if kind == 'failed':
                    continue
                since = str(v.get('since', '')) if isinstance(v, dict) else ''
                mine[_h(agent, kind, since)] = (agent, str(kind), since, AGENT_DESC.get(kind, str(kind)))
            for n in (w.get('failed') if isinstance(w.get('failed'), list) else []):
                mine[_h(agent, 'failed', n)] = (agent, 'failed', '', AGENT_DESC['failed'])
            try:
                mt = os.path.getmtime(os.path.join(st, 'stalled'))
            except OSError:
                mt = None
            if mt:
                since = time.strftime('%Y-%m-%d %H:%M', time.localtime(mt))
                mine[_h(agent, 'stalled', since)] = (agent, 'stalled', since, AGENT_DESC['stalled'])
            upd = str(w.get('updated', ''))
            try:
                age = now - time.mktime(time.strptime(upd, '%Y-%m-%d %H:%M:%S'))
            except Exception:
                age = 0
            if age > AGENT_STALE_MIN * 60 and now - awake_since > AGENT_AWAKE_MIN * 60:
                mine[_h(agent, 'stale', upd)] = (agent, 'stale', upd, AGENT_DESC['stale'] + f' {int(age / 60)}분째')
            out.update(mine)
            meta[agent] = upd
        except Exception:
            meta[agent] = None   # 이 에이전트만 건너뜀(감시 전체는 계속), 이전 열쇠는 agent_events 가 그대로 둠
    return out, meta


def agent_events(now=None, awake_since=0, open_path=None):
    """(새로 열린 것, 풀린 것) 목록. 풀린 것은 알림판에 올린(열쇠가 posted 에 있는) 것만, 풀림 열쇠(ok-열쇠)가 posted 에 들 때까지 되풀이."""
    open_path = open_path or AGENT_OPEN
    now = now or time.time()
    cur, meta = agent_problems(now, awake_since)
    try:
        with open(open_path, encoding='utf8') as f:
            saved = json.load(f)
        prev = {k: tuple(v) for k, v in saved['open'].items()}
        seen_prev = {k: tuple(v) for k, v in saved.get('seen', {}).items()}
    except Exception:
        prev, seen_prev = {}, {}
    # 실패 녹음은 감시가 처음 본 시각을 열쇠에 넣는다: 되돌려 다시 처리했다가 같은 이름으로 또 실패하면 새 열쇠.
    # seen 은 녹음 이름 해시 → (에이전트, 처음 본 시각)이라 이름은 남지 않는다
    stamp = time.strftime('%Y-%m-%d %H:%M:%S', time.localtime(now))
    seen = {b: v for b, v in seen_prev.items() if v[0] in meta and meta[v[0]] is None}   # 못 읽은 에이전트 것은 그대로
    for b in [k for k, v in cur.items() if v[1] == 'failed']:
        v = cur.pop(b)
        first = seen_prev[b][1] if b in seen_prev else stamp
        seen[b] = (v[0], first)
        cur[_h(b, first)] = (v[0], 'failed', first[:16], v[3])
    for k, v in prev.items():
        if k in cur:
            continue
        if v[0] in meta and meta[v[0]] is None:
            cur[k] = v      # 파일을 못 읽음: 풀렸는지 모름
        elif v[1] == 'stale' and meta.get(v[0]) == v[2]:
            cur[k] = v      # updated 가 그대로 = 아직 멈춤(깬 직후 유예라 못 셈)
    done = posted()
    opened = [(k, v) for k, v in cur.items() if k not in done]
    resolved = [(k, v) for k, v in prev.items() if k not in cur and k in done and (AGENT_OK + k) not in done]
    keep = dict(cur)
    keep.update(resolved)   # 당번이 풀림 열쇠(ok-)를 적을 때까지 남겨 둠(같이 열린 것과 함께 찍혀도 잃지 않게)
    try:
        with open(open_path, 'w', encoding='utf8') as f:
            json.dump({'open': {k: list(v) for k, v in keep.items()}, 'seen': {k: list(v) for k, v in seen.items()}}, f, ensure_ascii=False)
    except Exception:
        pass
    return opened, resolved


def agent_lines(items):
    # 같은 에이전트 · 종류는 한 줄로(실패 녹음 여러 건 등)
    g = {}
    for k, v in items:
        x = g.setdefault((v[0], v[1]), [v[3], 0, v[2]])
        x[1] += 1
        x[2] = min(x[2], v[2]) if x[2] and v[2] else (x[2] or v[2])
    return [f"{a} · {kind} · {d}{f' · {n}건' if n > 1 or kind == 'failed' else ''}{f' · {since} 부터' if since else ''}"
            for (a, kind), (d, n, since) in sorted(g.items())]


def awake_since():
    # 맥: 마지막으로 잠자기에서 깬 시각(없으면 켠 시각). 윈도우 · 그 밖: 이 감시를 건 시각, 앞 감시가 30분 안에 돌았으면 그 감시의 깬 시각(START_AWAKE).
    # 루프가 본 깸(WOKE, 한 바퀴가 3분 넘게 걸림)이 더 늦으면 그것. 윈도우는 이 WOKE 로 깬 시각을 안다
    base = START_AWAKE or t0
    if MAC:
        for name in ('kern.waketime', 'kern.boottime'):
            try:
                outp = subprocess.run(['/usr/sbin/sysctl', '-n', name], capture_output=True, text=True, timeout=10).stdout
            except Exception:
                outp = ''
            m = re.search(r'sec = (\d+)', outp)
            if m and int(m.group(1)) > 0:
                base = int(m.group(1))
                break
    return max(base, WOKE)


PSAVE = None   # 감시 바퀴 중이면 허용 창 2분 시계를 적는 함수(깨워 끝나기 전에 부름)


def fire(kind, name, h, body, key=''):
    if PSAVE:
        PSAVE()
    print(kind, name, h, ('열쇠 ' + key) if key else '')
    print(body)
    sys.exit(0)


if TRUST_H is not None:
    print(trust_yes(TRUST_H) if TRUST_H.startswith('term_') else '핸들을 주세요: --trust term_...')
    sys.exit(0)

if DENY_H is not None:
    print(deny_prompt(DENY_H, DENY_KEY, HOOK_OK) if DENY_H.startswith('term_') else '핸들을 주세요: --deny term_... <열쇠>')
    sys.exit(0)

if OPENED_MODE:
    _txt = sys.stdin.read()
    sys.stdout.write(_txt)
    _hs = opened_record(_txt)
    print(('지휘자가 연 탭으로 적음: ' + ' '.join(_hs)) if _hs else '핸들을 못 찾음(적지 않음): orca terminal create ... --json 출력을 파이프로 주세요', file=sys.stderr)
    sys.exit(0)

if '--check' in sys.argv:
    g = goal_rows()
    print('장부 줄', len(g), '| 상태별', {k: sum(1 for v in g.values() if v['state'] == k) for k in ('작업', '검토', '기다림')})
    now = time.time() * 1000
    for r in agents():
        v = g.get(r['name'])
        if v and v['state'] in IDLE_MIN and done(r['a']) and not r['unread']:
            print('멈춤 후보' if now - r['when'] > IDLE_MIN[v['state']] * 60000 else '쉬는 중', r['name'], v['state'],
                  int((now - r['when']) / 60000), '분')
    for n, path in closed_worktrees().items():
        if n in g and g[n]['state'] in IDLE_MIN:
            print('세션 없음', n, path)
    for how, x, proj, path, wt, ykey in sync_plan():
        print('맞추기', how, proj, wt, '(이미 처리)' if ykey in posted() else '')
    for path, x in LAG.items():
        print('맞추기 넛지에 붙임', path, '|', x[:120])
    for k, v in agent_problems(time.time(), 0)[0].items():
        print('에이전트 문제', ' · '.join(v), '(이미 올림)' if k in posted() else '')
    sys.exit(0)

_dfr = {k: v for k, v in deferred().items() if time.time() * 1000 - abs(v) < 6 * 3600000}
save_deferred(_dfr)
base = {r['key'] for r in agents() if _dfr.get(r['key'], -1) < 0}   # 아직 안 깬 미룸(양수)만 기준에서 빼 다시 걸어도 깸, 이미 깬 것(음수)은 다시 안 깸
t0 = time.time()
START_AWAKE = t0
if not MAC:
    # 윈도우: 당번은 깰 때마다 감시를 다시 건다. 건 시각을 늘 깬 시각으로 치면 바쁜 때는 20분 유예가 계속 새로 생겨 갱신 멈춤을 못 봄.
    # 앞 감시의 마지막 바퀴가 30분 안이면 그 감시의 깬 시각을 이어 쓴다(그보다 오래 비었으면 잠들었을 수 있어 건 시각부터)
    try:
        with open(AGENT_AWAKE, encoding='utf8') as f:
            _aw = json.load(f)
        if 0 <= t0 - float(_aw['beat']) < AGENT_REARM_S:
            START_AWAKE = min(t0, float(_aw['since']))
    except Exception:
        pass
SPECIAL_SEEN = {}   # 신뢰 창 · auto mode 창 열쇠 → 처음 본 시각
last_sync = last_closed = last_agent = last_loop = 0
plan = []
while time.time() - t0 < LIMIT * 60:
    if last_loop and time.time() - last_loop > 180:
        WOKE = time.time()   # 한 바퀴(45초 쉼)가 3분 넘게 걸림 = 잠들었다 깸(sysctl 이 없는 윈도우용, 갱신 멈춤을 20분 늦게 봄)
    last_loop = time.time()
    if not MAC:
        try:
            with open(AGENT_AWAKE, 'w', encoding='utf8') as f:
                json.dump({'beat': last_loop, 'since': awake_since()}, f)
        except Exception:
            pass
    # 0) 맞추기 계획(30분마다): 확인 · 멈춤 깸에 붙일 쉬는 세션 목록(LAG)을 먼저 채운다
    if time.time() - last_sync > SYNC_MIN * 60:
        last_sync = time.time()
        plan = sync_plan()
    # 1) 허용 창 · 선택 창 · 한도: 모든 탭 화면 끝부분
    listed = js('terminal', 'list')
    # 허용 창 · 계정 복사 창 2분 시계(상태 파일): 탭마다 창 모양 열쇠와 처음 본 시각을 둔다(감시를 다시 걸어도 이어 셈).
    # 이번 바퀴에 화면을 읽은 탭 가운데 창이 없는 탭은 지운다(창이 바뀌거나 한 바퀴라도 안 보이면 처음부터). 화면 읽기가 튄 탭은 그대로 두고
    # (읽기 한 번 실패로 새 열쇠가 되어 같은 창으로 다시 깨지 않게), 목록에 없는(닫힌) 탭은 지운다(12-21 원본 438d1e9)
    terms = listed.get('terminals', listed if isinstance(listed, list) else [])
    live = {t.get('handle') for t in terms if isinstance(t, dict)}
    pseen, prompt_now, looked, acct_wait = prompt_seen(), {}, set(), []
    PSAVE = lambda: save_prompt_seen({**{k: v for k, v in pseen.items() if k not in looked and (k in live or not live)}, **prompt_now})   # 깨워 끝나기 전에도 적음(fire)
    for t in terms:
        h = t.get('handle')
        if not isinstance(h, str) or not h.startswith('term_'):
            continue
        lines = screen(h)
        if lines:
            looked.add(h)
        names = re.findall(r'─ ([^─]+?) ─\s*$', '\n'.join(lines), re.M)
        name = names[-1].strip() if names else '?'
        belled, sc0 = False, None
        if ACCT.search(_flat(prompt_tail(lines))):
            sc0 = screen_now(h)
            belled = acct_gate(sc0 if sc0 is not None else prompt_tail(lines)) and acct_bell(t)
        if name in SKIP or (out_of_scope(name) and not ALLOW_ALL):
            continue
        tail = prompt_tail(lines)   # Monitor 알림(다른 화면을 옮긴 글, 꺾인 뒷줄 포함)은 빼고 끝 빈 줄을 뗀 18줄
        if LIMIT_SCREEN.search('\n'.join(lines[-10:])):
            fire('한도', name, h, '\n'.join(x[:200] for x in lines[-14:]))
        joined = '\n'.join(tail)
        base_hit = PROMPT.search(joined)
        acct_hit = ACCT.search(_flat(tail))
        if not base_hit and not acct_hit and not SPECIAL.search(joined):
            continue
        flat = ''.join(x.strip(' │') for x in tail)
        # 「… automatically block this request in 1:52」 남은 시각이 열쇠에 섞이면 같은 창이 1분마다 새 열쇠로 다시 깸
        flat = re.sub(r'(automatically block this request in )\d+:\d+', r'\1#', flat)
        key = hashlib.sha1((name + flat).encode()).hexdigest()[:16]
        if key in posted():
            continue
        sc = sc0 if sc0 is not None else screen_now(h)
        kind = dialog_kind(sc)
        # 그려진 화면 끝이 입력 칸이면 창이 아님(위쪽 글귀로 깨지 않게, 12-11). 기본 읽기(stream)는 다시 그린 줄이 겹쳐 끝줄을 믿을 수 없어
        # 그려진 화면으로만 보고, 그려진 화면을 못 읽으면 아래 창 모양 판정(deny_row)으로 가른다. 신뢰 · auto mode · 모드 전환 창은
        # 선택지 모양(dialog_kind)으로 이미 확인했으니 입력 칸 판정보다 앞에 둔다(키트 작업 끝 검토 둘째 바퀴)
        if not kind and sc is not None and at_input(sc):
            continue
        if kind:   # 신뢰 창 · auto mode 창: 2분 넘게 남았을 때만 깨움(지휘자가 막 연 탭은 지휘자가 다룸, 둘이 겹쳐 탭이 꺼진 일이 있음)
            if time.time() - SPECIAL_SEEN.setdefault(key, time.time()) < 120:
                continue
            how = {'신뢰': '\n[신뢰 창] 지휘자가 연 지 2분이 지나 도구가 예를 누르지 않음: 알림판에 할 일로(사람이 그 탭에서 폴더를 보고 고름)',
                   '모드 전환': '\n[모드 전환 창] bypass(권한 확인 끔)로 바꾸는 창이라 도구 · 당번 모두 누르지 않음(예 · 아니오 다 안 보냄): 알림판에 할 일로(사람이 그 탭에서 고름)'
                   }.get(kind, f'\n[{kind} 창] 아니오만 고름(설정 · 모드 바꾸기는 사용자 몫): python3 -I .claude/conductor/duty-watch.py --trust ' + h)
            fire('허용', name, h, '\n'.join(x[:200] for x in sc[-30:]) + how, key)
            continue   # 특수 창은 아래 일반 허용 창 길로 넘기지 않음
        if base_hit or acct_hit:
            # 창 모양 열쇠 시계: 위쪽 진행 줄이 바뀌어도 이어 세고, 창이 바뀌면 처음부터
            shape = prompt_shape(h, tail)
            rec = pseen.get(h)
            if not rec or rec[0] != shape:
                rec = [shape, time.time()]
            prompt_now[h] = rec
            pkey = occ_key(rec)
        if acct_hit and acct_gate(sc if sc is not None else tail):
            # 계정 복사 확인 창: 사용자 몫. 2분 넘게 남았을 때 깨운다(지휘자 · 계정 전환 도구가 막 다시 연 탭은 그쪽이 다룸).
            # 계정을 --all 로 바꾸면 여러 탭이 한꺼번에 걸리니 이 바퀴에 모아 한 번만 깨우고, 한 탭이 2분을 넘기면
            # 그때 떠 있는 계정 복사 탭을 모두 같이 싣는다(탭마다 뜬 때가 달라도, 12-21 원본 438d1e9)
            # Orca 알림에 띄운 탭은 당번을 깨우지 않는다. 못 띄운 탭만 글로 알린다
            # (위에서는 그려진 화면이 안 읽혀 창인지 몰랐던 탭이 여기서 잡히기도 해 한 번 더 부른다. 같은 창에는 한 번만 울린다)
            if not (belled or acct_bell(t)) and pkey not in posted():
                acct_wait.append((name, h, pkey, sc or lines, time.time() - rec[1] >= 120))
            continue
        if not base_hit:
            if not SPECIAL.search(joined):   # 계정 복사 창 글귀만(대화 글 · 지난 출력): 깨우지 않음
                continue
            # 신뢰 · auto mode · 권한 모드 창 글귀는 있는데 창 모양이 안 잡힘(그려진 화면 못 읽음 · 새 버전 창 모양 · 문서 글):
            # 같은 화면이 10분 이어지면 한 번 깨움(진짜 창을 놓치지 않게)
            teach = any(TEACH.search(x) for x in (sc or tail))
            if time.time() - SPECIAL_SEEN.setdefault(key, time.time()) < (120 if teach else 600):
                continue
            if teach:
                fire('허용', name, h, '\n'.join(x[:200] for x in (sc or lines)[-30:])
                     + '\n[auto mode 학습 창] 세션 기록 · 셸 기록 · 다른 저장소를 읽어 auto mode 를 맞추는 설정 창이라 켜지 않는다. 당번은 누르지 않고 알림판 할 일로(사람이 그 탭에서 esc 로 닫음, 옵션 줄 · Continue 는 고르지 않음). 닫힌 뒤 그 탭이 받았어야 할 글이 있었는지 보고 다시 보낸다', key)
                continue
            why = '그려진 화면 못 읽음' if sc is None else '창 모양 아님(두 선택지 · ❯ 가 안 잡힘)'
            fire('허용', name, h, '\n'.join(x[:200] for x in (sc or lines)[-30:])
                 + f'\n[신뢰 · auto mode · 권한 모드 창 글귀, {why}] 창인지 --screen 으로 먼저 확인. --trust 는 창 모양이 아니면 아무것도 안 보내고, bypass 로 바꾸는 창은 어떤 모양이든 안 보냄', key)
        # 보통 허용 창: 2분 넘게 남았을 때만 깨운다(사람이 막 누르는 창에 헛깨지 않고, 남은 창은 당번이 거절해 탭이 멈춰 있지 않게).
        # 「❯ 1. Yes」 · 창 머리 글귀만으로는 창으로 보지 않고 창 모양(deny_row: 머리 줄 바로 아래 번호 선택지가 화면 맨 아래)일 때만 2분,
        # 모양이 아니면(diff 본문 · 지시 글 · 새 버전 창 모양) 같은 화면이 10분 이어질 때 한 번(12-21 원본 438d1e9)
        if pkey in posted():
            continue
        shaped = deny_row(sc if sc is not None else lines) is not None
        # 그려진 화면을 못 읽은 탭은 기본 읽기 끝이 입력 칸이어도 건너뛰지 않는다(원본 438d1e9 는 건너뜀): 기본 읽기(stream) 끝에는 옛 입력 칸
        # 꼬리가 남을 수 있어 진짜 창을 끝까지 놓친다. 창 모양이 아니니 아래 10분 길로 한 번만 깨우고 열쇠가 적히면 끝(키트 작업 끝 검토 12-21)
        if time.time() - rec[1] < (120 if shaped else 600):
            continue
        if hold_prompt(pkey, '%s:%s' % (t.get('tabId'), t.get('leafId')), name):
            continue
        if shaped:
            how = ('\n[허용 창] 2분 넘게 남음, 당번은 예를 누르지 않음. 지휘 세션 탭이면 python3 -I .claude/conductor/duty-watch.py --deny ' + h + ' ' + pkey
                   + ' 로 거절(Esc 하나, 깨운 그 창일 때만) 뒤 그 탭에 [지휘자] 한 줄, 아니면 거절하지 않음. 어느 쪽이든 알림판에 할 일로 올리고 이 열쇠를 state/duty-posted.txt 에 한 줄(docs/duty.md 3절)')
            if any(HOOK_FLAG.search(x) for x in tail):
                how += '\n[훅이 표시한 창] 훅이 사람 확인을 걸어 둔 명령: Esc 없이 알림판 할 일로(--deny 도 안 보냄, 사용자가 거절하라고 하면 --hook-ok)'
            if any(AUTO_BLOCK.search(x) for x in tail):
                how += '\n[스스로 막히는 창] 남은 시각이 지나면 막힘: 기다리고 기록만(--deny 도 안 보냄)'
        else:
            why = '그려진 화면 못 읽음' if sc is None else '머리 줄 아래 번호 선택지가 맨 아래에 없음'
            how = (f'\n[허용 창 글귀, 창 모양 아님({why})] 같은 화면이 10분 넘게 이어짐. diff 본문 · 지시 글일 수 있으니 --screen 으로 먼저 확인'
                   '(--deny 는 창 모양이 아니면 아무것도 안 보냄). 창이면 알림판에 할 일로 올리고, 이 열쇠를 state/duty-posted.txt 에 한 줄')
        fire('허용', name, h, '\n'.join(x[:200] for x in lines[-30:]) + how, pkey)
    if any(a[4] for a in acct_wait):
        acct_wait.sort(key=lambda a: not a[4])
        fire('허용', ' · '.join(a[0] for a in acct_wait), acct_wait[0][1], '\n'.join(x[:200] for x in acct_wait[0][3][-30:])
             + f'\n[계정 복사 창] {len(acct_wait)}곳: ' + ', '.join(f'{a[0]}({a[1]}, 열쇠 {a[2]})' for a in acct_wait)
             + '\n이 대화를 다른 계정으로 복사하는 동의 창이라 사용자 몫: 당번 · 도구는 어떤 키도 보내지 않음(Copy · Continue 고르지 않음,'
             ' Esc 도 안 보냄: 창1 기본값이 Exit). 이 탭들은 Orca 알림에 못 띄움' + (f'({orca_bell.why_not()}. 켜면 다음부터 Orca 알림으로 뜸)' if orca_bell.why_not() else '')
             + '. 알림판에 한 줄(어느 탭들, 사용자가 그 탭에서 고름), 지휘자 · 계정 전환 도구가 다시 연 탭이면 지휘자에게.'
             ' 열쇠를 state/duty-posted.txt 에 한 줄씩(docs/duty.md 3절)', ' '.join(a[2] for a in acct_wait))
    PSAVE()
    PSAVE = None
    # 2) 결정 질문 · 3) 오류로 멈춤 · 4) 확인 · 5) 멈춤: Orca 가 계산해 둔 세션 상태와 마지막 답
    now = time.time() * 1000
    goals = goal_rows()
    quiet = {n.split(' (')[0].strip() for n, g in goals.items() if QUIET_MARK in g.get('line', '')}
    for r in agents():
        if r['name'] in SKIP or out_of_scope(r['name']) or not done(r['a']):
            continue
        mkey = hashlib.sha1((r['name'] + r['msg']).encode()).hexdigest()[:16]
        if mkey in posted():
            continue
        hold = False
        if r['key'] not in base and r['name'] not in quiet and ASK.search(r['msg'][-1500:]):
            hold = hold_decision(r, now)   # 미루는 동안 같은 답의 확인 깸도 멈춤(폰 원격으로 보면 안 읽음으로 남을 수 있음)
            if not hold:
                fire('결정', r['name'], handle_of(r['path'], r['a'].get('paneKey')), r['msg'][-1500:], mkey)
        if ERR.search(r['msg'][-400:]) and not LIMITED.search(r['msg'][-400:]) and now - r['when'] > 10 * 60000:
            fire('오류', r['name'], handle_of(r['path'], r['a'].get('paneKey')), r['msg'][-600:])
        # 확인으로 남음: 안 읽음인 채 CHECK_MIN 분이 지남(사용자가 그 탭을 보면 Orca 가 읽음으로 바꾸므로 그사이엔 깨우지 않음)
        # 사용자가 그 탭에서 직접 쓰는 중이면 끝 보고도 결정처럼 HUMAN_WAIT_MIN 분 미룸
        if r['unread'] and not hold and r['name'] not in quiet and now - r['when'] > CHECK_MIN * 60000 and pending_jobs(r['a'].get('paneKey'), r['path']) == 0 \
                and not hold_decision(r, now, '확인'):
            fire('확인', r['name'], handle_of(r['path'], r['a'].get('paneKey')) + ' ' + str(r['path']),
                 r['msg'][-1500:] + sync_note(r['path']), mkey)
        # 목표가 남았는데 멈춤(읽음인 채 쉼)
        g = goals.get(r['name'])
        idle = now - r['when']
        # 모델이 "No response requested." 한 줄로 턴을 끝내면 지시가 남았는데도 멈춘다. 일하는 상태 장부면 5분이면 깨운다
        lim = 5 if g and g['state'] != '기다림' and NORESP.search(r['msg'][-200:]) else (IDLE_MIN.get(g['state'], 0) if g else 0)
        if g and g['state'] in IDLE_MIN and not r['unread'] and idle > lim * 60000 \
                and pending_jobs(r['a'].get('paneKey'), r['path']) == 0:
            skey = hashlib.sha1((r['name'] + r['msg'] + str(int(idle // (REWAKE_H[g['state']] * 3600000)))).encode()).hexdigest()[:16]
            if skey not in posted():
                fire('멈춤', r['name'], handle_of(r['path'], r['a'].get('paneKey')) + ' ' + str(r['path']),
                     f"장부 상태 {g['state']} · {int(idle / 60000)}분 쉼\n끝 기준: {g['end']}\n다음: {g['next']}\n마지막 답:\n"
                     + r['msg'][-1200:] + sync_note(r['path']), skey)
    # 6) 토큰 이상 사용(새 줄만, 전역 토큰 훅이 있을 때)
    an = new_anomalies()
    if an:
        fire('토큰', ', '.join(sorted({str(a.get('who', '?')) for a in an})), '-',
             '\n'.join(f"{a.get('kind', '?')} · {a.get('who', '?')} · {a.get('value', '?')}(기준 {a.get('limit', '?')}) → {a.get('why', '')}" for a in an)
             + '\n원인 보기: 전역 훅 token-budget.py 의 --why <세션 이름 일부>')
    # 6-2) 설치된 에이전트의 열린 문제(5분마다, 위 agent_problems). 열림과 풀림은 한 번에 찍는다
    if time.time() - last_agent > 300:
        last_agent = time.time()
        if time.time() - last_loop > 180:
            WOKE = time.time()   # 이 바퀴의 일(화면 읽기 · orca 부르기) 도중에 잠들었다 깸: 바퀴 앞 확인만으로는 못 봄
        opened, resolved = agent_events(awake_since=awake_since())
        if opened or resolved:
            body = (['새로 열림:'] + agent_lines(opened) if opened else []) + (['풀림:'] + agent_lines(resolved) if resolved else [])
            fire('에이전트' if opened else '에이전트 풀림', ', '.join(sorted({v[0] for k, v in opened + resolved})), '-',
                 '\n'.join(body) + '\n(녹음 이름 · 글 칸은 옮기지 않음. 처리는 docs/duty.md 3절 에이전트)',
                 ' '.join([k for k, v in opened] + [AGENT_OK + k for k, v in resolved]))
    # 7) 장부에 목표가 남았는데 세션이 없음(10분마다)
    if time.time() - last_closed > 600:
        last_closed = time.time()
        for n, path in closed_worktrees().items():
            g = goals.get(n)
            if g and g['state'] in IDLE_MIN and not out_of_scope(n):
                ckey = hashlib.sha1((n + str(int(time.time() // (REWAKE_H[g['state']] * 3600)))).encode()).hexdigest()[:16]
                if ckey not in posted():
                    fire('세션 없음', n, str(path), f"장부 상태 {g['state']}\n끝 기준: {g['end']}\n다음: {g['next']}", ckey)
    # 8) main 맞추기: 일하는 세션 · 세션 없음은 바로, 쉬는 세션의 안 합친 기록만 혼자(감시를 다시 걸어도 30분에 하나)
    for how, x, proj, path, wt, ykey in plan:
        if ykey in posted() or out_of_scope(f'{proj} - {wt}'):
            continue
        if how == '혼자':
            if time.time() - sync_last() < SYNC_MIN * 60:
                continue
            open(SYNC_LAST, 'w').write(str(time.time()))
        save_um_base(ykey)
        fire('맞추기', proj, path, f'{x}\n대상: {wt} · {how}', ykey)
    time.sleep(45)
print('시간 끝, 처리할 것 없음')
