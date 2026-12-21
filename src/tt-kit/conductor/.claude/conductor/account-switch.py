#!/usr/bin/env python3
# Claude 계정 한 번에 바꾸기 (작성자 맥 2026-11-09 ~ 11-11 에 다듬은 것을 전달 키트로 일반화, 2026-11-11)
# Orca 에 Claude 계정을 여러 개 넣어 쓰는 맥(Orca 설정 > AI 제공자 계정)에서 지휘자 세션이 쓴다.
#
# Orca 가 하는 일은 Orca 에 맡긴다(Orca 1.4.255 에서 확인): 계정 넣기 · 고르기(orca account add · select),
#   계정 프로필에 개인 ~/.claude 의 규칙 · 훅 · 스킬 · 설정 · 대화 기록을 나눠 주기, 개인 쪽 폴더 신뢰를 프로필로 합치기.
# 이 도구는 그 앞뒤에서 Orca 가 안 하는 일만 한다:
#   1. 바꾸기 전 기록: 일하던 세션, 다시 열면 끊길 백그라운드 명령 · Monitor, 살아 있어야 할 세션 예약(CronCreate)
#   2. 다른 계정 프로필에서 받아들인 폴더 신뢰를 대상 계정에 넣을 수 있다(Orca 는 개인 → 프로필 한 방향만 합친다).
#      기본은 안 옮긴다: 옮길 수 있는 폴더 목록만 보여 주고, --merge-trust 를 줄 때만 넣는다(안 넣으면 그 폴더를 처음 열 때 Claude 의 폴더 신뢰 확인 창이 한 번 뜬다)
#   3. (설정 chrome) 대상 계정에 크롬 기본 켜기 · 확장 프로그램 짝을 넣는다(짝이 다른 프로필에만 있을 때도 찾아 넣는다)
#   4. orca account select 로 고르고, Orca 밖 프로그램용 캐시(~/.claude/state/claude-account.json)를 갱신한다
#   5. Orca 터미널의 claude 세션을 같은 대화(--resume)로 다시 연다. 새 대화로 열지 않고, 대화 ID 를 모르는 세션은 건드리지 않는다.
#      그 세션이 쓰던 꼴(승인 생략 · 원격 · 크롬 · --effort · --model)을 그대로 살린다. 확인 창을 보던 세션은 확인 모드 그대로 열고, 승인 생략은 원래 그랬던 세션만 그렇게 연다.
#      원격 · 크롬은 설정 reopen 으로 늘 켜게 할 수 있다. 승인 생략을 모든 세션에 늘 켜는 것은 설정 skip_permissions 에 더해 이번 실행에 --skip-permissions 를 줄 때만 한다.
#      일하던 세션 · 끊긴 백그라운드가 있던 세션 · 예약이 있던 세션에는 이어하기 지시를 첫 입력으로 넣는다. 쉬던 세션은 깨우지 않는다.
#      같은 대화를 연 탭이 둘 이상이면 하나만 남긴다(이미 맞게 열린 탭이 있으면 그것을 남긴다).
#      Orca 설정 "터미널에서 Claude가 실행되는 동안 계정을 전환하는 경우"는 작성자 맥처럼 "항상 다시 시작"으로 둔다(기본값 "묻기"면 바꿀 때마다 Orca 가 묻는다).
#      Orca 가 다시 연 탭에는 이어하기 지시가 안 들어가므로, Orca 가 늦게 다시 연 탭(1~5분 뒤)을 90초 · 5분 뒤 두 번 찾아 정리한다(작성자 맥 2026-11-11: 세션 31개, 겹침 0).
#   6. 지휘자 세션은 맨 마지막에 쉴 때 다시 열고, 끝나면 지휘자 터미널에 알림을 넣는다.
#      전환 도중 지휘자가 꺼졌으면 시작 때 적어 둔 대화 ID 로 새로 연다(작성자 맥에서 지휘자가 14분 빈 적이 있음)
#   7. (설정 chrome) 끝에 새 계정에서 크롬 확장 프로그램이 보이는지 claude -p(haiku) 로 한 번 묻는다
#   8. Orca 채팅 모드 세션(터미널 없이 stream-json 으로 도는 claude)은 계정이 다르면 끝내고 같은 대화를 터미널 탭으로 연다.
#      결과의 check.chat_wrong_account · chat_overlap · chat_lost 가 비어야 끝(채팅 찾기는 실제 채팅이 있는 전환에서 아직 시험 전).
#      쉬어서 일부러 옛 계정에 둔 세션은 check.idle_left 에 따로 적는다(wrong_account 에 안 넣음)
#
# 쓰는 법 (지휘자 저장소 맨 위에서):
#   python3 -I .claude/conductor/account-switch.py <설정의 이름 | 이메일 | 계정 ID | 개인> [--dry] [--fg] [--no-self]
#   python3 -I .claude/conductor/account-switch.py --fix [--dry]
#   python3 -I .claude/conductor/account-switch.py <대상> --prep
#   python3 -I .claude/conductor/account-switch.py --list
#     --dry      할 일만 보여 준다(아무것도 바꾸지 않음)
#     --fg       앞에서 돈다(기본은 뒤로 떼어 내 돌린다. 지휘자 자신이 닫혔다 열려도 끝까지 간다)
#     --no-self  지휘자 세션은 다시 열지 않는다
#     --prep     폴더 신뢰(--merge-trust 를 줄 때만) · 크롬 설정만 대상 계정에 맞춘다(Orca 에 계정을 넣은 직후)
#     --merge-trust  다른 계정 프로필에서 신뢰한 폴더를 대상 계정에도 신뢰로 넣는다(안 주면 목록만 보여 주고 안 넣는다: 폴더 신뢰 창을 건너뛰게 되는 것이라 사람이 고를 때만)
#     --skip-permissions  설정 reopen.skip_permissions 가 true 일 때만 효력: 확인 모드로 쓰던 세션까지 모두 승인 생략(모든 확인 창을 건너뜀)으로 다시 연다. 안 주면 세션마다 쓰던 모드 그대로
#     --fix      계정은 그대로 두고 정리만: 지금 Orca 계정과 다르거나, 설정에서 늘 켜게 한 꼴이 아니거나, 겹친 탭만 다시 연다
#     --list     설정의 이름이 Orca 의 어느 계정과 짝지어지는지 보여 준다
#     --all      계정 폴더가 같아도 떠 있던 세션을 모두 다시 연다(맥 기본 로그인을 다른 계정으로 바꾼 뒤)
#     --no-prompt  다시 열 때 이어하기 지시를 넣지 않는다(모두 쉬는 채로 엶, 토큰 0). 설정 · 훅을 새로 먹이려고 다시 열 때
#     --skip-busy  일하는 중인 세션은 건너뜀(뒤에서 개발 서버 · 배포 · 감시를 돌리는 세션이 끊기지 않게)
#     --effort-map  같은 폴더 effort-map.json 대로 --effort 를 바꿔 엶: 이름이 xhigh 목록의 앞부분으로 시작하는 세션은 xhigh, 나머지는 default(작성자 맥: 코드를 짓는 세션만 xhigh, 문서 · 리서치 · 운영은 high)
#     --only <이름[,이름…]> [--force]  그 이름이 든 세션만 다시 엶(쉼표로 여럿, --force 는 맞게 열려 있어도). 원격 제목을 Orca 이름으로 다시 만들 때 · 쉬는 세션에 일을 줄 때
#     --resume-work  --only 로 고른 세션이 지금 쉬어도(한도로 멈춰 둔 것) 이어하기 지시를 넣는다
#     --with-self  --only 와 같이 줘도 지휘자 자신도 옮긴다(일하던 곳만 먼저 옮길 때)
#     --include-idle  쉬는 세션도 다시 연다. 기본은 일하는 세션(작업 중 · 백그라운드 · 예약)만 다시 열고, 쉬는 세션은 옛 계정 그대로 두었다가 일을 줄 때 --fix --only <이름> 으로 연다
#     --set-model <이름> · --set-effort <값>  다시 열 때 모든 세션의 --model · --effort 를 이 값으로(계정은 그대로 두고 모델만 바꿀 때는 --all 과 같이.
#                     그때도 쉬는 세션은 열지 않으니, 일을 줄 때 기록 줄이 알려 주는 --fix --only "<이름>" --all --set-model <이름> 으로 연다.
#                     값은 영문 · 숫자 · . _ : [ ] - 만(어긋나면 세션을 끄기 전에 멈춤), [ ] 가 든 값은 따옴표로 묶어 친다)
#   한 번에 하나만 돈다: 다른 계정 전환이 돌고 있으면(state/account-switch.lock) pid 를 알리고 멈춘다
# 설정: 같은 폴더 accounts.json(git 제외, 보기는 accounts.example.json). 없으면 이메일 · 계정 ID · 개인 으로만 고른다.
# 기록: 같은 폴더 state/account-switch.log, 마지막 결과 state/account-switch-last.json (계정 이메일 · 폴더 경로가 들어가므로 파일은 나만 읽게 600 으로 만든다)
# 맥 기본 python3(3.9) 호환. 경로는 $HOME 과 이 파일 위치로만 찾는다.
# 윈도우: 프로세스 찾기 · 끄기 · 떼어 내기는 lib/winproc.py(PowerShell · taskkill), Orca 자리는 lib/orca_paths.py.
#   어느 탭인지 못 좁힌 세션 · 끄지 못한 세션은 끄지 않고 「다시 열어 주세요」 · 「먼저 끈 뒤 다시 열기」 목록으로 낸다.
import glob, json, os, re, shlex, shutil, stat, subprocess, sys, time
from concurrent.futures import ThreadPoolExecutor
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), 'lib'))
import orca_paths  # Orca 자리(맥 · 윈도우) 공용 함수
import orca_bell  # 탭 하나를 Orca 알림에 띄움(토큰 0)
import winproc  # 윈도우 프로세스 · 세션 자리 공용 함수(맥 갈래는 쓰지 않음)
for _s in (sys.stdin, sys.stdout, sys.stderr):   # 윈도우에서 python -I 는 PYTHONUTF8 을 무시해 한글 출력이 cp1252 로 깨지거나 멈춘다(윈도우 시험)
    try:
        _s.reconfigure(encoding='utf-8', errors='replace')
    except Exception:
        pass

WIN = os.name == 'nt'   # 윈도우 갈래: 프로세스 찾기 · 끄기 · 떼어 내기를 PowerShell · taskkill 로 한다(맥 갈래는 그대로)
_ENC = dict(encoding='utf-8', errors='replace')   # 윈도우 파이썬은 기본 인코딩이 cp949 · cp1252 라 한글 JSON 을 UTF-8 로 못박는다
winproc.utf8_open()   # 윈도우만: open() 기본 인코딩을 UTF-8 로(맥은 아무것도 안 함)

args = sys.argv[1:]
if not args or '-h' in args or '--help' in args:
    _doc = []
    for _l in open(__file__, encoding='utf-8').readlines()[1:]:
        if not _l.startswith('#'):
            break
        _doc.append(_l[2:])
    print(''.join(_doc))
    sys.exit(0)

H = os.path.expanduser('~')
DEF = os.path.join(H, '.claude')
PROFILES = os.path.join(orca_paths.orca_data_dir(), 'claude-profiles')  # Orca 계정 프로필 자리(맥 ~/Library/Application Support/orca, 윈도우 %APPDATA%\orca. 목록은 orca account list 의 home 을 먼저 쓴다)
PROFILE_HOMES = []  # 계정 프로필 폴더들. 계정 목록을 읽은 뒤 채운다
O = orca_paths.orca_cli(path_first=True)   # ORCA_BIN → PATH(윈도우는 orca.cmd 감싸개 건너뜀) → 앱 안 자리
HERE = os.path.dirname(os.path.abspath(__file__))
STATE = os.path.join(HERE, 'state')
LOG = os.path.join(STATE, 'account-switch.log')
LAST = os.path.join(STATE, 'account-switch-last.json')
CONF = os.path.join(HERE, 'accounts.json')
CACHE = os.path.join(DEF, 'state', 'claude-account.json')
SYSTEM_NAMES = ('개인', 'system', '기본')


def private_open(path, mode='w'):
    # 계정 이메일 · 폴더 경로가 들어가는 파일은 나만 읽게(600) 만든다. 이미 있으면 권한도 600 으로 조인다
    fd = os.open(path, os.O_WRONLY | os.O_CREAT | (os.O_APPEND if mode == 'a' else os.O_TRUNC), 0o600)
    try:
        os.fchmod(fd, 0o600)
    except (OSError, AttributeError):   # 윈도우 파이썬(3.12 까지)에는 fchmod 가 없다
        pass
    return os.fdopen(fd, mode, encoding='utf-8')


def load_conf():
    try:
        d = json.load(open(CONF, encoding='utf-8'))
    except FileNotFoundError:
        return {}
    except Exception as e:
        sys.exit(f'설정 파일을 읽지 못함: {CONF}: {e}')
    return d if isinstance(d, dict) else {}


CF = load_conf()
ALIASES = {k: v for k, v in (CF.get('aliases') or {}).items() if not k.startswith('_') and isinstance(v, dict)}
REOPEN = CF.get('reopen') or {}
CONF_BYPASS = REOPEN.get('skip_permissions') is True    # 설정에 승인 생략 늘 켜기가 있음
# 확인 모드로 쓰던 세션까지 승인 생략(모든 확인 창 건너뜀)으로 열리는 것이라, 설정에 더해 이번 실행에 --skip-permissions 를 줄 때만 한다. 아니면 세션마다 쓰던 모드 그대로
FORCE_BYPASS = CONF_BYPASS and '--skip-permissions' in args
MERGE_TRUST = '--merge-trust' in args                    # 다른 계정 프로필에서 신뢰한 폴더를 대상 계정에도 넣는다(기본은 안 넣음)
FORCE_REMOTE = REOPEN.get('remote_control') is True     # 늘 원격(--remote-control)으로 다시 연다
CHROME = CF.get('chrome') is True                        # 크롬 설정 넣기 · --chrome · 끝에 브라우저 보이는지 확인

DETACHED = os.environ.get('ACCOUNT_SWITCH_DETACHED') == '1'   # 윈도우에서 떼어 낸 자식은 화면 출력이 곧 기록 파일(맥은 환경변수가 없어 False)
DRY, FG, NOSELF, PREP, FIX, LIST = (x in args for x in ('--dry', '--fg', '--no-self', '--prep', '--fix', '--list'))
WORKING = ('busy', 'shell', 'waiting')  # shell = 백그라운드 명령 · CI 를 기다리는 중, waiting = 허용 창 · 하위 에이전트 대기. 끊으면 기다리던 것을 잃는다(작성자 맥 11-14)
IDLE_ONLY = '--idle-only' in args and FIX  # --fix 에서만: 계정은 맞고 일하는 세션은 건너뛴다(일하는 탭을 끊지 않고 쉴 때 다시 돌림)
# 계정 바꾸기에는 쓰지 않는다. 계정이 다른 세션은 일하는 중이어도 바로 옮기고 이어하기 지시를 넣는다
# (작성자 맥 11-14: 전환을 --idle-only 로 돌려 일하던 6곳이 옛 계정에 남았다가 그 계정 주간 한도에 걸림)
IGNORED_IDLE = '--idle-only' in args and not FIX
# 닫기 직전 화면이 사용량 한도 · API 오류로 멈춘 꼴이면 쉬는 세션이 아니라 멈춘 세션이다. 다시 열 때 이어하기 지시를 넣는다
STOPPED_RE = re.compile(r'hit your (weekly |session |daily |)limit|usage limit|Stop and wait for limit|limit reached|API Error|Request timed out|overloaded')
# --all: 계정 폴더가 같아도 떠 있던 세션을 모두 다시 연다. 맥 기본 로그인을 다른 계정으로 바꾼 뒤에는
# 기본 폴더 세션이 겉보기에 맞아도 옛 계정 로그인 · 원격 주인으로 돌고 있기 때문이다
ALL = '--all' in args
INCLUDE_IDLE = '--include-idle' in args  # 쉬는 세션도 다시 엶(예전 동작). 기본은 일하는 세션만 다시 열고, 쉬는 세션은 일을 줄 때 --fix --only <이름> 으로 연다
SKIPBUSY = '--skip-busy' in args
NOPROMPT = '--no-prompt' in args  # 설정을 먹이려고 다시 열 때 이어하기 지시를 넣으면 모두 한꺼번에 일을 시작해 한도를 태운다(작성자 맥 11-15)
# 12-09: Claude Code 2.1.340 부터 다른 계정에서 시작한 대화를 이어 열면 확인 창 둘이 뜬다.
#   창1 「This session belongs to another account」(기본값 Exit) → 창2 「Copy this session to …?」(Continue / 기본값 Go Back)
#   창2 Continue 는 대화 기록을 다른 계정으로 넘기는 동의라 사용자 몫이다. 스크립트 · 세션은 창1 에서 「Copy to … and continue」까지만 고른다.
#   12-11(2.1.345): 창1 에 「Enter to confirm」 줄이 없고, 「Copy to … and continue」를 고르면 창2 없이 바로 복사된다. 그래서 창1 고르기가
#   곧 동의라 스크립트는 키를 하나도 보내지 않고 창 탭을 consent_wait 로만 낸다(사용자가 탭마다 고름).
#   작성자 맥 12-09 사고: ① 창1 에 원격 예비 명령(/remote-control + Enter)이 들어가 기본값 Exit 가 눌려 세 세션이 꺼짐
#   ② 창에서 기다리는 세션은 원격이 없어 2차 · 3차 점검이 같은 탭을 또 닫았다 열었다(세 탭이 세 번씩)
GATE1, GATE2 = 'belongs to another account', 'Copy this session to'
CONSENT = {}  # 대화 ID → 이름: 계정 복사 확인 창에서 사용자 동의를 기다리는 세션(끝에 목록으로 알림)
EFFMAP = None
if '--effort-map' in args:
    try:
        EFFMAP = json.load(open(os.path.join(os.path.dirname(os.path.abspath(__file__)), 'effort-map.json'), encoding='utf-8'))
    except Exception:
        EFFMAP = None


# --set-model <이름>: 다시 열 때 모든 세션의 --model 을 이 값으로. --resume 으로 다시 열면 지난번 모델로 도는 수가 있어 바꿀 때는 이것으로 정해 준다.
# 같은 계정이면 --all 과 같이 써서 떠 있는 세션을 모두 다시 연다. 되돌릴 때는 --set-model <원래 모델> 로 다시.
SETMODEL = args[args.index('--set-model') + 1] if '--set-model' in args and args.index('--set-model') + 1 < len(args) else None
# --set-effort <값>: 다시 열 때 모든 세션 --effort 를 이 값으로(--effort-map 보다 먼저)
SETEFFORT = args[args.index('--set-effort') + 1] if '--set-effort' in args and args.index('--set-effort') + 1 < len(args) else None
# 값을 빠뜨리면(--set-effort --all) 다음 인자를 값으로 먹고, 셸 글자가 섞이면 세션을 끈 뒤에야 다시 열기가 실패한다. 그래서 끄기 전에 막는다
for _nm, _v in (('--set-model', SETMODEL), ('--set-effort', SETEFFORT)):
    if _nm in args and not (_v and re.fullmatch(r'[A-Za-z0-9][A-Za-z0-9._:\[\]-]*', _v)):
        sys.exit(f'{_nm} 뒤에 값을 적어라(영문 · 숫자 · . _ : [ ] - 만, 예: {_nm} <값>)')


def mapped_flags(flags, name, q=None):
    # --set-model · --set-effort 를 주면 모든 세션을 그 값으로. 아니면 effort-map.json: {"default": "high", "xhigh": ["<세션 이름 앞부분>", ...]}.
    # 둘 다 없거나 못 읽으면 원래 꼴 그대로. q: 그 탭 셸에 맞는 따옴표(값에 [ ] 가 있으면 맥 zsh 가 파일 이름 찾기로 읽어 claude 가 안 뜸)
    def val(v):
        v = v.strip('\'"')
        return v if re.fullmatch(r'[A-Za-z0-9._:-]+', v) else (q or _q)(v)
    # 떠 있던 세션 명령줄에서 읽은 값(ps 는 따옴표가 벗겨진 꼴)도 묶는다. 지난번 --set-model 'opus[1m]' 로 연 세션을 다음 전환이 다시 열 때 깨지지 않게
    flags = re.sub(r'(--(?:model|effort))([= ])(\S+)',
                   lambda m: m.group(0) if re.fullmatch(r'[A-Za-z0-9._:-]+', m.group(3)) else m.group(1) + ' ' + val(m.group(3)), flags or '')
    if SETMODEL:
        flags = (re.sub(r'--model[= ]\S+', '', flags or '').strip() + ' --model ' + val(SETMODEL)).strip()
    if SETEFFORT:
        return (re.sub(r'--effort[= ]\S+', '', flags or '').strip() + ' --effort ' + val(SETEFFORT)).strip()
    if not EFFMAP:
        return flags
    lv = 'xhigh' if any(k and name and name.startswith(k) for k in EFFMAP.get('xhigh', [])) else EFFMAP.get('default', 'high')
    rest = re.sub(r'--effort\s+\S+', '', flags or '').strip()
    return (rest + ' --effort ' + lv).strip()


FORCE = '--force' in args  # --only 와 같이: 맞게 열려 있어도 그 세션을 다시 연다
ONLY_RAW = args[args.index('--only') + 1] if '--only' in args and args.index('--only') + 1 < len(args) else None  # 이 이름이 든 세션만 다시 엶
# 쉼표로 여럿을 줄 수 있다(「프로젝트 A - main,프로젝트 B - main」). 한도로 멈춰 둔 일하던 세션만 새 계정으로 옮길 때
ONLY = [x.strip() for x in ONLY_RAW.split(',') if x.strip()] if ONLY_RAW else None


def only_hit(name):
    return bool(ONLY) and any(x in (name or '') for x in ONLY)


WITHSELF = '--with-self' in args  # --only 와 같이 줘도 지휘자도 옮김(사용자가 자리에 있을 때 계정 복사 확인까지 한 번에)
RESUMEWORK = '--resume-work' in args  # 고른 세션(--only)이 지금 쉬어도(한도로 멈춰 둔 것) 일하던 것으로 보고 이어하기 지시를 넣음
pos = [a for a in args if not a.startswith('--') and a != ONLY_RAW and a != SETMODEL and a != SETEFFORT]
TS = time.strftime('%Y%m%d-%H%M%S')
SINCE = time.strftime('%Y-%m-%dT%H:%M', time.gmtime(time.time() - 86400))


def log(*a):
    s = time.strftime('%m-%d %H:%M:%S ') + ' '.join(str(x) for x in a)
    print(s, flush=True)
    if not DRY and not DETACHED:  # 뒤로 떼어 낸 뒤에는 화면 출력이 곧 기록 파일이라 두 번 쓰지 않는다
        with private_open(LOG, 'a') as f:
            f.write(s + '\n')


def sh(*a, timeout=60):
    try:
        return subprocess.run(list(a), capture_output=True, text=True, timeout=timeout, **_ENC).stdout
    except Exception:
        return ''


# ---------- 계정 ----------
def accounts():
    out = sh(O, 'account', 'list', '--agent', 'claude', '--json')
    try:
        d = json.loads(out)
    except Exception:
        sys.exit('orca account list 실패(Orca 앱이 안 떠 있거나 응답이 이상함. 이 Orca 에 account 명령이 있는지 orca account --help): '
                 + (out or '')[:200].replace('\n', ' '))
    r = d.get('result', d) if isinstance(d, dict) else {}
    return r.get('claude', r) if isinstance(r, dict) else {}


def match(rule, a):
    """설정 aliases 의 조건(모두 맞아야 함): id · email · email_local(@ 앞) · email_contains · organization_contains"""
    email = (a.get('email') or '').lower()
    ok = []
    for k, v in rule.items():
        if k.startswith('_') or k == 'system':
            continue
        v = str(v)
        if k == 'id':
            ok.append(a.get('id') == v)
        elif k == 'email':
            ok.append(email == v.lower())
        elif k == 'email_local':
            ok.append(email.split('@')[0] == v.lower())
        elif k == 'email_contains':
            ok.append(v.lower() in email)
        elif k == 'organization_contains':
            ok.append(v in (a.get('organizationName') or ''))
        else:
            sys.exit(f'accounts.json aliases 에 모르는 조건: {k} (id · email · email_local · email_contains · organization_contains · system)')
    return bool(ok) and all(ok)


def system_target(c):
    return dict(sel='system', home=c.get('systemDefaultHome') or DEF, default=True,
                email=c.get('systemDefaultEmail'), org=None, id=None)


def resolve_target(c, want):
    accs = c.get('accounts') or []
    rule = ALIASES.get(want)
    if want in SYSTEM_NAMES or (rule and rule.get('system') is True):
        return system_target(c)
    if rule:
        cand = [a for a in accs if match(rule, a)]
        if len(cand) != 1:
            sys.exit(f'"{want}" 조건에 맞는 계정이 {len(cand)}개다. accounts.json 을 고치거나 이메일 · 계정 ID 로 적어라: '
                     + ', '.join(a.get('email', '?') for a in accs))
        a = cand[0]
    else:
        a = next((a for a in accs if want in (a.get('id'), a.get('email'))), None)
        if not a:
            sys.exit(f'계정 "{want}" 이 Orca 에 없다. 이름: ' + ', '.join(list(ALIASES) + ['개인'])
                     + ' / Orca 계정: ' + ', '.join(a.get('email', '?') for a in accs))
    return dict(sel=a['id'], home=a['home'], default=False, email=a.get('email'), org=a.get('organizationName'), id=a['id'])


def is_target_cfg(cfg, t):
    if WIN:
        return _cfgn(cfg) in ('', _cfgn(DEF)) if t['default'] else _cfgn(cfg) == _cfgn(t['home'])
    cfg = (cfg or '').rstrip('/')
    return cfg in ('', DEF) if t['default'] else cfg == t['home'].rstrip('/')


def profile_jsons():
    return [os.path.join(H, '.claude.json')] + [f for f in (os.path.join(h, '.claude.json') for h in PROFILE_HOMES) if os.path.isfile(f)]


def claude_json(t):
    return os.path.join(H, '.claude.json') if t['default'] else os.path.join(t['home'], '.claude.json')


def share_gaps(t):
    """Orca 가 대상 프로필에 개인 ~/.claude 를 나눠 줬는지(읽기만). 안 나눈 이름 목록"""
    if t['default']:
        return []
    gaps = []
    for n in ('projects', 'hooks', 'skills', 'docs'):
        src, dst = os.path.join(DEF, n), os.path.join(t['home'], n)
        if os.path.exists(src) and os.path.realpath(dst) != os.path.realpath(src):
            gaps.append(n)
    return gaps


# ---------- 폴더 신뢰 ----------
def trusted(path):
    try:
        d = json.load(open(path, encoding='utf-8'))
    except Exception:
        return {}
    return {k: v for k, v in (d.get('projects') or {}).items() if isinstance(v, dict) and v.get('hasTrustDialogAccepted')}


def plan_trust(t):
    # 옮길 수 있는 폴더(다른 프로필에서는 신뢰했고 대상 프로필에는 없는 것). 실제로 넣는 것은 --merge-trust 일 때만
    union = {}
    for s in profile_jsons():
        for k, v in trusted(s).items():
            union.setdefault(k, v)
    have = trusted(claude_json(t))
    return {k: v for k, v in union.items() if k not in have and os.path.isdir(k)}


def write_claude_json(t, change, tag):
    f = claude_json(t)
    d = json.load(open(f, encoding='utf-8'))
    os.makedirs(os.path.join(DEF, 'backups'), exist_ok=True)
    with private_open(os.path.join(DEF, 'backups', f'.claude.json.account-switch-{tag}-{TS}')) as b:
        json.dump(d, b)
    change(d)
    tmp = f + '.tmp-account-switch'
    with private_open(tmp) as w:
        json.dump(d, w, indent=2, ensure_ascii=False)
    try:  # 원래 파일의 권한을 그대로 둔다(새 파일이 더 느슨해지지 않게)
        os.chmod(tmp, stat.S_IMODE(os.stat(f).st_mode))
    except OSError:
        pass
    os.replace(tmp, f)


def do_trust(t, add):
    if not add:
        return

    def change(d):
        pr = d.setdefault('projects', {})
        for k, v in add.items():
            pr[k] = dict(pr[k], hasTrustDialogAccepted=True) if isinstance(pr.get(k), dict) else v
    write_claude_json(t, change, 'trust')
    log('폴더 신뢰 합침', len(add), '개')


# ---------- 크롬 ----------
def plan_chrome(t):
    if not CHROME:
        return {}
    try:
        d = json.load(open(claude_json(t), encoding='utf-8'))
    except Exception:
        return {}
    add = {}
    if d.get('claudeInChromeDefaultEnabled') is not True:
        add['claudeInChromeDefaultEnabled'] = True
    if d.get('hasCompletedClaudeInChromeOnboarding') is not True:
        add['hasCompletedClaudeInChromeOnboarding'] = True
    if not (d.get('chromeExtension') or {}).get('pairedDeviceId'):
        for s in profile_jsons():
            try:
                ce = json.load(open(s, encoding='utf-8')).get('chromeExtension') or {}
            except Exception:
                continue
            if ce.get('pairedDeviceId'):
                add['chromeExtension'] = ce
                break
    return add


def do_chrome(t, add):
    if not add:
        return
    write_claude_json(t, lambda d: d.update(add), 'chrome')
    log('크롬 설정 넣음:', ', '.join(add))


def chrome_probe(t):
    # 새 계정에서 크롬 확장 프로그램이 몇 개 보이는지 묻는다. 숫자면 그 수, 못 물으면 None
    exe = os.path.join(H, '.local', 'bin', 'claude')
    exe = exe if os.path.exists(exe) else (shutil.which('claude') or 'claude')
    env = dict(os.environ)
    env.pop('CLAUDE_CONFIG_DIR', None)
    if not t['default']:
        env['CLAUDE_CONFIG_DIR'] = t['home']
    q = ('mcp__claude-in-chrome__list_connected_browsers 도구를 한 번 부르고, 결과에 나온 브라우저 수를 아라비아 숫자 하나로만 답해. '
         '도구가 없거나 오류면 "없음" 이라고만 답해. 긴 줄표와 엔 대시는 쓰지 마.')
    try:
        out = subprocess.run([exe, '-p', q, '--chrome', '--model', 'haiku', '--effort', 'low',
                              '--allowedTools=mcp__claude-in-chrome__list_connected_browsers'],
                             capture_output=True, text=True, timeout=180, env=env, stdin=subprocess.DEVNULL, **_ENC).stdout
    except Exception:
        return None
    m = re.search(r'\d+', out or '')
    return int(m.group()) if m else (0 if '없음' in (out or '') else None)


# ---------- 세션 ----------
# ---------- 윈도우 갈래: ps · lsof · kill 대신 lib/winproc.py(PowerShell Get-CimInstance Win32_Process · taskkill) ----------
# 윈도우는 남의 프로세스 환경변수 · 작업 폴더를 표준으로 못 읽는다. 그래서
#   작업 폴더 · 대화 ID · 계정 폴더 = claude 가 스스로 적는 ~/.claude/sessions/<pid>.json (어느 폴더 아래 있는지가 계정 폴더)
#   터미널 핸들 = orca terminal list 의 (워크트리 경로, 제목)과 그 세션의 (작업 폴더, 이름)을 맞춰 찾는다
# 하나로 못 좁혀지는 세션은 끄지 않고 UNMANAGED 에 남겨 「다시 열어 주세요」 안내로 낸다(안전 쪽)
UNMANAGED = {}


def win_reg(pid):
    return winproc.session_reg(pid, DEF, orca_paths.orca_data_dir())


def _win_cmd_info(pid, row):
    r, cfg = win_reg(pid)
    sid = r.get('sessionId')
    if not sid:
        m2 = re.search(r'--(?:resume|session-id)[= ]([0-9a-f-]{36})', row['cmdline'])
        sid = m2.group(1) if m2 else None
    return r, cfg, r.get('cwd'), sid


STARTS = {}   # pid → 프로세스 시작 시각(ms). 윈도우는 PID 를 빨리 재사용해서, 끄거나 살아 있나 볼 때 같은 프로세스인지 이 값으로 확인한다
STUCK = {}    # 끈 뒤에도 살아 있거나 죽었는지 몰라 다시 열지 않은 세션(「pid N 을 먼저 끈 뒤 다시 열기」 목록으로 나감)


def win_procs():
    UNMANAGED.clear()   # 부를 때마다 지금 보이는 것으로 다시 만든다(이미 다시 연 세션 · 죽은 PID 가 쌓이지 않게)
    tab, terms = winproc.table(), winproc.terminals(O)
    panes = {a.get('paneKey') for w in worktrees() for a in w.get('agents') or [] if a.get('paneKey')}   # Orca 가 에이전트 탭으로 아는 탭(제목이 바뀌어도 그 탭으로 고름)
    found = []
    for pid, row in tab.items():
        if not winproc.is_claude(row) or re.search(r'--input-format[= ]stream-json', row['cmdline']):
            continue
        if not winproc.in_orca(pid, tab):
            continue   # Orca 가 띄운 것만: 윈도우 터미널 · VS Code 같은 바깥에서 띄운 claude 는 이 탭 세션이 아니다
        r, cfg, cwd, sid = _win_cmd_info(pid, row)
        if not r or not winproc.reg_matches(r, row):
            continue   # 세션 기록이 없거나(헤드리스 · 막 뜨는 중) 다른 프로세스의 옛 기록이면 건드리지 않는다
        STARTS[pid] = row['start']
        tm = winproc.pick(cwd, r.get('name'), terms, panes) if cwd else None
        if not tm:
            if cwd and winproc.terms_at(cwd, terms):   # Orca 워크트리 안인데 어느 탭인지 못 좁힘 → 끄지 않고 안내
                UNMANAGED[pid] = dict(pid=pid, name=r.get('name', '-'), cwd=cwd, sid=sid)
            continue
        found.append((pid, row, r, cfg, cwd, sid, tm['handle']))
    cnt = {}
    for f in found:
        cnt[f[6]] = cnt.get(f[6], 0) + 1
    out = []
    for pid, row, r, cfg, cwd, sid, h in found:
        if cnt[h] > 1:   # 한 탭에 두 세션이 맞물림: 어느 쪽인지 몰라 둘 다 안내로
            UNMANAGED[pid] = dict(pid=pid, name=r.get('name', '-'), cwd=cwd, sid=sid)
            continue
        cmd = row['cmdline']
        out.append(dict(pid=pid, handle=h, cfg=cfg, cwd=cwd, sid=sid,
                        flags=' '.join(re.findall(r'(--(?:effort|model)\s+\S+)', cmd)), bypass='--dangerously-skip-permissions' in cmd,
                        chrome=bool(re.search(r'(?:^|\s)--chrome(?:\s|$)', cmd)),
                        name=r.get('name', '-'), busy=r.get('status') in WORKING, remote=bool(r.get('bridgeSessionId'))))
    return out


def win_chats():
    tab, out = winproc.table(), []
    for pid, row in tab.items():
        if not winproc.is_claude(row) or not re.search(r'--input-format[= ]stream-json', row['cmdline']):
            continue
        up, found = row['ppid'], False
        for _ in range(4):
            r2 = tab.get(up)
            if not r2:
                break
            if 'orca-provider-exec' in r2['cmdline'] or winproc.exe_base(r2['cmdline']) == 'orca':
                found = True
                break
            if winproc.is_claude(r2):
                break
            up = r2['ppid']
            if up <= 1:
                break
        if not found:
            continue
        r, cfg, cwd, sid = _win_cmd_info(pid, row)
        if r and not winproc.reg_matches(r, row):
            continue
        STARTS[pid] = row['start']
        f = jsonl(sid) if sid else None
        recent = bool(f) and time.time() - os.path.getmtime(f) < 30
        cmd = row['cmdline']
        out.append(dict(pid=pid, handle=None, cfg=cfg, cwd=cwd, sid=sid, kind='chat',
                        flags=' '.join(f'--{k} {v}' for k, v in re.findall(r'--(effort|model)[= ](\S+)', cmd)),
                        bypass=bool(re.search(r'--dangerously-skip-permissions|--permission-mode[= ]bypassPermissions', cmd)),
                        name=r.get('name') or orca_name(cwd) or '채팅', busy=r.get('status') in WORKING or recent, remote=False, chrome=False))
    return out


def win_self_pid():
    tab = winproc.table()
    me = os.getpid()
    p = me
    for _ in range(30):
        row = tab.get(p)
        if not row:
            return None
        if p != me and winproc.is_claude(row):
            return p
        p = row['ppid']
        if p <= 1:
            return None
    return None


def resolve_me():
    # 윈도우에서 떼어 낸 자식은 부모(claude 아래의 셸)가 이미 끝나 조상을 따라 올라갈 수 없다. 부모가 구해 환경변수로 넘긴 값을 쓴다.
    # 못 구하면 지휘자를 모르는 채 가서 지휘자 탭이 1차에 닫히고 이어하기 지시를 받아 전환이 다시 돈다
    if WIN and DETACHED and 'ACCOUNT_SWITCH_ME' in os.environ:
        v = os.environ['ACCOUNT_SWITCH_ME'].strip()
        return int(v) if v.isdigit() else None
    return self_pid()


def win_detach_env(me):
    return dict(os.environ, ACCOUNT_SWITCH_DETACHED='1', PYTHONUTF8='1', ACCOUNT_SWITCH_ME=str(me) if me else '')


def _cfgn(p):
    return winproc.cfgn(p)


def _under(cwd, base):
    # 세션 폴더가 base 폴더이거나 그 아래인가(윈도우는 대소문자 · 슬래시 모양을 맞춰 본다)
    if WIN:
        return winproc.under(cwd, base)
    return bool(cwd and (cwd == base or cwd.startswith(base + '/')))


# 윈도우 터미널 명령에서 큰따옴표 묶음 안이라도 셸마다 뜻이 있는 글자: " 와 스마트 큰따옴표(묶음 깸, PowerShell 은 U+201C~U+201F 도 큰따옴표),
# $ ` (PowerShell · bash 치환), % (cmd 변수), ! (bash 기록 치환)
WIN_SPECIAL = re.compile('["\u201c\u201d\u201e\u201f$`%!]')


def _q(s):
    # 터미널에 칠 명령 속 글자 묶기: 맥은 셸 따옴표.
    # 윈도우는 큰따옴표: Orca 터미널 셸은 기본 %COMSPEC%(보통 cmd.exe)이고 PowerShell 5.1 · 7, Git Bash 로 바꿀 수 있는데
    # 큰따옴표 묶음은 넷 모두 한 인자로 읽는다(cmd 는 작은따옴표를 묶음으로 읽지 않음). 묶음 안의 특수 글자는 빼고(이름 · 글이라 뜻은 남음),
    # 끝 \ 는 닫는 따옴표를 먹으므로 뗀다. 줄바꿈도 공백으로
    if WIN:
        s = re.sub(r'[\r\n\x00]+', ' ', s)
        return '"' + WIN_SPECIAL.sub('', s).rstrip('\\') + '"'
    return shlex.quote(s)


def _q_ps(s, path=False):
    # PowerShell 작은따옴표 묶기(-EncodedCommand 안에서만 씀). ' 와 U+2018~U+201B 는 두 번 적어 글자 그대로, " 는 5.1 이 래퍼에 넘길 때 깨져 뺀다.
    # % 는 5.1 이 claude.cmd 를 cmd /c 로 부를 때 %이름% 짝이 변수로 풀릴 수 있어 이름 · 글에서는 뺀다. 지시 파일 경로(path=True)는
    # 한 글자만 바뀌어도 파일을 못 찾으니 남긴다(경로 안에 정의된 변수 이름이 %로 짝지어 든 아주 드문 경우만 풀릴 수 있음)
    s = re.sub(r'[\r\n\x00]+', ' ', s).replace('"', '')
    if not path:
        s = s.replace('%', '')
    s = s.rstrip('\\')   # 끝 \ 는 5.1 이 래퍼에 넘길 때 닫는 따옴표를 먹음
    return "'" + re.sub('[\'\u2018\u2019\u201a\u201b]', lambda m: m.group() * 2, s) + "'"


PROMPT_DIR = os.path.join(STATE, 'prompts')


def prompt_arg(sid, prompt):
    # 윈도우: 이어하기 지시는 명령줄에 길게 넣지 않고 파일에 쓰고 그 경로만 알려 준다(따옴표 · 줄바꿈 · 길이에 깨지지 않게). 맥은 그대로
    if not WIN or not prompt:
        return prompt
    os.makedirs(PROMPT_DIR, exist_ok=True)
    f = os.path.join(PROMPT_DIR, f'prompt-{sid}.txt')
    with open(f, 'w', encoding='utf-8') as fh:
        fh.write(prompt)
    return '이어하기 지시가 파일에 있다. 이 파일을 읽고 그 지시를 그대로 따라 이어서 일한다: ' + f


def build_open_cmd(keep, sid, empty, prompt, bypass, chrome, remote):
    # 새 터미널 탭에 칠 claude 명령. 승인 생략 · 크롬 · 원격은 설정이나 그 세션이 쓰던 꼴대로(reopen 이 고름). 첫 낱말이 claude 여야 Orca 가 그 탭을 claude 탭으로 안다(윈도우는 프로세스로 못 알아봄)
    pa = prompt_arg(sid, prompt) if prompt else ''

    def build(q, head, qp=None):
        return ' '.join(x for x in [head, '--dangerously-skip-permissions' if bypass else '', mapped_flags(keep['flags'], orca_name(keep['cwd']) or keep.get('name'), q),
                                    '--chrome' if chrome else '', ('--remote-control ' + q(remote_name(keep))) if remote else '',
                                    '' if empty else '--resume ' + sid, (qp or q)(pa) if pa else ''] if x)
    if not (WIN and WIN_SPECIAL.search(pa)):
        return build(_q, 'claude')
    # 드문 경우: 지시 파일 경로에 $ % ! 같은 글자가 있어 큰따옴표로 그대로 못 넘김(경로는 글자를 뺄 수 없음).
    # 그때만 영숫자뿐인 -EncodedCommand 로 감싸 어느 셸에서나 5.1 이 풀게 한다. 5.1 은 같은 폴더의 claude.ps1 을 먼저 골라
    # 실행 정책(기본 Restricted)에 막히므로 cmd 처럼 PATH 순서로 실행 파일(.exe · .cmd)만 찾아 부른다
    import base64
    head = ("& (Get-Command claude -CommandType Application -ErrorAction SilentlyContinue"
            " | Where-Object { $_.Extension -in '.exe', '.cmd' } | Select-Object -First 1).Path")
    log('지시 파일 경로에 셸 특수 글자가 있어 감싼 명령으로 엶(Orca 가 이 탭을 claude 탭으로 못 알아볼 수 있음)', pa.split(': ', 1)[-1])
    return 'powershell.exe -NoLogo -NoProfile -EncodedCommand ' + base64.b64encode(build(_q_ps, head, lambda s: _q_ps(s, path=True)).encode('utf-16-le')).decode('ascii')


def env_of(pid):
    if WIN:
        return {'ORCA_TERMINAL_HANDLE': None, 'CLAUDE_CONFIG_DIR': win_reg(pid)[1] or None}
    out = sh('ps', 'eww', '-o', 'command=', '-p', str(pid))
    e = {}
    for k in ('ORCA_TERMINAL_HANDLE', 'CLAUDE_CONFIG_DIR'):
        m = re.search(r'\b' + k + r'=(.+?)(?= [A-Z_][A-Z0-9_]*=|$)', out)
        e[k] = m.group(1) if m else None
    return e


def reg(pid):
    for d in [os.path.join(DEF, 'sessions')] + [os.path.join(h, 'sessions') for h in PROFILE_HOMES]:
        f = os.path.join(d, f'{pid}.json')
        if os.path.isfile(f):
            try:
                return json.load(open(f, encoding='utf-8'))
            except Exception:
                pass
    return {}


def alive(pid):
    if WIN:
        return winproc.alive(pid, STARTS.get(pid))   # True · False · None(모름): 모름은 죽은 것이 아니다
    return subprocess.run(['kill', '-0', str(pid)], capture_output=True).returncode == 0


def procs():
    if WIN:
        return win_procs()
    out = []
    for line in sh('ps', '-axww', '-o', 'pid=,command=').splitlines():
        m = re.match(r'\s*(\d+)\s+((?:\S*/)?claude(?:\s.*)?)$', line)
        if not m or '--chrome-native-host' in m.group(2):
            continue
        pid, cmd = int(m.group(1)), m.group(2)
        e = env_of(pid)
        if not e['ORCA_TERMINAL_HANDLE']:
            continue
        cwd = next((l[1:] for l in sh('lsof', '-a', '-d', 'cwd', '-p', str(pid), '-Fn').splitlines() if l.startswith('n')), None)
        r = reg(pid)
        sid = r.get('sessionId')
        if not sid:
            m2 = re.search(r'--resume\s+([0-9a-f-]{36})', cmd)
            sid = m2.group(1) if m2 else None
        out.append(dict(pid=pid, handle=e['ORCA_TERMINAL_HANDLE'], cfg=e['CLAUDE_CONFIG_DIR'] or '', cwd=cwd, sid=sid,
                        flags=' '.join(re.findall(r'(--(?:effort|model)\s+\S+)', cmd)),
                        bypass='--dangerously-skip-permissions' in cmd, chrome=bool(re.search(r'(?:^|\s)--chrome(?:\s|$)', cmd)),
                        name=r.get('name', '-'), busy=r.get('status') in WORKING, remote=bool(r.get('bridgeSessionId'))))
    return out


# Orca 채팅 모드 세션(orca-provider-exec 아래 stream-json claude)은 터미널 핸들이 없어 procs() 에 안 잡힌다.
# 작성자 맥 전환에서 채팅 모드 세션 하나만 옛 계정에 남아 다른 세션이 안 보였고,
# 지휘자가 손으로 끝내고 같은 대화를 터미널 탭으로 다시 열었다. 계정이 다른 채팅은 같은 방법으로 옮긴다(sweep)
def chats():
    if WIN:
        return win_chats()
    out = []
    for line in sh('ps', '-axww', '-o', 'pid=,ppid=,command=').splitlines():
        m = re.match(r'\s*(\d+)\s+(\d+)\s+((?:\S*/)?claude\s.*--input-format[= ]stream-json.*)$', line)
        if not m:
            continue
        pid, ppid, cmd = int(m.group(1)), int(m.group(2)), m.group(3)
        # 부모가 바로 orca-provider-exec 가 아닐 수 있어(셸 · node 를 거침) 네 단계 위까지 본다. orca-provider-exec 가 exec 로
        # 자기를 바꿨으면 부모가 Orca 앱이다. 가는 길에 다른 claude 를 만나면 그 세션이 띄운 헤드리스 claude 라 건드리지 않는다
        up, found = ppid, False
        for _ in range(4):
            line2 = sh('ps', '-o', 'ppid=,command=', '-p', str(up)).strip()
            if not line2:
                break
            pp2, cmd2 = (line2.split(None, 1) + [''])[:2]
            if 'orca-provider-exec' in cmd2 or '/Orca.app/Contents/MacOS/' in cmd2:
                found = True
                break
            if re.match(r'(?:\S*/)?claude(?:\s|$)', cmd2):
                break
            up = int(pp2)
            if up <= 1:
                break
        if not found:
            continue
        e = env_of(pid)
        if e['ORCA_TERMINAL_HANDLE']:
            continue
        cwd = next((l[1:] for l in sh('lsof', '-a', '-d', 'cwd', '-p', str(pid), '-Fn').splitlines() if l.startswith('n')), None)
        r = reg(pid)
        m2 = re.search(r'--(?:resume|session-id)[= ]([0-9a-f-]{36})', cmd)
        sid = r.get('sessionId') or (m2.group(1) if m2 else None)
        f = jsonl(sid) if sid else None
        recent = bool(f) and time.time() - os.path.getmtime(f) < 30
        out.append(dict(pid=pid, handle=None, cfg=e['CLAUDE_CONFIG_DIR'] or '', cwd=cwd, sid=sid, kind='chat',
                        flags=' '.join(f'--{k} {v}' for k, v in re.findall(r'--(effort|model)[= ](\S+)', cmd)),
                        bypass=bool(re.search(r'--dangerously-skip-permissions|--permission-mode[= ]bypassPermissions', cmd)),   # 채팅도 쓰던 꼴 그대로
                        name=r.get('name') or orca_name(cwd) or '채팅', busy=r.get('status') in WORKING or recent, remote=False, chrome=False))
    return out


def self_pid():
    if WIN:
        return win_self_pid()
    p = os.getpid()
    for _ in range(30):
        line = sh('ps', '-o', 'ppid=,command=', '-p', str(p)).strip()
        if not line:
            return None
        pp, cmd = line.split(None, 1)
        if re.match(r'(?:\S*/)?claude(?:\s|$)', cmd) and p != os.getpid():
            return p
        p = int(pp)
        if p <= 1:
            return None
    return None


def jsonl(sid):
    f = glob.glob(os.path.join(DEF, 'projects', '*', f'{sid}.jsonl'))
    return max(f, key=os.path.getmtime) if f else None


def open_bg(sid):
    # 지금 돌고 있는 백그라운드 명령 · Monitor (다시 열면 끊긴다)
    f = jsonl(sid)
    if not f:
        return []
    started, tid2use, ended = {}, {}, set()
    pat = re.compile(r'<task-id>(\w+)</task-id>.*?<status>(\w+)</status>', re.S)
    for l in open(f, errors='replace'):
        if 'run_in_background' not in l and '"Monitor"' not in l and 'task-id' not in l and 'TaskStop' not in l and 'tool_result' not in l:
            continue
        try:
            x = json.loads(l)
        except Exception:
            continue
        c = x.get('message', {}).get('content')
        if isinstance(c, str):
            ended.update(m.group(1) for m in pat.finditer(c))
            continue
        for b in c if isinstance(c, list) else []:
            t = b.get('type')
            if t == 'text':
                ended.update(m.group(1) for m in pat.finditer(b.get('text', '')))
            elif t == 'tool_use':
                n, i = b.get('name'), b.get('input', {})
                if (n == 'Bash' and i.get('run_in_background')) or n == 'Monitor':
                    if x.get('timestamp', '') >= SINCE:  # 하루 안에 시작한 것만(그 전 것은 알림 없이 끝난 경우가 많다)
                        started[b['id']] = (x.get('timestamp', '')[5:16], n, (i.get('description') or i.get('command') or '')[:80])
                elif n in ('TaskStop', 'KillShell'):
                    ended.add(i.get('task_id') or i.get('shell_id'))
            elif t == 'tool_result':
                tx = b.get('content')
                tx = tx if isinstance(tx, str) else ' '.join(y.get('text', '') for y in tx or [] if isinstance(y, dict))
                m = re.search(r'(?:with ID|task[ _]id)[: ]+([a-z0-9]{6,})', tx or '', re.I)
                if m and b.get('tool_use_id') in started:
                    tid2use[m.group(1)] = b['tool_use_id']
                ended.update(m.group(1) for m in pat.finditer(tx or ''))
    return [started[u] for tid, u in tid2use.items() if tid not in ended]


CRON_RE = re.compile(r'Scheduled (one-shot task|recurring job) ([0-9a-f]{8}) \(([^)]*)\)\.(?: Next run: ([A-Z][a-z]{2} \d+ \d+:\d\d[ap]m))?')


def open_crons(sid):
    # 살아 있어야 할 세션 예약(CronCreate): 7일 안에 만들고(그 뒤엔 만료) 지우지 않은 것. 한 번짜리는 다음 실행이 아직 안 온 것만
    f = jsonl(sid)
    if not f:
        return []
    made, gone = {}, set()
    week = time.strftime('%Y-%m-%dT%H:%M', time.gmtime(time.time() - 7 * 86400))
    for l in open(f, errors='replace'):
        if 'Cron' not in l and 'Scheduled' not in l:
            continue
        try:
            x = json.loads(l)
        except Exception:
            continue
        if x.get('timestamp', '') < week:
            continue
        c = x.get('message', {}).get('content')
        for b in c if isinstance(c, list) else []:
            if b.get('type') == 'tool_use' and b.get('name') == 'CronDelete':
                gone.add((b.get('input') or {}).get('id'))
            elif b.get('type') == 'tool_result':
                tx = b.get('content')
                tx = tx if isinstance(tx, str) else ' '.join(y.get('text', '') for y in tx or [] if isinstance(y, dict))
                for m in CRON_RE.finditer(tx or ''):
                    if m.group(1).startswith('one') and m.group(4):
                        try:
                            if time.mktime(time.strptime(f'{time.localtime().tm_year} {m.group(4)}', '%Y %b %d %I:%M%p')) < time.time():
                                continue  # 이미 실행된 한 번짜리
                        except ValueError:
                            pass
                    made[m.group(2)] = m.group(3)
    return [f'{k}({v})' for k, v in made.items() if k not in gone]


# 이어하기 지시 (실행 부분에서 채운다: 시작할 때 일하던 대화 · 끊길 백그라운드 · 살아 있어야 할 예약, 대화 ID 기준)
BUSY, BG, CRONS, PROMPTED, OPENED = set(), {}, {}, set(), set()
IDLE_LEFT = set()   # 쉬어서 일부러 다시 열지 않은 대화(sid). check 가 wrong_account 가 아니라 idle_left 로 적는다


def fix_hint():
    # 쉬어서 남긴 세션을 일 줄 때 여는 명령 꼴(이번 실행이 모델 · 노력을 정했으면 그 값까지).
    # --all 만 준 실행(기본 로그인을 바꾼 뒤)도 --all 을 넘겨야 needs() 가 그 세션을 다시 연다. --effort-map 도 같이 넘긴다.
    # --skip-permissions 로 돈 실행이면 그것도 넘긴다(needs() 가 승인 생략이 아닌 세션을 고르는 것은 이번 실행에 그 옵션이 있을 때뿐)
    # 값은 그 셸에 그대로 붙여도 되게 묶는다(맥 zsh 는 opus[1m] 을 파일 이름 찾기로 읽어 「no matches found」로 멈춤, 윈도우는 큰따옴표)
    def hv(v):
        return v if re.fullmatch(r'[A-Za-z0-9._:-]+', v) else _q(v)
    return ('--fix --only "<이름>"' + (' --all' if (ALL or SETMODEL or SETEFFORT) else '')
            + (' --effort-map' if EFFMAP else '') + (' --skip-permissions' if FORCE_BYPASS else '')
            + (f' --set-model {hv(SETMODEL)}' if SETMODEL else '') + (f' --set-effort {hv(SETEFFORT)}' if SETEFFORT else ''))


def working(p):
    # 일하는 세션: 작업 중 · 끊길 백그라운드 · Monitor · 살아 있어야 할 예약. 아니면 쉬는 세션(다시 열지 않음)
    return bool(p['sid'] in BUSY or BG.get(p['sid']) or CRONS.get(p['sid']) or p.get('busy'))


def chat_state(c, t, term_sids, me=None):
    # --dry 의 채팅 줄: 실제 sweep 의 거르기를 같은 순서로 따라 적는다(지휘자 자신 · 대화나 폴더 모름 · --only 밖은 그대로,
    # 계정이 같고 같은 대화 탭이 없거나 일하는 중이면 그대로, 지휘자 대화를 연 채팅은 닫음, 같은 대화 탭이 있으면 채팅은 닫고 묶어 정리,
    # --skip-busy 면 일하는 채팅은 건너뜀, 계정이 달라도 쉬는 채팅(작업 · 백그라운드 · 예약 없음)은 옮기지 않고 남김)
    if c['pid'] == me:
        return '지휘자 자신(지휘자 단계에서 다룸)'
    if not c['sid'] or not c.get('cwd'):
        return '대화 · 폴더를 몰라 그대로'
    if ONLY and not only_hit(c['name']):
        return '--only 밖이라 그대로'
    same = is_target_cfg(c['cfg'], t)
    if same and (c['sid'] not in term_sids or c.get('busy')):
        return '계정 맞음'
    if MY_SID and c['sid'] == MY_SID:
        return '지휘자 대화라 그대로(--no-self)' if NOSELF else '지휘자 대화를 연 채팅이라 닫음'
    if c['sid'] in term_sids:
        return '계정 맞음 · 같은 대화 탭이 있어 채팅만 닫음' if same else '계정 다름 · 같은 대화 탭과 묶어 터미널 탭 하나로 정리(채팅은 닫음)'
    if SKIPBUSY and c.get('busy'):
        return '계정 다름 · 일하는 중이라 건너뜀(--skip-busy)'
    return '계정 다름 · 옮김' if (ONLY or INCLUDE_IDLE or working(c)) else '계정 다름 · 쉬어서 남김'


CHATS_MOVED, CHATS_LOST = set(), set()  # 터미널 탭으로 옮긴 · 옮기다 놓친 채팅 모드 세션 대화 ID
READ_BEFORE, TO_READ = set(), set()  # 다시 열기 전 읽음이던 워크트리 · 다시 연 뒤 읽음으로 되돌릴 워크트리


def worktrees():
    try:
        d = json.loads(sh(O, 'worktree', 'ps', '--json'))
        return d.get('result', d).get('worktrees', [])
    except Exception:
        return []


def wt_path(cwd):
    # 세션 폴더가 든 워크트리 경로(가장 긴 것)
    ps = [w.get('path') for w in worktrees() if w.get('path') and cwd and _under(cwd, w['path'])]
    return max(ps, key=len) if ps else None


def bell(p):
    # 그 탭을 Orca 알림에 띄운다. 이미 띄웠으면(당번 감시와 같은 기록) 다시 울리지 않고 True
    try:
        return orca_bell.notify(p.get('handle'), wt=wt_path(p['cwd']))
    except Exception:
        return False


def restore_read():
    # 다시 열면 Orca 가 탭을 "읽지 않음"으로 바꿔 세션트래커에 모두 "확인"으로 뜬다. 다시 열기 전에 읽음이었고
    # 이어하기 지시 없이 연 탭만 읽음으로 되돌린다. 이어하기 지시를 넣은 탭은 일을 하므로 그대로 둔다.
    if not TO_READ:
        return
    time.sleep(20)
    now = {w.get('path'): w.get('unread') for w in worktrees()}
    done = []
    for path in sorted(TO_READ):
        if now.get(path):
            sh(O, 'worktree', 'set', '--worktree', 'path:' + path, '--read', '--json')
            done.append(os.path.basename(path))
    log('읽음으로 되돌림', f'{len(done)}개', ', '.join(done))
MY_SID = None


def cont_prompt(sid, busy_now, stopped=False, reopened=False):
    # 이번 실행이 앞서 연 프로세스(OPENED)를 닫고 다시 여는 경우(reopened)는 그 명령의 지시도 같이 닫히므로 다시 넣는다
    # (작성자 맥 12-11: 3차가 지시 없이 16개를 다시 열어 사용자가 창을 넘긴 뒤 모두 쉼). 그 밖의 PROMPTED 대화(예: 사용자가 이미 복사해
    # 새 대화로 이어 일하는 옛 대화를 Orca 가 늦게 연 탭)는 넣지 않는다: 같은 일이 두 탭에서 돈다
    if NOPROMPT or sid == MY_SID or (sid in PROMPTED and not reopened):
        return None
    parts = []
    if stopped:
        parts.append('닫히기 직전 화면이 이전 계정의 사용량 한도 · 오류로 멈춘 상태였다. 새 계정에는 그 한도가 없으니 멈춘 곳부터 묻지 말고 이어서 끝까지 해라.')
    if busy_now or sid in BUSY:
        parts.append('닫히기 직전까지 일하던 중이었다. 마지막으로 하던 일을 확인하고 묻지 말고 이어서 끝까지 해라.')
    if BG.get(sid):
        parts.append('다시 열면서 끊긴 백그라운드 명령 · Monitor: ' + '; '.join(f'{a} {n} {d}' for a, n, d in BG[sid])
                     + '. 아직 필요한 것만 다시 걸어라.')
    if CRONS.get(sid):
        parts.append('세션 예약: ' + ', '.join(CRONS[sid]) + '. CronList 로 살아 있는지만 보고, 빠졌으면 같은 내용으로 다시 걸어라.')
    if not parts:
        return None
    parts.append('이전 계정으로 게시한 아티팩트는 새 계정에서 열리지 않거나 고칠 수 없다. 사용자에게 줄 아티팩트를 고치거나 다시 줄 때는 새 계정으로 새로 게시하고 새 링크를 알려라.')
    return ('[계정 전환 자동 이어하기] Claude 계정을 바꾸느라 이 세션을 닫고 같은 대화로 다시 열었다'
            '(지휘자 계정 바꾸기 도구: 계정을 바꿔도 하던 일 · 예약은 사용자 손 없이 이어 간다). '
            + ' '.join(parts) + ' 이어서 할 일이 없으면 한 줄로 답하고 멈춰라.')


def screen(h):
    return sh(O, 'terminal', 'read', '--terminal', h, '--screen')


def gate_state(h):
    # 계정 복사 확인 창: 0 없음, 1 창1(belongs to another account), 2 창2(Copy this session to, 사용자 Continue 대기)
    # 화면 맨 아래가 선택 창일 때만 본다. 대화에 이 문구가 글로 남은 세션(지휘자 탭 등)을 창으로 잘못 보지 않게
    # 12-11: 2.1.345 의 창1 은 맨 아래에 「Enter to confirm」 줄이 없어 0 으로 보고, 창에 걸린 16개를 2차 · 3차가 또 다시 열었다
    # (작성자 맥, 3차는 이어하기 지시 없이 열어 사용자가 고른 뒤에도 모두 쉼). 그래서 창1 은 「문구 + Copy to … and continue 줄이 있고
    # 맨 아래 3줄이 입력 칸 꼬리(⏵⏵ · ⏸ · bypass permissions · shift+tab · ? for shortcuts · Ctrl-C again)가 아니며 마지막 ❯ 줄이 창 선택지」로도 본다. 대화에 이 문구가 글로 남은 탭 · 계획 모드 ·
    # 슬래시 명령 목록은 맨 아래가 입력 칸 꼬리이거나 ❯ 줄이 창 선택지가 아니라 창으로 보지 않는다
    if not h:
        return 0
    tail = [l for l in screen(h).splitlines() if l.strip()][-14:]
    # 좁은 탭에서 긴 계정 이름이면 창 문구 · 「Copy to … and continue」 줄이 꺾인다: 줄을 이어 붙인 글에서 찾는다
    s = ' '.join(' '.join(l.strip().strip('│').split()) for l in tail)
    if any('Enter to confirm' in l for l in tail[-3:]):
        return 2 if GATE2 in s else (1 if GATE1 in s else 0)
    at_input = any(k in l for l in tail[-3:] for k in ('⏵⏵', '⏸', 'bypass permissions', 'shift+tab', '? for shortcuts', 'Ctrl-C again'))
    i = next((j for j in range(len(tail) - 1, -1, -1) if tail[j].strip().startswith('❯')), None)
    sel = tail[i].strip() if i is not None else ''
    on_option = not sel.startswith('❯ /') and any(k in sel for k in ('Exit Claude Code', 'Change login', 'Copy to'))   # ❯ /… 는 슬래시 목록에서 고른 줄
    # 고른 ❯ 줄 아래에 입력 줄(> …)이 있으면 대화에 남은 창 글이다: 창 글을 붙여 넣은 대화에서 /co 를 치면 맨 아래가 슬래시 명령 목록으로
    # 바뀌어 입력 칸 꼬리가 안 보인다(키트 시험에서 찾음). 명령 목록은 입력 줄에 / 를 칠 때만 뜨니 입력 줄만 본다(목록 줄 · 경로 줄은 안 봄)
    below = [l.strip().strip('│').strip() for l in tail[i + 1:]] if i is not None else []
    typed = any(x == '>' or x.startswith('> ') for x in below)
    c = s.find('Copy to')
    if not at_input and not typed and on_option and GATE1 in s and c >= 0 and 'and continue' in s[c:]:
        return 1
    return 0


def acct_gate(h):
    # 계정 복사 확인 창 상태만 돌려준다. 키는 보내지 않는다.
    # 12-09(2.1.340): 창1 에서 「Copy to … and continue」까지만 고르고 창2 Continue 를 사용자에게 남겼다.
    # 12-11(2.1.345): 창1 에서 그 줄을 고르면 창2 없이 바로 복사된다(탭마다 「Copied to …」만 남음). 고르는 것이 곧 대화 기록을
    # 넘기는 동의라 사용자 몫이다. 스크립트는 창에 걸린 탭을 consent_wait 목록으로 알리기만 한다(사용자가 탭마다 고름).
    return gate_state(h)


def dialog_up(h):
    # 맨 아래가 선택 · 확인 창(계정 복사 창 · 권한 확인 창 · 신뢰 창 · auto mode 창 등): 글 · Enter 를 넣으면 창의 기본값이 눌린다
    # 12-11: 2.1.345 가 권한 창 바닥 줄(Enter to confirm · Esc to cancel)까지 빼도 잡게, 그려진 화면을 아래에서 위로 올라가며 처음 만나는
    # ❯ · > 줄로 정한다(창은 입력 칸을 가리고, 입력 칸은 지난 대화보다 아래에 있다. 윈도우는 ❯ 대신 > 로 올 수 있다):
    #   번호 줄(❯ 1. · > 1.) → 창 / 빈 입력 줄 · 슬래시 명령(입력 칸에 친 /… · 그 목록) → 창 아님 /
    #   그 밖의 글(번호 없는 auto mode · 모드 전환 창 선택지, 입력 칸의 초안 · 안내 글) → 그 줄 아래에 창 바닥 줄 표시가 있으면 창,
    #   입력 칸 꼬리(모드 줄 등)만 있으면 입력 칸, 둘 다 없으면 창. 모드 전환 창 바닥 줄에는 「shift+tab to cycle」도 들어 있어 바닥 줄을 먼저 본다
    #   (바닥 줄이 테두리 · 꺾임으로 아래에서 넷째 줄 위로 밀려도, 키트 작업 끝 검토 둘째 바퀴).
    # 들여쓴 > 줄(꺾인 선택지 둘째 줄 「   > /tmp/x」 등)은 입력 줄로 안 본다. 선택지 설명이 길어 ❯ 1. 이 위로 밀려도 잡게 화면 전체를 본다.
    # 모드 줄 아래에 /rc · 백그라운드 작업 · 업데이트 알림 줄이 더 붙은 화면도 같다(키트 작업 끝 검토, 실측 쉬는 화면).
    # 입력 칸 꼬리 낱말은 편집 창 선택지 「… (shift+tab)」 · 모드 전환 창 「Use bypass permissions for …」와 겹치지 않게 좁힌다(당번 감시 at_input 과 같은 규칙).
    # ❯ · > 줄이 하나도 없으면(그려지기 전 · 읽기 실패) 창 아님: 예비 명령은 글자가 입력 칸에 보일 때만 Enter 를 넣는다
    lines = [l for l in screen(h).splitlines() if l.strip()] if h else []
    if any('enter to confirm' in l.lower() or 'esc to cancel' in l.lower() for l in lines[-3:]):   # 2.1.345 권한 창 바닥은 소문자 「tab to amend · … · esc to cancel」(12-11 14:06 작성자 맥 당번 실화면)
        return True
    for i in range(len(lines) - 1, -1, -1):   # re 없이: 시험이 함수만 꺼내 돌린다
        r = lines[i].rstrip()
        r = r.lstrip()[1:] if r.lstrip()[:1] in ('│', '┃') else r
        x = r.strip().rstrip('│┃').strip()
        if not (x.startswith('❯') or (x.startswith('>') and len(r) - len(r.lstrip()) <= 3)):
            continue
        y = x[1:].lstrip()
        d = len(y) - len(y.lstrip('0123456789'))
        if d > 0 and y[d:d + 1] == '.':
            return True
        if y == '' or y.startswith('/'):
            return False
        below = [l.lower() for l in lines[i + 1:]]
        if any(k in l for l in below for k in ('enter to confirm', 'esc to cancel', 'to navigate', 'tab to amend')):
            return True
        return not any(k in l for l in below for k in ('⏵⏵', '⏸', 'bypass permissions on', 'shift+tab to cycle', '? for shortcuts', 'ctrl-c again'))
    return False


def input_has(h, text):
    # 입력 칸 줄(끝 8줄 중 마지막 「>」 · 「❯」 줄)에 글자가 있는지. 지난 대화의 「> …」 줄은 입력 칸보다 위라 안 본다
    tail = [l for l in screen(h).splitlines() if l.strip()][-8:]
    lines = [l.strip().strip('│').strip() for l in tail]
    last = next((l for l in reversed(lines) if l.startswith('>') or l.startswith('❯')), '')
    return text in last


def remote_enter(h):
    sh(O, 'terminal', 'send', '--terminal', h, '--text', '\r')
    time.sleep(8)
    if 'Esc to continue' in screen(h) and not gate_state(h):
        sh(O, 'terminal', 'send', '--terminal', h, '--text', '\x1b')


def remote_cmd(h):
    # 원격 예비 명령: 글자만 먼저 넣고, 그 글자가 입력 칸에 보이고 맨 아래가 선택 창이 아닐 때만 Enter.
    # 다시 연 뒤 12초에 창이 아직 안 그려졌다가 늦게 뜨면, 함께 넣은 Enter 가 창1 기본값 Exit 를 누른다(작성자 맥 12-09 사고와 같은 꼴)
    # 글자가 늦게 그려질 수 있어 몇 번 더 본다. 끝내 안 보이면 Enter 없이 두고, 늦게 들어간 글자는 끝 알림 앞에서 다시 본다
    if gate_state(h) or dialog_up(h):   # 12-11: 글자를 넣기 직전에 한 번 더 본다(창1 이 늦게 그려진 탭에 글자가 들어가지 않게)
        return False
    sh(O, 'terminal', 'send', '--terminal', h, '--text', '/remote-control')
    for _ in range(4):
        time.sleep(1.5)
        if gate_state(h) or dialog_up(h):
            return False
        if input_has(h, '/remote-control'):
            remote_enter(h)
            return True
    # 글자가 안 보인 채 두면, 화면이 그려지기 전 입력 버퍼에 남았다가 나중에 다른 입력(이름 맞추기 /rename)과 붙어
    # 「/remote-control/rename …」 이 보통 질문으로 들어간다(작성자 맥: 쉬던 세션 여럿이 대화 전체를 새로 읽음).
    # 같은 버퍼 뒤에 줄 지우기(Ctrl+U)를 넣어 두면 순서대로 먹혀 글자가 지워진다
    if not (gate_state(h) or dialog_up(h)):
        sh(O, 'terminal', 'send', '--terminal', h, '--text', '\x15')
    return False


# 원격(모바일 · 웹) 세션 이름은 늘 Orca 의 "<프로젝트> - <워크트리>" 꼴로 준다(작성자 맥 11-15 결정).
# 세션 기록의 이름(name)을 믿지 않는다: 11-15 한 탭이 "TOSS-PREP.md 4절" 같은 다른 제목을 갖고 있었다. 규칙은 orca-title.mjs 와 같다
_WTS = None
USED_NAMES = set()


def orca_name(cwd):
    global _WTS
    if _WTS is None:
        try:
            d = json.loads(sh(O, 'worktree', 'ps', '--json'))
            r = d.get('result', d)
            _WTS = r if isinstance(r, list) else (r.get('worktrees') or [])
        except Exception:
            _WTS = []
    if not cwd:
        return None
    hits = [w for w in _WTS if w.get('path') and _under(cwd, w['path'])]
    if not hits:
        return None
    w = sorted(hits, key=lambda w: -len(w['path']))[0]
    repo = (w.get('repo') or '').strip()
    if not repo:
        return None
    wt = (w.get('displayName') or '').strip() or 'main'
    name = repo if wt == repo else f'{repo} - {wt}'
    return name[:120]


def remote_name(p):
    base = orca_name(p['cwd'])
    if not base:
        return p['name'] or 'claude'
    # 같은 워크트리에 탭이 둘 이상이면 훅이 " 2" 를 붙여 둔다. 기록 이름이 그 꼴이면 그대로 쓴다
    if p['name'] == base or re.fullmatch(re.escape(base) + r' \d+', p['name'] or ''):
        name = p['name']
    else:
        name = base
    base, i = name, 2
    while name in USED_NAMES:
        name, i = f'{base} {i}', i + 1
    USED_NAMES.add(name)
    return name[:120]


def wait_idle(p, quiet=30, limit=5 * 60):
    t0 = time.time()
    while time.time() - t0 < limit:
        if alive(p['pid']) is False:
            return
        f = jsonl(p['sid'])
        q = time.time() - os.path.getmtime(f) if f else 999
        if reg(p['pid']).get('status') not in WORKING and q > quiet:
            return
        time.sleep(10)


def close_all(ps):
    old = {p['pid'] for p in ps}
    for p in ps:
        if p.get('handle'):  # 채팅 모드 세션은 터미널이 없어 아래에서 끝낸다
            sh(O, 'terminal', 'close', '--terminal', p['handle'])
    for _ in range(20 if any(p.get('handle') for p in ps) else 3):
        if not any(alive(x) is not False for x in old):   # 모름(None)은 살아 있는 것으로 본다
            break
        time.sleep(1)
    for x in old:
        if alive(x) is not False:
            if WIN:
                winproc.kill(x, False, STARTS.get(x))
            else:
                subprocess.run(['kill', '-TERM', str(x)])
    # 옛 프로세스가 대화 기록에 쓰는 동안 같은 대화를 --resume 으로 열면 두 프로세스가 한 기록에 쓴다. 꺼질 때까지 기다리고 남으면 KILL
    for _ in range(10):
        if not any(alive(x) is not False for x in old):
            break
        time.sleep(1)
    for x in old:
        if alive(x) is not False:
            if WIN:
                winproc.kill(x, True, STARTS.get(x))
            else:
                subprocess.run(['kill', '-KILL', str(x)])
    return old


def only_remote_missing(p, t):
    # 이번 실행이 새 계정(· 승인 생략을 늘 켤 때는 승인 생략)으로 연 탭인데 원격만 안 붙음: 다시 열어도 붙는다는 보장이 없고 일만 끊긴다
    # (작성자 맥 12-11: 2차가 지시를 넣어 연 탭을 3차가 또 닫고 염). 원격을 늘 켜지 않으면(FORCE_REMOTE 없음) needs 가 원격을 안 봐 해당 없음
    return (p['pid'] in OPENED and p.get('kind') != 'chat' and is_target_cfg(p['cfg'], t)
            and not (FORCE_BYPASS and not p['bypass']) and FORCE_REMOTE and not p['remote'])


def needs(p, t):
    if p.get('kind') == 'chat':  # 채팅 모드 세션은 늘 터미널 탭으로 옮긴다(남길 탭이 되지 않게)
        return True
    if ALL and p['pid'] in BEFORE_PIDS and p['pid'] not in OPENED:
        return True
    return (not is_target_cfg(p['cfg'], t) or (FORCE_BYPASS and not p['bypass'])
            or (FORCE_REMOTE and not p['remote']))


def reopen(group, t, me=False):
    sid = group[0]['sid']
    # 이미 맞게 열린 탭이 있으면 다시 열지 않고 겹친 나머지만 닫는다. 이어서 일하는 중인 탭을 끊지 않기 위해서다
    good = [p for p in group if (not needs(p, t) or only_remote_missing(p, t)) and alive(p['pid']) is not False and not gate_state(p.get('handle'))]  # 이미 꺼진 프로세스는 남길 탭이 아니다(전환 도중 꺼진 지휘자). 모름(None, 윈도우)은 꺼짐으로 치지 않는다
    if good and not (FORCE and only_hit(group[0]['name'])):
        keep = sorted(good, key=lambda p: (p['pid'] not in OPENED, not p['busy'], -p['pid']))[0]
        extra = [p for p in group if p['pid'] != keep['pid']]
        close_all(extra)
        log('겹친 탭만 정리', keep['name'], f'{len(extra)}개 닫음', sid)
        return keep
    keep = sorted(group, key=lambda p: (not p['remote'], -p['pid']))[0]
    if me:
        wait_idle(keep)
    busy_now = (any(p['busy'] for p in group) or (RESUMEWORK and only_hit(group[0]['name']))) and not me
    want_remote = FORCE_REMOTE or any(p['remote'] for p in group)
    want_bypass = FORCE_BYPASS or any(p['bypass'] for p in group)
    want_chrome = CHROME or any(p['chrome'] for p in group)
    stopped = not me and any(STOPPED_RE.search('\n'.join(screen(p['handle']).splitlines()[-25:])) for p in group if p.get('handle'))
    # 한 마디도 안 한 탭은 대화 기록이 없어 --resume 이 실패하고 탭이 셸로 남는다(작성자 맥 11-10).
    # 잃을 대화가 없으니 같은 폴더에 새로 연다
    empty = not jsonl(sid)
    old = close_all(group)
    if WIN:
        left = [x for x in old if alive(x) is not False]
        if left:   # 꺼졌는지 확인 못 함(살아 있음 · 모름): 같은 대화를 또 열면 한 기록에 둘이 쓰므로 열지 않고 「먼저 끈 뒤 다시 열기」 목록으로 남긴다
            for p in group:
                if p['pid'] in left:
                    STUCK[p['pid']] = dict(pid=p['pid'], name=p['name'], cwd=p['cwd'], sid=p['sid'])
            log('끄지 못했거나 꺼졌는지 모름: 다시 열지 않음(pid ' + ', '.join(str(x) for x in left) + ' 을 먼저 끈 뒤 다시 열어야 함)', keep['name'], sid)
            return None
    time.sleep(2)
    # 다시 열 때 되살리지 못하는 아티팩트 댓글 감시가 탭을 "확인"으로 만들 수 있다. 전역 훅이 있으면 한 번 더 꺼 둔다(없으면 건너뜀)
    ws = os.path.expanduser('~/.claude/hooks/artifact-watch-stop.py')
    if not empty and os.path.isfile(ws):
        sh(sys.executable if WIN else 'python3', '-I', ws, jsonl(sid))
    prompt = None if me or empty else cont_prompt(sid, busy_now, stopped, reopened=any(p['pid'] in OPENED for p in group))
    # 원격 세션 이름을 Orca 이름("<프로젝트> - <워크트리>")으로 준다. 이름 없이 --remote-control 만 주면 임의 이름이 생긴다
    cmd = build_open_cmd(keep, sid, empty, prompt, want_bypass, want_chrome, want_remote)
    r = sh(O, 'terminal', 'create', '--worktree', 'path:' + keep['cwd'], '--command', cmd, '--json')
    try:
        nh = json.loads(r)['result']['terminal']['handle']
    except Exception:
        nh = None
    if prompt:
        PROMPTED.add(sid)
    q = None
    for _ in range(30):
        q = next((x for x in procs() if x['pid'] not in old and ((nh and x['handle'] == nh) or (not empty and x['sid'] == sid))), None)
        if q:
            break
        time.sleep(2)
    if not q:
        log('다시 열기 실패', keep['name'], sid)
        return None
    OPENED.add(q['pid'])
    wp = wt_path(keep['cwd'])
    if wp and wp in READ_BEFORE and not prompt:
        TO_READ.add(wp)
    time.sleep(12)
    gate = acct_gate(q['handle'])
    if gate:   # 계정 복사 확인 창: 원격 예비 명령 · Esc 를 넣지 않는다(Enter 가 기본값 Exit 를, Esc 가 창1 을 끔, 작성자 맥 12-09 사고)
        CONSENT[sid] = orca_name(keep['cwd']) or keep['name']
        log('다시 엶', keep['name'], 'pid', q['pid'], '계정 복사 확인 창: ' + ('창2(사용자 Continue 대기)' if gate == 2 else '창1(사용자가 Copy to … and continue 고르기 대기)'),
            '이어하기 지시 넣음(동의 뒤 그대로 돎, 작성자 맥 12-11 확인)' if prompt else '', sid)
        return q
    remote = bool(reg(q['pid']).get('bridgeSessionId'))
    # 예비: --remote-control 이 안 먹었으면 쉬는 세션에만 명령으로 켠다(일하는 세션 입력에 섞이지 않게). 선택 창이 떠 있으면 Enter 가 엉뚱한 답을 고르므로 넣지 않음
    if want_remote and not remote and not prompt and not (gate_state(q['handle']) or dialog_up(q['handle'])):
        if not remote_cmd(q['handle']):
            log('원격 예비 명령 Enter 안 넣음(입력 칸에 글자가 안 보이거나 선택 창): 탭 입력 칸에 /remote-control 이 남았을 수 있음', keep['name'], sid)
        time.sleep(3)
        remote = bool(reg(q['pid']).get('bridgeSessionId'))
    ok_acct = is_target_cfg(env_of(q['pid'])['CLAUDE_CONFIG_DIR'], t)
    log('다시 엶', keep['name'], 'pid', q['pid'], '계정 맞음' if ok_acct else '계정 다름!',
        ('원격' if remote else '원격 확인 필요') if want_remote else '',
        '이어하기 지시 넣음' if prompt else '', '빈 탭이라 새로 엶' if empty else '',
        f'(겹친 {len(group)}개 정리)' if len(group) > 1 else '', sid)
    return q


def sweep(t, me, label):
    ps = [p for p in procs() if p['pid'] != me]
    groups = {}
    for p in ps:
        if p['sid'] and p['cwd']:
            groups.setdefault(p['sid'], []).append(p)
    # 채팅 모드 세션: 계정이 다르면 옮기고, 같은 대화의 터미널 탭이 이미 있으면 계정과 상관없이 그 묶음에 넣어 채팅만 끝낸다(겹침).
    # 부른 세션(me)은 여기서 빼고 지휘자 단계에서 다룬다
    for c in chats():
        if c['pid'] == me or not c['sid'] or not c['cwd'] or (ONLY and not only_hit(c['name'])):
            continue
        # 계정이 맞는 채팅이 일하는 중이면 끄지 않는다(사용자가 그 채팅에 막 보낸 말이 사라짐). check.chat_overlap 으로 알리기만
        if not is_target_cfg(c['cfg'], t) or (c['sid'] in groups and not c['busy']):
            groups.setdefault(c['sid'], []).append(c)
    # 지휘자 대화(MY_SID)는 지휘자 단계만 연다. 여기서는 Orca 가 늦게 되살린 옛 탭 · 채팅만 닫는다(지휘자 탭이 둘 생기지 않게)
    # 지휘자가 살아 있을 때만 닫는다. 꺼졌으면 남은 탭이 하나뿐인 지휘자일 수 있어 보통 묶음으로 두고(맞게 다시 엶) 지휘자 단계가 그 탭을 이어받는다
    # --no-self 면 지휘자 대화는 닫지도 다시 열지도 않는다(작성자 맥 12-09: 사용자가 지휘자 탭에서 /exit 한 뒤 새로 연 지휘자 탭을
    # 2차 · 3차 점검이 보통 세션으로 보고 두 번 닫았다 열었다)
    if NOSELF and MY_SID and MY_SID in groups:
        groups.pop(MY_SID)
        log(label, '--no-self: 지휘자 대화 탭은 건드리지 않음', MY_SID)
    if MY_SID and MY_SID in groups and me and alive(me) is True:
        dup = groups.pop(MY_SID)
        close_all(dup)
        log(label, '지휘자 대화를 연 다른 탭 · 채팅 닫음', len(dup), MY_SID)
    bad = [g for g in groups.values() if len(g) > 1 or any(needs(p, t) for p in g) or (FORCE and only_hit(g[0]['name']))]
    # 이 스크립트가 이미 새 계정 · --remote-control 로 연 탭이 원격만 안 붙었으면 다시 열지 않는다. 다시 열어도 원격이 붙는다는
    # 보장이 없고, 이어하기 지시를 받아 일하던 것만 끊긴다(작성자 맥 12-11). check.no_remote 로 알리기만 한다
    # 계정 복사 확인 창에 걸린 탭도 원격이 없지만 그 탭은 아래 창 갈래가 사용자 동의 대기로 적는다(로그 · consent_wait 가 맞게)
    only_remote = [g for g in bad if len(g) == 1 and only_remote_missing(g[0], t) and not gate_state(g[0].get('handle'))]
    if only_remote:
        bad = [g for g in bad if g not in only_remote]
        log(label, '원격만 안 붙어 다시 열지 않음(check.no_remote 로 알림):', ', '.join(g[0]['name'] for g in only_remote))
    if ONLY:
        bad = [g for g in bad if only_hit(g[0]['name'])]
    elif not INCLUDE_IDLE:
        # 계정 선택은 한 번에 바꾸고, 다시 열기는 일하는 세션(작업 · 백그라운드 · 예약)만. 쉬는 세션은 일을 줄 때 --fix --only <이름> 으로 연다
        # (쓰지 않을 세션까지 다시 열어 새 계정에서 대화를 새로 읽게 하지 않으려고. 예전처럼 다 열려면 --include-idle).
        # 같은 대화가 두 탭에 열린 겹침은 쉬는 세션이어도 정리한다
        idle = [g for g in bad if len(g) == 1 and not any(working(p) for p in g)]
        bad = [g for g in bad if g not in idle]
        IDLE_LEFT.update(g[0]['sid'] for g in idle)
        if idle:
            log(label, f'쉬는 세션 {len(idle)}개는 다시 열지 않음(일 줄 때 {fix_hint()} 로 엶, check.idle_left):', ', '.join(g[0]['name'] for g in idle))
    IDLE_LEFT.difference_update(p['sid'] for g in bad for p in g)   # 앞 차례에 쉬다가 이번에 다시 열 세션은 남긴 세션이 아니다(실패하면 wrong_account 로 보이게)
    if IDLE_ONLY:
        skip = [g for g in bad if any(p['busy'] for p in g) and all(is_target_cfg(p['cfg'], t) for p in g)]  # 계정이 다르면 일하는 중이어도 옮긴다
        bad = [g for g in bad if g not in skip]
        if skip:
            log(label, '일하는 중이라 건너뜀:', ', '.join(g[0]['name'] for g in skip))
    if SKIPBUSY:
        skip = [g for g in bad if any(p['busy'] for p in g)]
        bad = [g for g in bad if g not in skip]
        if skip:
            log(label, '일하는 중이라 건너뜀:', ', '.join(g[0]['name'] for g in skip))
    # 새 계정으로 연 탭이 계정 복사 확인 창에 있으면 원격이 없어 needs 에 걸리지만, 다시 열면 같은 창이 또 뜰 뿐이다(작성자 맥 12-09 세 번씩 다시 엶).
    # 창 탭은 키를 넣지 않고 사용자 동의를 기다리는 목록에 넣는다(12-11 부터 창1 도 그대로 둠). 창 탭 하나(창2 먼저, 스크립트가 연 것 먼저)만 남기고 같은 대화의 겹친 탭
    # (Orca 가 늦게 연 탭 · 옛 계정 탭)은 닫는다: 남겨 두면 사용자가 Continue 를 두 번 눌러 사본이 둘 생기거나 옛 계정 탭이 계속 돈다.
    # 옛 계정 탭만 창에 있으면 그대로 닫고 새 계정으로 다시 연다
    # 같은 대화에 창 없이 맞게 도는 탭이 있으면(사용자가 Continue 를 눌러 이어 일하는 탭) 그 묶음은 reopen 이 그 탭을 남기고
    # 창 탭 · 겹친 탭만 닫는다(창 탭에는 키를 넣지 않음). 남길 창 탭은 창2(이미 넘긴 것) 먼저
    waiting = []
    for g in bad:
        # 이번 실행이 연 탭이 원격만 없는 것도 맞게 도는 탭으로 본다: 창 탭(Orca 가 늦게 연 탭)을 남기고 그 탭을 닫으면 일하던 것이 끊기고
        # 사용자가 한 번 더 동의해야 한다(키트 작업 끝 검토 12-11, reopen 의 good 과 같은 조건)
        if any((not needs(p, t) or only_remote_missing(p, t)) and not gate_state(p.get('handle')) for p in g):
            continue
        st = {p['pid']: gate_state(p['handle']) for p in g if p.get('handle') and is_target_cfg(p['cfg'], t)}
        gates = [p for p in g if st.get(p['pid'])]
        if gates:
            keep = sorted(gates, key=lambda p: (st[p['pid']] != 2, p['pid'] not in OPENED, -p['pid']))[0]
            acct_gate(keep['handle'])
            extra = [p for p in g if p['pid'] != keep['pid']]
            if extra:
                close_all(extra)
            CONSENT[g[0]['sid']] = orca_name(keep['cwd']) or keep['name']
            log(label, '계정 복사 확인 창이라 다시 열지 않음(사용자 동의 대기):', CONSENT[g[0]['sid']], f'겹친 탭 {len(extra)}개 닫음' if extra else '')
            waiting.append(g)
    bad = [g for g in bad if g not in waiting]
    log(label, f'세션 {len(groups)}개 중 다시 열 것 {len(bad)}개')
    with ThreadPoolExecutor(8) as ex:
        res = list(ex.map(lambda g: (g, reopen(g, t)), bad))
    for g, q in res:  # 옮겼다고 적는 것은 새 탭을 찾았을 때만. 채팅을 끈 뒤 새 탭이 안 뜨면 그 대화는 어디에도 없다
        cs = [p for p in g if p.get('kind') == 'chat']
        if cs:
            (CHATS_MOVED if q else CHATS_LOST).add(cs[0]['sid'])
            if q:
                log(label, '채팅 모드 세션을 터미널 탭으로 옮김', cs[0]['name'], cs[0]['sid'])
            elif cs[0]['pid'] in STUCK:   # 끄지 못했거나 꺼졌는지 모름: 옛 프로세스가 살아 있을 수 있어 손으로 --resume 하면 둘이 같이 쓴다
                log(label, f"채팅 모드 세션을 끄지 못함(pid {cs[0]['pid']} 을 먼저 끈 뒤 다시 열어야 함, 지금 --resume 하지 말 것):", cs[0]['name'], cs[0]['sid'])
            else:
                log(label, '채팅 모드 세션 옮기기 실패(대화가 안 열려 있음, 손으로 --resume 필요):', cs[0]['name'], cs[0]['sid'])
    return len(bad)


def check(t):
    ps = procs()
    cs = [c for c in chats() if c['sid']]  # 대화 ID 없는 채팅(Orca 모델 목록 확인 같은 잠깐 뜨는 것)은 보지 않는다
    sids = [p['sid'] for p in ps]
    res = dict(total=len(ps),
               wrong_account=[p['name'] for p in ps if not is_target_cfg(p['cfg'], t) and p['sid'] not in IDLE_LEFT],
               idle_left=sorted({p['name'] for p in ps + cs if p['sid'] in IDLE_LEFT}),   # 계정이 같아도(모델만 바꾼 --all) 옛 꼴일 수 있어 적는다
               overlap=sorted({p['name'] for p in ps if sids.count(p['sid']) > 1}),
               no_sid=[p['pid'] for p in ps if not p['sid']])
    if FORCE_BYPASS:
        res['not_bypass'] = [p['name'] for p in ps if not p['bypass'] and p['sid'] not in IDLE_LEFT]
    if FORCE_REMOTE:
        res['no_remote'] = [p['name'] for p in ps if not p['remote'] and p['sid'] not in IDLE_LEFT]
    live = set(sids) | {c['sid'] for c in cs}
    if WIN:   # 어느 탭인지 못 좁힌(UNMANAGED) 세션도 살아 있다: 같은 대화가 다른 프로세스로도 떠 있으면 겹침이다
        um = [u for u in UNMANAGED.values() if u.get('sid')]
        res['overlap'] = sorted(set(res['overlap']) | {u['name'] for u in um if u['sid'] in live or sum(1 for v in um if v['sid'] == u['sid']) > 1})
    res.update(chat_wrong_account=[c['name'] for c in cs if not is_target_cfg(c['cfg'], t) and c['sid'] not in IDLE_LEFT],
               chat_overlap=sorted({c['name'] for c in cs if c['sid'] in sids}),
               chat_lost=sorted((CHATS_MOVED | CHATS_LOST) - live))
    return res


def write_cache(t):
    d = dict(home=t['home'], default=t['default'], email=t['email'], org=t['org'], id=t['id'], at=time.time())
    os.makedirs(os.path.dirname(CACHE), exist_ok=True)
    with private_open(CACHE + '.tmp') as w:
        json.dump(d, w, ensure_ascii=False)
    os.replace(CACHE + '.tmp', CACHE)


def reopen_by_hand_list():
    # 어느 탭인지 못 좁혀 끄지 않은 세션(UNMANAGED). 마지막 procs() 한 번으로 다시 만든 것이라 죽은 PID · 이미 다시 연 대화는 없다.
    # 같은 대화가 다른 프로세스로도 살아 있으면 그것은 진짜 겹침이라 빼지 않고 그대로 낸다(check 의 overlap 에도 센다)
    procs()
    return sorted(f"{u['name']}(pid {u['pid']}, {u['cwd']})" for u in UNMANAGED.values())


def close_first_list():
    # 끈 뒤에도 살아 있거나 꺼졌는지 모르는 세션(STUCK). 손으로 --resume 하면 숨은 옛 프로세스와 둘이 같이 쓰므로 먼저 끄게 안내한다.
    # 그 PID 가 이제 죽었으면(False) 빼고, 모르면(None) 남긴다
    return sorted(f"pid {u['pid']} 을 먼저 끈 뒤 다시 열기: {u['name']}({u['cwd']})" for u in STUCK.values()
                  if winproc.alive(u['pid'], STARTS.get(u['pid'])) is not False)


# 한 번에 하나만 돈다(작성자 맥: 앞 전환이 점검을 도는 중에 또 띄워 두 실행이 같은 탭들을 따로 다시 열었다. 같은 대화가 두 프로세스로
# 열렸고, 앞 실행은 지휘자가 꺼졌다고 보고 옛 대화 ID 로 지휘자를 하나 더 열었다)
LOCK = os.path.join(STATE, 'account-switch.lock')


def other_run():
    try:
        pid = int(open(LOCK).read().split()[0])
    except Exception:
        return None
    if pid == os.getpid():
        return None
    if WIN:   # 윈도우는 PID 를 빨리 재사용해서 살아 있나만 보면 남은 잠금 파일로 영영 못 돈다. 명령줄로 같은 도구인지 보고, 모름은 막지 않는다
        st, row = winproc.info(pid)
        return pid if st == 'ok' and 'account-switch.py' in (row or {}).get('cmdline', '') else None
    return pid if 'account-switch.py' in sh('ps', '-o', 'command=', '-p', str(pid)) else None


def take_lock():
    with open(LOCK, 'w') as f:
        f.write(f'{os.getpid()} {TS}\n')

    def drop():
        try:
            if open(LOCK).read().split()[0] == str(os.getpid()):
                os.remove(LOCK)
        except Exception:
            pass
    import atexit
    atexit.register(drop)


# ---------- 실행 ----------
c = accounts()
PROFILE_HOMES[:] = sorted({a['home'] for a in c.get('accounts') or [] if a.get('home') and os.path.isdir(a['home'])}
                          | set(glob.glob(os.path.join(PROFILES, '*', 'home'))))
if LIST:
    print('개인(개인 · system · 기본):', c.get('systemDefaultEmail') or '맥 기본 로그인')
    for n, rule in ALIASES.items():
        if rule.get('system') is True:
            print(f'{n}: 개인')
            continue
        cand = [a.get('email', '?') for a in c.get('accounts') or [] if match(rule, a)]
        print(f'{n}:', ', '.join(cand) if len(cand) == 1 else f'맞는 계정 {len(cand)}개(1개여야 함) {cand}')
    print('Orca 계정:', ', '.join(f"{a.get('email', '?')}({(a.get('id') or '')[:8]})" for a in c.get('accounts') or []) or '없음')
    sys.exit(0)
if not pos and not FIX:
    sys.exit('대상 계정을 적어라: account-switch.py <이름 | 이메일 | 계정 ID | 개인> [--dry] / --fix [--dry] / --list / --help')
_busy_run = other_run()
if _busy_run:
    sys.exit(f'이미 계정 전환이 돌고 있음(pid {_busy_run}, 기록 {LOG}). 끝나기를 기다리거나, 그 실행을 멈추려면 명령줄을 확인한 뒤 그 pid 만 끄고 다시 돌린다.')
os.makedirs(STATE, mode=0o700, exist_ok=True)
try:
    os.chmod(STATE, 0o700)
except OSError:
    pass
cur = c.get('activeAccountId')
t = resolve_target(c, (cur or 'system') if FIX else pos[0])
me = resolve_me()
before = procs()
BEFORE_PIDS = {p['pid'] for p in before}
trust_all = plan_trust(t)
trust = trust_all if MERGE_TRUST else {}   # 기본은 안 옮긴다(폴더 신뢰 창을 건너뛰게 되는 것이라 --merge-trust 를 줄 때만)
chrome = plan_chrome(t)
gaps = share_gaps(t)
names = {p['sid']: p['name'] for p in before if p['sid']}
_chats0 = chats()   # 한 번만 받아 이름 · 백그라운드 · 예약 · dry 에 같이 쓴다(윈도우는 부를 때마다 프로세스 전체 조회라 느리고, 두 번 받으면 목록이 어긋날 수 있음)
names.update({c['sid']: c['name'] for c in _chats0 if c['sid'] and c['sid'] not in names})  # 채팅 모드 세션 이름도 기록에 쓰게
READ_BEFORE.update(w.get('path') for w in worktrees() if w.get('path') and not w.get('unread'))
MY_SID = next((p['sid'] for p in before if p['pid'] == me), None)
MY_P = next((p for p in before if p['pid'] == me), None)  # 지휘자가 도중에 꺼져도 같은 대화 · 폴더 · 옵션으로 다시 열려고 적어 둔다
others = [p for p in before if p['sid'] and p['pid'] != me]
BUSY.update(p['sid'] for p in others if p['busy'])
# 시작 때 일하던 채팅도 넣는다(옮긴 새 탭이 다음 차례에 계정 복사 창에 걸려도 쉬는 세션으로 남기지 않고, 다시 열 때 이어하기 지시를 넣게).
# sweep 이 실제로 옮길 채팅(대상 계정이 아닌 것)만: 대상 계정에서 일하는 채팅은 그대로 두므로, 넣으면 같은 대화의 쉬는 터미널 탭까지
# 일하는 세션으로 보여 다시 열고 이어하기 지시를 넣어 한 대화를 두 곳이 같이 잇게 된다
BUSY.update(c['sid'] for c in _chats0 if c['sid'] and c['pid'] != me and c.get('busy') and not is_target_cfg(c['cfg'], t))
# 채팅 모드 세션도 본다(예약 · 백그라운드가 걸린 채 쉬는 채팅을 쉬는 세션으로 걸러 옛 계정에 남기지 않게)
_seen = [p['sid'] for p in others] + [c['sid'] for c in _chats0 if c['sid'] and c['pid'] != me]
BG.update({s: open_bg(s) for s in _seen})
CRONS.update({s: open_crons(s) for s in _seen})
busy = sorted({names.get(s, s) for s in BUSY})
bg = {names.get(s, s): v for s, v in BG.items() if v}
crons = {names.get(s, s): v for s, v in CRONS.items() if v}
# 같은 대화가 터미널 탭과 채팅으로 같이 떠 있으면 sweep 은 겹침으로 묶어 정리하므로 dry 도 쉬는 세션으로 치지 않는다
_sids = [p['sid'] for p in others] + [c['sid'] for c in _chats0 if c['sid'] and c['pid'] != me and (not is_target_cfg(c['cfg'], t) or not c['busy'])]
_idle_dry = [] if ONLY or INCLUDE_IDLE else [p for p in others if _sids.count(p['sid']) == 1 and not working(p)]
todo = sorted({p['name'] for p in others if needs(p, t) and (not ONLY or only_hit(p['name'])) and p not in _idle_dry}) if FIX else None
# 쉬는 세션 가운데 실제로 다시 열 일이 있는 것만 보인다(이미 대상에 맞게 떠 있는 쉬는 세션은 sweep 도 건드리지 않음)
_idle_show = sorted({p['name'] for p in _idle_dry if needs(p, t)})
log('계획', '정리만(--fix)' if FIX else '', f"대상 {t['email'] or '개인'}({t['org'] or '개인'})", f"지금 {'개인' if not cur else cur[:8]}",
    f'세션 {len({p["sid"] for p in before})}개', f'일하는 중 {len(busy)}', f'예약 있는 세션 {len(crons)}',
    f'신뢰 추가 {len(trust)}' + ('' if MERGE_TRUST else f'(안 옮김, 옮길 수 있는 폴더 {len(trust_all)}개)'), f'크롬 설정 {len(chrome)}', f'지휘자 pid {me}')
if trust_all and not MERGE_TRUST:
    log('폴더 신뢰는 옮기지 않음: 다른 계정 프로필에서 신뢰한 폴더가 이 계정에는 없음', f'{len(trust_all)}개',
        '(옮기면 그 폴더를 열 때 폴더 신뢰 확인 창이 안 뜸. 옮기려면 --merge-trust. 안 옮기면 처음 열 때 창이 한 번 뜸)')
if CONF_BYPASS and not FORCE_BYPASS:
    log('설정에 승인 생략 늘 켜기(skip_permissions)가 있지만 이번 실행에는 --skip-permissions 가 없어 적용하지 않음: 세션마다 쓰던 모드를 그대로 지킴(확인 모드였던 세션은 확인 모드로 열림)')
if FORCE_BYPASS:
    _was_ask = sorted({p['name'] for p in before if p['sid'] and not p['bypass']})
    log('주의: --skip-permissions: 승인 생략(모든 확인 창 건너뜀)이 아니던 세션', f'{len(_was_ask)}개도 승인 생략으로 다시 열림:', ', '.join(_was_ask) or '없음')
if gaps:
    log('주의: Orca 가 대상 프로필에 개인 ~/.claude 를 아직 나눠 주지 않음:', ' '.join(gaps),
        '(Orca 를 최신으로 올리고 그 계정을 한 번 고르면 Orca 가 준비한다. 이 도구는 링크를 만들지 않는다)')
if PREP:
    do_trust(t, trust)
    do_chrome(t, chrome)
    log('폴더 신뢰 · 크롬 설정만 맞춤', t['email'] or '개인')
    sys.exit(0)
if DRY:
    if FIX:
        print('다시 열 세션(계정 다름' + (' · 승인 생략 아님' if FORCE_BYPASS else '') + (' · 원격 꺼짐' if FORCE_REMOTE else '') + '):',
              ', '.join(todo) or '없음')
    if _idle_show:
        print(f'쉬는 세션(다시 열지 않음, 일을 줄 때 {fix_hint()} 로 엶):', ', '.join(_idle_show))
    if SETMODEL or SETEFFORT:
        print('다시 열 때 모델 · 노력:', SETMODEL or '쓰던 대로', '·', SETEFFORT or '쓰던 대로')
    print('일하는 중(다시 열 때 이어하기 지시를 넣음):', ', '.join(busy) or '없음')
    print('끊길 백그라운드 · Monitor(지시에 목록을 넣음):', json.dumps(bg, ensure_ascii=False) if bg else '없음')
    print('살아 있어야 할 세션 예약(지시에 CronList 확인을 넣음):', json.dumps(crons, ensure_ascii=False) if crons else '없음')
    print('넣을 폴더 신뢰:', len(trust), '개' + ('' if MERGE_TRUST else f'(안 넣음. 다른 계정에서 신뢰한 폴더 {len(trust_all)}개를 넣으려면 --merge-trust)'))
    for _k in sorted(trust_all)[:30]:
        print('  ' + ('넣음 ' if MERGE_TRUST else '안 넣음 ') + _k)
    if len(trust_all) > 30:
        print(f'  ... 외 {len(trust_all) - 30}개')
    print('넣을 크롬 설정:', (', '.join(chrome) or '없음(이미 맞음)') if CHROME else '안 함(설정 chrome 꺼짐)')
    if CONF_BYPASS and not FORCE_BYPASS:
        print('설정에 승인 생략 늘 켜기가 있지만 --skip-permissions 를 안 줘서 적용 안 함(세션마다 쓰던 모드 그대로)')
    if FORCE_BYPASS:
        print('승인 생략이 아니던 세션도 승인 생략(모든 확인 창 건너뜀)으로 열림:', ', '.join(sorted({p['name'] for p in before if p['sid'] and not p['bypass']})) or '없음')
    print('다시 열 때 꼴:', '승인 생략 늘' if FORCE_BYPASS else '승인 생략은 쓰던 대로', '·',
          '원격 늘' if FORCE_REMOTE else '원격은 쓰던 대로', '·', '크롬 늘' if CHROME else '크롬은 쓰던 대로')
    cs = _chats0
    _term = {p['sid'] for p in others}
    print('채팅 모드 세션(계정 다르면 터미널 탭으로 옮김, 쉬는 채팅은 남김):',
          ', '.join(f"{c['name']}({chat_state(c, t, _term, me)})" for c in cs) or '없음')
    if WIN:
        print('다시 열어 주세요(윈도우: 어느 탭인지 못 좁혀 끄지 않음):', ', '.join(f"{u['name']}(pid {u['pid']})" for u in UNMANAGED.values()) or '없음')
    sys.exit(0)

if not FG and WIN:   # 윈도우는 fork 가 없어 자기를 --fg 로 새 프로세스에 띄우고 빠진다(보이지 않는 콘솔, 기록 파일로 출력)
    # DETACHED_PROCESS(콘솔 없음)로 띄우면 자식이 부르는 PowerShell · taskkill · orca.exe 마다 윈도우가 새 콘솔 창을 띄운다.
    # CREATE_NO_WINDOW 는 보이지 않는 콘솔을 주고 손자 프로세스가 그것을 물려받는다. 새 프로세스 묶음이라 부모 탭의 Ctrl+C 도 닿지 않음
    lg = private_open(LOG, 'a')
    subprocess.Popen([sys.executable, '-I', os.path.abspath(__file__)] + args + ['--fg'], stdin=subprocess.DEVNULL, stdout=lg, stderr=lg,
                     creationflags=0x08000000 | 0x00000200, close_fds=True, env=win_detach_env(me))
    print(f'뒤에서 시작함. 기록: {LOG}')
    sys.exit(0)
if not FG:  # 지휘자 세션이 닫혀도 끝까지 가게 떼어 낸다
    if os.fork():
        print(f'뒤에서 시작함. 기록: {LOG}')
        sys.exit(0)
    os.setsid()
    if os.fork():
        os._exit(0)
    fd = os.open(LOG, os.O_WRONLY | os.O_APPEND | os.O_CREAT, 0o600)
    os.fchmod(fd, 0o600)
    os.dup2(fd, 1), os.dup2(fd, 2)
    DETACHED = True

if other_run():   # 떼어 내는 사이에 다른 실행이 잡았으면 물러난다
    log('이미 계정 전환이 돌고 있어 이번 실행은 멈춤', 'pid', other_run())
    sys.exit(0)
take_lock()
log('시작', TS, '정리만(--fix)' if FIX else '')
if IGNORED_IDLE:
    log('--idle-only 는 계정 바꾸기에 쓰지 않아 무시함: 일하는 세션도 바로 옮기고 이어하기 지시를 넣는다')
do_trust(t, trust)
do_chrome(t, chrome)
if not FIX:
    r = sh(O, 'account', 'select', '--agent', 'claude', '--account', t['sel'], '--json')
    log('Orca 계정 선택', t['sel'], 'ok' if '"ok": true' in r or '"ok":true' in r else r[:200])
    write_cache(t)
sweep(t, me, '1차')
if not FIX:
    time.sleep(90)
    sweep(t, me, '2차(90초 뒤, Orca 가 늦게 연 탭)')
if me and not NOSELF and (not ONLY or WITHSELF):
    mine = [p for p in procs() if p['pid'] == me]
    if not mine and MY_SID:
        # 작성자 맥 전환에서 지휘자가 시작 직후 꺼졌는데 이 단계가 "mine 없음"으로 그냥 지나가 14분 동안 지휘자가 없었다.
        # 같은 대화가 이미 다른 탭으로 열려 있으면 그것을 지휘자로 보고, 없으면 같은 대화로 새로 연다
        same = [p for p in procs() if p['sid'] == MY_SID]
        if same:
            me, mine = same[0]['pid'], same[:1]
            log('지휘자가 다른 탭으로 열려 있음', 'pid', me)
        elif MY_P:
            log('지휘자가 전환 도중 꺼짐: 같은 대화로 다시 엶', MY_SID)
            q = reopen([MY_P], t, me=True)
            me = q['pid'] if q else me
    if mine and any(needs(p, t) for p in mine):
        log('지휘자 차례: 쉬면 다시 엶')
        q = reopen(mine, t, me=True)
        me = q['pid'] if q else me
if not FIX:
    time.sleep(max(0, 300 - 90))
    sweep(t, me, '3차(5분 뒤)')
# 계정 복사 확인 창이 뜬 탭은 읽음으로 되돌리지 않는다: 당번 감시가 먼저 Orca 알림에 띄웠으면 그 표시까지 지워진다
if TO_READ:
    TO_READ.difference_update({wt_path(p['cwd']) for p in procs() if gate_state(p.get('handle'))})
restore_read()
cb = chrome_probe(t) if CHROME else None
if CHROME:
    log('크롬:', f'브라우저 {cb}개 보임' if cb else ('확인 실패' if cb is None else '새 계정에서 브라우저가 안 보임(사용자 할 일: 크롬 확장 프로그램을 새 계정으로 로그인하거나 아무 세션에서 /chrome → Reconnect extension)'))
res = dict(at=TS, fix=FIX, target=t, busy=busy, background=bg, crons=crons,
           continued=sorted(names.get(s, s) for s in PROMPTED), chats_moved=sorted(names.get(s, s) for s in CHATS_MOVED), check=check(t), chrome_browsers=cb if CHROME else '확인 안 함',
           share_gaps=gaps)
if WIN:   # 윈도우는 어느 탭인지 못 좁힌 세션 · 끄지 못한 세션을 끄지 않고 이 목록으로 남긴다
    res['reopen_by_hand'] = reopen_by_hand_list()
    res['kill_first_then_reopen'] = close_first_list()
# 끝날 때도 아직 계정 복사 확인 창에 있는 탭. 2.1.345 는 창1 에서 사용자가 「Copy to … and continue」를 고르면 바로 복사되고,
# 2.1.340 은 창2 에서 Continue 를 눌러야 복사된다. 탭마다 Orca 알림에 띄우고(창에는 어떤 키도 넣지 않음), 못 띄운 탭만 bell_failed 로 남겨 글로 알린다
_gated = [(CONSENT.get(p['sid']) or orca_name(p['cwd']) or p['name'], p) for p in procs() if gate_state(p.get('handle'))]
res['consent_wait'] = sorted({n for n, _ in _gated})
res['bell_failed'] = sorted({n for n, p in _gated if not bell(p)})
if res['bell_failed'] and orca_bell.why_not():
    res['bell_hint'] = orca_bell.why_not()
with private_open(LAST) as w:
    json.dump(res, w, ensure_ascii=False, indent=1)
if res['consent_wait']:
    log('사용자 동의 대기(계정 복사 확인 창, 사용자 몫):', ', '.join(res['consent_wait']), '| Orca 알림에 못 띄움:', ', '.join(res['bell_failed']) or '없음', res.get('bell_hint', ''))
log('끝', '이어하기 지시:', ', '.join(res['continued']) or '없음', json.dumps(res['check'], ensure_ascii=False))
if me and not NOSELF and (not ONLY or WITHSELF):
    h = next((p['handle'] for p in procs() if p['pid'] == me), None)
    # 슬랙 지휘 봇은 지휘자 폴더의 탭 가운데 제목이 Orca 이름과 같은 탭만 지휘자로 본다. 다시 열 때 같은 폴더에 탭이 둘이면
    # 「<이름> 2」가 붙어 봇이 지휘자 답을 막을 수 있다. 끝에 탭 제목을 Orca 이름으로 되돌린다(같은 이름이면 그대로)
    _want = orca_name(MY_P['cwd']) if MY_P else None
    if h and _want:
        sh(O, 'terminal', 'rename', '--terminal', h, '--title', _want)
    if h and input_has(h, '/remote-control') and not (gate_state(h) or dialog_up(h)):
        remote_enter(h)   # 예비 명령 글자가 늦게 입력 칸에 들어감: 그대로 실행해 비운다(알림이 그 글자 뒤에 붙어 엉뚱한 명령이 되지 않게)
    if h and (gate_state(h) or dialog_up(h) or input_has(h, '/remote-control')):
        # 지휘자 탭이 계정 복사 확인 창 · 권한 확인 창 등: 글 · Enter 를 넣으면 창의 기본값(Go Back · Yes)이 눌린다
        log('지휘자 탭이 선택 창이거나 입력 칸이 비지 않아 끝 알림을 안 넣음(창을 닫은 뒤 account-switch-last.json 을 볼 것)')
    elif h:
        sh(O, 'terminal', 'send', '--terminal', h, '--text',
           '[지휘자 자동 알림] 계정 전환(정리) 스크립트가 끝났다. 일하던 세션 · 예약이나 백그라운드가 있던 세션은 다시 열 때 이어하기 지시를 넣었다(continued). '
           'docs/conductor.md "계정 바꾸기" 절대로 .claude/conductor/state/account-switch-last.json 의 check · chrome_browsers · share_gaps, '
           'consent_wait(계정 복사 확인 창에 남은 탭: 「Copy to … and continue」 고르기 · Continue 는 사용자 몫이라 누르지 않는다. 탭마다 Orca 알림에 띄웠으니 글로 또 알리지 말고, 못 띄운 bell_failed 의 탭만 까닭 bell_hint 와 함께 한 번에 알린다. 눌린 뒤 그 탭 화면에 이어하기 지시가 안 보일 때만 넣는다: 다시 여는 명령에 이미 넣었으면 동의 뒤 그대로 돈다)를 보고 사용자에게 보고한다.', '--enter')
