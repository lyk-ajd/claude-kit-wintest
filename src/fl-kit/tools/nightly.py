"""저녁 일괄: 하루치 사람 메시지 → 1차 거름(Haiku) → 확정(Opus, 앞뒤 대화) → 원인 · 고칠 안(Opus, 규칙 파일 읽음) → 아침 보고.

  python3 -I tools/nightly.py                 오늘(정오 전이면 어제) 대화. 전날 늦은 메시지도 아직 안 본 것은 같이 본다
  python3 -I tools/nightly.py --date 2026-11-20
  python3 -I tools/nightly.py --plan          모델을 부르지 않고 볼 메시지 수만
  python3 -I tools/nightly.py --dry           끝까지 돌리되 상태(본 메시지 · 관찰함 · 낸 기억)를 갱신하지 않음. 보고서에 시험 실행 표시
  python3 -I tools/nightly.py --max-weight 3000000   하룻밤 가중 상한(usage-watch 식). 넘으면 멈추고 남은 것은 다음 밤
  python3 -I tools/nightly.py --dry --limit 20       시험용: 앞 20건만
  python3 -I tools/nightly.py --redo-list            실행기용: 앞 실행이 끝까지 못 돈 날짜(먼저 다시 돌릴 것), 한 줄에 하나
  python3 -I tools/nightly.py --date 2026-11-20 --redo   실행기용: 그 날짜 다시 돌림(볼 메시지가 없으면 보고서 없이 목록에서 뺌)
  python3 -I tools/nightly.py --fail-rec [같은 인자]      실행기용: 그 실행이 실패했을 때 알림판 실패 줄의 추천 한 줄(다시 돌림 목록 · 시도 수 · 그만둔 날짜를 보고 고름)

규칙 파일은 고치지 않는다. 안은 reports/<날짜>.md 와 state/nightly/<날짜>.json 에만.
"""
import argparse
import collections
import datetime as dt
import difflib
import glob
import hashlib
import json
import os
import re
import sys
import time
import traceback

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import checks as K  # noqa: E402
import common as C  # noqa: E402
import ledger as G  # noqa: E402
import pipeline as P  # noqa: E402
import selfimp as S  # noqa: E402

USAGE = os.path.join(C.STATE, 'usage.jsonl')
DONE = os.path.join(C.STATE, 'done-ids.txt')
OBSERVE = os.path.join(C.STATE, 'observe.jsonl')
REJECTED = os.path.join(C.STATE, 'rejected.jsonl')
MEM_RETRY = os.path.join(C.STATE, 'memory-retry.txt')  # 안이 버려져 한 번 더 볼 기억(두 번째도 버려지면 본 것으로)
MEM_SEEN = os.path.join(C.STATE, 'memory-seen.txt')
INBOX = os.path.join(C.STATE, 'inbox.jsonl')
DECISIONS = os.path.join(C.STATE, 'decisions.jsonl')
NIGHTLY = os.path.join(C.STATE, 'nightly')
SLACK_SINCE = os.path.join(C.STATE, 'slack-since.txt')  # 슬랙 지휘 봇 글을 처음 읽은 날
ISSUED_IN_PROMPT = 40  # 지시문에는 답 전 안 모두와 최근 40개(안 하나 약 450자). 코드 거름은 전부로. 글자 합은 pipeline.fit_ctx 가 다시 줄임
DUP_RATIO = 0.6  # 같은 파일에서 바꿀 글이 이만큼 닮으면 같은 안(작성자 맥에서 이틀 동안 낸 안 8개끼리 최대 0.37)
YES_RATIO = 0.9  # 예로 받은 안은 반영 전 밤에 거의 같은 글이 다시 나올 때만 같은 안
ADD_NEAR, ADD_RATIO = 5, 0.45  # 줄더함끼리는 넣을 자리가 5줄 안이고 0.45 닮으면 같은 안(재생 61개: 헛잡음 0, 0.40 이면 헛잡음 2)
DEFAULT_MAX = 3_000_000  # 11-20 시험: 30건에 0.22M, 하루 최대 205건이어도 약 1.5M
MAX_PROPS = 10
MEM_PER_NIGHT = 12
LOOKBACK = 2  # 그날 앞 며칠의 안 본 메시지도 같이(늦은 밤 메시지 · 상한으로 남은 것)
# 주인이 따로 있는 규칙 파일: 예여도 지휘자가 바로 고치지 않고 그 프로젝트로 넘긴다(그 프로젝트가 점검 뒤 반영).
# 어떤 문서를 한 프로젝트가 시험 · 점검한 뒤에만 넣기로 했으면 config/local.json 의 owners 에 적는다.
# 예: {"owners": {"~/.claude/docs/planning-docs.md": "기획 문서 점검(~/orca/projects/<이름>)"}}
OWNERS = C.conf().get('owners') or {}
WHO = C.conf().get('decider') or '지휘자'  # 안에 추천을 붙여 묻는 쪽. 지휘자가 없는 PC 는 사용자가 아침에 보고서를 직접 본다
# 결정 기록 명령(보고서 · 결정 요청 줄). 윈도우에는 python3 · ~ 가 없어 이 PC 의 파이썬과 설치 경로를 그대로 적는다.
# 받는 지휘자 세션은 Claude Code 의 Bash 도구로 돌리고, 그 도구는 윈도우에서 Git Bash 라(공식 문서) 따옴표 + / 경로 꼴(cmd 에서도 됨)
DECIDE = ('python3 -I ~/Agents/feedback-loop/tools/decide.py' if not C.WIN
          else '"{}" -X utf8 -I "{}"'.format(sys.executable.replace('\\', '/'),
                                             os.path.join(C.AGENT_HOME, 'tools', 'decide.py').replace('\\', '/')))
JUDGE_MIN = 200_000  # 쓸모 판정 몫: 앞 단계가 상한을 거의 썼어도 이만큼은 쓴다(안 10개에 약 0.1M, 추천의 질이 먼저라 앞 단계가 상한을 써도 남김)
WHO_AT, LOGIN_AT = '@@WHO@@', '@@LOGIN@@'  # 우리가 쓰는 안내 문장에서 정하는 사람 이름 자리. 다 만든 글에서 「지휘자」를 바꾸면 규칙 글 · 근거 · 경로까지 바뀐다
REPORT_AT = '@@REPORT@@'  # 결정 요청 줄의 보고서 자리(같은 날 두 번째 실행이면 파일 이름이 -2 라서 저장할 때 채움)
# 끝까지 못 돈 날짜(모델 부르기 실패 · 멈춤 · 상한 · 실행이 꺼짐)는 다음 실행이 먼저 다시 돌린다
# (실패한 밤 뒤 아무도 다시 돌리지 않으면 그 날짜 메시지가 며칠째 판정 없이 남는다).
REDO = os.path.join(C.STATE, 'redo.json')
REDO_GAVEUP = os.path.join(C.STATE, 'redo-gaveup.jsonl')  # 그만둔 날짜: 다음 진짜 실행의 알림판 위험 줄로 한 번
REDO_TRIES = 3  # 처음 실행 + 다시 돌림 두 번까지. 그래도 못 끝내면 그만두고 알림판으로
MAX_REDO = 2  # 한 실행에서 다시 돌릴 날짜 수(오래된 것부터). 남으면 다음 실행
REDO_MIN = 500_000  # 하룻밤 상한이 이만큼도 안 남으면 다시 돌리기는 다음 실행으로(하루 치를 도는 데 보통 0.4~0.5M)
# 먼저 다시 돌리기는 실행기가 한다(맥 run.sh · 윈도우 run.ps1). 실행기 글을 보고, 안 하는 옛 실행기면 목록을 적지 않고 예전처럼
# 「다음 밤에 다시 봄」(앞 2일 안)으로 적는다. 하지 않을 일을 보고서 · 알림판에 약속하지 않게
def _runner_redo():
    try:
        with open(os.path.join(C.AGENT_HOME, 'run.ps1'), encoding='utf-8-sig') as f:
            return '--redo-list' in f.read()
    except (OSError, ValueError):
        return False


AUTO_REDO = not C.WIN or _runner_redo()
REDO_SAY = '다음 실행이 이 날짜를 먼저 다시 돌려 봄' if AUTO_REDO else '다음 밤에 다시 봄(앞 2일 안)'
RUN_SECS = 7200  # 실행기가 마감(FEEDBACK_LOOP_DEADLINE)을 안 주면(손으로 · 윈도우) 시작부터 2시간(run.ps1 상한과 같음)
BY_USER = C.conf().get('decider') == '사용자'  # 이 PC 는 모든 안을 사용자가 정함(지휘자는 묻기만)
USER_YES = ' "사유" --by 사용자' if BY_USER else ''
NIGHT_AT = '@@NIGHT@@'  # decide 명령의 밤 자리: 같은 날 두 번째 실행이면 <날짜>-2 (안 번호가 P1 부터 다시라 날짜만 쓰면 첫 실행 안에 답이 붙음)


def owner(f):
    """주인이 따로 있는 파일이면 그 주인. 모델이 절대 경로 · 빈칸을 붙여 내도 맞춘다."""
    f = C.file_id(str(f or '').strip())
    return next((v for k, v in OWNERS.items() if C.file_id(k) == f), None)
MARK = re.compile(r'^> (CLAUDE\.md 로 옮김|MD 로 올릴 것|기억에 둠)', re.M)


def log(s, out=None):
    line = f'{dt.datetime.now():%F %H:%M:%S} {C.safe(str(s))}'
    print(line, flush=True, file=out or sys.stdout)
    os.makedirs(C.STATE, exist_ok=True)
    with open(os.path.join(C.STATE, 'nightly.log'), 'a') as f:
        f.write(line + '\n')


def load_redo():
    try:
        with open(REDO, encoding='utf-8') as f:
            d = json.load(f)
    except (OSError, ValueError):
        return {}
    return {k: v for k, v in d.items() if re.fullmatch(r'\d{4}-\d{2}-\d{2}', k) and isinstance(v, dict)} if isinstance(d, dict) else {}


def save_redo(d):
    os.makedirs(os.path.dirname(REDO), exist_ok=True)
    tmp = REDO + '.tmp'
    with open(tmp, 'w', encoding='utf-8') as f:
        json.dump(C.safe(d), f, ensure_ascii=False, indent=1, sort_keys=True)
    os.replace(tmp, REDO)


def redo_note(day, why, start=False):
    """그 날짜를 다시 돌림 목록에 적는다. start 는 모델을 부르기 전: 시도 수를 올리고, 실행이 꺼져도(rc 142 · 143) 목록에 남는다."""
    d = load_redo()
    now = dt.datetime.now(C.KST).isoformat(timespec='seconds')
    e = d.get(day) or {'tries': 0, 'first': now}
    e['tries'] = int(e.get('tries') or 0) + (1 if start else 0)
    e['why'], e['at'] = why, now
    d[day] = e
    save_redo(d)


def redo_clear(day):
    d = load_redo()
    if d.pop(day, None) is not None:
        save_redo(d)


def redo_list(today):
    """다시 돌릴 날짜: 오래된 것부터 MAX_REDO 개(오늘 밤 날짜는 이 실행이 보니 뺌). REDO_TRIES 번 돌린 날짜는 그만두고 REDO_GAVEUP 에."""
    d = load_redo()
    gave = sorted(k for k, v in d.items() if int(v.get('tries') or 0) >= REDO_TRIES)
    if gave:
        with open(REDO_GAVEUP, 'a', encoding='utf-8') as f:
            for k in gave:
                f.write(json.dumps(C.safe({'day': k, 'tries': d[k].get('tries'), 'why': d[k].get('why')}), ensure_ascii=False) + '\n')
                # 표준 출력은 실행기가 날짜 목록으로 읽으니 기록 줄은 표준 오류로
                log(f'다시 돌리기 그만둠: {k} {d[k].get("tries")}번 돌려도 못 끝냄({d[k].get("why")}) → 다음 실행 알림판 위험 줄로', sys.stderr)
                d.pop(k)
        save_redo(d)
    return sorted(k for k in d if k != today)[:MAX_REDO]


def fail_rec(day, auto):
    """실패한 실행의 알림판 줄 추천. 「손으로 할 것 없음」은 다음 실행이 그 날짜를 실제로 다시 돌릴 때만.
    읽기에서 매번 죽으면 보고서(그만둠 알림 자리)에 닿지 못하니, 마지막 시도 · 그만둔 날짜는 이 줄에 싣는다(지울 때는 보고서가)."""
    r = load_redo().get(day) if auto else None
    n = int((r or {}).get('tries') or 0)
    if r and n < REDO_TRIES:
        rec = f'다음 실행이 그 날짜를 먼저 다시 돌림(손으로 할 것 없음, {n}/{REDO_TRIES}번째). 세 번 돌려도 안 되면 알림판에 따로 알림'
    elif r:
        rec = (f'{day} 대화는 {n}번 돌려도 못 끝내 다시 돌리기를 그만둠 → 지휘자가 state/run.log · state/nightly.log 로 까닭을 고친 뒤'
               f' 손으로 run.sh --date {day}')
    else:
        rec = '지휘자가 state/run.log · state/nightly.log 보고 손으로 다시 돌리기(이 실패는 다시 돌림 목록에 안 남음)'
    gave = sorted({g.get('day') for g in C.read_jsonl(REDO_GAVEUP) if g.get('day')} - {day}) if auto else []
    if gave:
        rec += f'. 앞서 다시 돌리기를 그만둔 날짜({", ".join(gave)})도 까닭을 고친 뒤 손으로 run.sh --date <날>'
    return rec


def night_spent():
    """실행기 한 번(앞 날짜 다시 돌리기 + 그날)이 이미 쓴 가중. 하룻밤 상한을 나눠 쓰게."""
    try:
        start = float(os.environ.get('FEEDBACK_LOOP_START') or 0)
    except ValueError:
        return 0.0
    if not start:
        return 0.0
    return float(sum(r.get('weight', 0) for r in C.read_jsonl(USAGE) if r.get('ts', 0) >= start
                     and str(r.get('tag', '')).startswith('nightly-') and not str(r.get('tag', '')).endswith('-dry')))


def read_first(path):
    """파일 첫 줄이 날짜(YYYY-MM-DD)면 그 날, 아니면 ''."""
    try:
        with open(path, encoding='utf-8') as f:
            v = f.readline().strip()
    except OSError:
        return ''
    return v if re.fullmatch(r'\d{4}-\d{2}-\d{2}', v) else ''


def read_set(path):
    if not os.path.exists(path):
        return set()
    with open(path) as f:
        return {l.strip() for l in f if l.strip()}


def add_set(path, items):
    with open(path, 'a') as f:
        for i in items:
            f.write(i + '\n')


RAW = {}  # 잘라 쓴 기억 글 → 원래 앞 2,500자의 해시(본 기억 목록과 어긋나지 않게)


def mem_hash(body):
    if body in RAW:
        return RAW[body]
    return hashlib.md5(body.encode()).hexdigest()[:12]


def untreated_memories(seen):
    """처리 표시 없는 지침 기억(type: feedback). 최근 것부터 하룻밤 MEM_PER_NIGHT 개.
    11-20 시험 실행에서 오래된 것부터 보니 12개 모두 옛 프로젝트의 한 번 일이었다."""
    out = []
    for f in C.memory_files():
        if os.path.basename(f) == 'MEMORY.md':
            continue
        key = f.replace(C.HOME, '~')
        try:
            body = open(f, errors='ignore').read()
        except OSError:
            continue
        if mem_hash(body[:2500]) in seen:  # 본 것은 내용으로 가린다(복사본도 같이)
            continue
        if not re.search(r'^\s*type:\s*feedback\b', body, re.M) or MARK.search(body):
            continue
        cut = C._head(body, 2500)
        RAW.setdefault(cut, mem_hash(body[:2500]))
        out.append((os.path.getmtime(f), key, cut))
    out.sort(reverse=True)
    uniq, seen_body = [], set()
    for _, k, b in out:  # 프로젝트를 옮기며 같은 기억이 두 폴더에 복사된 것은 하나만
        h = mem_hash(b)
        if h not in seen_body:
            seen_body.add(h)
            uniq.append((k, b))
    return uniq


def inbox_count(days):
    n = collections.Counter()
    for r in C.read_jsonl(INBOX):
        d = dt.datetime.fromtimestamp(r.get('ts', 0), C.KST).date().isoformat()
        if d in days:
            n[d] += 1
    return n


CUTS = ('지우기', '되돌리기', '합치기')  # 있는 줄을 없애는 안: 새 글이 비거나 같을 수 있어 옛 줄로 가른다


def prop_key(p):
    if p.get('check_of'):  # 같은 규칙의 검사 안은 어느 파일에 냈든 같은 안
        return hashlib.md5(f'검사|{p["check_of"]}'.encode()).hexdigest()[:10]
    t = f'{p.get("file")}|{p.get("action")}|{p.get("new")}' + (f'|{p.get("old")}' if p.get('action') in CUTS else '')
    return hashlib.md5(t.encode()).hexdigest()[:10]


def issued_props(day, dry=False):
    """앞서 낸 안 가운데 아니오가 아닌 것(답 전 · 예). 시험 실행 결과는 넣지 않는다.
    오늘 밤 같은 교훈이 다시 나와도 사용자가 같은 안에 두 번 답하지 않게 분류에 넘기고 코드로도 거른다.
    진짜 실행은 날짜와 상관없이 낸 안을 모두 넣고(앞 날짜를 다시 돌려도 사용자가 본 뒤 밤 안이 다시 나가지 않게),
    시험 실행은 그날과 뒤 날짜를 뺀다(진짜 실행 뒤 같은 날 시험해도 모든 안이 이미 낸 안이 되지 않게)."""
    ans = {k: r.get('answer') for k, r in C.last_answers(C.said(DECISIONS))[0].items()}  # 두 번 답한 안은 마지막 답
    texts = {}

    def applied(p):
        f = os.path.expanduser(str(p.get('file') or ''))
        if f not in texts:
            try:
                texts[f] = _norm(open(f).read())
            except OSError:
                texts[f] = ''
        n = _norm(p.get('new'))
        return bool(n) and n in texts[f]
    out = []
    for f in sorted(glob.glob(os.path.join(NIGHTLY, '*.json'))):
        name = os.path.basename(f)[:-5]
        if name.endswith('-dry') or (dry and name[:10] >= day):
            continue
        try:
            d = json.load(open(f))
        except Exception:
            continue
        if d.get('dry'):
            continue
        for p in d.get('classify', {}).get('proposals', []):
            k = p.get('key') or prop_key(p)
            if ans.get(k) == 'no':
                continue  # 거절 보관으로 따로 넘긴다
            out.append({x: p.get(x) for x in ('pid', 'cause', 'action', 'file', 'line', 'old', 'new', 'trim', 'held', 'guard')}
                       | {'night': name, 'key': k, 'status': '예' if ans.get(k) == 'yes' or applied(p) else '답 전'})
    return out


def _norm(s):
    s = s if isinstance(s, str) else ('' if s is None else str(s))
    return re.sub(r'\s+', ' ', re.sub(r'\([^)]*\d{2}-\d{2}[^)]*\)', '', s or '')).strip()  # 날짜 · 원문 괄호는 빼고 견줌


def _same_file(a, b):
    return C.file_id(a) == C.file_id(b)


def _int(x):
    try:
        return int(x)
    except (TypeError, ValueError):
        return None


CHECK_NEW = re.compile(r'→ 검사 `[^`]+`\([^)]*초안 [0-9a-f]{6}\)')


def dup_of(p, prior):
    """앞서 낸 안(prior) 가운데 p 와 같은 안이면 그 안. 같은 열쇠, 같은 줄을 고침, 같은 파일에서 바꿀 글이 닮음,
    줄더함끼리 자리가 가깝고 닮음 가운데 하나.
    예로 받은 안: 반영된 줄(그 안의 새 글)을 더 고치는 안은 새 안. 반영 전이면 같은 옛 줄을 고치거나 글이 0.9 넘게 닮을 때 같은 안.
    거절한 안: 같은 옛 줄 조건은 쓰지 않는다(한 번 아니오 받은 줄을 다른 교훈으로 고치는 안까지 막지 않게)."""
    for q in prior:
        if q.get('key') and q.get('key') == prop_key(p):
            return q
        if not _same_file(p.get('file'), q.get('file')):
            continue
        pn, qn, po = _norm(p.get('new')), _norm(q.get('new')), _norm(p.get('old'))
        olds = {po, _norm((p.get('full') or {}).get('said'))} - {''}  # 옛 버전이 낸 안에는 모델이 적은 글이 남아 있음
        if CHECK_NEW.search(str(p.get('new') or '')) or CHECK_NEW.search(str(q.get('new') or '')):  # 검사 안은 초안까지 같을 때만 같은 안
            if pn == qn:
                return q
            continue
        if p.get('action') in CUTS or q.get('action') in CUTS:  # 지우는 안은 같은 갈래로 같은 줄을 건드릴 때만 같은 안
            if p.get('action') == q.get('action') and _norm(q.get('old')) in olds:
                return q
            continue
        same_old = p.get('action') == q.get('action') == '줄고침' and _norm(q.get('old')) in olds
        r = difflib.SequenceMatcher(None, pn, qn).ratio()
        if q.get('status') == '예':
            if p.get('action') == '줄고침' and po and po == qn:
                continue
            if (pn and pn == qn) or r >= YES_RATIO or same_old:
                return q
            continue
        if same_old and q.get('status') != '아니오':
            return q
        if r >= DUP_RATIO:
            return q
        lp, lq = _int(p.get('line')), _int(q.get('line'))
        if (p.get('action') == q.get('action') == '줄더함' and lp is not None and lq is not None
                and abs(lp - lq) <= ADD_NEAR and r >= ADD_RATIO):
            return q
    return None


PREV_RE = re.compile(r'(?:\d{4}-)?(\d{2}-\d{2}(?:-\d+)?)\s*(P\d+)')


def add_again(again, q, ids, new, by):
    """again(이름 → 줄)에 이미 낸 안 q 의 근거를 더한다. 같은 안에 두 번 붙으면 id 를 합친다."""
    name = f'{q["night"]} {q["pid"]}'
    g = again.setdefault(name, {'prev': name, 'status': q.get('status', ''), 'ids': [], 'new': '', 'by': [],
                                'file': q.get('file'), 'line': q.get('line'), 'action': q.get('action'), 'text': q.get('new'), 'old': q.get('old'),
                                'reason': q.get('reason', '')})
    g['ids'] += [i for i in ids if isinstance(i, str) and i not in g['ids']]
    # 새 글 후보는 답 전인 안에만. 예로 받은 안에 붙이면 사용자가 본 적 없는 글이 그대로 반영된다
    if q.get('status') != '예' and isinstance(new, str) and new.strip() and not g['new'] and _norm(new) != _norm(q.get('new')):
        c = C.with_lines({**{k: q.get(k) for k in ('action', 'file', 'line', 'old', 'trim', 'held', 'guard')}, 'new': new})
        if c.get('full'):
            c['full']['why'] = ''  # 이미 답한 안의 줄은 파일에서 바뀌었을 수 있다: 못 찾은 것만으로 빼지 않음
        if C.gate(c)[0]:
            g['cut'] = True  # 지키는 규칙에 닿는 새 글은 「지휘자가 둘 중 나은 글로 반영」에 실리지 않게 뺀다
        else:
            g['new'] = new
    if by not in g['by']:
        g['by'].append(by)


def model_again(rows, issued, log):
    """모델이 낸 again 줄을 이미 낸 안(거절한 안 포함)과 맞춰 본다. 맞는 안이 없거나 꼴이 틀린 줄은 버리고 기록에 남긴다."""
    by_name = {(str(q.get('night') or '')[5:], q.get('pid')): q for q in issued if q.get('night') and q.get('pid')}
    again, bad = {}, 0
    for g in rows if isinstance(rows, list) else []:
        m = PREV_RE.search(str(g.get('prev') or '')) if isinstance(g, dict) else None
        q = by_name.get((m.group(1), m.group(2))) if m else None
        ids = g.get('ids') if isinstance(g, dict) and isinstance(g.get('ids'), list) else []
        if not q or not ids:
            bad += 1
            continue
        add_again(again, q, ids, g.get('new'), '모델')
    if bad:
        log(f'모델 again 줄 {bad}개는 이미 낸 안과 맞지 않거나 근거가 없어 버림')
    return again


def live_rejected():
    """거절 보관 가운데 그 안의 마지막 답이 아직 아니오인 것만. 다시 물어 예로 바뀐 안을 아니오로 다루지 않게."""
    last = {k: r.get('answer') for k, r in C.last_answers(C.said(DECISIONS))[0].items()}
    # 같은 안에 아니오를 두 번 하면 옛 판은 거절 보관에 같은 열쇠 줄이 겹쳐 있다. 열쇠마다 마지막 줄만
    rows = {C.answer_key(r): r for r in C.said(REJECTED)}
    return [r for k, r in rows.items() if last.get(k, 'no') == 'no']


def answer_conflicts(since=''):
    """같은 안에 앞뒤 다른 답이 적힌 것: [(안 이름, 마지막 답, 답 순서)]. 보고서와 로그에 경고로 남긴다.
    since(앞 밤 실행 시각, iso) 뒤에 마지막 답이 적힌 것만. 한 번 알린 엇갈림이 밤마다 되풀이되지 않게."""
    out = []
    for _, rows in C.last_answers(C.said(DECISIONS))[1]:
        if since and str(rows[-1].get('at') or '') < since:
            continue
        out.append((f'{rows[-1].get("day")} {rows[-1].get("pid")}', rows[-1].get('answer'),
                    ' → '.join(f'{x.get("answer")}({str(x.get("at") or "")[5:16]})' for x in rows)))
    return out


def last_run_at():
    """앞 진짜 밤 실행이 결과를 쓴 시각(iso, KST). 없으면 ''."""
    ts = [os.path.getmtime(f) for f in glob.glob(os.path.join(NIGHTLY, '*.json')) if not f.endswith('-dry.json')]
    return dt.datetime.fromtimestamp(max(ts), C.KST).isoformat(timespec='seconds') if ts else ''


def mem_bodies(names):
    """기억 파일 이름(mem: 뒤) → 본문. 안의 근거가 지침 기억일 때 지침 꼴인지 보려고."""
    out = {}
    for f in C.memory_files():
        b = os.path.basename(f)
        if b in names and b not in out:
            try:
                out[b] = C._head(open(f, errors='ignore').read(), 2500)
            except OSError:
                pass
    return out


def mem_core(body):
    """기억 본문에서 지침 꼴을 볼 부분: 앞머리(description 만 남김)와 처리 표시 줄(> CLAUDE.md 로 옮김 등)을 뺀다.
    처리 표시 줄의 "CLAUDE.md" 만으로 모든 기억이 지침으로 잡히지 않게."""
    m = re.match(r'\s*---\n(.*?)\n---\n?', body or '', re.S)
    head, rest = (m.group(1), body[m.end():]) if m else ('', body or '')
    desc = ' '.join(l.split(':', 1)[1] for l in head.split('\n') if l.strip().startswith('description:'))
    rest = re.sub(r'>\s*(CLAUDE\.md 로 옮김|MD 로 올릴 것|기억에 둠)[^\n]*', '', rest)  # 줄 가운데 붙은 표시도
    return desc + '\n' + rest


def directive_evidence(p, byid, mems, names=()):
    """안 p 의 근거가 사용자 지침인지. 근거 메시지가 지침 꼴, 지침 기억 본문이 지침 꼴,
    또는 모델이 낸 directive 인용이 근거 글에 실제로 있으면 그 까닭 한 줄, 아니면 ''."""
    ids = [i for i in p.get('ids') or [] if isinstance(i, str)]
    texts = [byid[i]['text'] for i in ids if i in byid]
    bodies = [mems[i[4:]] for i in ids if i.startswith('mem:') and i[4:] in mems]
    for i in ids:
        if i in byid and C.is_directive(byid[i]['text']):
            return f'원문 "{C.clip(byid[i]["text"].replace(chr(10), " "), 60)}"'
    for i in ids:
        if i.startswith('mem:') and C.is_directive(mem_core(mems.get(i[4:], ''))):
            return f'지침 기억 {i[4:]}'
    q = str(p.get('directive') or '').strip()
    # 모델 인용은 그날 사용자가 직접 친 말 한 개에 조각이 모두 글자 그대로 있고, 그 조각 가운데 5자 넘는 것에 지침 꼴이 있을 때만
    # (지침 아닌 진짜 원문이 통과하던 길. 두 번째 검토: 지침 낱말만 짧은 조각으로 붙이는 길).
    # 안 글은 이름을 가린 뒤라 사용자 말도 같은 이름 목록으로 가려 맞춘다
    parts = C.quote_parts_in(q, [C.mask_names(m['text'], names) for m in byid.values()]) if q else None
    if parts and C.is_directive(' '.join(x for x in parts if len(x) > 4)):
        return f'모델 지침 인용 "{C.clip(q, 60)}"(그날 사용자 말에 있음)'
    if ids and not texts and not bodies:
        # 근거 글을 하나도 못 찾으면(그 밤 메시지 밖 id) 지침인지 가릴 수 없다. 사용자 지침을 거르는 쪽이 더 나빠 남긴다
        return f'근거 글을 못 찾아 지침인지 못 가림(남김, {WHO}가 근거 확인)'
    return ''


def cap_again(cls, byid, mems, log, names=()):
    """이미 낸 안에 근거가 더해진 것(again)도 상한 넘은 파일을 키우지 않게.
    - 아니오였던 안: 줄더함이거나 글자를 늘리는 줄고침이면, 더해진 근거가 사용자 지침일 때만 다시 묻는다.
    - 답 전인 안의 새 글 후보: 원래 안 글보다 길면, 근거가 사용자 지침일 때만 둔다."""
    n = m = 0
    for g in cls.get('again') or []:
        if g.get('action') not in ('줄더함', '줄고침') or not C.over_cap(g.get('file')):
            continue
        if directive_evidence({'ids': g.get('ids')}, byid, mems, names):
            continue
        if g.get('status') == '아니오' and char_delta({'action': g.get('action'), 'file': g.get('file'), 'line': g.get('line'),
                                                       'old': g.get('old'), 'new': g.get('text')})[0] > 0:
            g['status'] = '아니오(상한, 다시 묻지 않음)'
            n += 1
        if g.get('new') and len(str(g['new'])) > len(str(g.get('text') or '')):
            g['new'] = ''
            m += 1
    if n or m:
        log(f'상한 넘은 파일이라 다시 묻지 않은 아니오 안 {n}개 · 버린 긴 새 글 후보 {m}개')
    return cls


def _file_text(path):
    try:
        with open(os.path.expanduser(str(path or '').strip()), errors='ignore') as f:
            return f.read()
    except OSError:
        return ''


def _ws(s):
    return re.sub(r'\s+', ' ', str(s or '')).strip()


def char_delta(p, used=None):
    """안 p 가 반영되면 그 파일 글자 수가 얼마나 바뀌는지(줄일 줄 포함)와 줄일 줄이 쓸 만한지.
    길이는 모델이 적은 글이 아니라 파일에서 실제로 찾은 글로 센다(공백만 맞춤, 날짜 괄호를 지우지 않음).
    - 줄고침의 old 가 파일에 없으면 그 줄 번호의 실제 줄 길이, 그것도 없으면 0(새 줄처럼 셈).
    - 줄일 줄은 파일에 있고, 고치는 줄과 서로 포함되지 않고, 같은 밤 같은 파일에서 아직 안 쓴 줄이어야 센다.
    used: (파일, 줄일 줄) 집합. 센 줄일 줄을 넣는다."""
    p, text = C.applied(p), _file_text(p.get('file'))  # 안에 일부만 적었어도 실제로 바뀔 줄 전체로 센다
    wt = _ws(text)
    new, old = _ws(p.get('new')), _ws(p.get('old'))
    if p.get('action') == '줄고침':
        if old and old in wt:
            ol = len(old)
        else:
            k = _int(p.get('line'))
            lines = text.split('\n')
            ol = len(_ws(lines[k - 1])) if k and 0 < k <= len(lines) else 0
        d = len(new) - ol
    else:
        d = len(new) + 1 if p.get('action') == '줄더함' else 0
    t = p.get('trim') if isinstance(p.get('trim'), dict) else {}
    to, tn = _ws(t.get('old')), _ws(t.get('new'))
    f = os.path.expanduser(str(p.get('file') or '').strip())
    ok = (bool(to) and to in wt and not (old and (to in old or old in to))
          and (used is None or (f, to) not in used) and len(tn) < len(to))
    if ok and used is not None:
        used.add((f, to))
    return (d - (len(to) - len(tn)) if ok else d), ok


def cap_filter(cls, byid, log, mems=None, names=()):
    """상한(최상위 CLAUDE.md 100줄 · 6천 자)을 넘은 파일이 더 자라지 않게 한다.
    - 사용자 지침이 아닌 줄더함은 내지 않는다.
    - 줄고침 · 합치기도 줄일 줄(trim)을 셈한 글자 수 합이 늘면 내지 않는다.
    - 사용자가 늘 지킬 지침을 직접 말한 안(근거 메시지가 지침 꼴, 지침 기억, 그날 사용자 말에 있는 지침 꼴 모델 인용)은 거르지 않는다.
      글자가 늘면 그만큼 줄일 줄이 없을 때 need_trim(모자란 글자 수)으로 표시해 지휘자가 고르게 한다.
    거른 안의 교훈은 관찰함으로 보내 다음에 합치는 안 · 훅으로 안으로 다시 나오게 한다."""
    keep, capped, used = [], [], set()
    if mems is None:
        mems = mem_bodies({i[4:] for p in cls.get('proposals') or [] if isinstance(p, dict)
                           for i in p.get('ids') or [] if isinstance(i, str) and i.startswith('mem:')})
    for p in [p for p in cls.get('proposals') or [] if isinstance(p, dict)]:
        size = C.over_cap(p.get('file')) if p.get('action') in ('줄더함', '줄고침') else None
        if not size:
            keep.append(p)
            continue
        delta, trim_ok = char_delta(p, used)
        p['cap'] = {'lines': size[0], 'chars': size[1], 'delta': delta, 'trim_ok': trim_ok}
        why = directive_evidence(p, byid, mems, names)
        if why:
            p['directive_why'] = C.mask_names(why, names)  # 원문 인용은 json 에도 남으니 이름을 가린다
            if delta > 0:
                p['need_trim'] = delta
            keep.append(p)
        elif p.get('action') == '줄고침' and delta <= 0:
            keep.append(p)
        else:
            capped.append(p)
    if capped:
        log(f'상한 넘은 파일이라 뺀 안 {len(capped)}개(사용자 지침 아님, 줄더함이거나 글자가 늚): '
            + ' · '.join(f'{p.get("pid")} {p.get("action")} {p.get("file")} {p["cap"]["delta"]:+}자' for p in capped))
    for x in cls.get('memory_done') or []:
        m = re.fullmatch(r'\s*안\s*(P\d+)\s*', str(x.get('result') or '')) if isinstance(x, dict) else None
        if m and m.group(1) in {p.get('pid') for p in capped}:
            x['result'] = '안 냄: 상한(관찰함으로)'
    cls['proposals'] = keep
    cls['capped'] = [{k: p.get(k) for k in ('pid', 'action', 'file', 'line', 'new', 'ids', 'cap')} for p in capped]
    cls['observe'] = list(cls.get('observe') or []) + [
        {'lesson': f'(상한으로 뺀 {p.get("action")}, 글자를 늘리지 않는 합치기 · 훅으로 안으로) {C._head(str(p.get("new") or ""), 200)}',
         'ids': p.get('ids') or []}
        for p in capped]
    return cls


def same_night(p, f):
    """같은 밤 안끼리: 같은 파일에 가까운 자리 줄더함 둘이 같은 정정(기억 제외)을 근거로 대면 같은 안이다.
    묶음으로 나눠 부른 밤은 두 묶음이 같은 교훈을 다른 글로 따로 낸다(작성자 시험에서 두 안의 글 닮음 0.43)."""
    if p.get('action') != '줄더함' or f.get('action') != '줄더함' or not _same_file(p.get('file'), f.get('file')):
        return False
    a, b = _int(p.get('line')), _int(f.get('line'))
    if a is None or b is None or abs(a - b) > ADD_NEAR:
        return False
    mine = {i for i in p.get('ids') or [] if isinstance(i, str) and not i.startswith('mem:')}
    return bool(mine & {i for i in f.get('ids') or [] if isinstance(i, str)})


def sieve(cls, rejected, issued, log):
    # 거절 보관 · 이미 낸 안과 같은 안은 새로 묻지 않는다(모델이 놓쳐도). 거절과 같은 것은 버리고,
    # 이미 낸 것과 같은 것은 그 안의 근거로 더한다. 같은 줄을 다르게 고친 글은 후보로 붙인다(재생 13밤에 걸린 7개 중 3개는 뒤 글이 정답에 더 가까웠음)
    # 거절한 안과 같은 안은 새로 내지 않고 그 안에 근거로 더한다. 근거가 늘면 그 안만 다시 묻는다
    rej = [{x: r.get(x) for x in ('key', 'action', 'file', 'line', 'old', 'new', 'pid', 'reason', 'trim', 'held', 'guard')}
           | {'status': '아니오', 'night': r.get('day')} for r in rejected]
    again = model_again(cls.get('again'), list(issued) + [q for q in rej if q.get('night') and q.get('pid')], log)
    fresh, renum, n_rej, n_iss, n_same = [], {}, 0, 0, 0
    for p in [p for p in cls.get('proposals') or [] if isinstance(p, dict)]:
        q = dup_of(p, rej)
        if q:
            n_rej += 1
            if q.get('night') and q.get('pid'):
                add_again(again, q, p.get('ids') or [], p.get('new'), '코드')
                renum[p.get('pid')] = f'거절한 안 {q["night"]} {q["pid"]} 에 근거 더함'
            else:
                renum[p.get('pid')] = '안 냄: 거절 보관과 같음'
            continue
        q = dup_of(p, issued)
        if q:
            n_iss += 1
            add_again(again, q, p.get('ids') or [], p.get('new'), '코드')
            renum[p.get('pid')] = f'이미 낸 안 {q["night"]} {q["pid"]}'
            continue
        # 같은 밤 안끼리(묶음으로 나눠 부른 밤은 묶음끼리 같은 줄을 낼 수 있음) 같으면 앞 안에 근거를 합친다
        same = [dict(f, status='답 전', key=prop_key(f)) for f in fresh]
        q = dup_of(p, same)
        k = next((j for j, x in enumerate(same) if x is q), None) if q else next((j for j, f in enumerate(fresh) if same_night(p, f)), None)
        if k is not None:
            f = fresh[k]
            f['ids'] = list(f.get('ids') or []) + [i for i in p.get('ids') or [] if i not in (f.get('ids') or [])]
            renum[p.get('pid')] = ('same', f.get('pid'))
            n_same += 1
            continue
        fresh.append(p)
    if n_rej or n_iss or n_same:
        log(f'새 안에서 뺌: 거절 보관과 같음 {n_rej} · 이미 낸 안과 같음 {n_iss} · 같은 밤 안과 합침 {n_same}')
    for p in fresh[MAX_PROPS:]:
        renum[p.get('pid')] = '안 냄: 안 수 상한'
    cls['_cut'] = fresh[MAX_PROPS:]  # 상한에 걸려 잘린 안: 그 기억은 다음 밤에 한 번 더 본다(main 이 꺼내 씀)
    cls['proposals'], cls['again'] = fresh[:MAX_PROPS], list(again.values())
    for k, p in enumerate(cls['proposals'], 1):
        renum[p.get('pid')] = f'안 P{k}'
        p['key'] = prop_key(p)
        p['pid'] = f'P{k}'
    for old, v in list(renum.items()):  # 같은 밤 안에 합친 것은 합친 안의 새 번호로
        if isinstance(v, tuple):
            renum[old] = renum.get(v[1], '안 냄: 안 수 상한')
    # 지침 기억 처리 결과의 "안 P<n>" 은 모델이 매긴 번호라 걸러 내고 다시 매긴 번호로 바꾼다
    for x in cls.get('memory_done') or []:
        m = re.fullmatch(r'\s*안\s*(P\d+)\s*', str(x.get('result') or '')) if isinstance(x, dict) else None
        if m and m.group(1) in renum:
            x['result'] = renum[m.group(1)]
    return cls


# 작성자 시험: 원인이 갈린 15건 중 13건이 채점 방향틀림 · 파이프라인 규칙없음. 지시문은 고치지 않고 보고에 적는다
KNOWN_LIMITS = ('고칠 안이 규칙 늘리기 쪽으로 기울 수 있음(작성자 시험에서 원인이 갈린 15건 중 13건이 채점 방향틀림 · 파이프라인 규칙없음). '
                '상한 넘은 최상위 CLAUDE.md 에는 사용자 지침이 아닌 줄더함을 내지 않음. 하위 문서(docs/*.md)는 상한이 정해져 있지 않아 거르지 않음.')


def shut_again(cls, log):
    """아니오였던 안을 다시 묻기 전에 답할 때(decide.py)와 같은 함수로 가린다: 예를 받을 수 없는 안은 묻지 않고, 「사용자만」은 표시한다."""
    for g in reasked(cls):
        night, _, pid = str(g.get('prev') or '').partition(' ')
        try:
            with open(os.path.join(C.STATE, 'nightly', f'{night}.json'), encoding='utf-8') as f:
                p = next(p for p in json.load(f)['classify']['proposals'] if p.get('pid') == pid)
        except (OSError, ValueError, KeyError, StopIteration):
            p = {**{k: g.get(k) for k in ('action', 'file', 'line', 'old')}, 'new': g.get('text')}
        p = p if 'full' in p else C.with_lines(p)
        step, why = C.gate(p)
        if 'old' in p:
            g['change'] = {k: p.get(k) for k in ('action', 'file', 'line', 'old', 'new', 'trim', 'full')}  # 보고서에 바뀔 줄을 모두 보임
        if step == '버림':
            g['shut'] = why
            log(f'다시 묻지 않음({why}): {g.get("prev")}')
        elif step:
            g['guard'], g['guard_why'] = True, why


def reasked(cls):
    """아니오였던 안에 근거가 늘어 다시 정할 줄(again 가운데 status 가 그대로 아니오인 것)."""
    return [g for g in cls.get('again') or [] if isinstance(g, dict) and g.get('status') == '아니오' and not g.get('shut')]


def recommend(props, reask=()):
    """쓸모 판정으로 안마다 추천: 예 · 주인에게 넘김(주인 있는 파일) · 아니오 · 판정 없음.
    다시 정할 안은 앞 밤 날짜와 번호(예: 11-23 P5)로 같은 칸에 넣는다(모든 안에 추천)."""
    out = {'예': [], '예, 주인에게 넘김': [], '아니오': [], '판정 없음': []}
    for p, name in [(p, p.get('pid')) for p in props] + [(g, str(g.get('prev') or '')[5:]) for g in reask]:
        v = (p.get('judge') or {}).get('verdict')
        k = ('아니오' if v in ('useless', 'harmful') else '판정 없음' if v != 'useful'
             else '예, 주인에게 넘김' if owner(p.get('file')) else '예')
        out[k].append(name)
    # 다시 정할 안 이름에 빈칸이 있어 그런 칸만 쉼표로 가른다(새 안만 있는 밤의 줄은 그대로)
    return ' · '.join(f'{k} {(", " if any(" " in x for x in v) else " ").join(v)}' for k, v in out.items() if v) or '없음'


CODE_KEYS = ('check', 'check_spec', 'check_lines', 'check_of', 'guard', 'guard_why', 'held', 'guard_gone', 'full', 'effect', 'parent')  # 코드만 붙이는 칸


def own_files(cls, log):
    """안의 파일은 규칙 파일만: 이번에 읽은 것, 홈 안 프로젝트의 CLAUDE.md(지침 기억에서 나온 안), ~/.claude/docs/*.md. 뺀 안을 돌려준다.
    대화 속 글에 끌려 settings.json · 셸 설정 · 훅 코드 같은 다른 파일을 고치자는 안이 나가지 않게."""
    allowed = {os.path.realpath(os.path.expanduser(f)) for f in cls.get('_rule_files') or [] if f.endswith('.md')}
    home = os.path.realpath(C.HOME) + os.sep
    docs = os.path.realpath(os.path.join(C.HOME, '.claude', 'docs')) + os.sep

    def rule_file(f):
        if f in allowed:
            return True
        if not os.path.isfile(f) or not f.startswith(home) or f'{os.sep}node_modules{os.sep}' in f or f'{os.sep}.git{os.sep}' in f:
            return False
        return os.path.basename(f) == 'CLAUDE.md' or (f.startswith(docs) and f.endswith('.md') and os.sep not in f[len(docs):])
    kept, out = [], []
    for p in [p for p in cls.get('proposals') or [] if isinstance(p, dict)]:
        if not rule_file(os.path.realpath(os.path.expanduser(str(p.get('file') or '')))) or p.get('action') not in ('줄고침', '줄더함', '훅으로'):
            log(f'안 버림(읽은 규칙 파일이 아니거나 갈래가 틀림): {p.get("action")} {p.get("file")}')
            out.append(p)
            continue
        for k in CODE_KEYS:  # 모델 답에 있으면 버림
            p.pop(k, None)
        p['trim'] = C.one_trim(p)  # 모델이 목록이나 글로 내도 뒤 단계가 멈추지 않게
        p['ids'] = [i for i in p['ids'] if isinstance(i, str)] if isinstance(p.get('ids'), list) else []
        kept.append(p)
    if 'proposals' in cls or kept:
        cls['proposals'] = kept
    return out


def gone_note(cls, gone):
    """버린 안을 가리키는 기억 결과는 sieve 가 새 번호로 바꾸지 않게 먼저 적어 둔다."""
    pids = {str(p.get('pid') or '') for p in gone}
    for x in cls.get('memory_done') or []:
        m = re.fullmatch(r'\s*안\s*(P\d+)\s*', str(x.get('result') or '')) if isinstance(x, dict) else None
        if m and m.group(1) in pids:
            x['result'] = '안 냄: 버림(다음 밤에 다시 봄)'


def mask_rule(p, names):
    """안 하나의 이름 가리기. 지금 줄 · 바꿀 줄 · 줄일 줄은 규칙 파일에 들어갈 글이라 그 파일에 이미 있는 이름은 두고, 비밀값은 고쳐 쓰지 않는다(든 안은 drop_secret 이 버림)."""
    if not isinstance(p, dict):
        return C.mask_obj(p, names)
    text = C.rule_text(p.get('file'))
    rule = lambda d: {k: C.mask_names(d[k], names, text) for k in ('old', 'new') if k in d}  # noqa: E731
    q = {**C.mask_obj({k: v for k, v in p.items() if k not in ('file', 'old', 'new', 'trim')}, names), **{k: p[k] for k in ('file',) if k in p}, **rule(p)}
    if 'trim' in p:
        t = C.one_trim(p)
        q['trim'] = {**C.mask_obj({k: v for k, v in t.items() if k not in ('old', 'new')}, names), **rule(t)}
    return q


def mask_cls(cls, names):
    keep = ('proposals', 'again', '_rule_files')
    out = {**cls, **C.mask_obj({k: v for k, v in cls.items() if k not in keep}, names)}
    return {**out, **{k: [mask_rule(p, names) for p in cls[k]] for k in keep[:2] if isinstance(cls.get(k), list)}}


def drop_secret(props, log):
    """진짜 비밀값이 든 안은 가려서 내지 않고 뺀다(가린 글이 규칙 파일에 들어가지 않게). 뺀 안의 자리만 돌려준다.
    줄 전체(full)를 붙인 뒤에 한 번 더 부른다: 안에는 일부만 적혀 있어도 그 줄 나머지에 값이 있으면 보고서에 실린다."""
    out = []
    for p in list(props):
        f = (p.get('full') or {}) if isinstance(p, dict) else {}
        if isinstance(p, dict) and any(C.has_secret(d.get(k)) for d in (p, C.one_trim(p), f, f.get('trim') or {}) for k in ('old', 'new', 'real')):
            log(f'안 버림(비밀값으로 보이는 글이 듦): {p.get("action")} {p.get("file")}:{p.get("line")}')
            props.remove(p)
            out.append(p)
    return out


def _touch(rule, old):
    a, b = _norm(rule), _norm(old)
    return bool(a and b) and (a == b or (min(len(a), len(b)) >= 8 and (a in b or b in a)))


def mark_guard(cls, log, props=None):
    """안마다 누가 정하나(common.gate): 지키는 줄을 줄일 줄로 지우는 몫은 떼어 내고, 「사용자만」이면 표시하고, 「버림」이면 빼서 돌려준다.
    느슨하게 하는 글은 criteria.json 의 loosen 이 「사용자만」이면 버리지 않고 표시만 한다: 사용자가 직접 한 말일 수 있음."""
    held = [r for r in C.read_jsonl(G.LEDGER) if r.get('group') == 'rule' and r.get('guard') and not r.get('settled')]
    props = cls.get('proposals') or [] if props is None else props
    cut = []
    for p in list(props):
        if not isinstance(p, dict) or p.get('check'):  # 검사 안은 막기만 더함(켜는 것은 따로 사용자가 정함)
            continue
        try:
            q, bad = C.applied(C.with_lines(p)), ''
            if C.trim_loosens(q) or (p.get('action') != '합치기' and p.get('full', {}).get('trim', {}).get('how') == '없음'):  # 파일에 없는 줄일 줄도 뗀다(셀 수도 지울 수도 없음)
                log(f'줄일 줄 뗌({C.trim_loosens(q) or "파일에 없는 글"}): {p.get("file")}')
                bad = '줄일 줄을 지키는 줄 번호로 잘못 적음' if p['full']['trim']['how'] == '다름' else ''
                p['trim'] = {}
                q = C.applied(C.with_lines(p))
            step, why = C.gate(p)
            if not step and any(_same_file(r['file'], p.get('file')) and _touch(r['new'], x) for r in held for x in (q.get('old'), C.one_trim(q).get('old'))):
                step, why = '사용자만', '장부의 보호 규칙 줄'
            if not step and bad:
                step, why = '사용자만', bad
        except Exception as e:  # 모양이 이상한 안 하나 때문에 밤이 멈추지 않게, 못 가린 안은 느슨한 쪽이 아니라 사용자에게
            log(f'지키는 규칙 검사 실패({type(e).__name__} {e}): {p.get("file")}')
            step, why = '사용자만', '자동으로 가리지 못함'
        if step == '버림':
            log(f'안 버림({why}): {p.get("action")} {p.get("file")}')
            props.remove(p)
            cut.append(p)
        elif step:
            p['guard'], p['guard_why'] = True, why
    return cut


def settle_all(cls, log, props=None):
    """안마다 보고서에 보일 것과 저장할 것을 하나로 맞춘다(common.settle). 글자 수에 넣지 않은 줄일 줄(상한을 안 넘은 파일 · 글이 줄지 않음 · 같은 밤 다른 안이 씀)은
    보고서에 안 보이던 것이라 떼고, 뗀 안은 남은 글만으로 누가 정할지 다시 가린다. 다시 가려 버린 안을 돌려준다."""
    props, cut = cls.get('proposals') or [] if props is None else props, []
    for p in list(props):
        if not isinstance(p, dict) or p.get('check'):
            continue
        t = C.one_trim(p)
        if t and not (p.get('action') == '합치기' or (p.get('action') in ('줄더함', '줄고침') and (p.get('cap') or {}).get('trim_ok'))):
            p['trim'] = {}
            if t.get('old') or t.get('line'):
                log(f'줄일 줄 뗌(상한 계산에 안 쓰임): {p.get("file")}:{t.get("line")}')
                for k in ('guard', 'guard_why'):
                    p.pop(k, None)
                one = [p]
                if mark_guard(cls, log, one):
                    props.remove(p)
                    cut.append(p)
                    continue
        C.settle(p)
    return cut


def show(s, n=1500):
    """보고서에 적을 규칙 줄. 아주 긴 줄만 자르고, 자르면 줄 전체가 바뀐다고 적는다."""
    s = str(s or '')
    return s if len(s) <= n else f'{C.cut(s, 0, n)}…(전체 {len(s):,}자, 줄 전체가 바뀜)'


def change_lines(p, rule):
    """안 하나를 반영하면 바뀌는 줄을 모두 적는다: 지금 줄 · 바꿀 줄 · 더할 자리 · 줄일 줄. 모두 full(실제로 바뀔 줄)에서 만든다."""
    f, act, L = p.get('full') or {}, p.get('action'), []
    was = lambda x, d: x.get('real') if x.get('how') == '다름' else x['old'] if 'old' in x else d.get('old')  # noqa: E731
    now = lambda x, d: x['new'] if 'new' in x else d.get('new')  # noqa: E731
    if act == '훅으로':
        L += [f'- 관련 규칙 줄(바꾸지 않음): {rule(show(p["old"]))}'] if p.get('old') else []
        return L + [f'- 훅으로 할 일(규칙 파일은 안 바뀜): {rule(show(p.get("new")))}']
    if act == '줄더함':
        L += [f'- 더할 자리: {p.get("line") or "파일 끝"}줄 뒤' if p.get('line') else '- 더할 자리: 파일 끝']
    elif was(f, p):
        L.append(f'- 지금: {rule(show(was(f, p)))}')
    new = now(f, p) if act != '줄더함' else p.get('new')
    L.append(f'- 바꿀 글: {rule(show(new))}' if str(new or '').strip() else '- 바꿀 글: (지움)')
    if f.get('how') == '일부':
        L.append(f'- 안에는 {f.get("line")}줄의 일부만 적혀 있어 줄 전체를 적음(적힌 글: {rule(show(f.get("said", p.get("old")), 300))})')
    elif f.get('how') == '다름':
        L.append(f'- 「지금」 글이 파일에 없어 {f.get("line")}줄로 봄(안에 적힌 글: {rule(show(f.get("said", p.get("old")), 300)) if f.get("said", p.get("old")) else "없음"})')
    elif f.get('how') == '없음':
        L.append('- 「지금」 글이 파일에 없음: 이대로는 바뀔 줄이 없음')
    t, x = C.one_trim(p), f.get('trim') or {}
    if was(x, t):
        gone, to = str(now(x, t) or '').strip(), str(t.get('to') or '').strip()
        L.append(f'- {"함께 지울 줄" if act == "합치기" else "줄일 줄"}: {x.get("line") or t.get("line")}줄 "{rule(show(was(x, t)))}" → '
                 + (f'"{rule(show(now(x, t)))}"' if gone else f'하위 문서 {rule(to)} 로 옮김(이 파일에서는 지움)' if C.moved_to(p) else '지움' + (f'(옮길 곳으로 적힌 {rule(to)} 은 없는 문서)' if to else ''))
                 + ('. 이 글이 파일에 없어 반영하면 바뀔 줄이 없음' if x.get('how') == '없음' else ''))
    return L


def attach_judge(cls, b, log, byid, names, judge=None):
    """지휘자가 사용자에게 물을 때 붙일 추천: 근거 대화를 읽는 판정자(시험에서 판마다 쓰던 것). 실패해도 보고는 낸다.
    새 안과 다시 정할 안(아니오였던 안에 근거가 늘어난 것) 모두에 붙인다(다시 정할 안이 추천 없이 가지 않게).
    다시 정할 안은 판정자에게 R1, R2 로 넘기고(새 안 P 번호와 안 겹치게) 앞 밤 아니오 이유를 참고로 붙인다."""
    judge = judge or P.judge_useful
    props = [p for p in cls.get('proposals') or [] if isinstance(p, dict)]
    alias, items = {}, list(props)
    for k, g in enumerate(reasked(cls), 1):
        alias[f'R{k}'] = g
        items.append({'pid': f'R{k}', 'action': g.get('action'), 'file': g.get('file'), 'line': g.get('line'),
                      'old': g.get('old'), 'new': g.get('text'), 'ids': g.get('ids') or [],
                      # 앞 밤 P 번호는 넣지 않는다. 판정자가 그 번호로 답하면 같은 밤 새 안 판정을 덮는다
                      'note': f'{str(g.get("prev") or "")[:10]} 밤에 낸 안을 {WHO}가 아니오로 정했음(이유: {g.get("reason") or "적지 않음"}). '
                              '그 뒤 근거가 늘어 다시 정하는 안이고, 근거 대화는 늘어난 근거만'
                              + (f'. 새 글 후보: {g["new"]}' if g.get('new') else '')})
    if not items:
        return cls
    try:
        verdict = judge(items, b, log, byid)
    except Exception as e:
        log(f'쓸모 판정 실패(추천 없이 보냄): {e}')
        return cls
    for p in props:
        if p.get('pid') in verdict:
            p['judge'] = C.mask_obj({k: verdict[p['pid']].get(k) for k in ('verdict', 'why')}, names)
    for rid, g in alias.items():
        if rid in verdict:
            g['judge'] = C.mask_obj({k: verdict[rid].get(k) for k in ('verdict', 'why')}, names)
    return cls


def where(m):
    """보고서의 프로젝트 칸. 슬랙 글은 「슬랙」, 봇이 넣은 탭을 찾았으면 그 탭 프로젝트도."""
    if m.get('via') != 'slack':
        return C.short_proj(m['proj'])
    return '슬랙' + (f' → {C.short_proj(m["proj"])}' if m.get('sid') else '')


def render_report(day, ctx, dry):
    msgs, res, cls, cost, extra = ctx['msgs'], ctx['res'], ctx['cls'], ctx['cost'], ctx['extra']
    byid = {m['id']: m for m in msgs}
    conf = [m for m in msgs if res.get(m['id'], {}).get('label') == 'Y']
    cand = sum(1 for r in res.values() if r.get('stage') == 'verify')
    items = {i.get('id'): i for i in cls.get('items', [])}
    causes = collections.Counter(i.get('cause') for i in items.values())
    props = cls.get('proposals', [])  # 분류 단계 안은 sieve 가 MAX_PROPS 까지, 효과 없는 규칙 안은 그 뒤에 붙음
    kinds = collections.Counter(p.get('cause') for p in props)
    title = f'# 피드백 루프 아침 보고: {day} 대화' + (' (시험 실행)' if dry else '')
    rate = f'{len(conf) / len(msgs) * 100:.0f}%' if msgs else '0%'
    # 슬랙 지휘 봇으로 온 글은 따로 센다. 봇이 없는 PC 는 적지 않음
    nsl = sum(1 for m in msgs if m.get('via') == 'slack')
    sl = extra.get('slack') or {}
    src = (f'(대화 기록 {len(msgs) - nsl} · 슬랙 {nsl}' + (f', 따로 두기 PC 라 탭을 못 찾아 뺀 슬랙 {sl["sep"]}' if sl.get('sep') else '')
           + ')') if sl.get('dir') else ''
    csl = sum(1 for m in conf if m.get('via') == 'slack')
    csrc = f'(슬랙 {csl})' if src else ''
    # 알림판 종류(지휘자 docs/inbox.md 2절): 이 에이전트는 위험만 보낸다(안은 지휘자 탭, 안 0 밤은 run.log 에만).
    # 판정 · 원인 단계 실패 · 미판정 · 상한이면 위험(로그인 만료처럼 모두 실패해도 rc 0 이라 여기서 드러내야 함)
    # 모델 부르기가 모두 실패한 밤(로그인 만료 등)은 「0건 · 0개」만 보면 왜 위험인지 몰라 까닭을 요약에 넣는다(키트 Orca 없는 맥 시험).
    # 대화 없이 지침 기억만 본 밤도 위험으로 올린다: 지금은 원인 단계 실패가 failed 로 잡히지만, 거기 안 잡히는 길이 생겨도 알림판 줄이 비지 않게
    mf = extra.get('model_fail')
    halt = extra.get('halt')  # 연속 실패 · 실제 시계 마감으로 남은 부르기를 멈춤
    trouble = extra.get('classify_failed') or extra.get('failed') or extra.get('undecided') or cost.get('stopped') or mf or halt
    say = REDO_SAY if extra.get('redo') else '다음 밤에 다시 봄(앞 2일 안)'  # 목록에 남지 않은 밤(가벼운 누락 · 윈도우)은 앞 2일 안에서
    redo = f'못 본 것은 {say}'
    fix = f'{WHO_AT}가 state/nightly.log 확인. {redo}'
    # 무엇을 못 봤는지: 메시지 N건, 없으면 지침 기억 N개(괄호를 겹치지 않게, 보고서 줄이 「0건」이 되지 않게)
    mf_what = (f' {mf["n"]}건' if mf['n'] else f' 지침 기억 {mf["mems"]}개' if mf['mems'] else '') if mf else ''
    calls = extra.get('calls') or {}
    nf, nok = int(calls.get('fail') or 0), int(calls.get('ok') or 0)
    heavy = bool(mf or halt or (nf and nf * 5 >= nf + nok))  # 부르기의 20% 넘게 실패
    fixmap = {'로그인 필요': f'{LOGIN_AT}(터미널에서 claude 를 열고 /login). {redo}',
              '결제 · 구독 문제': f'{WHO_AT}가 밤 실행 계정(이 PC 의 기본 Claude 로그인)의 결제 · 구독을 확인. {redo}',
              '네트워크 끊김': f'네트워크(VPN · DNS) 끊김이라 손으로 할 것 없음. {redo}'}
    if mf:
        fix = fixmap.get(mf['why'], fix)
    elif halt:  # 연속 실패면 그 까닭대로, 시간 상한이면 손으로 할 것 없음
        fix = fixmap.get(calls.get('why'), f'손으로 할 것 없음. {redo}')
    # 알림판은 사람 할 일 · 결정만. 답 전인 앞 안에 근거가 더해진 것은 이미 남은 결정과 겹쳐 올리지 않고 보고서에만 적는다.
    # 다시 묻는 것은 아니오였던 안에 근거가 늘었을 때만
    reask = reasked(cls)
    # 안은 지휘자 탭에 [결정 요청] 한 줄로 가고, 지휘자가 보고서를 읽어 추천을 붙여 사용자에게 묻는다.
    # 반영은 사용자 예 뒤에만(지휘자 혼자 예로 정하지 않음, decide.py 도 yes 는 --by 사용자 만 받음). 아니오는 지휘자가 정해도 된다.
    # 알림판에는 실패(위험)만 간다.
    ask = ''
    if props or reask:
        ask = (f'[결정 요청] 피드백 루프 {day} 규칙 고칠 안 {len(props)}개'
               + (f' · 아니오였던 안 {len(reask)}개에 근거가 늘어 다시 정함(' + ' · '.join(g['prev'] for g in reask) + ')' if reask else '')
               + (' 추천을 붙여 사용자에게 물어 주세요(반영은 사용자 예 뒤에만)' if BY_USER else ' 예 · 아니오를 정해 반영해 주세요(「사용자만」 안은 사용자에게)') + ' | 추천(쓸모 판정): ' + recommend(props, reask)
               + (' | 사용자만 정할 것: ' + ' · '.join([str(p.get('pid')) for p in props if p.get('guard')] + [str(g.get('prev'))[5:] for g in reask if g.get('guard')]) if any(p.get('guard') for p in [*props, *reask]) else '')
               + f' | 보고서: {REPORT_AT}'
               + (f' | 기록: {DECIDE} {NIGHT_AT} <P번호> yes{USER_YES} 또는 no "사유"' if props else '')
               + (' | 다시 정할 안은 앞 밤 날짜와 번호로 decide(보고서 끝 명령)' if reask else '')
               + (' | 주인 있는 파일의 예는 decide 를 yes 로 적고 그 프로젝트로 넘김' if any(owner(p.get('file')) for p in list(props) + reask) else '')
               + (f' | 일부 실패: {fix}' if trouble else ''))
    if extra.get('sens_ask'):  # 안이 없는 밤에도 사용자에게 가야 하는 물음(보고서에만 남아 아무도 못 봄)
        ask = (ask or f'[결정 요청] 피드백 루프 {day}') + f' | 사용자에게 여쭐 것: {S.SENS_ASK}' + ('' if props or reask else f' | 보고서: {REPORT_AT}')
    # 알림판(사용자)에는 위험 줄만 보낸다. 안 0 · 위험 없는 밤은 사용자가 할 것도 정할 것도 없어 run.log 에만 남김
    # (알림판에는 끝 보고와 사용자 몫만)
    summary = (f'{day} 정정 · 불만 {len(conf)}건, 규칙 고칠 안 {len(props)}개'
               f'(지켜지지않음 {kinds.get("지켜지지않음", 0)} · 규칙없음 {kinds.get("규칙없음", 0)}'
               + (f' · 효과없음 {kinds["효과없음"]}' if kinds.get('효과없음') else '') + (f' · 파일 정리 {kinds["파일 정리"]}' if kinds.get('파일 정리') else '') + ')')
    if mf:
        summary = f'{day} 판정 못 함{mf_what}(모델 부르기 실패: {mf["why"]}), 정정 · 불만 · 고칠 안은 {say}'
    elif trouble:  # 일부만 못 본 밤: 「0건 · 0개」만으로는 왜 위험인지 몰라 까닭을 붙인다
        part = ([f'판정 못 한 메시지 {extra["undecided"]}건'] if extra.get('undecided') else []) + \
               (['가중 상한'] if cost.get('stopped') else []) + (['원인 · 안 단계 못 함'] if extra.get('classify_failed') else [])
        if not part and extra.get('failed'):
            part = [f'실패한 묶음 {extra["failed"]}개']
        why = halt or (f'모델 부르기 실패 {nf}건: {calls.get("why")}' if heavy and nf else '')
        summary += ', ' + ' · '.join(part) + (f'({why})' if why else '') if part else (f', {why}' if why else '')
    # 따로 두기로 한 계정이 평소 계정과 대화를 같은 곳에 저장하면 그 대화를 못 빼고 밤 실행 계정으로 넘긴다: 사용자가 고른 경계라 위험으로 올림.
    # 따로 두기 목록 줄이 어느 계정과도 안 맞으면(오타 · 둘 이상과 맞는 짧은 앞부분) 빼려던 계정이 읽히고 있을 수 있어 같이 올림.
    # 사람이 읽는 줄이라 경로 · 링크 · 키트 결정 번호 없이 쉬운 말로, 추천은 예 · 아니오로 답할 물음. 예일 때 할 일은 키트 global.md (차)
    notsep = extra.get('notsep') or []
    bad = extra.get('skip_bad') or []
    risks, fixes = ([summary[len(day) + 1:]], [fix]) if trouble else ([], [])
    if notsep:
        risks.append(f'따로 두기로 하신 계정({", ".join(notsep)})이 평소 쓰는 계정과 대화를 같은 곳에 저장하고 있어서, 밤 되짚기가 그 대화도 읽고 있어요')
        fixes.append('그 계정을 평소 계정과 따로 저장하게 바꿀까요?(예 / 아니오)')
    if bad:
        risks.append(f'따로 두기로 적어 두신 줄 중 맞는 계정이 없는 줄이 있어요({", ".join(bad)}). 빼려던 계정 대화가 지금 읽히고 있을 수 있어요')
        fixes.append('Claude 계정 목록을 보고 그 줄을 맞는 계정으로 고칠까요?(예 / 아니오, 없어진 계정이면 그 줄을 지움)')
    for g in extra.get('gaveup') or []:  # 세 번 돌려도 못 끝낸 날짜: 그 날 메시지는 더 보지 않으니 지휘자가 알게
        risks.append(f'{g.get("day")} 대화는 {g.get("tries")}번 돌려도 끝까지 못 봐 다시 돌리기를 그만둠({g.get("why")})')
        fixes.append(f'{WHO_AT}가 state/nightly.log 로 까닭을 고친 뒤 손으로 run.sh --date {g.get("day")}')
    if extra.get('lock_bad'):  # 루프가 못 고치게 잠근 파일(채점 지시문 · 묶음 · 기준 · 상한 · 실행 코드)이 설치 뒤 달라짐
        risks.append(f'루프가 못 고치게 잠근 파일이 달라져 자기 고치기를 멈춤({", ".join(extra["lock_bad"][:3])})')
        fixes.append('설치로 바꾼 것이면 install.sh 를 다시 돌려 잠금을 새로 만들고, 아니면 앞 설치본으로 되돌림')
    if extra.get('sens_bad'):
        risks.append('빼야 할 이름 목록을 못 읽어 자기 고치기를 쉼')
        fixes.append(extra['sens_bad'])
    board = (f'[알림판] 위험 | 피드백 루프 | {day} ' + '. '.join(risks) + ' | 추천: ' + ' · '.join(fixes)
             + f' | 답 전할 곳: {WHO_AT}') if risks else ''
    if not risks and not ask:
        ctx['quiet'] = f'알림판 안 보냄(안 0 · 위험 없음, 사용자 할 것 없음): {summary}'
    noscan = sum(1 for r in res.values() if r.get('noscan'))  # 1차 거름 답이 없어 후보로 넘긴 것(거름이 고른 것이 아님)
    rules = []

    def rule(s):  # 규칙 글 · 파일 경로 자리. 한 글자도 바뀌지 않게 다 만든 뒤 끼운다
        rules.append(str(s if s is not None else ''))
        return f'\ue000{len(rules) - 1}\ue001'
    rb = extra.get('redo_before')
    L = [title, '', *([board, ''] if board else []), *([ask, ''] if ask else []), '## 한눈에', '',
         *([f'- 다시 돌림: 앞 실행이 끝까지 못 돈 날짜({rb.get("why")}), 이번이 {int(rb.get("tries") or 0) + 1}번째'] if rb else []),
         f'- 사람 메시지 {len(msgs)}건{src} → 1차 후보 {cand}건' + (f'(그중 거름 답 없이 넘긴 {noscan}건)' if noscan else '')
         + f' → 확정 정정 · 불만 {len(conf)}건{csrc} (사람 메시지 중 {rate})',
         f'- 원인: 지켜지지않음 {causes.get("지켜지지않음", 0)} · 규칙없음 {causes.get("규칙없음", 0)} · 방향틀림 {causes.get("방향틀림", 0)}',
         f'- 비용: 가중 {cost["w"] / 1e6:.2f}M (상한 {cost["cap"] / 1e6:.1f}M' + (f', 규칙 효과 {cost["effect_w"] / 1e6:.2f}M' if cost.get('effect_w') else '') + (f', 자기 고치기 {cost["self_w"] / 1e6:.2f}M' if cost.get('self_w') else '') + f') · 호출 {cost["n"]}번 · {cost["secs"] / 60:.0f}분' +
         (' · **상한에 걸려 남은 메시지는 다음 밤으로**' if cost.get('stopped') else ''),
         *([f'- **판정 못 함{mf_what}: 모델 부르기가 모두 실패({mf["why"]}), {say}**'] if mf else
           [f'- **남은 모델 부르기 멈춤({halt}). 판정 못 한 메시지 {extra.get("undecided", 0)}건은 {say}**'] if halt else
           [f'- 판정 못 한 메시지 {extra["undecided"]}건: ' + say] if extra.get('undecided') else []),
         f'- 기록 훅 받은편지: {extra.get("inbox", "없음(윈도우, 판정에는 영향 없음)" if C.WIN else "설치 전")} · 기록 파일 낱말 적중 {sum(1 for m in msgs if m["fam"] and m.get("via") != "slack")}건',
         *([f'- {extra["accounts"]}'] if extra.get('accounts') else []),
         '']
    L += ['## 규칙 효과 (예로 받아 넣은 규칙마다 막으려던 지적이 다시 나왔나)', '']
    L += [f'- **집계 못 함: {extra["ledger_err"]}**'] if extra.get('ledger_err') else []
    L += (extra.get('ledger') or ['- 없음']) + ['']
    if extra.get('checks'):
        L += ['## 안 지키는 규칙을 기계 검사로', '', *extra['checks'], '']
    if extra.get('self'):
        L += ['## 루프가 자기 지시문을 고친 것 (주 1회)', '', *[f'- {t}' for t in extra['self']], '']
    L += [f'## 고칠 안 (안마다 예 · 아니오, {WHO_AT}가 정함)', '']
    if not props:
        L.append('- 없음')
    if extra.get('secret'):
        L.append(f'- 비밀값으로 보이는 글이 들어 버린 안 {len(extra["secret"])}개(글은 남기지 않음, 그 줄에 진짜 값이 있으면 지울 것): ' + ' · '.join(f'{p.get("action")} {rule(p.get("file"))}:{p.get("line")}' for p in extra['secret']))
    for p in props:
        full = p.get('full') or {}
        L.append(f'### {p.get("pid")} [{p.get("cause")} → {p.get("action")}] {rule(p.get("file"))}:{full.get("line") or p.get("line")}')
        ev = []
        for i in p.get('ids', []):
            if i.startswith('mem:'):
                ev.append(f'지침 기억 {i[4:]}')
            elif i in byid:
                m = byid[i]
                ev.append(f'`{i}` ({where(m)}) "{C.clip(m["text"].replace(chr(10), " "), 80)}"')
            else:
                ev.append(f'`{i}`')
        L.append('- 근거: ' + ' · '.join(ev))
        L += change_lines(p, rule)
        if p.get('effect'):
            e = p['effect']
            L.append(f'- 효과: {e["from"]} 안의 규칙, 판정 {e["verdict"]}. 재발 반영 앞 {e["k0"]}번(사용자 글 {e["n0"]}개) → 뒤 {e["k1"]}번(글 {e["n1"]}개), 쓰일 상황 뒤 {e["e1"]}번')
        if p.get('guard'):
            L.append('- **사용자만 결정**: 보안 · 권한 · 비밀값 · 돈 · 남에게 보내는 메시지 · 되돌릴 수 없는 일에 닿는 규칙'
                     + (f'({p["guard_why"]})' if p.get('guard_why') else '') + '. 사용자가 예라고 한 뒤에만 `decide.py … yes --by 사용자`')
        for t in p.get('check_lines') or []:
            L.append(t)
        L.append(f'- 왜: {p.get("why")}')
        j = p.get('judge') or {}
        L.append(f'- 쓸모 판정: {({"useful": "있음", "useless": "없음", "harmful": "해로움"}).get(j.get("verdict"), "못 함")}'
                 + (f' · {j.get("why")}' if j.get('why') else ''))
        if p.get('cap'):
            c = p['cap']
            L.append(f'- 상한 넘은 파일({c["lines"]}줄 · {c["chars"]:,}자, 기준 {C.RULE_CAP_LINES}줄 · {C.RULE_CAP_CHARS:,}자). '
                     f'반영하면 글자 {c.get("delta", 0):+}자(줄일 줄 포함)'
                     + (f'. 사용자 지침이라 냄({p.get("directive_why", "")})' if p.get('directive_why') else ''))
            if p.get('need_trim'):
                L.append(f'- 줄일 줄 모자람: {p["need_trim"]}자 이상 줄여야 함. 예이면 {WHO_AT}가 같은 파일에서 합치거나 하위 문서로 옮길 줄을 함께 고름')
        if owner(p.get('file')):
            L.append(f'- 주인: {owner(p.get("file"))}. 예이면 바로 고치지 않고 그 프로젝트로 넘김(그 프로젝트 점검 뒤 반영)')
        L.append('')
    if props:
        L += ['답 기록(예는 사용자가 예라고 한 뒤에만, 아니오는 바로 적어도 됨):' if BY_USER else f'답 기록({WHO_AT}가 정해 안마다 실행. 「사용자만」 안의 예는 사용자가 예라고 한 뒤에 끝에 --by 사용자):', '', '```',
              f'{DECIDE} {NIGHT_AT} P1 yes{USER_YES}',
              f'{DECIDE} {NIGHT_AT} P1 no "사유"', '```', '']
    if cls.get('again'):
        L += ['## 이미 낸 안에 더해진 근거 (답 전 · 예인 안은 새로 정할 것 없음, 아니오였던 안만 다시 정함)', '']
        L += [f'- {g.get("prev")} [{g.get("status")}' + (', 근거가 늘어 다시 정함' if g in reask else '')
              + f']: 근거 +{len(g.get("ids", []))} ' + ' · '.join(f'`{i}`' for i in g.get('ids', []))
              + (f'\n  - 그 안: `{rule(g.get("file"))}:{g.get("line")}` {g.get("action")}' + (''.join(f'\n  {x}' for x in change_lines(g['change'], rule)) if g.get('change') else f' → {rule(show(g.get("text")))}')
                 + (f'\n  - **사용자만 결정**({g.get("guard_why")})' if g.get('guard') else '')
                 + (f' · 아니오 이유: {g.get("reason")}' if g.get('reason') else '')
                 + (f'\n  - 쓸모 판정: {({"useful": "있음", "useless": "없음", "harmful": "해로움"}).get(g["judge"].get("verdict"), "못 함")}'
                    + (f' · {g["judge"]["why"]}' if g['judge'].get('why') else '') if isinstance(g.get('judge'), dict) else '')
                 + (f'\n  - 주인: {owner(g.get("file"))}. 예이면 바로 고치지 않고 그 프로젝트로 넘김(그 프로젝트 점검 뒤 반영)' if owner(g.get('file')) else '')
                 if g.get('status') == '아니오' else '')
              + (f'\n  - 새 글 후보(예이면 {WHO_AT}가 둘 중 나은 글로 반영): {rule(g["new"])}' if g.get('new') else '')
              + (f'\n  - 근거가 늘었지만 이 루프로 반영하지 않는 안이라 다시 묻지 않음({g["shut"]})' if g.get('shut') else '')
              + ('\n  - 새 글 후보는 지키는 규칙에 닿아 뺌: 사용자가 정할 것이면 사람이 직접 고침' if g.get('cut') else '')
              for g in cls['again']] + ['']
        reask = [g for g in reask if len(str(g.get('prev') or '').split()) == 2]
        if reask:
            L += ['다시 정하는 안에 답 기록(앞 밤 날짜와 번호로):', '', '```']
            L += [f'{DECIDE} {g["prev"]} {a}' for g in reask for a in (f'yes{USER_YES}', 'no "사유"')]
            L += ['```', '']
    if cls.get('capped'):
        L += [f'## 상한으로 뺀 안 (최상위 CLAUDE.md {C.RULE_CAP_LINES}줄 · {C.RULE_CAP_CHARS:,}자 넘음, 사용자 지침 아님 → 관찰함)', '']
        L += [f'- {g.get("action")} {rule(g.get("file"))}:{g.get("line")} (파일 {(g.get("cap") or {}).get("chars", 0):,}자, '
              f'반영하면 {(g.get("cap") or {}).get("delta", 0):+}자) {rule(C._head(str(g.get("new") or ""), 160))}' for g in cls['capped']] + ['']
    if extra.get('conflicts'):
        L += ['## 경고: 같은 안에 앞뒤 다른 답 (마지막 답을 따름)', '']
        L += [f'- {n}: 따르는 답 {a} · 순서 {seq}' for n, a, seq in extra['conflicts']] + ['']
    L += [f'## 방향틀림 (규칙 안 없음, {WHO_AT} 참고)', '']
    L += [f'- `{d.get("id")}` {d.get("note")}' for d in cls.get('direction', [])] or ['- 없음']
    L += ['', '## 관찰함에 넣은 것 (한 번 나온 교훈, 또 나오면 안으로 올림)', '']
    L += [f'- {o.get("lesson")} ({", ".join(o.get("ids", []))})' for o in cls.get('observe', [])] or ['- 없음']
    if cls.get('memory_done'):
        L += ['', '## 처리 표시 없는 지침 기억 검토', '']
        L += [f'- {x.get("file")}: {x.get("result")}' for x in cls['memory_done']]
    L += ['', '## 확정된 정정 · 불만', '', '| 위치 | 프로젝트 | 갈래 | 원인 | 근거 구절 |', '|---|---|---|---|---|']
    for m in conf:
        r, it = res[m['id']], items.get(m['id'], {})
        L.append(f'| `{m["id"]}` | {where(m)} | {r.get("kind", "")} | {it.get("cause", "")} | {r.get("evidence", "")} |')
    L += ['', '## 에이전트 개선 제안 (근거 있는 것만)', '']
    tips = []
    # 모델 부르기가 많이 실패한 밤은 거름이 답을 못 해 모두 후보로 넘어간다(후보 수가 메시지 수와 같아짐).
    # 그때 「거름이 느슨함」을 내면 지시문을 잘못 조이게 되니 실패를 실패로 적고 거름 제안은 내지 않는다.
    # 거름 느슨 판단도 거름이 실제로 답한 메시지만으로 센다.
    if heavy:
        head = ', '.join(([f'모델 부르기 실패 {nf}건({calls.get("why") or "까닭 모름"})'] if nf else []) + ([f'남은 부르기 멈춤({halt})'] if halt else []))
        tips.append(f'{head}: 거름 · 판정 결과가 아니라 모델을 못 부른 것이라 거름 · 지시문 제안은 내지 않음. '
                    f'판정 못 한 메시지 {extra.get("undecided", 0)}건은 {say}')
    judged, jc = len(msgs) - noscan, cand - noscan
    if not heavy and judged and jc / judged > 0.5:
        tips.append(f'1차 거름이 느슨함: 후보 {jc}/{judged}건. 확정 비용이 커지니 scan 지시문을 조이는 안을 시험')
    if extra.get('classify_failed') and not heavy:
        tips.append(f'원인 · 안 단계가 실패하거나 상한에 걸림: 오늘 확정 정정은 {say}')
    if extra.get('failed') and not heavy:
        tips.append(f'실패한 묶음 {extra["failed"]}개: state/nightly.log 확인')
    if cost.get('stopped'):
        tips.append(f'가중 상한에 걸림: 상한을 올릴지, 1차 거름을 조일지 {WHO_AT}가 정함')
    L += [f'- {t}' for t in tips[:2]] or ['- 없음']
    L += ['', '## 알려진 한계', '', f'- {KNOWN_LIMITS}']
    names, who = ctx.get('names') or (), {WHO_AT: WHO, LOGIN_AT: '사용자가 Claude 에 다시 로그인' if BY_USER else f'{WHO}가 사용자에게 Claude 다시 로그인을 부탁'}

    def done(s, who=who):  # 가리기 · 정하는 사람 이름은 우리가 쓴 안내 문장과 대화에서 옮긴 글에만. 규칙 글은 맨 끝에 그대로 끼운다
        s = C.safe(s, names)
        for k, v in who.items():
            s = s.replace(k, v)
        return re.sub('\ue000(\\d+)\ue001', lambda m: C.strip_dashes(rules[int(m.group(1))]), s)
    rep, ask = done('\n'.join(L)) + '\n', done(ask)
    board = done(board, {WHO_AT: '지휘자', LOGIN_AT: '지휘자가 사용자에게 Claude 다시 로그인을 부탁'})  # 알림판 줄은 받는 쪽(지휘자)이 읽는 글이라 늘 같다
    return rep, board, ask


def main():
    C.utf8_or_rerun()  # 윈도우에서 -X utf8 없이 불렸으면 붙여 다시(맥은 그대로)
    ap = argparse.ArgumentParser(allow_abbrev=False)  # run.sh 가 --dry · --plan 을 글자 그대로 보고 알림판에 안 보내므로 줄임말 금지
    ap.add_argument('--date')
    ap.add_argument('--dry', action='store_true')
    ap.add_argument('--plan', action='store_true')
    ap.add_argument('--max-weight', type=float, default=DEFAULT_MAX)
    ap.add_argument('--limit', type=int, default=0, help='시험용: 앞에서 N 건만')
    ap.add_argument('--redo', action='store_true', help='실행기가 붙임: 앞 실행이 끝까지 못 돈 날짜를 다시 돌림')
    ap.add_argument('--redo-list', action='store_true', help='실행기가 부름: 먼저 다시 돌릴 날짜를 한 줄에 하나')
    ap.add_argument('--fail-rec', action='store_true', help='실행기가 부름: 실패한 실행의 알림판 줄 추천 한 줄')
    a = ap.parse_args()
    # 그날 날짜는 실행기 시작 때(FEEDBACK_LOOP_START)로 센다: 앞 날짜 다시 돌리기가 정오를 넘겨도 그 밤 날짜를 잡게
    try:
        now = dt.datetime.fromtimestamp(float(os.environ.get('FEEDBACK_LOOP_START') or 0) or time.time(), C.KST)
    except (ValueError, OverflowError, OSError):
        now = dt.datetime.now(C.KST)
    day = a.date or (now.date() if now.hour >= 12 else now.date() - dt.timedelta(days=1)).isoformat()
    if a.redo_list:
        os.makedirs(C.STATE, exist_ok=True)
        print('\n'.join(redo_list(day)))
        return 0
    if a.fail_rec:  # 읽기만(목록 · 그만둠 기록을 바꾸지 않음). 끝 코드로 짐작하지 않고 목록을 보고 고름
        print(fail_rec(day, AUTO_REDO and not (a.dry or a.plan)))
        return 0
    d0 = dt.date.fromisoformat(day)
    days = {(d0 - dt.timedelta(days=k)).isoformat() for k in range(LOOKBACK + 1)}
    done = read_set(DONE)
    t0 = time.time()
    # 실제 시계 마감: 실행기가 준 값(실제 시계 감시와 같은 시각), 없으면 시작부터 RUN_SECS. 10분 전부터 새로 부르지 않음(common.SOFT_MARGIN)
    try:
        C.DEADLINE['at'] = float(os.environ.get('FEEDBACK_LOOP_DEADLINE') or 0) or t0 + RUN_SECS
    except ValueError:
        C.DEADLINE['at'] = t0 + RUN_SECS
    C.ON_HALT.append(log)
    C.HALT['on'] = True  # 연속 실패 끊기는 밤 실행만(common.HALT)
    # 하룻밤 상한은 실행기 한 번이 나눠 쓴다: 앞 날짜 다시 돌리기가 쓴 만큼 이 실행 상한에서 뺀다
    spent = 0.0 if (a.dry or a.plan) else night_spent()
    a.max_weight = max(0.0, a.max_weight - spent)
    if a.redo and not a.dry and a.max_weight < REDO_MIN:  # 상한이 모자라 미루는 것은 시도로 치지 않음(목록 적기 앞에서)
        log(f'다시 돌림 {day}: 하룻밤 상한이 {a.max_weight / 1e6:.2f}M 남아 다음 실행으로')
        return 0
    # 다시 돌림 목록에는 대화 기록을 읽기 전에 적는다(시도 +1): 읽기에서 죽거나 꺼져도(rc 1 · 142 · 143) 다음 실행이 이 날짜를
    # 다시 돌리고, 매번 같은 곳에서 죽는 날짜도 시도 수가 올라 REDO_TRIES 번 뒤 그만둠(알림판 위험 줄)으로 간다.
    redo_before = load_redo().get(day) if AUTO_REDO and not (a.dry or a.plan) else None
    if AUTO_REDO and not (a.dry or a.plan):
        redo_note(day, '끝까지 못 돎(실행이 중간에 꺼지거나 멈춤)', start=True)
    files = C.session_files(since_day=min(days))
    if not os.path.exists(DONE):  # 첫 밤: 그날만
        days = {day}
    inj = {}
    sess = [m for m in C.messages_for(files, inj=inj) if m['day'] in days]
    # 슬랙 지휘 봇 스레드의 사용자 글도 사람 메시지로. 봇이 없는 PC 는 빈 목록.
    # 슬랙 글을 처음 읽은 날(SLACK_SINCE) 앞은 보지 않는다: 첫 밤이나 그다음 밤에 앞 이틀치(작성자 맥은 하루에 100건 넘음)가
    # 「앞날 안 본 것」으로 한꺼번에 들어와 상한을 먹지 않게. 정규 밤(--date 없음)만 적고 시험 실행 · 셈만(--plan) · 손으로 준
    # 지난 날(--date)은 적지 않음: 지난 날이 적히면 다음 정규 밤에 그 뒤 날들이 몰림(오전엔 「오늘 밤」도 어제라 날짜로 못 막음)
    since = min(read_first(SLACK_SINCE) or day, day)  # 지난 날을 다시 돌려도(--date · 시험 실행) 그날 슬랙 글은 봄
    slack, sinfo = C.slack_messages({d for d in days if d >= since}, inj, {(m['day'], C.norm_key(m['text'])) for m in sess})
    if sinfo['dir'] and not (a.dry or a.plan or a.date) and not os.path.exists(SLACK_SINCE):
        with open(SLACK_SINCE, 'w', encoding='utf-8') as f:
            f.write(day + '\n')
    # 그날은 안 본 것(시험 실행이면 전부), 앞 날들은 안 본 것만
    msgs = [m for m in sess + slack if m['id'] not in done or (a.dry and m['day'] == day)]
    if a.limit:
        msgs = msgs[:a.limit]
    nsl = sum(1 for m in msgs if m.get('via') == 'slack')
    C.NAMES.update(C.names_in(msgs))
    sys.excepthook = lambda t, e, tb: print(C.safe(''.join(traceback.format_exception(t, e, tb))), file=sys.stderr)  # 꺼질 때 남는 글(run.log)도 가림
    log(f'== {day} 시작: 볼 메시지 {len(msgs)}건(그날 {sum(1 for m in msgs if m["day"] == day)}'
        + (f' · 슬랙 {nsl}, 대화 기록과 겹쳐 뺀 {sinfo["dup"]} · 봇이 넣은 탭을 찾아 앞뒤를 붙인 {sinfo["ctx"]}' + (f' · 따로 두기 PC 라 탭을 못 찾아 뺀 {sinfo["sep"]}' if sinfo['sep'] else '') if sinfo['dir'] else '')
        + f') · 상한 {a.max_weight / 1e6:.1f}M' + (f'(이 실행에서 앞 날짜 다시 돌리기가 쓴 {spent / 1e6:.2f}M 뺌)' if spent else '')
        + (' · 시험 실행' if a.dry else '') + (' · 다시 돌림' if a.redo else ''))
    if a.plan:
        print(json.dumps({'day': day, 'msgs': len(msgs), 'by_day': collections.Counter(m['day'] for m in msgs), 'slack': nsl}, ensure_ascii=False))
        return
    if a.redo and not a.dry and not msgs:  # 그 날짜 메시지를 뒤 실행이 이미 봄(앞 날 안 본 것도 같이 보므로). 빈 보고서를 남기지 않는다
        log(f'다시 돌림 {day}: 볼 메시지 0건(뒤 실행이 이미 봄) → 다시 돌림 목록에서 뺌, 보고서 없음')
        redo_clear(day)
        return 0
    tag = f'nightly-{day}' + ('-dry' if a.dry else '')
    lock_bad = S.activate(log)  # 스스로 고친 지시문 버전 켜기. 잠근 파일이 달라졌으면 바탕 지시문으로 돌고 보고서 · 알림에 위험으로
    b1 = C.Budget(a.max_weight * 0.7, USAGE, tag)  # 원인 · 안 단계 몫을 남겨 둔다
    failed = []
    res = P.detect(msgs, 'full', b1, lambda s: (failed.append(s) if '실패' in s else None, log(s)))
    conf_pairs = [(m, res[m['id']]) for m in msgs if res.get(m['id'], {}).get('label') == 'Y']
    log(f'확정 {len(conf_pairs)}건 · 가중 {b1.used / 1e6:.2f}M')
    observe = C.read_jsonl(OBSERVE)
    rejected = live_rejected()
    issued = issued_props(day, a.dry)
    mem_seen = read_set(MEM_SEEN)
    mems = untreated_memories(mem_seen)[:MEM_PER_NIGHT]
    C.NAMES |= C.harvest_names([b for _, b in mems])
    b2 = C.Budget(a.max_weight - b1.used, USAGE, tag)
    cls = {}
    classify_ok = not (conf_pairs or mems)  # 넣을 것이 없으면 성공으로 본다
    if conf_pairs or mems:
        try:
            # 확정이 많아 한 번에 부르면 맥락이 27만을 넘을 밤은 프로젝트 묶음으로 나눠 부른다(작성자 시험: 두 밤 모두 기준 다섯 넘음)
            cls = P.classify_grouped(conf_pairs, b2, log, observe=observe, rejected=rejected, memories=mems, max_props=MAX_PROPS,
                                     issued=[q for i, q in enumerate(issued)
                                             if q.get('status') == '답 전' or i >= len(issued) - ISSUED_IN_PROMPT])
            classify_ok = True
        except C.Halted as e:
            log(f'원인 · 안 단계: 모델 부르기 멈춤({e})이라 건너뜀({REDO_SAY})')
        except C.OverBudget:
            log(f'원인 · 안 단계: 가중 상한에 걸려 건너뜀({REDO_SAY})')
        except Exception as e:
            failed.append(str(e))
            log(f'원인 · 안 단계 실패: {e}')
    cls = C.strip_dashes(cls)
    # 사람 이름(동료 · 임원)은 안 · 보고 · 알림판 어디에도 남기지 않고 역할로. 지시문에도 적었지만 모델이 놓쳐도 여기서 가린다
    names = C.NAMES | C.harvest_names([*C.texts(cls), *C.texts(res)])
    C.NAMES |= names
    cls = mask_cls(cls, names)
    secret = drop_secret(cls['proposals'], log) if isinstance(cls.get('proposals'), list) else []
    for g in cls.get('again') or []:
        if isinstance(g, dict) and C.has_secret(g.get('new')):
            g['new'] = ''
    res = C.mask_obj(res, names)
    conf_pairs = [(m, res[m['id']]) for m, _ in conf_pairs]  # 가린 값으로 다시 묶음: 앞 값을 들고 있어 그대로 저장됐음
    dropped, loose = own_files(cls, log), []  # 규칙 파일이 아닌 곳을 고치자는 안은 거름(sieve) 전에 뺀다
    byid = {m['id']: m for m in msgs}
    since = last_run_at()
    mb = mem_bodies({i[4:] for p in (cls.get('proposals') or []) + list(cls.get('again') or []) if isinstance(p, dict)
                     for i in p.get('ids') or [] if isinstance(i, str) and i.startswith('mem:')})
    # 장부 재료(판정한 글 · 지적)는 멈추거나 상한에 걸린 밤도 먼저 적는다. 그다음 안 지키는 규칙은 글을 더 쓰지 않고
    # 기계 검사부터: 글 안을 검사 안으로 바꾸는 일은 같은 안 거르기(sieve) 앞에서 해야 이미 낸 안 · 아니오 받은 안과 견줘짐
    bg = C.Budget(max(a.max_weight - b1.used - b2.used - JUDGE_MIN, 0), USAGE, tag)
    led = {}
    if not a.limit:
        try:
            comps, _ = G.record(msgs, res, cls, names, dry=a.dry)
            if not C.HALT['why']:
                span = [G.day_add(day, -k) for k in range(31)]
                gs, led['checks'] = K.step(day, comps, lambda ids: G.fetch(ids, span, log), bg, log, dry=a.dry)
                done = [q for q in issued if q.get('status') == '예'] + list(rejected)
                led['swapped'] = K.attach(cls, gs, {str(q.get('new') or '') for q in done})
                secret += drop_secret(cls.get('proposals') or [], log)  # 검사 안의 글은 새로 만든 것이라 한 번 더
        except Exception as e:
            log(f'검사 만들기 실패(보고서는 그대로 냄): {type(e).__name__} {e}')
            led['checks'] = [f'- 못 봄: {type(e).__name__} {C.clip(e, 120)}']
    loose += mark_guard(cls, log)
    secret += drop_secret(cls.get('proposals') or [], log)  # 줄 전체에 든 것까지
    gone_note(cls, dropped + loose + secret)
    cls = cap_filter(cls, byid, log, mb, names)
    loose += settle_all(cls, log)
    cls = sieve(cls, rejected, issued, log)
    cls = cap_again(cls, byid, mb, log, names)
    shut_again(cls, log)
    conflicts = answer_conflicts('' if a.dry else since)
    if conflicts:
        log('같은 안에 앞뒤 다른 답(마지막 답을 따름): ' + ' · '.join(f'{n} {a}' for n, a, _ in conflicts))
    # 버렸거나 상한에 걸려 잘린 안의 기억은 다음 밤에 한 번 더 본다. 거절 보관 · 이미 낸 안과 같아 근거로 더해진 것은 다룬 것으로 본다
    covered = {i for q in cls.get('proposals') or [] for i in (q.get('ids') or []) if isinstance(i, str)}
    lost_mems = {str(x.get('file') or '') for x in cls.get('memory_done') or []
                 if isinstance(x, dict) and str(x.get('result') or '').startswith(('안 냄: 버림', '안 냄: 안 수 상한'))}
    for p in dropped + loose + secret + cls.pop('_cut', []):
        lost_mems |= {i[4:] for i in p.get('ids') or [] if isinstance(i, str) and i.startswith('mem:') and i not in covered}
    # 규칙 효과 장부: 오늘 지적 · 노출을 더해 판정하고, 효과 없는 규칙을 다시 고치는 안과 글이 는 파일을 줄이는 안을 뒤에 붙인다.
    # 여기서 무엇이 잘못돼도 보고서와 안은 그대로 나간다. 상한은 하룻밤 상한에서 앞 단계가 쓰고 남은 몫(쓸모 판정 몫은 남김)
    if not C.HALT['why'] and not a.limit:
        try:
            rows, comps, _ = G.night_step(day, msgs, res, cls, bg, log, names, dry=a.dry)
            grow = collections.Counter()
            for p in cls.get('proposals') or []:
                grow[p.get('file')] += char_delta(p)[0]
            grown = [f for f, n in grow.most_common(1) if n > 0]
            more = [mask_rule(p, names) for p in C.strip_dashes(G.revise(rows, comps, day, bg, log, grown))]
            # 이미 낸 안 · 아니오 받은 안과 같은 것은 빼고, 번호는 분류 단계 안 뒤에 잇는다
            rej = [dict(r, status='아니오', night=r.get('day')) for r in rejected]
            more = [p for p in more if not dup_of(p, issued) and not dup_of(p, rej)]
            loose += mark_guard(cls, log, more) + settle_all(cls, log, more)  # 새 안과 같은 거르기
            secret += drop_secret(more, log)
            for p in list(more):  # 오늘 밤 새 안이 이미 그 줄을 고치면 안을 둘 내지 않고 효과 숫자만 그 안에 붙인다
                q = next((q for q in cls.get('proposals') or [] if _same_file(q.get('file'), p['file']) and _norm(p.get('old')) and _norm(q.get('old')) == _norm(p['old'])), None)
                if q:
                    more.remove(p)
                    q.setdefault('effect', p.get('effect'))
                    q.setdefault('parent', p.get('parent'))
                    if p.get('guard'):
                        q['guard'] = True
                        q.setdefault('guard_why', p.get('guard_why') or '보호 표시')
                    log(f'효과 없는 규칙을 다시 고치는 안 하나는 같은 줄을 고치는 {q.get("pid")} 에 효과만 붙임')
            k = len(cls.get('proposals') or [])
            for n, p in enumerate(more, k + 1):
                p['key'], p['pid'] = prop_key(p), f'P{n}'
            cls['proposals'] = list(cls.get('proposals') or []) + more
            if not a.dry:
                G.save(G.LEDGER, rows)
            led['ledger'] = G.report_lines(rows)
        except Exception as e:
            log(f'규칙 효과 장부 실패(보고서는 그대로 냄): {type(e).__name__} {e}')
            led['ledger_err'] = f'{type(e).__name__} {C.clip(e, 120)}'
    bj = C.Budget(max(a.max_weight - b1.used - b2.used - bg.used, JUDGE_MIN), USAGE, tag)  # 상한 판단(stopped)에는 넣지 않고 비용에만 더함
    attach_judge(cls, bj, log, byid, names)
    # 주 1회 자기 지시문 고치기: 하룻밤 상한에서 남은 몫 안에서만, 모자라면 다음 밤으로. 실패해도 보고서는 나간다
    bs = C.Budget(max(a.max_weight - b1.used - b2.used - bg.used - bj.used, 0), USAGE, tag)
    if lock_bad == ['locks.json 없음']:  # 아직 잠금을 만들지 않은 설치본(옛 설치 위에 파일만 얹음): 위험이 아니라 쉼
        led['self'] = ['쉼: 잠금 파일이 없음(install.sh · install.ps1 이 설치할 때 만듦). 지시문은 바탕 그대로']
    elif lock_bad:
        led['lock_bad'] = lock_bad
        led['self'] = [f'**멈춤: 잠근 파일이 달라짐**({", ".join(lock_bad[:6])}). 바탕 지시문으로 돌았고 자기 고치기는 하지 않음']
    elif not C.HALT['why'] and not a.limit and not a.dry and not a.redo:
        held = dict(C.CALLS), C.HALT['why'], C.HALT['streak']  # 여기서 난 실패 · 시간 상한은 본 일(판정 · 안)을 못 끝낸 것이 아니라 밤을 다시 돌릴 까닭으로 치지 않는다
        turn = False
        try:
            lost, turn = S.sens_lost(), S.due(day)  # 민감 목록이 사라졌거나 깨진 PC 는 자기 고치기 · 채점 묶음 만들기를 모두 쉰다
            if lost:
                led['self'] = [lost]
                led['sens_bad'] = lost.split('**. ')[-1]
            elif turn:
                if bs.limit < S.sc()['need']:
                    led['self'] = [f'주 1회 차례이나 남은 상한 {bs.limit / 1e6:.2f}M 이 모자라 다음 밤으로']
                else:
                    led['self'], _ = S.weekly(day, bs, log)
        except Exception as e:
            log(f'자기 고치기 실패(보고서는 그대로 냄): {type(e).__name__} {e}')
            led['self'] = [f'실패: {type(e).__name__} {C.clip(e, 120)}. 지시문은 그대로']
        try:  # 채점 묶음이 없으면 남은 몫으로 며칠에 나눠 만들고 한 번 잠금
            led['self'] = (led.get('self') or []) + S.prepare(day, bs, log, turn)
            led['sens_ask'] = S.SENS_ASK in led['self']
        except Exception as e:
            log(f'채점 묶음 만들기 실패(보고서는 그대로 냄): {type(e).__name__} {e}')
        C.CALLS.update(held[0])
        C.HALT.update(why=held[1], streak=held[2])
    stopped = not b1.ok() or not b2.ok()
    undecided = sum(1 for r in res.values() if r.get('label') not in ('Y', 'N'))
    cost = {'w': b1.used + b2.used + bg.used + bj.used + bs.used, 'cap': a.max_weight, 'n': b1.calls + b2.calls + bg.calls + bj.calls + bs.calls,
            'secs': time.time() - t0, 'stopped': stopped, 'effect_w': bg.used, 'self_w': bs.used}
    ib = inbox_count(days)
    # 윈도우는 기록 훅을 걸지 않는다(node 가 없을 수 있음). 「설치 전」이면 안 깔린 것처럼 읽혀 따로 적는다(12-06 지휘자 F2)
    extra = {'inbox': f'{ib.get(day, 0)}건' if os.path.exists(INBOX) else ('없음(윈도우, 판정에는 영향 없음)' if C.WIN else '설치 전'), 'failed': len(failed), 'undecided': undecided,
             'dropped': len(dropped), 'loosen': len(loose), 'secret': [{k: p.get(k) for k in ('action', 'file', 'line')} for p in secret], 'conflicts': conflicts, 'slack': sinfo, **led}
    # 모델 부르기가 한 번도 성공하지 못한 밤: 보고서 · 알림판 요약에 까닭을 넣고 끝 코드 3
    all_failed = C.CALLS['fail'] > 0 and C.CALLS['ok'] == 0
    if all_failed:
        extra['model_fail'] = {'n': undecided, 'mems': len(mems), 'why': C.fail_reason(C.CALLS['last'])}
    extra['calls'] = {'ok': C.CALLS['ok'], 'fail': C.CALLS['fail'], 'why': C.fail_reason(C.CALLS['last']) if C.CALLS['fail'] else ''}
    if C.HALT['why']:
        extra['halt'] = C.HALT['why']
    if redo_before:
        extra['redo_before'] = redo_before
    gaveup = C.read_jsonl(REDO_GAVEUP) if AUTO_REDO and not a.dry else []
    if gaveup:
        extra['gaveup'] = gaveup
    acc = C.accounts()
    extra['accounts'] = acc['line']
    if acc['notsep']:
        extra['notsep'] = acc['notsep']
    if acc['bad']:
        extra['skip_bad'] = acc['bad']
    if not classify_ok and conf_pairs:
        extra['classify_failed'] = True
    # 이 날짜를 다시 돌릴 까닭(없으면 끝까지 봄). 판정 못 한 메시지 · 원인 단계를 못 한 정정은 done 에 안 들어가 다시 돌릴 때 다시 뽑힌다
    # 다시 돌림 목록에는 실행이 제 일을 못 끝낸 밤만 넣는다(모두 실패 · 멈춤 · 상한 · 원인 단계 못 함 · 부르기 20% 넘게 실패로 판정 못 함).
    # 부르기는 잘 됐는데 답이 몇 건 빠진 밤은 예전처럼 다음 두 밤이 앞 2일 안에서 다시 본다: 꾸준히 답이 빠지는 메시지 하나가
    # 날짜마다 목록에 올라 다른 날짜를 막고 「세 번 못 봄」 위험 줄을 내지 않게
    nf, nok = C.CALLS['fail'], C.CALLS['ok']
    heavy = bool(nf) and nf * 5 >= nf + nok
    incomplete = bool(undecided or extra.get('classify_failed'))
    left = (f'모델 부르기 모두 실패({extra["model_fail"]["why"]})' if all_failed else
            (C.HALT['why'] or ('가중 상한' if stopped else '원인 · 안 단계 실패' if extra.get('classify_failed') else
                                f'판정 못 한 메시지 {undecided}건(모델 부르기 실패 {nf}건)'))
            if incomplete and (C.HALT['why'] or stopped or extra.get('classify_failed') or heavy) else '')
    extra['redo'] = bool(left) and AUTO_REDO
    for p in cls.get('proposals') or []:
        C.place(p)
    cls, res, extra = C.safe(cls), C.safe(res), C.safe(extra)  # 보고서와 밤 결과 파일이 같은 글에서 나오게 여기서 한 번에
    names = names | C.NAMES
    ctx_quiet = {'msgs': msgs, 'res': res, 'cls': cls, 'cost': cost, 'extra': extra, 'names': names}
    report, board, ask = render_report(day, ctx_quiet, a.dry)
    if ctx_quiet.get('quiet'):
        log(C.mask_names(ctx_quiet['quiet'], names))
    os.makedirs(C.REPORTS, exist_ok=True)
    os.makedirs(os.path.join(C.STATE, 'nightly'), exist_ok=True)
    suffix = '-dry' if a.dry else ''
    if not a.dry:  # 같은 날 두 번째 실행(잠자기 뒤 · 손으로)은 앞 결과와 P 번호를 덮지 않게 -2, -3 으로
        k = 1
        while os.path.exists(os.path.join(C.STATE, 'nightly', f'{day}{suffix}.json')):
            k += 1
            suffix = f'-{k}'
    rpath = os.path.join(C.REPORTS, f'{day}{suffix}.md')
    home = os.path.expanduser('~')
    rshow = '~' + rpath[len(home):] if rpath.startswith(home + os.sep) else rpath
    report, ask = (x.replace(REPORT_AT, rshow).replace(NIGHT_AT, f'{day}{suffix}') for x in (report, ask))
    with open(rpath, 'w') as f:
        f.write(report)
    if not a.dry:  # board-send 가 못 보낸 옛 줄을 이 실행 보고서에 묶게
        with open(os.path.join(C.STATE, 'report-run.txt'), 'w', encoding='utf-8') as f:
            f.write(f"{os.environ.get('FEEDBACK_LOOP_RUN_ID') or ''}\t{rpath}\n")
    machine = {'day': day, 'dry': a.dry, 'cost': cost, 'board': board, 'ask': ask,
               'confirmed': [{'id': m['id'], 'sid': m['sid'], 'line': m['line'], 'proj': m['proj'], 'kind': v.get('kind'),
                              'cause': next((i.get('cause') for i in cls.get('items', []) if i.get('id') == m['id']), ''),
                              'lesson': v.get('lesson'), 'claude_did': v.get('claude_did')}  # 장부를 거슬러 채울 때 씀
                             for m, v in conf_pairs],
               'counts': {'msgs': len(msgs), 'slack': sum(1 for m in msgs if m.get('via') == 'slack'), 'cand': sum(1 for r in res.values() if r.get('stage') == 'verify'),
                          'confirmed': len(conf_pairs)},
               'res': {i: {k: r.get(k) for k in ('label', 'stage', 'kind', 'evidence')} | ({'noscan': True} if r.get('noscan') else {}) for i, r in res.items()},
               'classify': cls}
    with open(os.path.join(C.STATE, 'nightly', f'{day}{suffix}.json'), 'w') as f:
        json.dump(C.safe(machine), f, ensure_ascii=False, indent=1)
    with open(os.path.join(C.STATE, 'board-line.txt'), 'w') as f:  # 알림판(사람): 위험 줄만. 위험 없는 밤은 빈 줄(안 0 밤 결과는 run.log)
        f.write(board + '\n')
    with open(os.path.join(C.STATE, 'ask-line.txt'), 'w') as f:  # 지휘자 탭: 안이 있으면 [결정 요청] 한 줄, 없으면 빈 줄
        f.write(ask + '\n')
    if gaveup:  # 알림판 위험 줄에 실었으니 한 번만
        os.remove(REDO_GAVEUP)
    if AUTO_REDO and not a.dry:
        if left:
            redo_note(day, left)
        else:
            redo_clear(day)
    if not a.dry:  # 윈도우도: 본 글을 안 적으면 앞날 못 본 글을 놓침
        # 확정(Y)은 원인 · 안 단계가 성공했을 때만 본 것으로 둔다. 실패 · 상한이면 다음 밤에 다시(앞 날들도 LOOKBACK 안에서 다시 뽑힘)
        add_set(DONE, [i for i, r in res.items() if r.get('label') == 'N' or (r.get('label') == 'Y' and classify_ok)])
        today_obs = [{'lesson': o.get('lesson'), 'ids': o.get('ids', []), 'first_day': day, 'count': len(o.get('ids', [])) or 1}
                     for o in cls.get('observe', [])]
        if today_obs:
            C.write_jsonl(OBSERVE, C.safe(observe + today_obs))
        if classify_ok and mems:
            retry = read_set(MEM_RETRY)
            lost = [mem_hash(b) for k, b in mems if os.path.basename(k) in lost_mems or k in lost_mems]
            add_set(MEM_SEEN, [mem_hash(b) for _, b in mems if mem_hash(b) not in lost or mem_hash(b) in retry])
            add_set(MEM_RETRY, [h for h in lost if h not in retry])
    log(f'== 끝: 확정 {len(conf_pairs)} · 안 {len(cls.get("proposals", []))} · 가중 {cost["w"] / 1e6:.2f}M · {cost["secs"] / 60:.1f}분'
        + (f' · 끝까지 못 봄({left})' + (', 다음 실행이 이 날짜를 먼저 다시 돌림' if extra['redo'] and not a.dry else '')
           + (' → 끝 코드 3' if AUTO_REDO or all_failed else '') if left else ''))
    # 3: 보고서 · 알림판 줄은 썼지만 끝까지 못 봄(모델 부르기 실패 · 멈춤 · 상한 · 판정 못 한 메시지). 이 날짜는 다시 돌림 목록에 남는다.
    # run.sh · run.ps1 은 0 처럼 알림판 줄을 보내고 끝 코드는 그대로 남긴다
    return 3 if (left if AUTO_REDO else all_failed) else 0  # 다시 돌리기가 없는 실행기는 모두 실패만 3


if __name__ == '__main__':
    sys.exit(main())
