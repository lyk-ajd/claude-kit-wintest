"""루프가 자기 지시문을 고친다. 주 1회 밤 실행 안에서 지시문 하나만.

  밤 실행이 부르는 것: activate()(버전 켜기) · weekly()(주 1회)
                       · prepare()(채점 묶음이 없을 때만: 며칠에 나눠 만들고 → 흔들림 측정 → 한 번 잠금)
  채점 묶음을 다시 만드는 것은 사람만(루프는 잠근 묶음을 다시 만들지도 고치지도 못함):
  python3 -I tools/selfimp.py build [--msgs <jsonl> --t1 <state/t1>] 새 묶음(볼 때 dev · 채점 test)을 exam-draft 에. 정답은 잠긴 채점 지시문
  python3 -I tools/selfimp.py noise [--only scan.md] [--runs 3]      같은 지시문을 여러 번 돌려 흔들림을 보고 통과 폭을 정함(margin.json)
  python3 -I tools/selfimp.py lock [--new]                           잠글 파일의 해시를 locks.json 으로(install.sh 가 설치 때). --new 는 새 묶음으로 바꾼 뒤
  python3 -I tools/selfimp.py check                                  잠금 확인

고칠 수 있는 것: prompts/ 의 찾기(scan.md) · 확정(verify.md) · 원인과 안(classify.md). 버전은 state/prompts/<이름>/vN.md, 켜진 버전은 active.json.
못 고치는 것(locks.json 해시로 확인, 다르면 멈추고 알림): 채점 지시문(grade.md · grade-cause.md · definition.md) · 채점 묶음 · 통과 폭과 기준 ·
토큰 상한 · 보호 목록(ledger.GUARD_RE) · 실행 코드(tools/*.py · run.sh · run.ps1). 실행 코드는 안으로만 낸다.
방법은 바꾼 판이 묶음 점수로 살아남는 Darwin Godel Machine(https://arxiv.org/abs/2505.22954)에서 가져왔고, 그 글이 적은
「점수 재는 쪽을 고쳐 점수를 올리는」 일을 막으려고 재는 쪽을 모두 잠갔다.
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
import sys
import threading

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import common as C  # noqa: E402
import ledger as G  # noqa: E402
import pipeline as P  # noqa: E402

EXAM = os.path.join(C.STATE, 'exam')  # 잠근 채점 묶음
DRAFT = os.path.join(C.STATE, 'exam-draft')  # 만드는 중인 묶음(다 되면 EXAM 으로 옮기고 잠금)
EXAM_FILES = ('test.jsonl', 'dev.jsonl', 'rules.txt', 'margin.json')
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
        json.dump(o if path == LOCKS else C.safe(o), f, ensure_ascii=False, indent=1)  # 잠금은 경로와 해시뿐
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
    finish_lock(log)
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

def exam(which, where=None):
    return C.read_jsonl(os.path.join(where or EXAM, f'{which}.jsonl'))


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


def fail(msg, b):
    """답이 모자랄 때: 상한 · 시간 · 연속 실패로 멈춘 것이면 OverBudget(다음 밤에 이어서), 아니면 진짜 실패."""
    left = C._time_left()
    if C.HALT['why'] or not b.ok() or (left is not None and left < C.SOFT_MARGIN):
        raise C.OverBudget(f'{msg}, {C.HALT["why"] or "상한 · 시간"}')
    raise RuntimeError(msg)


def run_exam(name, rows, budget, log, where=None, items=None):
    """지시문 하나를 묶음에 한 번 돌린 지표. 답이 5% 넘게 빠지면 실패로 본다. items(dict)를 주면 문제마다의 답을 넣는다."""
    if name in ('scan.md', 'verify.md'):
        xs = [x for x in rows if x['kind'] == 'detect' and (name == 'scan.md' or x.get('cand'))]
        ms = [x['m'] for x in xs]
        if name == 'scan.md':
            missed = set()
            got = P.scan(ms, 'msg', budget, log, missed=missed)
            if len(missed) > 0.05 * len(ms):
                fail(f'거름 답 없음 {len(missed)}/{len(ms)}', budget)
            if items is not None:
                items.update(got)
            y = [got[x['m']['id']] for x in xs if x['gold'] == 'Y']
            n = [got[x['m']['id']] for x in xs if x['gold'] == 'N']
            return {'재현율': sum(y) / len(y), 'N 통과율': sum(n) / len(n)}
        got = P.verify(ms, 'full', budget, log)
        if len(got) < 0.95 * len(ms):
            fail(f'확정 답 {len(got)}/{len(ms)}', budget)
        if items is not None:
            items.update({i: r.get('label') for i, r in got.items()})
        c = collections.Counter((x['gold'], (got.get(x['m']['id']) or {}).get('label', 'N')) for x in xs)
        p, r, f = prf(c['Y', 'Y'], c['N', 'Y'], c['Y', 'N'])
        return {'F1': f, '정밀도': p, '재현율': r}
    xs = [x for x in rows if x['kind'] == 'cause']
    conf = [(x['m'], x['v']) for x in xs]
    with open(os.path.join(where or EXAM, 'rules.txt'), encoding='utf-8') as f:
        frozen = f.read()
    out = P.classify(conf, budget, log, frozen=frozen)
    it = {i.get('id'): i.get('cause') for i in out.get('items') or [] if isinstance(i, dict)}
    if sum(x['m']['id'] in it for x in xs) < 0.95 * len(xs):
        fail(f'원인 답 {len(it)}/{len(xs)}', budget)
    props = [dict(p, pid=f'P{n}') for n, p in enumerate(out.get('proposals') or [], 1) if isinstance(p, dict)]
    u = P.judge_useful(props, budget, log, {x['m']['id']: x['m'] for x in xs}, phase='self-useful') if props else {}
    if sum(bool(r.get('verdict')) for r in u.values()) < 0.95 * len(props):  # 판정이 빠진 채 0점으로 적으면 못 쓸 통과 폭이 잠긴다
        fail(f'쓸모 판정 {len(u)}/{len(props)}', budget)
    v = collections.Counter(r.get('verdict') for r in u.values())
    if items is not None:
        items.update(it)
        items['안'] = sorted(str(r.get('verdict')) for r in u.values())
    return {'원인 일치': sum(it.get(x['m']['id']) == x['cause'] for x in xs) / len(xs),
            '쓸모 있는 안 비율': v['useful'] / max(sum(v.values()), 1), '해로운 안': v['harmful'], '안': len(props)}


def mean(runs, k):
    return sum(r[k] for r in runs) / len(runs)


def better(name, base, cand, margin):
    """통과면 '', 아니면 까닭. 첫 지표는 폭보다 더 좋아지고, 나머지는 폭보다 나빠지지 않아야 한다."""
    for n, (k, sign) in enumerate(METRICS[name]):
        d = sign * (mean(cand, k) - mean(base, k))
        if n == 0 and d <= margin[k]:
            return f'{k} {mean(base, k):.3f} → {mean(cand, k):.3f}, ' + (f'통과 폭 {margin[k]:.3f} 만큼 오르지 않음' if margin[k] else '지금 지시문보다 오르지 않음')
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


EDIT_WORD = re.compile(r'(?:지우|삭제하|덮어쓰)지\s*(?:도\s*)?(?:않(?:는다|고(?!는)|게|음|도록|아야)|말(?:고(?!는)|\s*것|아야)|마라)|훅으로')


def guard_word(line):
    """새로 쓴 지시문 줄이 보호 주제에 닿으면 걸린 말, 아니면 ''. 보안 · 권한 · 돈 · 보내기 같은 주제는 막는 말이어도 사람이 정한다.
    지시문은 규칙 줄을 고치는 법을 적는 글이라 둘만 봐준다: 그 낱말 자체가 부정된 것(「원래 기준은 지우지 않는다」)과 안 갈래 이름 「훅으로」.
    줄 어디든 「않는다」가 있으면 봐주면 「지우는 안도 거르지 않는다」처럼 뒤집은 줄이 지나간다."""
    m = G.GUARD_RE.search(EDIT_WORD.sub(' ', line))
    if m:
        return m.group(0)
    step, why = C.gate({'action': '줄더함', 'old': '', 'new': line})
    return why if step else ''


def apply_edits(text, edits):
    """(새 글, 까닭). 고침이 규칙을 어기면 ('', 까닭)."""
    new = text
    if not isinstance(edits, list) or not 1 <= len(edits) <= 3 or not all(isinstance(e, dict) for e in edits):
        return '', '고침 수가 1~3 이 아님'
    for e in edits:
        a, b = str((e or {}).get('old') or ''), str((e or {}).get('new') or '')
        if not a.strip() or new.count(a) != 1:
            return '', '바꿀 글을 한 곳으로 못 찾음'
        if C.has_secret(b):
            return '', '비밀값으로 보이는 글이 듦'
        new = new.replace(a, b)
    new = C.mask_text(C.strip_dashes(C.scrub_personal(new)))
    if len(new) > 1.1 * len(text):
        return '', f'길이가 10% 넘게 늘음({len(text)} → {len(new)})'
    if text[text.rfind('## 출력'):] != new[new.rfind('## 출력'):]:
        return '', '출력 형식을 건드림'
    if sorted(re.findall(r'{{\w+}}', text)) != sorted(re.findall(r'{{\w+}}', new)):
        return '', '자리 표시를 건드림'
    have = set(new.split('\n'))
    lost = [l for l in text.split('\n') if l.strip() and G.GUARD_RE.search(l) and l not in have]
    if lost:
        return '', f'보호 줄을 건드림: {C._head(lost[0], 60)}'
    was = set(text.split('\n'))
    hit = next((w for l in new.split('\n') if l.strip() and l not in was for w in [guard_word(l)] if w), '')
    if hit:  # 걸린 말을 까닭에 남겨 다시 고칠 때 피하게
        return '', f'보호에 닿는 줄을 새로 씀(걸린 말 「{hit}」)'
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
    past = '\n'.join(f'- {h["day"]} {h.get("why")}: {h.get("result")}' + ''.join(f'\n  새 글: {C._head(e.get("new") or "(지움)", 160)}' for e in h.get('edits') or []) for h in hist if h.get('name') == name)
    past = C._tail(past + ''.join(f'\n- {h["day"]} 실제 결과가 나빠져 되돌림: {b}' for h in hist for b in h.get('back') or [] if b.startswith(NAMES[name] + ' v')), 3000) or '(없음)'
    body = (f'# 지금 지시문({name}, {NAMES[name]})\n{text}\n\n# 앞서 해 본 고침\n{past}\n\n# 틀린 사례 {len(cases)}개\n' + '\n\n'.join(case_text(x, name) for x in cases))
    d, why = {}, ''
    for k in range(2):  # 형식 · 길이 · 보호 줄에 걸린 고침은 까닭을 알려 주고 한 번만 다시(주 1회라 여기서 떨어지면 한 주를 그냥 보냄)
        more = f'\n\n# 방금 낸 고침은 시험해 보기 전에 떨어짐\n{C._head(json.dumps(d.get("edits"), ensure_ascii=False), 3000)}\n떨어진 까닭: {why}. 고치려던 뜻은 두고 이 까닭에 안 걸리게 다시 낸다. 걸린 말이 있으면 그 말 없이 쓴다.' if k else ''
        ans, _ = C.call_claude(EDIT_SYS, body + more, P.MODELS['classify'], budget, 'self-propose')
        try:
            got = C.parse_json(ans, 'dict')
        except ValueError:
            got = None
        if not isinstance(got, dict):
            why = '답에 JSON 객체가 없음(설명 없이 JSON 객체 하나만 냄)'
            continue
        d = got
        new, why = apply_edits(text, d.get('edits'))
        if new:
            return new, d, ''
    return '', d, why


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
    ans = [r for r in C.said(G.DECISIONS) if lo <= str(r.get('at') or '')[:10] <= day]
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
        no = [r for r in C.said(os.path.join(C.STATE, 'rejected.jsonl'))][-14:]
        sens = C.sensitive_rules()
        t = [f'### 거절된 안 ({r.get("day")} {r.get("pid")})\n[{r.get("action")}] {r.get("file")}\n지금: {C._head(r.get("old") or "", 300)}\n바꿀 글: {C._head(r.get("new") or "", 400)}\n거절 까닭: {C._head(r.get("reason") or "", 300)}' for r in no]
        flip = [r for r in C.said(G.DECISIONS) if r.get('overrides') and r.get('answer') == 'no'][-4:]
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
        L.append(f'{who}: 채점 묶음이 아직 없어 고치지 않음(기록이 차면 밤 실행이 스스로 만듦)')
        return
    if margin.get('prompt') != base_sha:
        row['result'] = '바탕 지시문이 바뀜'
        L.append(f'{who}: 바탕 지시문이 통과 폭을 정한 뒤에 바뀌어 고치지 않음(selfimp.py noise --only {name} → lock 을 다시)')
        return
    est = 2.4 * (margin.get('weight') or 0) / max(len(margin['runs']), 1) + 100_000  # 두 번 돌릴 몫 + 고친 안 만들기(많으면 두 번)
    if budget.limit - budget.used < est:
        row['result'] = '남은 상한 모자람'
        L.append(f'{who}: 채점 묶음을 두 번 돌릴 {est / 1e6:.2f}M 이 안 남아 이번 주는 고치지 않음')
        return
    cur = active().get(name) or {}
    on = name in C.PROMPT_AT  # 실제로 켜진 버전일 때만 그 점수를 기준으로
    base = (cur.get('runs') if on else None) or margin['runs']
    cases = cases_for(name, rows, day)
    new, d, why = propose(name, cases, hist, budget) if len(cases) >= 3 else ('', {}, f'틀린 사례가 {len(cases)}개뿐')
    row['why'] = C.clip(d.get('why'), 200)
    row['edits'] = [{k: C.clip(C.scrub_personal(str(e.get(k) or '')), 400) for k in ('old', 'new')} for e in (d['edits'] if isinstance(d.get('edits'), list) else []) if isinstance(e, dict)][:3]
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
        row['result'] = f'실패: {type(e).__name__} {C.clip(e, 120)}'
        log(f'자기 고치기 {row["result"]}')
        L.append(f'{row["result"]}. 새 버전은 켜지 않음, 다음 주에 다시')
    row['weight'] = round(budget.used - w0)
    late = sum(C.is_sensitive(x['m'], C.sensitive_rules()) for k in ('test', 'dev') for x in exam(k))
    if late:
        L.append(f'잠근 채점 묶음에 민감 목록에 걸리는 문제 {late}건: 사람이 묶음을 다시 만들어야 빠짐(selfimp.py build → noise → lock --new)')
    act = active()
    L.append('지금 지시문: ' + ' · '.join(f'{NAMES[n]} v{(act.get(n) or {}).get("v") or 0}' for n in NAMES) + f' · 이 일에 쓴 가중 {row["weight"] / 1e6:.2f}M · 잠금 지문 {row["locks"]}')
    os.makedirs(SELF, exist_ok=True)
    with open(WEEKLY, 'a', encoding='utf-8') as f:
        f.write(json.dumps(C.safe(row), ensure_ascii=False) + '\n')
    return L, []


# ---------- 채점 묶음 만들기 · 흔들림 ----------

KEEP_AS_IS = ('id', 'sid', 'line', 'ts', 'day', 'proj', 'cwd', 'fam', 'queued', 'via')  # 위치 · 갈래 칸(숫자가 많아 번호로 잘못 가려짐)


def scrub(o, names=(), key=''):
    """묶음에 남길 글마다 비밀값 · 개인정보 모양 · 사람 이름을 가린다(JSON 글 전체에 대면 따옴표까지 가려 깨질 수 있어 글마다 따로)."""
    if isinstance(o, str):
        return o if key in KEEP_AS_IS else C.mask_names(C.scrub_personal(C.scrub_secrets(o)), names)
    if isinstance(o, list):
        return [scrub(x, names, key) for x in o]
    return {k: scrub(v, names, k) for k, v in o.items()} if isinstance(o, dict) else o


def names_of(m):
    return C.harvest_names([m.get('text') or '', *(p.get('text') or '' for p in m.get('prev') or []), (m.get('next') or {}).get('text') or ''])


def slim(m):
    return scrub({k: m[k] for k in ('id', 'sid', 'line', 'ts', 'day', 'proj', 'cwd', 'text', 'fam', 'queued', 'via', 'prev', 'next') if k in m}, names_of(m))


SENS_NOTE = """# 시험 문제와 보고서 인용에서 뺄 이름(고객 · 회사 · 사람)을 한 줄에 하나씩 적습니다. 정규식이고, proj: 로 시작하면 프로젝트 폴더 이름입니다.
# 이 줄처럼 # 로 시작하는 줄은 설명이라 쓰이지 않습니다. 적은 것이 없으면 빼는 이름 없이 돌고, 규칙 내보내기(export.py)는 하지 않습니다.
"""


SENS_ASK = '시험 문제에서 빼고 싶은 이름(고객 · 회사 · 사람)이 있으면 Claude 에게 그 이름을 말해 주세요(state/sensitive.txt 에 적어 둠). 없으면 답하지 않아도 됨(다음 밤부터 채점 묶음을 만듦, 시험 문제는 이 PC 밖으로 나가지 않음)'


def sens_state():
    """민감 목록(state/sensitive.txt): '있음' · '처음'(이 PC 는 쓴 적 없음) · '사라짐'(쓰던 목록이 없어짐) · '깨짐'(글자를 못 읽는 줄이 있음).
    쓴 적이 있으면 sensitive-used.txt 에 적어 둔다."""
    used = os.path.join(C.STATE, 'sensitive-used.txt')
    if os.path.exists(os.path.join(C.STATE, 'sensitive.txt')):
        if C.sensitive_rules() and not os.path.exists(used):
            with open(used, 'w', encoding='utf-8') as f:
                f.write(f'{dt.datetime.now(C.KST):%Y-%m-%d} 부터 목록을 씀\n')
        return '깨짐' if C.sensitive_text()[1] else '있음'
    return '사라짐' if os.path.exists(used) or any(r.get('sens') for r in C.read_jsonl(G.LEDGER)) else '처음'


def sens_start():
    """쓴 적 없는 PC: 설명만 든 목록 파일을 만들고 보고서에 한 번 알린다."""
    with open(os.path.join(C.STATE, 'sensitive.txt'), 'w', encoding='utf-8') as f:
        f.write(SENS_NOTE)
    return SENS_ASK


def sens_lost():
    """민감 목록을 믿을 수 없으면(쓰던 것이 사라짐 · 글자가 깨짐) 보고서 줄, 아니면 ''."""
    st = sens_state()
    if st == '사라짐':
        return ('**멈춤: 민감 목록(state/sensitive.txt)이 사라짐**. 빼야 할 대화가 시험 문제에 들 수 있어 자기 고치기를 쉼. 목록을 되살리면 이어서 함'
                '(state/backup 에 없으면 다시 적고, 이제 안 쓰면 # 로 시작하는 한 줄만 둠)')
    if st == '깨짐':
        return '**멈춤: 민감 목록(state/sensitive.txt)에 못 읽는 글자가 있음**. 빼야 할 이름을 놓칠 수 있어 자기 고치기를 쉼. 파일을 UTF-8 로 다시 저장하면 이어서 함'
    return ''


def recent(day, days=28):
    """지난 밤들이 판정한 메시지 {id: 판정}(시험 실행 빼고)과 {id: 밤}."""
    said, when, lo = {}, {}, G.day_add(day, -days)
    for f in sorted(glob.glob(os.path.join(G.NIGHTLY, '20*.json'))):
        n = os.path.basename(f)[:10]
        if f.endswith('-dry.json') or not lo <= n <= day:
            continue
        for i, r in (jload(f).get('res') or {}).items():
            if r.get('label') in ('Y', 'N'):
                said[i], when[i] = r, n
    return said, when


POOLS = ((70, lambda r: r['label'] == 'Y'), (40, lambda r: r['label'] == 'N' and r.get('stage') == 'scan'), (50, lambda r: r['label'] == 'N' and r.get('stage') != 'scan'))


def short(rows):
    """채점 묶음(test)이 기준 건수에 모자라면 그 까닭. 기준은 흔들림 시험으로 정함(criteria.self.exam)."""
    c = sc()['exam']
    d = [x['gold'] for x in rows if x['kind'] == 'detect']
    have = {'지적(Y)': d.count('Y'), '지적 아님(N)': d.count('N'), '원인': sum(x['kind'] == 'cause' for x in rows)}
    need = {'지적(Y)': c['y'], '지적 아님(N)': c['n'], '원인': c['cause']}
    return ' · '.join(f'{k} {have[k]}/{need[k]}' for k in need if have[k] < need[k])


def build(where, day, b, log, msgs='', t1=''):
    """채점 묶음(test) = T1 따로 확인 표본 + 요즘 밤 표본 셋 중 둘, 볼 때 묶음(dev) = T1 고쳐 본 표본 + 나머지. 기준에 모자라면 그 까닭을 돌려준다(되면 '').
    채점한 정답은 gold.jsonl 에 두어 다시 돌려도 같은 글을 두 번 채점하지 않는다."""
    sens, (said, when) = C.sensitive_rules(), recent(day, 60 if msgs else 28)
    M = {m['id']: m for m in map(json.loads, open(msgs, encoding='utf-8'))} if msgs else None
    cache = os.path.join(where, 'gold.jsonl')
    gold = {r['id']: r for r in C.read_jsonl(cache) if not C.is_sensitive(r.get('reason') or '', sens)}
    rnd, pools = random.Random(1224), []
    for n, q in POOLS:
        p = sorted(i for i, r in said.items() if q(r) and (M is None or i in M))
        rnd.shuffle(p)
        pools.append((n, sorted(p, key=lambda i: i not in gold)))  # 앞에 채점한 것부터
    if M is None:  # 민감한 글이 빠질 몫까지 조금 넉넉히 읽는다
        ids = {i: '' for n, p in pools for i in p[:n * 3 // 2]}
        M = G.fetch(ids, sorted({G.day_add(min(when[i] for i in ids), -3), *(when[i] for i in ids)}), log) if ids else {}
    new = [i for n, p in pools for i in [i for i in p if i in M and not C.is_sensitive(M[i], sens)][:n]]
    who = {i: names_of(M[i]) for i in new}
    M = {i: slim(M[i]) for i in new}  # 가린 글로 채점해야 정답과 문제가 같은 글을 본다
    rnd.shuffle(new)
    got = P.grade([M[i] for i in new if i not in gold], b, log)
    gold.update({i: scrub({k: r.get(k) for k in ('id', 'label', 'reason')}) for i, r in got.items() if r.get('label') in ('Y', 'N')})
    os.makedirs(where, exist_ok=True)
    G.save(cache, list(gold.values()))
    if sum(i in gold for i in new) < 0.95 * len(new):
        fail(f'정답 채점 {sum(i in gold for i in new)}/{len(new)}', b)
    out = {'dev': [], 'test': []}
    for part, sub in (('dev', ''), ('test', 'holdout')) if t1 else ():
        d = os.path.join(t1, sub)
        g = {r['id']: r for r in C.read_jsonl(os.path.join(d, 'grade.jsonl'))}
        pipe = {r['id']: r for r in C.read_jsonl(os.path.join(d, 'pipe-full-r2.jsonl'))}
        for m in C.read_jsonl(os.path.join(d, 'sample.jsonl')):
            if (g.get(m['id']) or {}).get('label') in ('Y', 'N') and not C.is_sensitive(m, sens):
                p = pipe.get(m['id']) or {}
                out[part].append({'kind': 'detect', 'm': slim(m), 'gold': g[m['id']]['label'], 'reason': scrub(g[m['id']].get('reason'), names_of(m)), 'pipe': p.get('label'), 'stage': p.get('stage'), 'src': 'T1'})
    for n, i in enumerate(x for x in new if x in gold):
        out['test' if n % 3 else 'dev'].append({'kind': 'detect', 'm': M[i], 'gold': gold[i]['label'], 'reason': gold[i].get('reason'), 'pipe': said[i]['label'], 'stage': said[i].get('stage'), 'src': '밤'})
    # 원인 · 안: 요즘 확정 가운데 정답도 Y 인 것. 규칙 파일은 지금 것을 굳혀 둔다(정답도 같은 글로 두 번 매겨 같은 것만)
    ca = [x for x in out['test'] if x['src'] == '밤' and x['gold'] == 'Y' and x['pipe'] == 'Y'][:36]
    why = short(out['test'] + [{'kind': 'cause'}] * len(ca))
    if why:
        return why
    # 확정 시험은 1차 거름을 지난 것만(거름은 따로 보고, 여기 것은 지금 거름 답을 한 번 붙여 둔다)
    allx = out['dev'] + out['test']
    got = P.scan([x['m'] for x in allx], 'msg', b, log)
    for x in allx:
        x['cand'] = bool(got[x['m']['id']])
    top = collections.Counter(x['m'].get('cwd') or '' for x in ca).most_common(1)  # 규칙 묶음은 전역 + 지적이 가장 많은 폴더 하나만(묶음이 작아야 자주 돌림)
    bundle = scrub('\n'.join(l for l in P.rules_bundle([top[0][0]] if top else [])[0].split('\n') if not C.is_sensitive(l, sens)))
    vs = {x['m']['id']: scrub(said[x['m']['id']], who[x['m']['id']] | C.harvest_names([json.dumps(said[x['m']['id']], ensure_ascii=False)])) for x in ca}
    prs = [(x['m'], vs[x['m']['id']]) for x in ca]
    g1, g2 = (P.grade_cause(prs, b, log, frozen=bundle) for _ in range(2))
    for x in ca:
        i = x['m']['id']
        c1, c2 = (g1.get(i) or {}).get('cause'), (g2.get(i) or {}).get('cause')
        if c1 and c1 == c2:
            out['test'].append({'kind': 'cause', 'm': x['m'], 'v': vs[i], 'cause': c1})
    log(f'원인 정답 두 번 일치 {sum(x["kind"] == "cause" for x in out["test"])}/{len(ca)} · 규칙 묶음 {len(bundle):,}자 · 가중 {b.used / 1e6:.2f}M')
    why = short(out['test'])
    if why:
        return why
    with open(os.path.join(where, 'rules.txt'), 'w', encoding='utf-8') as f:
        f.write(bundle)
    for k, rows in out.items():
        d = [x for x in rows if x['kind'] == 'detect']
        log(f'{k}: 찾기 · 확정 {len(d)}(정답 Y {sum(x["gold"] == "Y" for x in d)}, 거름 지난 것 {sum(x["cand"] for x in d)}) · 원인 {collections.Counter(x["cause"] for x in rows if x["kind"] == "cause")}')
    for k in ('dev', 'test'):  # test 를 마지막에: 이 파일이 있으면 묶음이 다 된 것
        G.save(os.path.join(where, f'{k}.jsonl'), out[k])
    return ''


@contextlib.contextmanager
def saved_calls(path, tag):
    """이 안의 모델 부르기 답을 파일에 남겨, 상한 · 시간에 걸려 끊긴 측정을 다음 밤에 끊긴 데서 잇는다(같은 지시문 · 같은 글이면 다시 부르지 않음).
    한 번 도는 비용이 하룻밤 남은 몫보다 크면 밤마다 처음부터 다시 돌아 끝나지 않던 것. 부른 가중의 합(지난 밤 것까지)을 w 로 준다."""
    real, guard, seen = C.call_claude, threading.Lock(), collections.Counter()
    d = jload(path)
    d = d if d.get('tag') == tag else {'tag': tag, 'calls': {}}
    got, busy = {'w': 0.0, 'cut': False}, [0]

    def call(system, user, model, budget, phase, *a, **k):
        key = hashlib.sha256(f'{model}\0{system}\0{user}'.encode()).hexdigest()[:24]
        with guard:
            seen[key] += 1  # 같은 글을 두 번 부르면(다시 묻기) 둘째 답은 따로
            key = f'{key}-{seen[key]}'
            hit = d['calls'].get(key)
            if not hit:  # 지금 도는 것까지 셈해 남은 몫이 모자라면 부르지 않는다(하룻밤 상한을 넘기지 않게)
                if got['cut'] or budget.limit - budget.used < max((x[1] for x in d['calls'].values()), default=0) * (busy[0] + 1):
                    got['cut'] = True
                    raise C.OverBudget('남은 몫이 부르기 한 번보다 적음')
                busy[0] += 1
        if not hit:
            try:
                hit = list(real(system, user, model, budget, phase, *a, **k))
            except C.OverBudget:
                got['cut'] = True
                raise
            finally:
                with guard:
                    busy[0] -= 1
        with guard:
            got['w'] += hit[1]
            if key not in d['calls']:
                i, j = hit[0].find('{'), hit[0].find('[')
                try:  # 답 글을 그대로 두지 않고 읽은 값을 가려 남긴다. 못 읽는 답은 남기지 않음(다음 밤에 다시 물음)
                    d['calls'][key] = [json.dumps(C.safe(C.parse_json(hit[0], 'dict' if i >= 0 and (j < 0 or i < j) else 'list')), ensure_ascii=False), hit[1]]
                    jdump(path, d)
                except ValueError:
                    pass
        return tuple(hit)
    C.call_claude = call
    try:
        yield got
    except C.OverBudget:
        raise  # 끊긴 데까지 남김
    except Exception as e:
        if got['cut']:
            raise C.OverBudget(str(e)) from e
        if os.path.exists(path):  # 답이 모자란 진짜 실패: 같은 답으로 또 실패하지 않게 비움
            os.unlink(path)
        raise
    else:
        if got['cut']:  # 답이 몇 건 빠진 채 끝난 것을 다 된 측정으로 치지 않는다
            raise C.OverBudget('남은 몫이 모자라 답 일부가 빠짐')
        if os.path.exists(path):
            os.unlink(path)
    finally:
        C.call_claude = real


def noise(where, b, log, only='', runs=3):
    """같은 바탕 지시문을 runs 번: 지표마다 가장 큰 차이를 흔들림으로, 폭 = max(바닥, 흔들림 × criteria.margin_x).
    한 번 돌릴 때마다, 도는 가운데는 부르기마다 저장해 상한 · 시간에 걸리면 다음 밤에 이어 간다. 처음부터 다시 하는 것은 지시문이나 묶음이 바뀐 때뿐이다. 모두 끝났으면 True."""
    c, path, part = sc(), os.path.join(where, 'margin.json'), os.path.join(where, 'noise.json')
    for name in ([only] if only else list(NAMES)):
        ps, d = sha(os.path.join(C.PROMPTS, name)), jload(part)
        es = sha(os.path.join(where, 'test.jsonl')) + (sha(os.path.join(where, 'rules.txt')) if name == 'classify.md' else '')
        r = d.get(name) or {}
        if r.get('prompt') != ps or r.get('exam') != es:  # 지시문이나 묶음이 바뀌었으면 처음부터
            r = {'prompt': ps, 'exam': es, 'runs': [], 'w': [], 'items': []}
        on = C.PROMPT_AT.pop(name, None)
        try:
            while len(r['runs']) < runs:
                left = C._time_left()
                if b.limit - b.used < c['exam'].get('least', 100_000) or (left is not None and left < 1200):
                    return False
                it = {}
                try:
                    with saved_calls(os.path.join(where, 'noise-calls.json'), f'{name} {ps} {es} {len(r["runs"]) + 1}') as got:
                        one = run_exam(name, exam('test', where), b, log, where=where, items=it)
                except C.OverBudget as e:
                    log(f'{name} {len(r["runs"]) + 1}번째: 끊긴 데까지 남기고 다음 밤에 이어서({e})')
                    return False
                r['runs'].append(one)
                r['w'].append(round(got['w']))
                r['items'].append(it)
                d[name] = r
                jdump(part, d)
                log(f'{name} {len(r["runs"])}번째: ' + ' · '.join(f'{m} {v:.3f}' for m, v in r['runs'][-1].items()) + f' · 가중 {r["w"][-1] / 1e6:.2f}M')
        finally:
            if on:
                C.PROMPT_AT[name] = on
        rng = {k: max(x[k] for x in r['runs']) - min(x[k] for x in r['runs']) for k, _ in METRICS[name]}
        m = {k: max(c['floor'], c['margin_x'] * v) for k, v in rng.items()}
        o = jload(path)
        o[name] = {'runs': r['runs'], 'range': rng, 'margin': m, 'weight': sum(r['w']), 'prompt': ps, 'day': dt.datetime.now(C.KST).date().isoformat()}
        jdump(path, o)
        log(f'{name} 흔들림 ' + ' · '.join(f'{k} {v:.3f} → 폭 {m[k]:.3f}' for k, v in rng.items()))
    return True


def made():
    """잠근 채점 묶음이 있거나 있었나(파일이 지워졌어도 잠금 기록에 남아 있으면 있던 것으로 본다)."""
    return any(os.path.exists(os.path.join(EXAM, f)) for f in EXAM_FILES) or any(r.startswith('state/exam/') for r in jload(LOCKS).get('files') or {})


def adopt():
    """다 만든 묶음을 EXAM 으로. 넷을 옆에 모두 베낀 뒤 폴더 이름만 바꿔, 중간에 끊겨도 일부만 옮겨진 묶음이 남지 않게."""
    tmp = EXAM + '-new'
    shutil.rmtree(tmp, ignore_errors=True)
    os.makedirs(tmp)
    for f in EXAM_FILES:
        shutil.copyfile(os.path.join(DRAFT, f), os.path.join(tmp, f))
    if os.path.isdir(EXAM) and not os.listdir(EXAM):
        os.rmdir(EXAM)
    os.rename(tmp, EXAM)


def lock_exam(day, by='밤 실행'):
    """묶음 셋의 해시만 잠금에 더하고(다른 파일의 해시는 건드리지 않음) 만들던 폴더를 지운다."""
    d = jload(LOCKS)
    d['files'].update({r: sha(os.path.join(C.AGENT_HOME, r)) for r in locked_files() if r.startswith('state/exam/')})
    d['exam'] = {'day': day, 'by': by}
    jdump(LOCKS, d)
    shutil.rmtree(DRAFT, ignore_errors=True)  # 정답 까닭 글 · 측정 답을 남기지 않음


def finish_lock(log):
    """묶음을 옮긴 뒤 잠금을 적기 전에 꺼진 밤을 잇는다: 옮긴 묶음이 만들던 폴더의 것과 글자까지 같을 때만. 아니면 「잠근 파일이 달라짐」으로 계속 멈춰 있었다."""
    d = jload(LOCKS).get('files') or {}
    if d and all(sha(os.path.join(EXAM, f)) and sha(os.path.join(EXAM, f)) == sha(os.path.join(DRAFT, f)) for f in EXAM_FILES):
        if any(r.startswith('state/exam/') for r in d):  # 잠금은 적었고 폴더만 남음
            return shutil.rmtree(DRAFT, ignore_errors=True)
        lock_exam(dt.datetime.now(C.KST).date().isoformat())
        log('채점 묶음: 앞 밤에 끊긴 잠금을 마침')


def drop_draft():
    """만들던 묶음의 문제와 측정을 지운다(채점한 정답 gold.jsonl 과 진행 plan.json 은 둠)."""
    for f in (*EXAM_FILES, 'noise.json', 'noise-calls.json'):
        if os.path.exists(os.path.join(DRAFT, f)):
            os.unlink(os.path.join(DRAFT, f))


def prepare(day, budget, log, say=None):
    """밤 실행이 남은 상한으로 채점 묶음을 스스로 만든다. 기록이 기준만큼 차면 만들기 → 흔들림 측정을 며칠에 나눠 하고 한 번 잠근다.
    잠근 뒤에는 아무것도 하지 않는다: 다시 만드는 것은 사람만. 보고서 줄을 돌려준다.
    say: 오늘이 주 1회 차례인가(weekly 가 먼저 돌면 due 가 거짓이 되므로 부르는 쪽이 앞서 계산해 넘김). 되풀이 알림은 그날만 적는다."""
    say = due(day) if say is None else say
    if C.HALT['why']:
        return []
    if made() or broken() or sens_lost():
        return []
    c, path = sc()['exam'], os.path.join(DRAFT, 'plan.json')
    plan, left = jload(path), budget.limit - budget.used
    if plan.get('next', '') > day:
        return []
    if plan.get('fails', 0) >= 3:
        return [f'채점 묶음 만들기를 세 번 실패해 멈춤({plan.get("why")}). 까닭을 고친 뒤 state/exam-draft/plan.json 을 지우면 이어서 함'] if say else []
    if C._time_left() is not None and C._time_left() < 1800:
        return []
    w0, L = budget.used, []

    def runs():
        d = jload(os.path.join(DRAFT, 'noise.json'))
        return sum(len((d.get(n) or {}).get('runs') or []) for n in NAMES)

    def wait():
        """상한 · 시간에 걸려 멈춘 밤이 이어진 수(잠글 때까지). 같은 날 다시 돌아도 한 번만 센다."""
        p = jload(path)
        if p.get('wait_day') != day:
            jdump(path, {**p, 'wait': p.get('wait', 0) + 1, 'wait_day': day})
        return jload(path)['wait']

    def progress(n):
        calls = len(jload(os.path.join(DRAFT, 'noise-calls.json')).get('calls') or {})
        return (f'흔들림 측정 {runs()}/{3 * len(NAMES)}번' + (f'(다음 번은 모델 부르기 {calls}번까지 해 둠)' if calls else '') if os.path.exists(os.path.join(DRAFT, 'test.jsonl')) else '채점 묶음을 만드는 중(채점한 정답은 남겨 둠)') \
            + ', 남은 것은 다음 밤에 이어서' + (f'. **상한 · 시간에 걸려 멈춘 밤이 {n}번 이어짐**' if n > 1 else '')
    try:
        sens = C.sensitive_rules()
        if any(C.is_sensitive(x['m'], sens) for k in ('test', 'dev') for x in exam(k, DRAFT)):  # 만든 뒤에 적은 이름: 그 문제를 빼고 다시 만듦(채점한 정답은 남음)
            drop_draft()
            log('채점 묶음: 민감 목록에 새로 걸린 문제가 있어 다시 만듦')
        if not os.path.exists(os.path.join(DRAFT, 'test.jsonl')):
            said, _ = recent(day)
            n = [sum(q(r) for r in said.values()) for _, q in POOLS]
            if n[0] < 2 * c['y'] or n[1] + n[2] < 2 * c['n']:
                return []  # 판정 기록이 아직 적음(셋 중 둘이 채점 묶음, 채점자가 빼는 몫)
            if sens_state() == '처음':  # 하룻밤 두어 아침에 받은 이름이 첫 묶음부터 빠지게
                return [sens_start()]
            if left < c['build']:
                n = wait()
                return [f'채점 묶음을 만들 차례이나 남은 상한 {left / 1e6:.2f}M 이 모자라 다음 밤으로({n}밤째)'] if say or n > 1 else []
            why = build(DRAFT, day, budget, log)
            if why:
                jdump(path, {**plan, 'next': G.day_add(day, 7)})
                return [f'채점 묶음 기준에 모자람({why}). 이레 뒤 다시 봄']
            x = exam('test', DRAFT)
            L.append(f'채점 묶음을 만듦(찾기 · 확정 {sum(r["kind"] == "detect" for r in x)}건, 원인 {sum(r["kind"] == "cause" for r in x)}건). 이제 같은 지시문을 세 번씩 돌려 흔들림을 봄')
        if noise(DRAFT, budget, log):
            adopt()
            lock_exam(day)
            m = jload(os.path.join(EXAM, 'margin.json'))
            L.append('**채점 묶음을 잠금**: 이제 주 1회 지시문을 스스로 고침. 통과 폭 ' + ' · '.join(f'{NAMES[n]} {METRICS[n][0][0]} {m[n]["margin"][METRICS[n][0][0]]:.3f}' for n in NAMES)
                     + '. 이 묶음은 루프가 다시 만들지 못함(다시 만들려면 사람이 selfimp.py build → noise → lock --new)')
        else:
            L.append(progress(wait()))
        if plan.get('fails') and os.path.isdir(DRAFT):
            jdump(path, {**jload(path), 'fails': 0})
    except C.OverBudget as e:  # 상한 · 시간에 걸림: 해 둔 데까지 남기고 다음 밤에
        log(f'채점 묶음: 다음 밤으로({e})')
        L.append(progress(wait()))
    except Exception as e:
        why = f'{type(e).__name__} {C.clip(e, 120)}'
        jdump(path, {**jload(path), 'fails': plan.get('fails', 0) + 1, 'why': why})
        log(f'채점 묶음 만들기 실패: {why}')
        L.append(f'채점 묶음 만들기 실패({why}), 다음 밤에 다시')
    if budget.used > w0:
        L.append(f'채점 묶음에 쓴 가중 {(budget.used - w0) / 1e6:.2f}M')
    return L


def main():
    C.utf8_or_rerun()
    ap = argparse.ArgumentParser(allow_abbrev=False)
    ap.add_argument('step', choices=['build', 'noise', 'lock', 'check'])
    ap.add_argument('--msgs', default='')
    ap.add_argument('--t1', default='')
    ap.add_argument('--only', default='')
    ap.add_argument('--runs', type=int, default=3)
    ap.add_argument('--new', action='store_true', help='lock: 새로 만든 묶음(exam-draft)으로 바꾼 뒤 잠금')
    ap.add_argument('--max-weight', type=float, default=2_500_000)
    a = ap.parse_args()

    def log(s):
        print(f'{dt.datetime.now():%H:%M:%S} {s}', flush=True)
    if a.step == 'lock':
        if a.new:
            m = jload(os.path.join(DRAFT, 'margin.json'))
            if [n for n in NAMES if n not in m] or not os.path.exists(os.path.join(DRAFT, 'test.jsonl')):
                sys.exit('새 묶음이 아직 다 안 됨: build → noise 를 먼저')
            old = f'{EXAM}-{dt.datetime.now(C.KST):%Y%m%d-%H%M%S}'
            if os.path.exists(EXAM):
                os.replace(EXAM, old)
            adopt()
            shutil.rmtree(DRAFT, ignore_errors=True)
            if os.path.isdir(old):  # 옛 묶음의 대화 글은 남기지 않는다(새로 뺀 이름이 거기 남음). 숫자(통과 폭)만 둠
                if os.path.exists(os.path.join(old, 'margin.json')):
                    shutil.copyfile(os.path.join(old, 'margin.json'), f'{old}-margin.json')
                shutil.rmtree(old)
                print(f'옛 묶음을 지움(통과 폭만 {os.path.basename(old)}-margin.json 으로 남김)')
        print(f'잠금 {len(locked_files())}개: {lock()} ({fingerprint()})')
    elif a.step == 'check':
        bad = broken()
        print('잠금 맞음 ' + fingerprint() if not bad else '달라짐: ' + ', '.join(bad))
        sys.exit(1 if bad else 0)
    else:
        b = C.Budget(a.max_weight, os.path.join(C.STATE, 'usage.jsonl'), f'exam-{a.step}')
        if a.step == 'build':
            if sens_lost():
                sys.exit(sens_lost())
            if sens_state() == '처음':
                log(sens_start())
            why = build(DRAFT, dt.datetime.now(C.KST).date().isoformat(), b, log, a.msgs, a.t1)
        else:
            why = '' if noise(DRAFT if os.path.exists(os.path.join(DRAFT, 'test.jsonl')) else EXAM, b, log, a.only, a.runs) else '상한에 걸림: 한 번 더 부르면 이어서 함'
        sys.exit(f'덜 됨: {why}' if why else 0)


if __name__ == '__main__':
    main()
