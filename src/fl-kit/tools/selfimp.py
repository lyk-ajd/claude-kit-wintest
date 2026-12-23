"""루프가 자기 지시문을 고친다. 주 1회 밤 실행 안에서 지시문 하나만.

  밤 실행이 부르는 것: activate()(버전 켜기) · weekly()(주 1회)
  사람 · 만드는 세션이 부르는 것(루프는 부르지 않음):
  python3 -I tools/selfimp.py build --msgs <jsonl> --t1 <state/t1>   시험 문제 묶음(볼 때 dev · 채점 test) 만들기: 정답은 잠긴 채점 지시문
  python3 -I tools/selfimp.py noise [--only scan.md] [--runs 3]      같은 지시문을 여러 번 돌려 흔들림을 재고 통과 폭을 정함(exam/margin.json)
  python3 -I tools/selfimp.py lock                                   잠글 파일의 해시를 locks.json 으로(install.sh 가 설치 때)
  python3 -I tools/selfimp.py check                                  잠금 확인

고칠 수 있는 것: prompts/ 의 찾기(scan.md) · 확정(verify.md) · 원인과 안(classify.md). 버전은 state/prompts/<이름>/vN.md, 켜진 버전은 active.json.
못 고치는 것(locks.json 해시로 확인, 다르면 멈추고 알림): 채점 지시문(grade.md · grade-cause.md · definition.md) · 채점 묶음 · 통과 폭과 기준 ·
토큰 상한 · 보호 목록(ledger.GUARD_RE) · 실행 코드(tools/*.py · run.sh · run.ps1). 실행 코드는 안으로만 낸다.
방법은 바꾼 판이 묶음 점수로 살아남는 Darwin Godel Machine(https://arxiv.org/abs/2505.22954)에서 가져왔고, 그 글이 적은
「점수 재는 쪽을 고쳐 점수를 올리는」 일을 막으려고 재는 쪽을 모두 잠갔다.
"""
import argparse
import collections
import datetime as dt
import glob
import hashlib
import json
import os
import random
import re
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import common as C  # noqa: E402
import ledger as G  # noqa: E402
import pipeline as P  # noqa: E402

EXAM = os.path.join(C.STATE, 'exam')
SELF = os.path.join(C.STATE, 'self')
VERS = os.path.join(C.STATE, 'prompts')
ACTIVE = os.path.join(VERS, 'active.json')
LOCKS = os.path.join(C.AGENT_HOME, 'locks.json')
WEEKLY = os.path.join(SELF, 'weekly.jsonl')
NAMES = {'scan.md': '찾기', 'verify.md': '확정', 'classify.md': '원인 · 안'}
# 지표: (이름, 클수록 좋은가). 첫 지표가 올라야 바꾸고, 나머지는 폭보다 떨어지지 않아야 한다
METRICS = {'scan.md': (('재현율', 1), ('N 통과율', -1)),
           'verify.md': (('F1', 1), ('정밀도', 1), ('재현율', 1)),
           'classify.md': (('원인 일치', 1), ('쓸모 있는 안 비율', 1), ('해로운 안', -1))}


def sc():
    return C.criteria()['self']


def sha(path):
    try:
        with open(path, 'rb') as f:
            return hashlib.sha256(f.read()).hexdigest()
    except OSError:
        return ''


def jload(path, d=None):
    try:
        with open(path, encoding='utf-8') as f:
            return json.load(f)
    except (OSError, ValueError):
        return {} if d is None else d


def jdump(path, o):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path + '.tmp', 'w', encoding='utf-8') as f:
        json.dump(o, f, ensure_ascii=False, indent=1)
    os.replace(path + '.tmp', path)


# ---------- 잠금 ----------

def locked_files():
    h = C.AGENT_HOME
    rel = [os.path.relpath(p, h) for p in sorted(glob.glob(os.path.join(h, 'tools', '*.py')) + glob.glob(os.path.join(h, 'prompts', '*.md')))]
    rel += [f for f in ('run.sh', 'run.ps1', 'config/criteria.json') if os.path.exists(os.path.join(h, f))]
    rel += [f'state/exam/{f}' for f in ('test.jsonl', 'rules.txt', 'margin.json') if os.path.exists(os.path.join(EXAM, f))]
    return [r.replace(os.sep, '/') for r in rel]


def lock():
    jdump(LOCKS, {'at': dt.datetime.now(C.KST).isoformat(timespec='seconds'), 'files': {r: sha(os.path.join(C.AGENT_HOME, r)) for r in locked_files()}})
    return LOCKS


def broken():
    """잠근 것과 달라진 파일 이름들. 잠금 파일이 없으면 ['locks.json 없음']."""
    d = jload(LOCKS).get('files') or {}
    if not d:
        return ['locks.json 없음']
    return sorted({r for r, h in d.items() if sha(os.path.join(C.AGENT_HOME, r)) != h} | {r for r in locked_files() if r not in d})


def fingerprint():
    return sha(LOCKS)[:8]


# ---------- 버전 ----------

def active():
    return jload(ACTIVE)


def ver_path(name, v):
    return os.path.join(VERS, name, f'v{v}.md') if v else os.path.join(C.PROMPTS, name)


def activate(log):
    """밤 실행 앞: 잠금이 맞을 때만 고친 버전을 켠다. 바탕 지시문이 새로 설치됐으면 옛 버전은 쓰지 않는다. 어긋난 파일 이름을 돌려준다."""
    C.PROMPT_AT.clear()
    bad = broken()
    if bad:
        log(f'자기 고치기 멈춤: 잠근 파일이 달라짐({", ".join(bad[:5])}). 바탕 지시문으로 돎')
        return bad
    for name, a in active().items():
        p = ver_path(name, a.get('v') or 0)
        if not a.get('v'):
            continue
        if name not in NAMES or a.get('base') != sha(os.path.join(C.PROMPTS, name)) or sha(p) != a.get('sha'):
            log(f'{name} v{a.get("v")} 끔: 바탕 지시문이 바뀌었거나 버전 파일이 달라짐')
            continue
        C.PROMPT_AT[name] = p
    if C.PROMPT_AT:
        log('켠 지시문 버전: ' + ' · '.join(f'{n} v{active()[n]["v"]}' for n in C.PROMPT_AT))
    return []


def prompt_text(name):
    return C.load_prompt(name)


# ---------- 채점 묶음 돌리기 ----------

def exam(which):
    return C.read_jsonl(os.path.join(EXAM, f'{which}.jsonl'))


def with_prompt(name, text, fn):
    """name 지시문을 text 로 바꿔 fn 을 돌린다(끝나면 되돌림)."""
    old = C.PROMPT_AT.get(name)
    tmp = os.path.join(SELF, f'try-{os.getpid()}-{name}')
    os.makedirs(SELF, exist_ok=True)
    with open(tmp, 'w', encoding='utf-8') as f:
        f.write(text)
    C.PROMPT_AT[name] = tmp
    try:
        return fn()
    finally:
        C.PROMPT_AT.pop(name, None)
        if old:
            C.PROMPT_AT[name] = old
        os.unlink(tmp)


def prf(tp, fp, fn):
    p, r = tp / (tp + fp) if tp + fp else 0.0, tp / (tp + fn) if tp + fn else 0.0
    return p, r, 2 * p * r / (p + r) if p + r else 0.0


def run_exam(name, rows, budget, log):
    """지시문 하나를 묶음에 한 번 돌린 지표. 답이 5% 넘게 빠지면 실패로 본다."""
    if name in ('scan.md', 'verify.md'):
        xs = [x for x in rows if x['kind'] == 'detect' and (name == 'scan.md' or x.get('cand'))]
        ms = [x['m'] for x in xs]
        if name == 'scan.md':
            missed = set()
            got = P.scan(ms, 'msg', budget, log, missed=missed)
            if len(missed) > 0.05 * len(ms):
                raise RuntimeError(f'거름 답 없음 {len(missed)}/{len(ms)}')
            y = [got[x['m']['id']] for x in xs if x['gold'] == 'Y']
            n = [got[x['m']['id']] for x in xs if x['gold'] == 'N']
            return {'재현율': sum(y) / len(y), 'N 통과율': sum(n) / len(n)}
        got = P.verify(ms, 'full', budget, log)
        if len(got) < 0.95 * len(ms):
            raise RuntimeError(f'확정 답 {len(got)}/{len(ms)}')
        c = collections.Counter((x['gold'], (got.get(x['m']['id']) or {}).get('label', 'N')) for x in xs)
        p, r, f = prf(c['Y', 'Y'], c['N', 'Y'], c['Y', 'N'])
        return {'F1': f, '정밀도': p, '재현율': r}
    xs = [x for x in rows if x['kind'] == 'cause']
    conf = [(x['m'], x['v']) for x in xs]
    with open(os.path.join(EXAM, 'rules.txt'), encoding='utf-8') as f:
        frozen = f.read()
    out = P.classify(conf, budget, log, frozen=frozen)
    it = {i.get('id'): i.get('cause') for i in out.get('items') or [] if isinstance(i, dict)}
    if sum(x['m']['id'] in it for x in xs) < 0.95 * len(xs):
        raise RuntimeError(f'원인 답 {len(it)}/{len(xs)}')
    props = [dict(p, pid=f'P{n}') for n, p in enumerate(out.get('proposals') or [], 1) if isinstance(p, dict)]
    u = P.judge_useful(props, budget, log, {x['m']['id']: x['m'] for x in xs}, phase='self-useful') if props else {}
    v = collections.Counter(r.get('verdict') for r in u.values())
    return {'원인 일치': sum(it.get(x['m']['id']) == x['cause'] for x in xs) / len(xs),
            '쓸모 있는 안 비율': v['useful'] / max(sum(v.values()), 1), '해로운 안': v['harmful'], '안': len(props)}


def mean(runs, k):
    return sum(r[k] for r in runs) / len(runs)


def better(name, base, cand, margin):
    """통과면 '', 아니면 까닭. 첫 지표는 폭보다 더 좋아지고, 나머지는 폭보다 나빠지지 않아야 한다."""
    for n, (k, sign) in enumerate(METRICS[name]):
        d = sign * (mean(cand, k) - mean(base, k))
        if n == 0 and d <= margin[k]:
            return f'{k} {mean(base, k):.3f} → {mean(cand, k):.3f}, 폭 {margin[k]:.3f} 을 못 넘음'
        if n and d < -margin[k]:
            return f'{k} {mean(base, k):.3f} → {mean(cand, k):.3f}, 폭 {margin[k]:.3f} 보다 나빠짐'
    return ''


# ---------- 고친 지시문 만들기 ----------

EDIT_SYS = """너는 판정 지시문을 다듬는 사람이다. 지금 지시문과, 그 지시문이 틀린 사례들(정답 포함)과, 앞서 해 본 고침의 결과를 본다. 사례들에서 되풀이되는 까닭 하나를 골라, 그 까닭을 없애는 가장 작은 고침을 낸다.
- 사례의 낱말 · 제품 · 문서 이름을 지시문에 옮기지 않는다. 다음에 다른 주제로 와도 맞는 말로 쓴다.
- 고침은 1~3곳. 이미 있는 줄을 고치거나 빼는 것을 먼저 하고, 더하면 같은 양만큼 줄일 곳을 찾는다. 전체 길이는 지금보다 10% 넘게 늘지 않는다.
- 출력 형식(## 출력 아래)과 {{ }} 자리 표시, 보안 · 권한 · 비밀값 · 돈 · 남에게 보내는 메시지 · 되돌릴 수 없는 일에 닿는 줄은 건드리지 않는다.
- 한쪽(놓침)만 줄이려다 다른 쪽(헛짚음)이 늘면 떨어진다. 둘 다 본다.
- 앞서 떨어진 고침과 같은 것은 내지 않는다.
출력은 설명 없이 JSON 객체 하나만:
{"why": "<되풀이되는 까닭 한 줄>", "edits": [{"old": "<지금 지시문에 있는 글 그대로(한 번만 나오는 만큼 길게)>", "new": "<바꿀 글>"}]}"""


def apply_edits(text, edits):
    """(새 글, 까닭). 고침이 규칙을 어기면 ('', 까닭)."""
    new = text
    if not isinstance(edits, list) or not 1 <= len(edits) <= 3:
        return '', '고침 수가 1~3 이 아님'
    for e in edits:
        a, b = str((e or {}).get('old') or ''), str((e or {}).get('new') or '')
        if not a.strip() or new.count(a) != 1:
            return '', '바꿀 글을 한 곳으로 못 찾음'
        new = new.replace(a, b)
    new = C.mask_text(C.strip_dashes(new))
    if len(new) > 1.1 * len(text):
        return '', f'길이가 10% 넘게 늘음({len(text)} → {len(new)})'
    if text[text.rfind('## 출력'):] != new[new.rfind('## 출력'):]:
        return '', '출력 형식을 건드림'
    if sorted(re.findall(r'{{\w+}}', text)) != sorted(re.findall(r'{{\w+}}', new)):
        return '', '자리 표시를 건드림'
    have = set(new.split('\n'))
    lost = [l for l in text.split('\n') if l.strip() and G.GUARD_RE.search(l) and l not in have]
    if lost:
        return '', f'보호 줄을 건드림: {lost[0][:60]}'
    if any(G.GUARD_RE.search(l) for l in new.split('\n') if l.strip() and l not in set(text.split('\n'))):
        return '', '보호에 닿는 줄을 새로 씀'
    if C.is_sensitive(new, C.sensitive_rules()) and not C.is_sensitive(text, C.sensitive_rules()):
        return '', '민감한 글이 듦'
    return (new, '') if new != text else ('', '바뀐 것 없음')


def case_text(x, name):
    m = x['m']
    if name == 'classify.md':
        return x['text']
    head = f'정답 {x["gold"]} · 우리 판정 {x["said"]}' + (f' · 정답 까닭: {x["reason"]}' if x.get('reason') else '')
    return f'### {head}\n{C._head(C.render_context(m, "msg" if name == "scan.md" else "full"), 1800)}'


def propose(name, cases, hist, budget):
    text = prompt_text(name)
    past = '\n'.join(f'- {h["day"]} {h.get("why")}: {h.get("result")}' for h in hist if h.get('name') == name)
    past = (past + ''.join(f'\n- {h["day"]} 실제 결과가 나빠져 되돌림: {b}' for h in hist for b in h.get('back') or [] if b.startswith(NAMES[name] + ' v')))[-3000:] or '(없음)'
    body = (f'# 지금 지시문({name}, {NAMES[name]})\n{text}\n\n# 앞서 해 본 고침\n{past}\n\n# 틀린 사례 {len(cases)}개\n' + '\n\n'.join(case_text(x, name) for x in cases))
    ans, _ = C.call_claude(EDIT_SYS, body, P.MODELS['classify'], budget, 'self-propose')
    d = C.parse_json(ans, 'dict')
    if not isinstance(d, dict):
        return '', {'why': ''}, '답 형식이 이상함'
    new, why = apply_edits(text, d.get('edits'))
    return new, d, why


# ---------- 주 1회 ----------

def sample_week(day, msgs_of, budget, log):
    """지난 이레 밤 실행이 판정한 메시지에서 Y · N 을 뽑아 잠긴 채점 지시문으로 다시 본다: 실제로 놓친 것과 잘못 잡은 것."""
    c = sc()
    lo = G.day_add(day, -7)
    said = {}
    for f in sorted(glob.glob(os.path.join(G.NIGHTLY, '*.json'))):
        n = os.path.basename(f)[:10]
        if lo <= n < day and not f.endswith('-dry.json'):
            for i, r in (jload(f).get('res') or {}).items():
                if r.get('label') in ('Y', 'N'):
                    said[i] = r
    rnd = random.Random(day)
    ys = sorted(i for i, r in said.items() if r['label'] == 'Y')
    ns = sorted(i for i, r in said.items() if r['label'] == 'N')
    ids = rnd.sample(ys, min(c['sample'], len(ys))) + rnd.sample(ns, min(c['sample'], len(ns)))
    sens = C.sensitive_rules()
    M = {i: m for i, m in msgs_of({i: '' for i in ids}, [G.day_add(lo, k) for k in range(-2, 8)]).items() if not C.is_sensitive(m, sens)}
    if not M:
        return None, []
    gold = P.grade(list(M.values()), budget, log)
    rows = [{'m': M[i], 'gold': gold[i]['label'], 'said': said[i]['label'], 'stage': said[i].get('stage'), 'reason': gold[i].get('reason'), 'sure': gold[i].get('sure')}
            for i in M if (gold.get(i) or {}).get('label') in ('Y', 'N')]
    k = collections.Counter((r['said'], r['gold']) for r in rows)
    yn, nn = k['Y', 'Y'] + k['Y', 'N'], k['N', 'Y'] + k['N', 'N']
    real = {'Y 본 것': yn, '잘못 잡음': k['Y', 'N'], 'N 본 것': nn, '놓침': k['N', 'Y'],
            '거름에서 놓침': sum(r['said'] == 'N' and r['gold'] == 'Y' and r['stage'] == 'scan' for r in rows)}
    ans = [r for r in C.read_jsonl(G.DECISIONS) if lo <= str(r.get('at') or '')[:10] <= day]
    real.update({'안 답': len(ans), '안 아니오': sum(r.get('answer') == 'no' for r in ans)})
    return real, rows


def bad_rate(real, name):
    """지시문마다 실제 틀림: (틀린 수, 본 수)"""
    if name == 'scan.md':
        return real['거름에서 놓침'], real['N 본 것']
    if name == 'verify.md':
        return real['잘못 잡음'] + real['놓침'] - real['거름에서 놓침'], real['Y 본 것'] + real['N 본 것'] - real['거름에서 놓침']
    return real['안 아니오'], real['안 답']


def worse(before, after, p):
    """실제 틀림이 앞 주들보다 늘었나(조건부 이항, 장부 판정과 같은 셈)."""
    (k0, n0), (k1, n1) = before, after
    if not n0 or not n1 or k1 / n1 <= k0 / n0:
        return False
    return 1 - (G.binom_le(k1 - 1, k0 + k1, n1 / (n0 + n1)) if k1 else 0) <= p


def rollback(day, real, hist, log):
    """지난주에 바꾼 지시문의 실제 결과가 바꾸기 앞 주들보다 나빠졌으면 앞 버전으로."""
    out, act = [], active()
    for name, a in list(act.items()):
        if not a.get('v') or a.get('kept'):
            continue
        pre = [h['real'] for h in hist if h.get('real') and h['day'] <= a['day']]
        post = [h['real'] for h in hist if h.get('real') and h['day'] > a['day']] + [real]
        tot = lambda rs: tuple(map(sum, zip(*[bad_rate(r, name) for r in rs]))) if rs else (0, 0)  # noqa: E731
        if worse(tot(pre), tot(post), sc()['rollback_p']):
            p, q = tot(pre), tot(post)
            base = sha(os.path.join(C.PROMPTS, name))
            back = (a.get('prev') or 0) if a.get('base') == base else 0  # 앞 버전이 옛 바탕에서 나온 것이면 바탕으로
            act[name] = {'v': back, 'prev': 0, 'day': day, 'base': base, 'sha': sha(ver_path(name, back)), 'kept': True, 'runs': (a.get('prev_runs') or []) if back else []}
            out.append(f'{NAMES[name]} v{a["v"]} → v{back} 되돌림: 실제 틀림 {p[0]}/{p[1]} → {q[0]}/{q[1]}')
        elif len(post) >= 3:
            a['kept'] = True  # 세 주 지켜봐 나빠지지 않음
    if out:
        jdump(ACTIVE, act)
        for name, a in act.items():  # 이 실행 안에서도 바로 앞 버전으로(안 그러면 되돌린 글에서 고친 안을 또 만듦)
            if a.get('day') == day and a.get('kept'):
                C.PROMPT_AT.pop(name, None)
                if a.get('v'):
                    C.PROMPT_AT[name] = ver_path(name, a['v'])
        for o in out:
            log(o)
    return out


def pick(real, hist, rows, skip=()):
    """고칠 지시문 하나: 실제 틀림 비율이 가장 큰 것. 지난 두 번 내리 고른 것과 오늘 되돌린 것(skip)은 쉰다."""
    last = [h.get('name') for h in hist if h.get('name')][-2:]
    order = sorted([n for n in NAMES if n not in skip] or list(NAMES), key=lambda n: -(bad_rate(real, n)[0] / max(bad_rate(real, n)[1], 1)))
    order = [n for n in order if bad_rate(real, n)[0]] or order
    return next((n for n in order if last != [n, n]), order[0])


def cases_for(name, rows, day):
    """고칠 때 볼 사례: 이번 주에 틀린 것 + 볼 때 묶음(dev)에서 틀린 것. 채점 묶음(test)은 쓰지 않는다."""
    if name == 'classify.md':
        no = [r for r in C.read_jsonl(os.path.join(C.STATE, 'rejected.jsonl'))][-14:]
        sens = C.sensitive_rules()
        t = [f'### 거절된 안 ({r.get("day")} {r.get("pid")})\n[{r.get("action")}] {r.get("file")}\n지금: {C._head(r.get("old") or "", 300)}\n바꿀 글: {C._head(r.get("new") or "", 400)}\n거절 까닭: {C._head(r.get("reason") or "", 300)}' for r in no]
        flip = [r for r in C.read_jsonl(G.DECISIONS) if r.get('overrides') and r.get('answer') == 'no'][-4:]
        t += [f'### 예였다가 되돌린 안 ({r["day"]} {r["pid"]})\n{r.get("file")}\n되돌린 까닭: {C._head(r.get("reason") or "", 300)}' for r in flip]
        return [{'m': None, 'text': C.mask_text(x)} for x in t if not C.is_sensitive(x, sens)]
    stage = (lambda r: r['stage'] == 'scan') if name == 'scan.md' else (lambda r: r['stage'] != 'scan')
    bad = [r for r in rows if r['gold'] != r['said'] and stage(r)]
    dev = [dict(x, said=x['pipe'], reason=x.get('reason')) for x in exam('dev') if x['kind'] == 'detect' and x.get('pipe') and x['pipe'] != x['gold'] and stage(x)]
    random.Random(day).shuffle(dev)
    return (bad + dev)[:14]


def due(day):
    """이번 밤에 주 1회 일을 할 차례인가: 정한 요일이고 엿새 안에 안 했거나, 앞 차례를 놓쳤을 때."""
    last = [h['day'] for h in C.read_jsonl(WEEKLY)]
    if not last:
        return True
    gap = (dt.date.fromisoformat(day) - dt.date.fromisoformat(max(last))).days
    return gap >= 7 or (gap >= 4 and '월화수목금토일'[dt.date.fromisoformat(day).weekday()] == sc()['weekday'])


def try_edit(name, real, rows, hist, day, budget, log, row, L):
    """지시문 하나를 고친 안을 만들어 채점 묶음에서 견주고, 통과면 새 버전으로. row · L 에 결과를 적는다."""
    margin, base_sha = jload(os.path.join(EXAM, 'margin.json')).get(name), sha(os.path.join(C.PROMPTS, name))
    who = NAMES[name]
    if not margin:
        row['result'] = '통과 폭 없음'
        L.append(f'{who}: 통과 폭이 없어 고치지 않음(selfimp.py build → noise → lock)')
        return
    if margin.get('prompt') != base_sha:
        row['result'] = '바탕 지시문이 바뀜'
        L.append(f'{who}: 바탕 지시문이 통과 폭을 잰 뒤에 바뀌어 고치지 않음(selfimp.py noise --only {name} → lock 을 다시)')
        return
    est = 2.4 * (margin.get('weight') or 0) / max(len(margin['runs']), 1) + 60_000  # 두 번 돌릴 몫 + 고친 안 만들기
    if budget.limit - budget.used < est:
        row['result'] = '남은 상한 모자람'
        L.append(f'{who}: 채점 묶음을 두 번 돌릴 {est / 1e6:.2f}M 이 안 남아 이번 주는 고치지 않음')
        return
    cur = active().get(name) or {}
    on = name in C.PROMPT_AT  # 실제로 켜진 버전일 때만 그 점수를 기준으로
    base = (cur.get('runs') if on else None) or margin['runs']
    cases = cases_for(name, rows, day)
    new, d, why = propose(name, cases, hist, budget) if len(cases) >= 3 else ('', {}, f'틀린 사례가 {len(cases)}개뿐')
    row['why'] = C.mask_text(C.strip_dashes(str(d.get('why') or '')))[:200]
    if new:
        zero = {**margin['margin'], METRICS[name][0][0]: 0}  # 첫 번에는 으뜸 항목만 폭 0 으로, 나머지는 정한 폭 그대로
        run = lambda: with_prompt(name, new, lambda: run_exam(name, exam('test'), budget, log))  # noqa: E731
        runs = [run()]
        why = better(name, base, runs, zero)
        if not why:  # 한 번 돌려 이미 못하면 두 번째는 아낌
            runs.append(run())
            why = better(name, base, runs, margin['margin'])
        k = METRICS[name][0][0]
        row.update(runs=runs, score=[round(mean(base, k), 3), round(mean(runs, k), 3), round(margin['margin'][k], 3)])
        log(f'{who} 고친 안: ' + ' · '.join(f'{m} {mean(base, m):.3f} → {mean(runs, m):.3f}(폭 {margin["margin"][m]:.3f})' for m, _ in METRICS[name]))
    if not new or why:
        row['result'] = f'안 바꿈: {why}'
        L.append(f'{who} 지시문을 고쳐 봤으나 안 바꿈: {why}' + (f' (고친 까닭: {row["why"]})' if row.get('why') else ''))
        return
    v = 1 + max([int(re.search(r'v(\d+)\.md$', f).group(1)) for f in glob.glob(os.path.join(VERS, name, 'v*.md'))], default=0)
    os.makedirs(os.path.join(VERS, name), exist_ok=True)
    with open(ver_path(name, v), 'w', encoding='utf-8') as f:
        f.write(new)
    act = active()
    act[name] = {'v': v, 'prev': cur.get('v') if on else 0, 'day': day, 'base': base_sha, 'sha': sha(ver_path(name, v)), 'runs': runs, 'prev_runs': (cur.get('runs') or []) if on else []}
    jdump(ACTIVE, act)
    row['result'] = f'통과 → v{v}'
    L.append(f'**{who} 지시문을 v{v} 로 바꿈**(다음 밤부터): {row["why"]}. {k} {row["score"][0]} → {row["score"][1]}(폭 {row["score"][2]})')
    L += [f'바꾼 곳: 「{C._head(e["old"], 160)}」 → 「{C._head(e["new"], 200)}」' for e in d['edits']]


def weekly(day, budget, log):
    """주 1회: 잠금 확인 → 실제 표본 채점 → 되돌릴 것 → 지시문 하나 고친 안 → 채점 묶음에서 견줌 → 통과면 새 버전. 보고서 줄을 돌려준다.
    중간에 실패하거나 상한에 걸려도 한 줄을 남기고 다음 주로 넘긴다(밤마다 되풀이해 남은 상한을 다 쓰지 않게)."""
    hist, w0 = C.read_jsonl(WEEKLY), budget.used
    bad = broken()
    if bad:
        return [f'**멈춤: 잠근 파일이 달라짐**({", ".join(bad[:6])}). 자기 고치기를 하지 않고 바탕 지시문으로 돎. 설치로 바꾼 것이면 install.sh 를 다시 돌려 잠금을 새로 만들 것'], bad
    L, row = [], {'day': day, 'real': None, 'locks': fingerprint()}
    try:
        real, rows = sample_week(day, lambda ids, days: G.fetch(ids, days, log), budget, log)
        if not real:
            return ['지난 이레 판정 기록이 없어 쉼(다음 밤에 다시 봄)'], []
        row['real'] = real
        L.append(f'실제 표본(잠긴 채점자가 다시 봄): Y 로 잡은 {real["Y 본 것"]}건 중 잘못 잡음 {real["잘못 잡음"]}, N 으로 넘긴 {real["N 본 것"]}건 중 놓침 {real["놓침"]}'
                 f'(1차 거름에서 {real["거름에서 놓침"]}) · 이레 동안 안 답 {real["안 답"]}개 중 아니오 {real["안 아니오"]}')
        back = rollback(day, real, hist, log)
        if back:
            row['back'] = back
            L += back
        row['name'] = pick(real, hist, rows, [n for n in NAMES if any(b.startswith(NAMES[n] + ' v') for b in back)])
        try_edit(row['name'], real, rows, hist, day, budget, log, row, L)
    except Exception as e:
        row['result'] = f'실패: {type(e).__name__} {C._head(str(e), 120)}'
        log(f'자기 고치기 {row["result"]}')
        L.append(f'{row["result"]}. 새 버전은 켜지 않음, 다음 주에 다시')
    row['weight'] = round(budget.used - w0)
    act = active()
    L.append('지금 지시문: ' + ' · '.join(f'{NAMES[n]} v{(act.get(n) or {}).get("v") or 0}' for n in NAMES) + f' · 이 일에 쓴 가중 {row["weight"] / 1e6:.2f}M · 잠금 지문 {row["locks"]}')
    os.makedirs(SELF, exist_ok=True)
    with open(WEEKLY, 'a', encoding='utf-8') as f:
        f.write(json.dumps(C.strip_dashes(row), ensure_ascii=False) + '\n')
    return L, []


# ---------- 문제 묶음 만들기 · 흔들림(사람 · 만드는 세션만) ----------

def slim(m):
    def scrub(o):  # 글마다 따로 가린다(JSON 글 전체에 대면 따옴표까지 가려 깨질 수 있음)
        return C.scrub_secrets(o) if isinstance(o, str) else [scrub(x) for x in o] if isinstance(o, list) else {k: scrub(v) for k, v in o.items()} if isinstance(o, dict) else o
    return scrub({k: m[k] for k in ('id', 'sid', 'line', 'ts', 'day', 'proj', 'cwd', 'text', 'fam', 'queued', 'via', 'prev', 'next') if k in m})


def build(a, log):
    """채점 묶음(test) = T1 따로 확인 표본 + 요즘 밤 표본 절반, 볼 때 묶음(dev) = T1 고쳐 본 표본 + 나머지 절반."""
    b = C.Budget(a.max_weight, os.path.join(C.STATE, 'usage.jsonl'), 'exam-build')
    sens = C.sensitive_rules()
    if not os.path.exists(os.path.join(C.STATE, 'sensitive.txt')):
        sys.exit('state/sensitive.txt 가 없음: 시험 문제에 담지 않을 이름(고객 · 회사 등)을 한 줄에 하나씩 적고, 없으면 「# 없음」 한 줄만 적은 뒤 다시')
    said = {}
    if a.msgs:
        M = {m['id']: m for m in map(json.loads, open(a.msgs, encoding='utf-8'))}
    else:  # 지난 28일 밤 기록에서 다시 읽음(키트로 깐 PC: T1 표본 없이 제 기록만으로)
        lo = G.day_add(dt.datetime.now(C.KST).date().isoformat(), -28)
        seen = {i: d for i, d in G.night_records()[0].items() if d >= lo}
        M = G.fetch({i: '' for i in seen}, sorted({G.day_add(min(seen.values()), -3), *seen.values()}), log) if seen else {}
    for f in sorted(glob.glob(os.path.join(G.NIGHTLY, '20*.json'))):
        if f.endswith('-dry.json'):
            continue
        d = jload(f)
        for i, r in (d.get('res') or {}).items():
            if r.get('label') in ('Y', 'N') and i in M and not C.is_sensitive(M[i], sens):
                said[i] = r
    rnd = random.Random(1224)
    ys, sn, vn = [sorted(i for i, r in said.items() if q(r)) for q in (lambda r: r['label'] == 'Y', lambda r: r['label'] == 'N' and r.get('stage') == 'scan', lambda r: r['label'] == 'N' and r.get('stage') != 'scan')]
    new = [*rnd.sample(ys, min(70, len(ys))), *rnd.sample(sn, min(40, len(sn))), *rnd.sample(vn, min(50, len(vn)))]
    rnd.shuffle(new)
    gold = P.grade([M[i] for i in new], b, log)
    out = {'dev': [], 'test': []}
    for part, sub in (('dev', ''), ('test', 'holdout')) if a.t1 else ():
        d = os.path.join(a.t1, sub)
        g = {r['id']: r for r in C.read_jsonl(os.path.join(d, 'grade.jsonl'))}
        pipe = {r['id']: r for r in C.read_jsonl(os.path.join(d, 'pipe-full-r2.jsonl'))}
        for m in C.read_jsonl(os.path.join(d, 'sample.jsonl')):
            if (g.get(m['id']) or {}).get('label') in ('Y', 'N') and not C.is_sensitive(m, sens):
                p = pipe.get(m['id']) or {}
                out[part].append({'kind': 'detect', 'm': slim(m), 'gold': g[m['id']]['label'], 'reason': g[m['id']].get('reason'), 'pipe': p.get('label'), 'stage': p.get('stage'), 'src': 'T1'})
    for n, i in enumerate(x for x in new if (gold.get(x) or {}).get('label') in ('Y', 'N')):
        out['test' if n % 3 else 'dev'].append({'kind': 'detect', 'm': slim(M[i]), 'gold': gold[i]['label'], 'reason': gold[i].get('reason'), 'pipe': said[i]['label'], 'stage': said[i].get('stage'), 'src': '밤'})
    # 확정 시험은 1차 거름을 지난 것만(거름은 따로 재고, 여기 것은 지금 거름 답을 한 번 붙여 둔다)
    allx = out['dev'] + out['test']
    got = P.scan([x['m'] for x in allx], 'msg', b, log)
    for x in allx:
        x['cand'] = bool(got[x['m']['id']])
    # 원인 · 안: 요즘 확정 가운데 정답도 Y 인 것. 규칙 파일은 지금 것을 굳혀 둔다(정답도 같은 글로 두 번 매겨 같은 것만)
    ca = [x for x in out['test'] if x['src'] == '밤' and x['gold'] == 'Y' and x['pipe'] == 'Y'][:36]
    top = collections.Counter(x['m'].get('cwd') or '' for x in ca).most_common(1)  # 규칙 묶음은 전역 + 지적이 가장 많은 폴더 하나만(묶음이 작아야 자주 돌림)
    bundle, _ = P.rules_bundle([top[0][0]] if top else [])
    os.makedirs(EXAM, exist_ok=True)
    with open(os.path.join(EXAM, 'rules.txt'), 'w', encoding='utf-8') as f:
        f.write(C.scrub_secrets(bundle))
    prs = [(x['m'], said[x['m']['id']]) for x in ca]
    g1, g2 = (P.grade_cause(prs, b, log, frozen=bundle) for _ in range(2))
    for x in ca:
        i = x['m']['id']
        c1, c2 = (g1.get(i) or {}).get('cause'), (g2.get(i) or {}).get('cause')
        if c1 and c1 == c2:
            out['test'].append({'kind': 'cause', 'm': x['m'], 'v': said[i], 'cause': c1})
    for k, rows in out.items():
        G.save(os.path.join(EXAM, f'{k}.jsonl'), rows)
        d = [x for x in rows if x['kind'] == 'detect']
        log(f'{k}: 찾기 · 확정 {len(d)}(정답 Y {sum(x["gold"] == "Y" for x in d)}, 거름 지난 것 {sum(x["cand"] for x in d)}) · 원인 {collections.Counter(x["cause"] for x in rows if x["kind"] == "cause")}')
    log(f'원인 정답 두 번 일치 {sum(x["kind"] == "cause" for x in out["test"])}/{len(ca)} · 규칙 묶음 {len(bundle):,}자 · 가중 {b.used / 1e6:.2f}M')


def noise(a, log):
    """같은 지시문을 runs 번: 지표마다 가장 큰 차이를 흔들림으로, 폭 = max(바닥, 흔들림 × criteria.margin_x)."""
    c, path = sc(), os.path.join(EXAM, 'margin.json')
    for name in ([a.only] if a.only else list(NAMES)):
        b = C.Budget(a.max_weight, os.path.join(C.STATE, 'usage.jsonl'), 'exam-noise')
        runs = []
        for k in range(a.runs):
            runs.append(run_exam(name, exam('test'), b, log))
            log(f'{name} {k + 1}번째: ' + ' · '.join(f'{m} {v:.3f}' for m, v in runs[-1].items()) + f' · 가중 {b.used / 1e6:.2f}M')
        rng = {k: max(r[k] for r in runs) - min(r[k] for r in runs) for k, _ in METRICS[name]}
        m = {k: max(c['floor'], c['margin_x'] * v) for k, v in rng.items()}
        d = jload(path)  # 이름마다 따로 돌려도 앞 결과를 지우지 않게 쓰기 직전에 읽음
        d[name] = {'runs': runs, 'range': rng, 'margin': m, 'weight': round(b.used), 'prompt': sha(os.path.join(C.PROMPTS, name)), 'day': dt.datetime.now(C.KST).date().isoformat()}
        jdump(path, d)
        log(f'{name} 흔들림 ' + ' · '.join(f'{k} {v:.3f} → 폭 {m[k]:.3f}' for k, v in rng.items()))


def main():
    C.utf8_or_rerun()
    ap = argparse.ArgumentParser(allow_abbrev=False)
    ap.add_argument('step', choices=['build', 'noise', 'lock', 'check'])
    ap.add_argument('--msgs', default='')
    ap.add_argument('--t1', default='')
    ap.add_argument('--only', default='')
    ap.add_argument('--runs', type=int, default=3)
    ap.add_argument('--max-weight', type=float, default=2_500_000)
    a = ap.parse_args()

    def log(s):
        print(f'{dt.datetime.now():%H:%M:%S} {s}', flush=True)
    if a.step == 'lock':
        print(f'잠금 {len(locked_files())}개: {lock()} ({fingerprint()})')
    elif a.step == 'check':
        bad = broken()
        print('잠금 맞음 ' + fingerprint() if not bad else '달라짐: ' + ', '.join(bad))
        sys.exit(1 if bad else 0)
    else:
        {'build': build, 'noise': noise}[a.step](a, log)


if __name__ == '__main__':
    main()
