"""안 지키는 규칙을 기계 검사로. 검사는 코드가 아니라 정해진 꼴의 글(spec)이라 훅 하나가 모두 읽는다.

  python3 -I tools/checks.py --scout [--days 28] [--max-weight N]   지난 「규칙이 있는데 안 지킴」을 규칙끼리 묶고, 두 번 넘는 것마다 검사 초안(한 번에 --drafts 개) → 지난 기록에 돌린 숫자
  python3 -I tools/checks.py --test <spec.json> [--days 28]         검사 하나를 지난 기록에 돌려 봄(모델 호출 없음)
  python3 -I tools/checks.py --on <밤> <P번호> · --off <검사 id> · --live      사용자가 예라고 한 검사를 켜기 · 끄기 · 켠 것 보기

검사 한 개의 꼴(install/checks.mjs 도 같은 꼴을 읽는다):
  {"id": "...", "rule": "<규칙 파일:줄 앞부분>", "where": "say|cmd|file",      say = 답을 마칠 때 마지막 글, cmd = 명령 실행 직전, file = 파일 저장 뒤
   "scope": "<cmd 는 명령, file 은 경로가 맞아야 하는 정규식, 없으면 \"\">",
   "any": ["하나라도 맞으면"], "all": ["모두 맞아야"], "not": ["하나라도 맞으면 안 걸림"],
   "mode": "막음|알림", "say": "걸렸을 때 Claude 에게 보일 한 줄"}
훅 등록은 하지 않는다. 숫자와 초안만 만들고(state/checks/checks.json), 사용자가 예라고 한 것만 켠다(state/checks/live.json).
"""
import argparse
import collections
import contextlib
import datetime as dt
import glob
import hashlib
import json
import os
import random
import re
import shutil
import signal
import subprocess
import sys
import time
from concurrent.futures import ProcessPoolExecutor

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import common as C  # noqa: E402
import pipeline as P  # noqa: E402

DIR = os.path.join(C.STATE, 'checks')
WHERE = ('say', 'cmd', 'file')
TEXT_CAP = 20000  # 훅도 앞 2만 자만 본다(느린 정규식이 훅을 붙잡지 않게)


# ---------- 지난 기록 ----------

def _items(args):
    """세션 하나에서 Claude 가 낸 글(차례마다 마지막 글) · 명령 · 파일 저장."""
    path, since = args
    sid, out, last = os.path.basename(path)[:-6], [], None
    try:
        fh = open(path, errors='ignore')
    except OSError:
        return out
    with fh:
        for i, line in enumerate(fh, 1):
            a = '"type":"assistant"' in line
            if not a and '"type":"user"' not in line and '"queued_command"' not in line:
                continue
            if not a and last is None:
                continue
            try:
                o = json.loads(line)
            except ValueError:
                continue
            if o.get('isSidechain'):
                continue
            if o.get('type') != 'assistant':
                c = (o.get('message') or {}).get('content')
                if isinstance(c, list) and any(isinstance(b, dict) and b.get('type') == 'tool_result' for b in c):
                    continue  # 도구 결과는 차례 끝이 아님
                out.append(last)
                last = None
                continue
            day = C.kst_day(o.get('timestamp') or '')
            if not day or day < since:
                continue
            for b in (o.get('message') or {}).get('content') or []:
                if not isinstance(b, dict):
                    continue
                if b.get('type') == 'text' and (b.get('text') or '').strip():
                    last = {'where': 'say', 'text': C._head(b['text'], TEXT_CAP), 'path': '', 'sid': sid, 'line': i, 'day': day}
                elif b.get('type') == 'tool_use':
                    n, x = b.get('name'), b.get('input') or {}
                    if n == 'Bash':
                        out.append({'where': 'cmd', 'text': C._head(str(x.get('command') or ''), TEXT_CAP), 'path': '', 'sid': sid, 'line': i, 'day': day})
                    elif n == 'SendMessage':
                        out.append({'where': 'cmd', 'text': C._head(f'SendMessage {x.get("to")}\n{x.get("message") or ""}', TEXT_CAP), 'path': '', 'sid': sid, 'line': i, 'day': day})
                    elif n in ('Write', 'Edit', 'MultiEdit'):
                        t = x.get('content') or x.get('new_string') or '\n'.join(str(e.get('new_string') or '') for e in x.get('edits') or [] if isinstance(e, dict))
                        out.append({'where': 'file', 'text': C._head(str(t), TEXT_CAP), 'path': str(x.get('file_path') or ''), 'sid': sid, 'line': i, 'day': day})
    if last:
        out.append(last)
    return out


def corpus(days, log, workers=3):
    since = (dt.datetime.now(C.KST).date() - dt.timedelta(days=days)).isoformat()
    t = time.time()
    files = sorted(C.session_files(since_day=since), key=os.path.getsize, reverse=True)
    out = []
    if C.WIN:  # 윈도우는 프로세스를 나누지 않는다(예약 작업에서 새 파이썬 창)
        for f in files:
            out += _items((f, since))
    else:
        with ProcessPoolExecutor(workers) as ex:
            for r in ex.map(_items, [(f, since) for f in files], chunksize=1):
                out += r
    log(f'지난 {days}일 기록: 세션 {len(files)}개에서 글 · 명령 · 저장 {len(out)}개, {time.time() - t:.0f}초')
    return out


# ---------- 검사 한 개를 돌리기 ----------

# 훅(node)과 파이썬이 다르게 읽거나 한쪽에서 오류가 나는 것은 받지 않는다: (?: (?= (?! 밖의 (?…), 되짚기, \A \Z, 되풀이 뒤 + (a++), {,n}
BAD_RE = re.compile(r'\(\?(?![:=!])|\\[1-9AZ]|[*+?}]\+|\{,')
TEXT_SLOW = 0.1  # 글 하나에 이만큼(초, 이 프로세스가 실제로 쓴 시간) 넘게 걸리는 검사는 버린다: 훅이 그 글에서 멈춤
RUN_SECS = 60  # 지난 기록에 돌리기 전체 상한


class Slow(Exception):
    pass


@contextlib.contextmanager
def limit(secs):
    """secs 가 지나면 정규식 한 번이 도는 중이어도 Slow 로 끊는다. 파이썬 정규식은 도는 동안 다른 스레드에 차례를 안 주어
    타이머 스레드로는 못 끊고 운영체제 신호로만 끊긴다. 윈도우에는 그 신호가 없어 probe(자식 프로세스)가 앞에서 막는다."""
    if not hasattr(signal, 'setitimer'):
        yield
        return

    def on(*_):
        raise Slow()
    old = signal.signal(signal.SIGALRM, on)
    signal.setitimer(signal.ITIMER_REAL, secs)
    try:
        yield
    finally:
        signal.setitimer(signal.ITIMER_REAL, 0)
        signal.signal(signal.SIGALRM, old if old is not None else signal.SIG_DFL)


PROBE = [' ' * 60 + 'x', 'a' * 60 + '!', '가' * 60 + '!', '가나 ' * 40 + '!', '1' * 60 + 'x', '\n' * 60 + 'x', '- 가나다 12:30\n' * 60, 'ab12 -_/.' * 40 + '!']


def probe(spec, items, more=(), secs=10):
    """자식 프로세스에서 고약한 글 · 가장 긴 글 · 아무 글 몇백 개에 먼저 대 본다. 시간 안에 못 끝내면 False(맥 · 윈도우 같은 길)."""
    pool = [x['text'] for x in items if x['where'] == spec['where']]
    texts = PROBE + [t * 3 for t in PROBE] + sorted(random.Random(2).sample(pool, min(2000, len(pool))), key=len)[-60:] + random.Random(4).sample(pool, min(200, len(pool))) + list(more)
    try:
        p = subprocess.run([sys.executable, '-X', 'utf8', '-I', os.path.abspath(__file__), '--probe'], input=json.dumps({'spec': spec, 'texts': texts}),
                           capture_output=True, text=True, encoding='utf-8', timeout=secs)
    except subprocess.TimeoutExpired:
        return False
    return p.returncode == 0


def dashes(spec):
    """무늬 안의 긴 줄표 · 엔 대시 글자를 코드값으로: 저장할 때 줄표를 걸러 내는 규칙(strip_dashes)에 무늬가 바뀌어 딴 글을 잡지 않게."""
    fix = lambda s: s.replace(C.EMD, '\\u2014').replace(C.END, '\\u2013') if isinstance(s, str) else s  # noqa: E731
    if isinstance(spec, dict):
        for k in ('scope', 'any', 'all', 'not'):
            if k in spec:
                spec[k] = [fix(x) for x in spec[k]] if isinstance(spec[k], list) else fix(spec[k])
    return spec


def loops(p):
    """되풀이되는 묶음((…)+ · (…)* · (…){n,}) 안에 또 되풀이나 갈래(|)가 있나: 맞는 글이 없을 때 시간이 끝없이 늘 수 있는 꼴."""
    stack, i, cls = [], 0, False
    while i < len(p):
        ch = p[i]
        if ch == '\\':
            i += 2
            continue
        if cls:
            cls = ch != ']'
        elif ch == '[':
            cls = True
        elif ch == '(':
            stack.append(False)
        elif ch == ')' and stack:
            risky = stack.pop()
            nxt = p[i + 1] if i + 1 < len(p) else ''
            if risky and nxt and nxt in '*+{':
                return True
            if stack and (risky or nxt in ('*', '+', '{')):
                stack[-1] = True
        elif stack and ch in '|*+{':
            stack[-1] = True
        i += 1
    return False


def valid(spec):
    """쓸 수 있는 검사면 '', 아니면 까닭."""
    if not isinstance(spec, dict) or not re.fullmatch(r'[a-z0-9][a-z0-9-]{1,40}', str(spec.get('id') or '')):
        return 'id 없음'
    if spec.get('where') not in WHERE:
        return 'where 가 say · cmd · file 이 아님'
    pats = [spec.get('scope') or '', *(spec.get('any') or []), *(spec.get('all') or []), *(spec.get('not') or [])]
    if not (spec.get('any') or spec.get('all')):
        return '볼 글이 없음'
    for p in pats:
        if not isinstance(p, str) or len(p) > 400 or BAD_RE.search(p) or loops(p):
            return f'쓰지 않는 정규식: {C._head(str(p), 60)}'
        try:
            re.compile(p, re.A)
        except re.error as e:
            return f'정규식 오류: {e}'
    return ''


def compiled(spec):
    r = lambda k: [re.compile(p, re.A) for p in spec.get(k) or []]  # noqa: E731  re.A: \w · \b · \d 를 자바스크립트처럼 영문 · 숫자로만
    return {'where': spec['where'], 'scope': re.compile(spec['scope'], re.A) if spec.get('scope') else None, 'any': r('any'), 'all': r('all'), 'not': r('not')}


def match_text(c, text):
    text = text[:TEXT_CAP]
    return (not c['any'] or any(p.search(text) for p in c['any'])) and all(p.search(text) for p in c['all']) and not any(p.search(text) for p in c['not'])


def hit(c, x):
    if x['where'] != c['where']:
        return False
    if c['scope'] and not c['scope'].search(x['path'] if x['where'] == 'file' else x['text']):
        return False
    return match_text(c, x['text'])


def before(m, items_by_sid):
    """지적 바로 앞 차례에 Claude 가 낸 것들(같은 세션, 앞 200줄 안). 슬랙 글은 봇이 넣은 탭을 찾은 것만 세션이 있다."""
    if not m.get('sid') or not m.get('line'):
        return []
    return [x for x in items_by_sid.get(m['sid'], []) if 0 < m['line'] - x['line'] <= 200]


def backtest(spec, items, msgs):
    """지난 기록에 돌린 숫자. msgs: 이 규칙을 어겨 받은 지적의 메시지들."""
    c = compiled(spec)
    t = time.time()
    hits = []
    prevs = {m['id']: [p['text'] for p in m.get('prev') or [] if p.get('role') == 'claude'][-1:] for m in msgs}
    if not probe(spec, items, [p for ps in prevs.values() for p in ps]):
        return {'slow': True, 'hits': 0}, hits
    try:
        with limit(RUN_SECS):
            for x in items:
                t1 = time.thread_time()
                if hit(c, x):
                    hits.append(x)
                if time.thread_time() - t1 > TEXT_SLOW:
                    raise Slow()
            by = collections.defaultdict(list)
            for x in items:
                by[x['sid']].append(x)
            caught = [m['id'] for m in msgs if any(hit(c, x) for x in before(m, by)) or any(match_text(c, p) for p in prevs[m['id']])]
    except Slow:
        return {'slow': True, 'hits': len(hits)}, hits
    n = sum(x['where'] == spec['where'] for x in items)
    return {'caught': len(caught), 'of': len(msgs), 'hits': len(hits), 'seen': n, 'secs': round(time.time() - t, 1), 'caught_ids': caught}, hits


JUDGE_SYS = """규칙 하나와, 검사(정규식)가 그 규칙을 어겼다고 건 글들이다. 글마다 정말 그 규칙을 어긴 것인지 읽고 가린다.
- Y: 이 글을 그대로 두면 규칙을 어긴 것이다.
- N: 낱말만 비슷하고 어긴 것이 아니다(인용 · 설명 · 코드 · 규칙이 말하지 않는 경우 등). 애매하면 N.
출력은 설명 없이 JSON 배열 하나만: [{"id": "H1", "v": "Y|N", "why": "짧게"}]"""


def near(spec, text, width=700):
    """걸린 자리 둘레만."""
    for p in [*(spec.get('any') or []), *(spec.get('all') or [])]:
        m = re.search(p, text, re.A)
        if m:
            a = max(0, m.start() - width // 2)
            return ('… ' if a else '') + C.cut(text, a, a + width)
    return C.cut(text, 0, width)


def false_rate(spec, rule, hits, budget, log, n=20):
    """걸린 글에서 n개를 뽑아 정말 어긴 것인지 다른 지시문으로 읽는다: {'n', 'wrong'}"""
    if not hits:
        return {'n': 0, 'wrong': 0}
    seen, uniq = set(), []
    for x in random.Random(5).sample(hits, len(hits)):
        k = re.sub(r'\s+', '', near(spec, x['text']))[:120]
        if k not in seen:
            seen.add(k)
            uniq.append(x)
    part = uniq[:n]
    body = f'# 규칙\n{rule}\n\n' + '\n\n'.join(f'### H{k}\n{C.scrub_secrets(near(spec, x["text"]))}' for k, x in enumerate(part, 1))
    text, _ = C.call_claude(JUDGE_SYS, body, P.MODELS['classify'], budget, 'check-judge')
    v = {r.get('id'): r for r in C.parse_json(text) if isinstance(r, dict)}
    got = [v.get(f'H{k}') for k in range(1, len(part) + 1)]
    return {'n': sum(g is not None for g in got), 'wrong': sum(1 for g in got if g and g.get('v') != 'Y'), 'why': [g.get('why') for g in got if g and g.get('v') != 'Y'][:4]}


# ---------- 안 지킨 규칙 → 검사 초안 ----------

def group(viol, old, budget, log):
    """새로 안 지켜진 지적(viol)을 이미 있는 묶음(old)에 넣거나 새 묶음으로. old 를 고쳐 돌려준다. 묶음: {'gid','rule','ref','ids','machine','how',...}"""
    if not viol:
        return old
    gs = {g['gid']: g for g in old}
    for part in P._batches(viol, 150):
        ids = {f'V{n}': x['id'] for n, x in enumerate(part, 1)}
        body = ('# 이미 있는 묶음\n' + ('\n'.join(f'{g["gid"]} | {g["rule"]}' for g in gs.values()) or '(없음)') + '\n\n# 새 지적\n'
                + '\n'.join(f'V{n} | {x["day"][5:]} | {x["rule_ref"]} | {C._head(x["brief"], 420)}' for n, x in enumerate(part, 1)))
        text, _ = C.call_claude(C.load_prompt('check-group.md'), body, P.MODELS['classify'], budget, 'check-group', timeout=1200)
        for r in C.parse_json(text):
            xs = [ids.pop(i) for i in (r.get('ids') or []) if i in ids] if isinstance(r, dict) else []
            if not xs:
                continue
            g = gs.get(str(r.get('g') or ''))
            if not g:
                g = {'gid': f'G{1 + max([int(k[1:]) for k in gs], default=0)}', 'rule': C._head(str(r.get('rule') or ''), 200), 'ref': C._head(str(r.get('ref') or ''), 120),
                     'ids': [], 'machine': r.get('machine'), 'how': C._head(str(r.get('how') or ''), 200)}
                gs[g['gid']] = g
            g['ids'] += [i for i in xs if i not in g['ids']]
    return C.strip_dashes(list(gs.values()))


def draft(g, msgs, items, budget, log, tries=2):
    """검사 초안 → 지난 기록에 돌림 → 잘못 거는 글을 보이고 한 번 더 고침. 가장 나은 것."""
    by = collections.defaultdict(list)
    for x in items:
        by[x['sid']].append(x)
    bad = []
    for m in msgs[:8]:
        prev = [p['text'] for p in m.get('prev') or [] if p.get('role') == 'claude'][-1:]
        xs = before(m, by)[-4:]
        L = [f'- (마지막 글) {C._tail(p, 700)}' for p in prev] + [f'- ({x["where"]}{" " + x["path"] if x["path"] else ""}) {C._head(x["text"], 500)}' for x in xs]
        bad.append(f'### 사례\n사용자 지적: {C._head(m["text"], 200)}\n그 앞에 Claude 가 낸 것:\n' + '\n'.join(L))
    rnd = random.Random(3)
    ok = [x for w in WHERE for x in rnd.sample([y for y in items if y['where'] == w], min(5, sum(y['where'] == w for y in items)))]
    body = (f'# 규칙\n{g["rule"]} ({g["ref"]})\n어떻게 가리나: {g.get("how")}\n\n# 어긴 사례\n' + '\n\n'.join(bad)
            + '\n\n# 지적받지 않은 보통 글(걸리면 안 됨)\n' + '\n'.join(f'- ({x["where"]}) {C._head(x["text"].replace(chr(10), " / "), 260)}' for x in ok))
    best, extra = None, ''
    for k in range(tries):
        text, _ = C.call_claude(C.load_prompt('check.md'), C.scrub_secrets(body + extra), P.MODELS['classify'], budget, 'check-draft')
        spec = dashes(C.parse_json(text, 'dict'))
        why = valid(spec)
        if why:
            log(f'검사 초안 못 씀({C.clip(g["rule"], 40)}): {why} {C.clip(spec.get("say"), 120)}')
            return best
        num, hits = backtest(spec, items, msgs)
        if num.get('slow'):
            log(f'검사 초안 느림: {spec["id"]}')
            return best
        num['judge'] = false_rate(spec, g['rule'], hits, budget, log)
        w = num['judge']
        spec.update(rule=C._head(f'{g["ref"]} {g["rule"]}', 200), mode='알림')
        cand = {'spec': spec, 'num': num}
        score = lambda x: (1 - x['num']['judge']['wrong'] / max(x['num']['judge']['n'], 1)) * (x['num']['caught'] / max(x['num']['of'], 1)) ** 0.5  # noqa: E731
        if best is None or score(cand) > score(best):
            best = cand
        log(f'검사 {spec["id"]} ({spec["where"]}): 잡았을 지적 {num["caught"]}/{num["of"]} · 28일에 걸림 {num["hits"]}/{num["seen"]} · 읽어 본 {w["n"]}개 중 잘못 {w["wrong"]}')
        if not w['n'] or w['wrong'] / w['n'] <= 0.1:
            break
        extra = (f'\n\n# 앞서 짠 검사\n{json.dumps(spec, ensure_ascii=False)}\n28일 기록에서 {num["hits"]}번 걸렸고 읽어 본 {w["n"]}개 중 {w["wrong"]}개가 잘못 걸림. 잘못 건 까닭: '
                 + ' / '.join(map(str, w.get('why') or [])) + '\n이 잘못을 없애게 고쳐 같은 형식으로 다시 낸다.')
    return best


def grade_mode(num):
    """막음 · 알림 · 버림: 읽어 본 것의 5% 넘게 잘못 걸면 막지 않고 알리기만, 절반 넘게 잘못 걸면 버린다."""
    w = num['judge']
    r = w['wrong'] / w['n'] if w['n'] else 1
    return '막음' if w['n'] >= 15 and r <= 0.05 else '알림' if num['caught'] and r <= 0.5 else '버림'


GROUPS = os.path.join(DIR, 'groups.json')
SPECS = os.path.join(DIR, 'checks.json')  # 초안 전부
LIVE = os.path.join(DIR, 'live.json')  # 사용자가 예라고 한 것만. 훅(install/checks.mjs)은 이 파일만 읽는다


def jload(path):
    try:
        with open(path, encoding='utf-8') as f:
            return json.load(f)
    except (OSError, ValueError):
        return []


def jsave(path, o):
    os.makedirs(DIR, exist_ok=True)
    with open(path + '.tmp', 'w', encoding='utf-8') as f:
        json.dump(C.safe(o), f, ensure_ascii=False, indent=1)
    os.replace(path + '.tmp', path)


def recent(g, since, day_of):
    return [i for i in g['ids'] if day_of.get(i, '') >= since]


def step(day, comps, fetch, budget, log, days=28, drafts=2, items=None, dry=False):
    """밤마다: 새로 안 지켜진 지적을 묶고, 28일에 두 번 넘은 규칙 가운데 글자로 가릴 수 있는 것은 검사 초안을 만들어 지난 기록에 돌린다.
    fetch(ids): {id: 메시지}. (묶음들, 보고서 줄)"""
    sens = C.sensitive_rules()
    since = (dt.date.fromisoformat(day) - dt.timedelta(days=days)).isoformat()
    gs = jload(GROUPS)
    seen = {i for g in gs for i in g['ids']}
    viol = [x for x in comps if x.get('cause') == '지켜지지않음' and x['day'] >= since and x['id'] not in seen and x.get('brief') and not x.get('sens') and not C.is_sensitive({'text': x['brief'], 'proj': x.get('proj')}, sens)]
    gs = group(viol, gs, budget, log)
    day_of = {x['id']: x['day'] for x in comps}
    many = sorted([g for g in gs if len(recent(g, since, day_of)) >= 2], key=lambda g: -len(recent(g, since, day_of)))
    # 한 번 만들어 본 묶음은 지적이 두 배로 늘 때 다시
    todo = [g for g in many if g.get('machine') == 'yes' and len(g['ids']) >= 2 * (g.get('tried') or 1)][:drafts]
    if todo:
        items = items if items is not None else corpus(days, log)
        M = fetch({i: '' for g in todo for i in recent(g, since, day_of)})
        for g in todo:
            was, g['tried'] = g.get('tried') or 0, len(g['ids'])  # 만들기 앞에 적음: 여기서 꺼져도 다음 밤이 같은 초안에 또 매이지 않게
            if not dry:
                jsave(GROUPS, gs)
            try:
                best = draft(g, [M[i] for i in recent(g, since, day_of) if i in M], items, budget, log)
            except C.OverBudget:
                log('검사 초안: 상한이라 다음 밤으로')
                g['tried'] = was
                break
            except Exception as e:
                log(f'검사 초안 실패({C.clip(g["rule"], 40)}), 다음 밤에 다시: {e}')
                g['tried'] = was
                continue
            if best:
                best['spec']['mode'] = grade_mode(best['num'])
                g.update(spec=best['spec'], num=best['num'], at=day)
    if not dry:
        jsave(GROUPS, gs)
        jsave(SPECS, [g['spec'] for g in gs if g.get('spec') and g['spec']['mode'] != '버림'])
    ready = [g for g in many if g.get('spec') and g['spec']['mode'] != '버림']
    drop = sum(1 for g in many if g.get('spec') and g['spec']['mode'] == '버림')
    L = [f'- {days}일 동안 「규칙이 있는데 안 지킴」 {sum(len(recent(g, since, day_of)) for g in gs)}건: 두 번 넘게 어긴 규칙 {len(many)}개'
         f'({sum(len(recent(g, since, day_of)) for g in many)}건), 그중 글자만 보고 가릴 수 있는 것 {sum(g.get("machine") == "yes" for g in many)}개 → '
         f'쓸 만한 검사 초안 {len(ready)}개 · 잘못 걸기가 많아 버린 것 {drop}개. 훅 등록은 하지 않음(사용자가 정함)']
    if ready:
        L += ['', '| 검사 | 어긴 규칙 | 잡았을 지적 | 28일에 걸림 | 읽어 본 것 중 잘못 걸림 | 추천 |', '|---|---|---|---|---|---|']
        for g in ready:
            n, w = g['num'], g['num']['judge']
            L.append(f'| `{g["spec"]["id"]}` ({g["spec"]["where"]}) | {g["rule"].replace("|", "/")} | {n["caught"]}/{n["of"]} | {n["hits"]}번(본 글 {n["seen"]}) | {w["wrong"]}/{w["n"]} | {g["spec"]["mode"]} |')
        L.append('')
    rest = [g for g in many if g.get('machine') != 'yes'][:6]
    if rest:
        L += ['- 글자로 못 가려 글(규칙)이나 사람 확인으로 남은 것: ' + ' · '.join(f'{g["rule"]}({len(recent(g, since, day_of))}번)' for g in rest)]
    log(f'검사: 안 지킨 규칙 묶음 {len(many)} · 가릴 수 있음 {sum(g.get("machine") == "yes" for g in many)} · 초안 {len(ready)}')
    return gs, L


def digest(spec):
    return hashlib.md5(json.dumps({k: spec.get(k) for k in ('id', 'where', 'scope', 'any', 'all', 'not', 'mode')}, ensure_ascii=False, sort_keys=True).encode()).hexdigest()[:6]


def attach(cls, gs, answered=()):
    """「규칙이 있는데 안 지킴」에 낸 글 안이 두 번 넘게 어긴 규칙이면: 쓸 만한 검사가 있으면 글 대신 검사 안으로 바꾸고 숫자를 붙인다.
    answered(예 · 아니오를 이미 받은 안의 새 글 모음)에 같은 초안이 있으면 바꾸지 않는다: 글 안이 「이미 낸 안」으로 묻혀 보고서에 안 보이지 않게."""
    by = {i: g for g in gs if len(g['ids']) >= 2 for i in g['ids']}
    n = 0
    for p in cls.get('proposals') or []:
        if not isinstance(p, dict) or p.get('cause') != '지켜지지않음':
            continue
        g = next((by[i] for i in p.get('ids') or [] if i in by), None)
        if not g:
            continue
        if g.get('spec') and g['spec']['mode'] != '버림' and p.get('action') != '훅으로':
            # 초안 번호까지 글에 넣는다: 새로 만든 초안은 새 안으로 나가, 사용자가 본 것과 켜지는 것이 늘 같게
            new = f'{g["rule"]} → 검사 `{g["spec"]["id"]}`({g["spec"]["where"]}, {g["spec"]["mode"]}, 초안 {digest(g["spec"])}): {g["spec"]["say"]}'
            if new in answered:
                p['check_lines'] = [f'- 이 규칙의 검사 `{g["spec"]["id"]}`(초안 {digest(g["spec"])})는 이미 답을 받음. 그 뒤에도 어겨서 글 안을 냄']
                continue
            p.update(action='훅으로', old='', trim={}, was=p.get('new'), check=g['spec']['id'], check_spec=g['spec'], check_of=f'{g["gid"]} {g["rule"]} {digest(g["spec"])}', new=new)
            n += 1
        if g.get('spec'):
            c, w = g['num'], g['num']['judge']
            p['check_lines'] = [f'- 검사 숫자: 지난 지적 {c["caught"]}/{c["of"]} 을 잡았을 것 · 28일에 {c["hits"]}번 걸림 · 읽어 본 {w["n"]}개 중 잘못 {w["wrong"]}개 · 추천 {g["spec"]["mode"]}. 초안 state/checks/checks.json']
        else:
            p['check_lines'] = [f'- 같은 규칙을 {len(g["ids"])}번 어김. 기계 검사는 못 만듦: {g.get("how")}']
    return n


def switch_on(night, pid):
    """사용자가 예라고 한 검사 안 하나를 훅이 읽는 목록에 넣는다. 밤마다 새로 생기는 초안은 저절로 켜지지 않는다. (끝 코드, 할 말)"""
    try:
        with open(os.path.join(C.STATE, 'nightly', f'{night}.json'), encoding='utf-8') as f:
            ps = ((json.load(f).get('classify') or {}).get('proposals')) or []
    except (OSError, ValueError):
        return 1, f'{night} 밤 기록이 없음'
    p = next((p for p in ps if p.get('pid') == pid), {})
    sp = p.get('check_spec')
    if not isinstance(sp, dict):
        return 1, f'{night} {pid} 는 검사 안이 아님'
    ans = C.last_answers(C.read_jsonl(os.path.join(C.STATE, 'decisions.jsonl')))[0].get(p.get('key')) or {}
    if ans.get('answer') != 'yes' or ans.get('by') != '사용자':
        return 1, f'{night} {pid} 에 사용자 예가 없음: decide.py {night} {pid} yes "사유" --by 사용자 를 먼저'
    bad = valid(sp)
    if bad:
        return 1, f'검사를 쓸 수 없음: {bad}'
    bad, warn = in_hook(sp)
    if bad:
        return 1, f'켜지 않음(훅에서 못 읽음): {bad}'
    on = dt.datetime.now(C.KST).date().isoformat()  # 켠 날: 규칙 효과 장부(ledger.evaluate)가 읽어 그 이튿날부터 센다
    jsave(LIVE, [x for x in jload(LIVE) if x.get('id') != sp['id']] + [{**sp, 'from': [night, pid], 'key': p.get('key'), 'on': on}])
    return 0, f'켬: {sp["id"]}({sp["where"]}, {sp["mode"]}). 효과는 내일부터 집계{warn}'


def in_hook(spec):
    """훅(node)이 이 검사를 읽을 수 있나: (못 읽는 까닭, 덧붙일 말). 파이썬으로만 보면 「켬」이라 하고 실제로는 안 도는 검사가 생긴다."""
    node = shutil.which('node')
    if not node:
        return '', '. 이 컴퓨터에서 node 를 못 찾아 훅이 돌지 않을 수 있음'
    js = os.path.join(C.AGENT_HOME, 'install', 'checks.mjs')
    if not os.path.isfile(js):
        js = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), 'install', 'checks.mjs')
    if not os.path.isfile(js):
        return f'검사를 읽는 파일이 없음({js}). 설치를 다시 해 주세요', ''
    try:
        r = subprocess.run([node, js, '--check'], input=json.dumps(spec), capture_output=True, text=True, encoding='utf-8', timeout=20)
    except (OSError, subprocess.TimeoutExpired) as e:
        return f'node 로 확인 못 함({type(e).__name__})', ''
    return (C.clip((r.stderr or '').strip(), 200) or f'node 끝 코드 {r.returncode}') if r.returncode else '', ''


def drop_live(key, frm):
    """그 안으로 켠 검사를 끈다(예를 아니오로 바꾼 때). 끈 검사 id 들."""
    xs = jload(LIVE)
    out = [x['id'] for x in xs if (key and x.get('key') == key) or x.get('from') == list(frm)]
    if out:
        jsave(LIVE, [x for x in xs if x['id'] not in out])
    return out


def switch_off(cid):
    xs = jload(LIVE)
    jsave(LIVE, [x for x in xs if x.get('id') != cid])
    return (0, f'끔: {cid}') if any(x.get('id') == cid for x in xs) else (1, f'켜 둔 검사에 {cid} 가 없음')


def main():
    C.utf8_or_rerun()
    ap = argparse.ArgumentParser(allow_abbrev=False)
    ap.add_argument('--scout', action='store_true')
    ap.add_argument('--test', default='')
    ap.add_argument('--on', nargs=2, metavar=('밤', 'P번호'), help='사용자가 예라고 한 검사 안을 훅이 읽는 목록에')
    ap.add_argument('--off', metavar='검사id', help='켜 둔 검사 끄기')
    ap.add_argument('--live', action='store_true', help='켜 둔 검사 보기')
    ap.add_argument('--probe', action='store_true', help='안에서 부름: 검사가 멈추지 않는지 자식 프로세스에서')
    ap.add_argument('--days', type=int, default=28)
    ap.add_argument('--drafts', type=int, default=2, help='한 번에 만들 검사 초안 수')
    ap.add_argument('--corpus', default='', help='미리 뽑아 둔 기록 jsonl')
    ap.add_argument('--msgs', default='', help='미리 모아 둔 메시지 jsonl')
    ap.add_argument('--max-weight', type=float, default=1_500_000)
    a = ap.parse_args()

    def log(s):
        print(f'{dt.datetime.now():%H:%M:%S} {s}', flush=True)
    if a.probe:
        d = json.loads(sys.stdin.read())
        c = compiled(d['spec'])
        for x in d['texts']:
            match_text(c, x)
            if c['scope']:
                c['scope'].search(x)
        return
    if a.on or a.off:
        rc, say = switch_on(*a.on) if a.on else switch_off(a.off)
        print(say)
        sys.exit(rc)
    if a.live:
        print('\n'.join(f'- {x["id"]}({x["where"]}, {x["mode"]}): {x["say"]}' for x in jload(LIVE)) or '켜 둔 검사 없음')
        return
    items = [json.loads(l) for l in open(a.corpus, encoding='utf-8')] if a.corpus else None
    if a.test:
        items = items or corpus(a.days, log)
        with open(a.test, encoding='utf-8') as f:
            spec = dashes(json.load(f))
        why = valid(spec)
        num, hits = backtest(spec, items, []) if not why else ({'못 씀': why}, [])
        print(json.dumps({k: v for k, v in num.items() if k != 'caught_ids'}, ensure_ascii=False))
        return
    if not a.scout:
        ap.error('--scout 나 --test 가 필요')
    b = C.Budget(a.max_weight, os.path.join(C.STATE, 'usage.jsonl'), 'checks')
    import ledger as G
    comps = C.read_jsonl(G.COMPLAINTS)
    M = {m['id']: m for m in map(json.loads, open(a.msgs, encoding='utf-8'))} if a.msgs else None
    day = max(x['day'] for x in comps)
    span = [G.day_add(day, -k) for k in range(a.days + 3)]
    _, L = step(day, comps, (lambda ids: M) if M else (lambda ids: G.fetch(ids, span, log)), b, log, a.days, a.drafts, items)
    print('\n'.join(L))
    log(f'가중 {b.used / 1e6:.2f}M')


if __name__ == '__main__':
    main()
