"""규칙 효과 장부: 예로 받아 반영한 안마다 막으려던 지적이 뒤에 다시 나왔는지 센다.

  python3 -I tools/ledger.py --backfill [--replay <폴더>] [--max-weight N]   지난 밤 기록으로 장부 · 지적 · 노출을 거슬러 채움
  python3 -I tools/ledger.py --live 2026-12-13 P1 2026-12-14                  훅 안을 실제로 등록한 날 적기(그 이튿날부터 집계)
  python3 -I tools/ledger.py --report                                        지금 장부 판정을 화면에(모델 호출 없음)

밤 실행(nightly.py)은 night_step() 만 부른다. 규칙 파일은 읽기만 한다.

상태 파일(state/, git 밖):
  ledger.jsonl      규칙 한 줄에 하나: 번호(seq) · 반영 날짜 · 파일 · 지금 자리(글로 찾음) · 막으려던 지적(target) · 쓰일 상황(when) · 보호(guard)
                    거절한 안도 group=control 로 같이 센다(규칙을 안 넣었을 때 저절로 얼마나 줄어 보이는지 견줄 것)
  complaints.jsonl  확정된 지적 한 줄에 하나: 짧은 설명과 같은 지적으로 판정된 규칙 번호(same)
  exposure.jsonl    본 사용자 메시지 한 줄에 하나: 그 차례에 쓰일 상황이던 규칙 번호(k). u 는 어느 번호까지 봤는지. 줄 수가 「사용자 글 100개당」의 분모
"""
import argparse
import collections
import datetime as dt
import difflib
import glob
import json
import math
import os
import re
import sys
import time
from concurrent.futures import ThreadPoolExecutor

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import common as C  # noqa: E402
import pipeline as P  # noqa: E402

LEDGER = os.path.join(C.STATE, 'ledger.jsonl')
COMPLAINTS = os.path.join(C.STATE, 'complaints.jsonl')
EXPOSURE = os.path.join(C.STATE, 'exposure.jsonl')
DECISIONS = os.path.join(C.STATE, 'decisions.jsonl')
NIGHTLY = os.path.join(C.STATE, 'nightly')
RECUR_BATCH = 12  # 지적 몇 건씩 한 번에
EXPO_BATCH = 15
VERDICTS = ('줄었음', '그대로', '늘었음', '노출 부족')
DECIDED = VERDICTS[:3]  # 판정이 난 것
NOT_FOUND = '반영 글 못 찾음'
HOOK_WAIT = '검사 등록 전'
# 보안 · 권한 · 비밀값 · 돈 · 남에게 보내는 메시지 · 되돌릴 수 없는 일. 모델 표시(guard)와 둘 중 하나라도 맞으면 보호
GUARD_RE = C.GUARD_RE
TAG = {'막음': ' · 보호', '사용자만': ' · 보호 주제', '': ''}  # 다시 고칠 안을 만드는 모델에게 보일 표시


def crit():
    return C.criteria()['effect']


def day_add(day, n):
    return (dt.date.fromisoformat(day) + dt.timedelta(days=n)).isoformat()


def norm(s):
    return re.sub(r'\s+', ' ', re.sub(r'\([^)]*\d{1,2}-\d{1,2}[^)]*\)', '', str(s or ''))).strip(' -')


# ---------- 규칙 줄 ----------

def decided():
    """답이 정해진 안: [(답 줄, 안)]. 같은 안에 두 번 답했으면 마지막 답."""
    props = {}
    for f in sorted(glob.glob(os.path.join(NIGHTLY, '*.json'))):
        name = os.path.basename(f)[:-5]
        if name.endswith('-dry'):
            continue
        try:
            with open(f, encoding='utf-8') as h:
                d = json.load(h)
        except (OSError, ValueError):
            continue
        for p in (d.get('classify') or {}).get('proposals') or []:
            if isinstance(p, dict) and p.get('key'):
                props.setdefault(p['key'], dict(p, night=name))
    out = []
    for k, r in C.last_answers(C.said(DECISIONS))[0].items():
        p = props.get(k)
        if p and r.get('answer') in ('yes', 'no'):
            out.append((r, p))
    return out


def new_rows(rows):
    """장부에 아직 없는 답 정해진 안을 줄로. 예 → rule, 아니오 → control. 답이 뒤집힌 안은 group 과 날짜를 고친다."""
    have = {r['key']: r for r in rows}
    out = []
    for a, p in decided():
        group = 'rule' if a['answer'] == 'yes' else 'control'
        at = str(a.get('at') or '')[:10] or str(p['night'])[:10]
        old = have.get(p['key'])
        if old:
            if old.get('moved') == a['answer']:
                continue  # 예로 정했지만 넣지 않기로 해 손으로 옮긴 줄(--dropped)
            if old['group'] != group:
                old.pop('moved', None)
                old.update(group=group, at=at, after=day_add(at, 1), flipped=True)
                if not old.get('next'):
                    reopen(old)
            continue
        par = have.get(p.get('parent') or '')
        if p.get('parent') and group == 'control':
            continue  # 있는 규칙을 다시 고치는 안에 아니오: 원래 규칙이 파일에 그대로라 「규칙을 안 넣은 쪽」이 아님
        if group == 'rule' and par and p.get('action') != '훅으로':  # 장부 규칙을 고치거나 지운 안: 앞 줄은 닫고 새 줄이 이어받음
            par['settled'], par['next'] = at, p['key']
        if p.get('action') == '지우기' or not str(p.get('new') or '').strip() or (p.get('action') == '합치기' and not par):
            continue  # 지운 규칙 · 파일 정리 안은 따로 막으려던 지적이 없어 세지 않음(합쳐진 규칙은 locate 가 새 자리를 찾음)
        out.append({'key': p['key'], 'group': group, 'night': p['night'], 'pid': p['pid'], 'at': at, 'after': day_add(at, 1),
                    'by': a.get('by') or '', 'cause': p.get('cause'), 'action': p.get('action'), 'file': p.get('file'),
                    'old': p.get('old') or '', 'new': p.get('new') or '', 'why': p.get('why') or '',
                    'ids': [i for i in p.get('ids') or [] if isinstance(i, str)],
                    **({'parent': par['key'], 'target': par.get('target'), 'when': par.get('when'), 'guard': par.get('guard')} if par else {})})
    return out


def reopen(r):
    """닫았던 줄을 다시 셈: 닫힌 동안 안 본 지적 · 글이 있어 번호도 새로 받는다."""
    if r.pop('settled', None):
        r.pop('seq', None)
    r.pop('stat', None)
    r.pop('verdict', None)


def number(rows):
    """막으려던 지적이 붙은 줄에 번호를 매긴다. 지적 · 메시지마다 어느 번호까지 봤는지(u)로 빠진 칸을 알므로,
    뜻이 붙기 전에는 매기지 않는다(붙이기가 하룻밤 실패한 규칙이 다음 밤에 건너뛰어지지 않게)."""
    top = max([r.get('seq') or 0 for r in rows], default=0)
    for r in rows:
        if r.get('target') and not r.get('seq'):
            top += 1
            r['seq'] = top


def derive(rows, briefs, budget, log):
    """새 줄에 막으려던 지적(target) · 쓰일 상황(when) · 보호(guard)를 붙인다. 못 받은 줄은 다음 밤에 다시."""
    system = C.load_prompt('target.md')
    todo = [r for r in rows if not r.get('target')]
    if not todo:
        return number(rows)

    def one(part):
        blocks = []
        for r in part:
            ev = '\n'.join(f'  - {briefs[i]}' for i in r['ids'][:6] if i in briefs) or '  - (근거 지적 글 없음)'
            blocks.append(f'## key {r["key"]}\n갈래: {r["action"]} ({r["cause"]})\n파일: {r["file"]}\n'
                          + (f'고치기 전: {C._head(r["old"], 500)}\n' if r['old'] else '')
                          + f'규칙 글: {C._head(r["new"], 700)}\n넣은 까닭: {C._head(r["why"], 300)}\n근거 지적:\n{ev}')
        try:
            text, _ = C.call_claude(system, '\n\n'.join(blocks), P.MODELS['classify'], budget, 'ledger-target')
            return {str(x.get('key')): x for x in C.parse_json(text) if isinstance(x, dict)}
        except C.OverBudget:
            return {}
        except Exception as e:
            log(f'장부: 막으려던 지적 붙이기 실패({len(part)}개): {e}')
            return {}
    got = {}
    for g in _parallel(one, P._batches(todo, 10)):
        got.update(g)
    names = C.harvest_names([json.dumps(got, ensure_ascii=False)])
    for r in todo:
        x = got.get(r['key'])
        if x and x.get('target') and x.get('when'):
            r['target'] = C.clip(C.mask_names(str(x['target']), names), 240)
            r['when'] = C.clip(C.mask_names(str(x['when']), names), 120)
            r['guard'] = bool(x.get('guard')) or bool(GUARD_RE.search(r['new'] + ' ' + r['when']))
    number(rows)


# ---------- 지금 자리 찾기 ----------

def cover(a, b):
    """a 의 글이 b 안에 얼마나 들어 있나(0~1). 다른 줄에 합쳐진 규칙도 찾게 4자 넘는 겹침만 센다."""
    if not a or not b:
        return 0.0
    return sum(m.size for m in difflib.SequenceMatcher(None, a, b, autojunk=False).get_matching_blocks() if m.size >= 4) / len(a)


def find_line(text, lines):
    """줄 번호가 아니라 글로 찾는다: 그대로 든 줄 → 많이 겹치는 줄. (번호, 겹침)"""
    a = norm(text)
    if len(a) < 8:
        return 0, 0.0
    best = (0, 0.0)
    for n, l in enumerate(lines, 1):
        b = norm(l)
        if len(b) < 8:
            continue
        if a in b:
            return n, 1.0
        sa, sb = set(a), set(b)
        if len(sa & sb) < 0.5 * len(sa):  # 빠른 거름
            continue
        c = cover(a, b)
        if c > best[1]:
            best = (n, c)
    return best


LOCATE_SYS = """너는 규칙 파일에서 예전에 넣기로 한 규칙이 지금 어느 줄에 있는지 찾는 사람이다. 규칙은 다듬어지거나 다른 줄에 합쳐졌을 수 있다.
안마다 같은 뜻의 지침(핵심 행동)이 지금 파일에 있으면 그 줄 번호를, 없으면 0 을 적는다. 주제만 같고 핵심 행동이 없으면 0 이다.
출력은 설명 없이 JSON 배열 하나만: [{"key": "<key>", "line": <번호 또는 0>}]"""


def locate(rows, budget, log):
    """반영한 규칙이 지금 어디 있는지. 글로 못 찾은 것만 파일마다 한 번 모델에게(같은 파일 내용이면 다시 묻지 않음)."""
    texts, ask = {}, collections.defaultdict(list)
    for r in rows:
        if r['group'] != 'rule':
            continue
        if r['action'] == '훅으로':
            r['loc'] = {'st': '검사'}
            continue
        f = os.path.expanduser(str(r['file'] or '').strip())
        if f not in texts:
            try:
                with open(f, errors='ignore') as h:
                    texts[f] = h.read().split('\n')
            except OSError:
                texts[f] = None
        L = texts[f]
        loc = r.get('loc') or {}
        if L is None:
            r['loc'] = {'st': '없음', 'why': '파일 없음'}
            continue
        for t, need in ((loc.get('text'), 0.6), (r['new'], 0.75)):
            n, c = find_line(t, L) if t else (0, 0.0)
            if n and c >= need:
                r['loc'] = {'st': '있음', 'line': n, 'text': C._head(L[n - 1], 1200), 'sim': round(c, 2)}
                break
        else:
            h = f'{len(L)}:{sum(map(len, L))}'
            if loc.get('st') == '없음' and loc.get('h') == h:
                continue
            ask[f].append(r)
    for f, rs in ask.items():
        L = texts[f]
        user = ('# 파일\n' + '\n'.join(f'{n}: {C._head(l, 900)}' for n, l in enumerate(L, 1)) + '\n\n# 찾을 안\n'
                + '\n'.join(f'- key {r["key"]}: {C._head(r["new"], 500)}' for r in rs))
        got = {}
        try:
            text, _ = C.call_claude(LOCATE_SYS, user, P.MODELS['classify'], budget, 'ledger-locate')
            got = {str(x.get('key')): x.get('line') for x in C.parse_json(text) if isinstance(x, dict)}
        except Exception as e:
            log(f'장부: 자리 찾기 실패({os.path.basename(f)} {len(rs)}개): {e}')
        for r in rs:
            n = got.get(r['key'])
            if r['key'] not in got:
                r['loc'] = {'st': '모름'}
            elif isinstance(n, int) and 0 < n <= len(L) and L[n - 1].strip():
                r['loc'] = {'st': '있음', 'line': n, 'text': C._head(L[n - 1], 1200), 'sim': 0, 'by': '모델'}
            else:
                r['loc'] = {'st': '없음', 'h': f'{len(L)}:{sum(map(len, L))}'}


# ---------- 같은 지적인가 ----------

def brief_of(m, v, it=None):
    """지적 한 건을 판정자에게 보일 짧은 글. v: 확정 판정(교훈 등), it: 원인 단계 한 줄."""
    bits = []
    if m:
        bits.append(f'사용자 말: "{C.clip(m["text"].replace(chr(10), " "), 260)}"')
    if v.get('evidence'):
        bits.append(f'근거 구절: "{v["evidence"]}"')
    if v.get('claude_did'):
        bits.append(f'Claude 가 한 일: {v["claude_did"]}')
    if v.get('lesson'):
        bits.append(f'교훈: {v["lesson"]}')
    elif it and it.get('why'):
        bits.append(f'원인: {C.clip(it["why"], 260)}')
    return C.safe(' / '.join(bits))


def _parallel(fn, xs):
    with ThreadPoolExecutor(P.WORKERS) as ex:
        return list(ex.map(fn, xs))


def judge(comps, rules, budget, log, phase='ledger-recur'):
    """지적(comps: {'id','brief'})마다 같은 지적인 규칙 열쇠. {id: {'same': [...], 'near': [...]}}. 답 못 받은 id 는 빠진다."""
    if not comps or not rules:
        return {}
    rid = {f'R{n}': r['key'] for n, r in enumerate(rules, 1)}
    system = (C.load_prompt('recur.md') + '\n\n## 규칙 목록\n'
              + '\n'.join(f'R{n} | {r["target"]} | {r["when"]}' for n, r in enumerate(rules, 1)))

    def one(batch):
        ids = {f'C{n}': c['id'] for n, c in enumerate(batch, 1)}
        body = '\n\n'.join(f'C{n}: {c["brief"]}' for n, c in enumerate(batch, 1))
        try:
            text, _ = C.call_claude(system, body, P.MODELS['classify'], budget, phase)
            rows = C.parse_json(text)
        except C.OverBudget:
            return {}
        except Exception as e:
            log(f'장부: 같은 지적 판정 실패({len(batch)}건): {e}')
            return {}
        out = {}
        for x in rows:
            if isinstance(x, dict) and x.get('id') in ids:
                pick = lambda k: [rid[q] for q in x.get(k) or [] if q in rid]  # noqa: B023,E731
                out[ids[x['id']]] = {'same': pick('same'), 'near': pick('near')}
        return out
    res = {}
    for r in _parallel(one, P._batches(comps, RECUR_BATCH if len(rules) > 40 else 3 * RECUR_BATCH)):  # 새 규칙 몇 개만 볼 때는 크게 묶어 부르기를 줄임
        res.update(r)
    return res


def expose(msgs, rules, budget, log, phase='ledger-expose', model='haiku'):
    """메시지마다 쓰일 상황이던 규칙 열쇠. {id: [열쇠]}"""
    if not msgs or not rules:
        return {}
    rid = {f'R{n}': r['key'] for n, r in enumerate(rules, 1)}
    system = (C.load_prompt('expose.md') + '\n\n## 상황 목록\n' + '\n'.join(f'R{n}: {r["when"]}' for n, r in enumerate(rules, 1)))

    def show(m):
        prev = next((p for p in reversed(m.get('prev') or []) if p['role'] == 'claude'), None)
        L = []
        if prev:
            t = f' (쓴 도구: {", ".join(prev["tools"][:8])})' if prev.get('tools') else ''
            L.append(f'[앞 Claude]{t} {C._tail(prev["text"], 500)}')
        L.append(f'[사용자] {C._head(m["text"], 500)}')
        if m.get('next'):
            t = f' (쓴 도구: {", ".join(m["next"]["tools"][:8])})' if m['next'].get('tools') else ''
            L.append(f'[다음 Claude]{t} {C._head(m["next"]["text"], 300)}')
        return '\n'.join(L)

    def one(batch):
        ids = {f'M{n}': m['id'] for n, m in enumerate(batch, 1)}
        body = '\n\n'.join(f'### M{n}\n{show(m)}' for n, m in enumerate(batch, 1))
        try:
            text, _ = C.call_claude(system, body, model, budget, phase)
            rows = C.parse_json(text)
        except C.OverBudget:
            return {}
        except Exception as e:
            log(f'장부: 쓰일 상황 집계 실패({len(batch)}건): {e}')
            return {}
        return {ids[x['id']]: sorted({rid[q] for q in x.get('r') or [] if q in rid}) for x in rows if isinstance(x, dict) and x.get('id') in ids}
    res = {}
    for r in _parallel(one, P._batches(msgs, EXPO_BATCH if len(rules) > 40 else 2 * EXPO_BATCH)):
        res.update(r)
    return res


# ---------- 숫자와 판정 ----------

def binom_le(k, n, p):
    return sum(math.comb(n, i) * p ** i * (1 - p) ** (n - i) for i in range(0, k + 1))


def stats(r, comps, expo, c=None):
    """반영 앞(before_days 일)과 뒤의 사용자 글 수 n · 재발 k · 노출 e."""
    c = c or crit()
    lo, cut = day_add(r['after'], -c['before_days']), r['after']
    s = {'n0': 0, 'n1': 0, 'k0': 0, 'k1': 0, 'e0': 0, 'e1': 0}
    for x in expo:
        d = x['day']
        w = '1' if d >= cut else '0' if d >= lo else ''
        if not w:
            continue
        s['n' + w] += 1
        s['e' + w] += r['seq'] in x['k'] or r['seq'] in x.get('same', ())  # 재발한 차례는 반드시 노출
    ids = []
    for x in comps:
        d = x['day']
        w = '1' if d >= cut else '0' if d >= lo else ''
        if w and r['seq'] in (x.get('same') or ()):
            s['k' + w] += 1
            if w == '1':
                ids.append(x['id'])
    s['ids1'] = ids
    return s


def verdict(s, c=None):
    """판정 넷. 건수가 아니라 사용자 글 100개당으로 견주고, 노출이 적으면 줄었다고 하지 않는다.
    앞뒤 합이 k0 + k1 일 때 뒤쪽 몫이 글 수 비율대로 나왔을 확률(조건부 이항)로 본다: 원래 드문 지적은 0번이어도 줄었다고 못 한다."""
    c = c or crit()
    k0, k1, n0, n1 = s['k0'], s['k1'], s['n0'], s['n1']
    if not n0 or not n1:
        return '노출 부족'
    if s['e1'] < c['expo_min'] and k1 < c['up_min']:
        return '노출 부족'
    k, q = k0 + k1, n1 / (n0 + n1)
    # 판정자는 반영 뒤 재발을 앞보다 덜 알아챈다(뒤의 지적은 규칙을 낳은 지적과 덜 닮음). 줄었음은 뒤를 그만큼 덜 본 것으로 쳐서 엄하게,
    # 늘었음은 덜 세고도 는 것이라 그대로 둔다
    rho = c.get('recall_ratio', 1.0)
    m1, x1 = n1 * rho, max(s['e1'] * rho, 1)
    if k and k1 / m1 < k0 / n0 and binom_le(k1, k, m1 / (n0 + m1)) <= c['p'] and (not s['e0'] or k1 / x1 < k0 / s['e0']):
        return '줄었음'
    if k1 >= c['up_min'] and k1 / n1 > k0 / n0 and 1 - (binom_le(k1 - 1, k, q) if k1 else 0) <= c['p']:
        return '늘었음'
    return '그대로' if k1 else '노출 부족'


def per100(k, n):
    return k / n * 100 if n else 0.0


def live_checks():
    """켜 둔 검사가 온 안 (밤, P번호) → 켠 날."""
    try:
        with open(os.path.join(C.STATE, 'checks', 'live.json'), encoding='utf-8') as f:
            return {tuple(x['from']): x['on'] for x in json.load(f) if x.get('from') and x.get('on')}
    except (OSError, ValueError):
        return {}


def evaluate(rows, comps, expo):
    """줄마다 stat · verdict 를 붙인다. 반영한 글을 못 찾은 규칙은 판정에서 뺀다."""
    c = crit()
    same = {x['id']: set(x.get('same') or ()) for x in comps}
    ex = [dict(x, same=same.get(x['id'], ())) for x in expo]
    hid = {x['id'] for x in comps if x.get('sens')}
    on = live_checks()
    for r in rows:
        d = on.get((r.get('night'), r.get('pid'))) if r['group'] == 'rule' and r['action'] == '훅으로' and not r.get('live') else None
        if d:  # 사용자가 예라고 해 켠 검사(checks.py --on): 켠 이튿날부터 집계
            reopen(r)
            r.update(live=d, after=day_add(d, 1))
        r['sens'] = bool(r.get('ids')) and set(r['ids']) <= hid  # 민감 대화에서만 나온 규칙: 세기는 하고 보고서에 글은 안 보임
        if r.get('settled') and r.get('stat') and r.get('verdict'):
            continue  # 닫은 규칙은 닫을 때 숫자로 굳힘(재발은 더 안 보는데 글 수만 늘어 줄었음으로 바뀌지 않게)
        if not r.get('target') or not r.get('seq'):
            r['stat'], r['verdict'] = None, ''
            continue
        if r['group'] == 'rule' and r['action'] == '훅으로' and not r.get('live'):
            r['stat'], r['verdict'] = None, HOOK_WAIT  # 예로 받았어도 훅은 따로 등록해야 돎: 등록한 날(--live)부터 집계
            continue
        r['stat'] = stats(r, comps, ex, c)
        r['verdict'] = (NOT_FOUND if r['group'] == 'rule' and (r.get('loc') or {}).get('st') in ('없음', '모름') else verdict(r['stat'], c))
    return rows


def pooled(rows):
    """묶음 전체의 앞뒤(사용자 글 100개당)와 노출당. 규칙마다 앞뒤 기간이 달라 더한 값끼리 견준다."""
    t = collections.Counter()
    for r in rows:
        for k in ('n0', 'n1', 'k0', 'k1', 'e0', 'e1'):
            t[k] += (r.get('stat') or {}).get(k, 0)
    return {'rows': len(rows), **t, 'r0': per100(t['k0'], t['n0']), 'r1': per100(t['k1'], t['n1']),
            'x0': per100(t['k0'], t['e0']), 'x1': per100(t['k1'], t['e1'])}


def summary(rows):
    rules = [r for r in rows if r['group'] == 'rule' and r.get('stat')]
    live = [r for r in rules if r['verdict'] != NOT_FOUND]
    ctrl = [r for r in rows if r['group'] == 'control' and r.get('stat')]
    return {'counts': dict(collections.Counter(r['verdict'] for r in rules)), 'rules': len(rules),
            'control_counts': dict(collections.Counter(r['verdict'] for r in ctrl)),
            'pool': pooled(live), 'control': pooled(ctrl)}


# ---------- 상태 읽고 쓰기 ----------

def save(path, rows):
    tmp = path + '.tmp'
    C.write_jsonl(tmp, C.safe(rows))
    os.replace(tmp, path)


def night_records():
    """지난 밤 결과(json)에서 본 메시지와 확정 지적: ({id: 밤}, {id: 지적})"""
    seen, conf = {}, {}
    for f in sorted(glob.glob(os.path.join(NIGHTLY, '*.json'))):
        name = os.path.basename(f)[:-5]
        if name.endswith('-dry'):
            continue
        try:
            with open(f, encoding='utf-8') as h:
                d = json.load(h)
        except (OSError, ValueError):
            continue
        cls = d.get('classify') or {}
        items = {x.get('id'): x for x in cls.get('items') or [] if isinstance(x, dict)}
        for i, r in (d.get('res') or {}).items():
            if r.get('label') in ('Y', 'N'):
                seen[i] = name[:10]
        for c in d.get('confirmed') or []:
            v = dict((d.get('res') or {}).get(c['id']) or {}, lesson=c.get('lesson'), claude_did=c.get('claude_did'))
            conf[c['id']] = {'id': c['id'], 'day': name[:10], 'proj': c.get('proj'), 'kind': c.get('kind'), 'cause': c.get('cause'),
                             'rule_ref': (items.get(c['id']) or {}).get('rule_ref') or '', 'v': v, 'it': items.get(c['id'])}
    return seen, conf


def fetch(ids_sids, days, log):
    """메시지 id 들의 글과 앞뒤. 세션 파일은 그 id 가 든 것만 읽는다(전체를 읽으면 28GB 에 100초)."""
    want = set(ids_sids)
    pre = {i.split(':')[0] for i in want if not i.startswith('slack:')} | {s[:8] for s in ids_sids.values() if s}
    files = [f for f in C.session_files(since_day=min(days)) if os.path.basename(f)[:8] in pre]
    inj, out = {}, {}
    ms = C.messages_for(files, inj=inj)
    if any(i.startswith('slack:') for i in want):
        sl, _ = C.slack_messages(set(days), inj, set())
        ms = ms + sl
    for m in ms:
        if m['id'] in want:
            out[m['id']] = m
    C.NAMES.update(C.names_in(out.values()))
    log(f'장부: 메시지 {len(out)}/{len(want)}건 다시 읽음(세션 파일 {len(files)}개)')
    return out


def active(rows):
    """판정 · 노출에 넣을 줄: 막으려던 지적이 붙은 것, 자리 잡아 닫은 것(settled) 빼고."""
    return [r for r in rows if r.get('target') and not r.get('settled')]


def fill(rows, comps, expo, msgs, budget, log, today, old_msgs=None):
    """빠진 칸을 채운다: 지적마다 아직 안 본 규칙, 메시지마다 아직 안 본 규칙. 줄마다 u(어느 규칙 번호까지 봤나)로 안다.
    새 규칙은 앞 before_days 일도 거슬러 본다. msgs: {id: 메시지}(오늘 것), old_msgs(ids): 지난 메시지를 읽는 함수."""
    act = [r for r in active(rows) if r.get('seq')]
    top = max([r['seq'] for r in act], default=0)
    lo = {r['seq']: day_add(r['after'], -crit()['before_days']) for r in act}
    byseq, seq = {r['seq']: r for r in act}, {r['key']: r['seq'] for r in rows if r.get('seq')}  # 뜻(target)을 아직 못 받은 줄은 seq 가 없음

    def groups(items):
        """안 본 규칙 묶음이 같은 것끼리: {규칙 번호들: 줄들}"""
        g = collections.defaultdict(list)
        for x in items:
            miss = tuple(n for n in sorted(byseq) if n > (x.get('u') or 0) and x['day'] >= lo[n])
            if miss:
                g[miss].append(x)
        return g
    nums = lambda ks: {seq[k] for k in ks}  # noqa: E731
    for miss, xs in groups([x for x in comps if x.get('brief')]).items():
        res = judge(xs, [byseq[n] for n in miss], budget, log)
        for x in xs:
            if x['id'] in res:
                x['same'] = sorted(set(x.get('same') or ()) | nums(res[x['id']]['same']))
                x['near'] = sorted(set(x.get('near') or ()) | nums(res[x['id']]['near']))
                x['u'] = top
    g = groups([x for x in expo if not x.get('gone')])
    need = {x['id']: x.get('sid') or '' for xs in g.values() for x in xs if x['id'] not in msgs}
    if need and old_msgs:
        got = old_msgs(need)
        for xs in g.values():
            for x in xs:
                if x['id'] in need and x['id'] not in got:
                    x['gone'] = True  # 기록이 지워져 다시 못 읽음: 분모에는 남김
        msgs = {**got, **msgs}
    for miss, xs in g.items():
        ms = [msgs[x['id']] for x in xs if x['id'] in msgs]
        res = expose(ms, [byseq[n] for n in miss], budget, log)
        for x in xs:
            if x['id'] in res:
                x['k'] = sorted(set(x.get('k') or ()) | nums(res[x['id']]))
                x['u'] = top


def settle(rows, today):
    """오래 지켜봐 재발이 없는 규칙은 판정 목록에서 내린다(목록이 끝없이 길어지지 않게). 규칙 글은 그대로."""
    for r in rows:
        if (r.get('target') and not r.get('settled') and r.get('verdict') != HOOK_WAIT and day_add(r['after'], crit()['settle_days']) <= today and not (r.get('stat') or {}).get('k1')):
            r['settled'] = today


def complaint_row(i, day, proj, kind, cause, rule_ref, brief, sens=False):
    """sens: 민감 목록에 걸린 대화. 세기만 하고 안 · 보고서 · 검사 만들기에는 글을 쓰지 않는다."""
    return {'id': i, 'day': day, 'proj': proj, 'kind': kind, 'cause': cause, 'rule_ref': rule_ref, 'brief': brief, **({'sens': True} if sens else {})}


def mark_sens(comps, msgs, sens):
    """민감 표시가 없는 옛 지적에도 붙인다(목록에 이름을 나중에 더한 때도)."""
    for x in comps:
        if not x.get('sens') and (C.is_sensitive({'text': x.get('brief') or '', 'proj': x.get('proj')}, sens) or (x['id'] in msgs and C.is_sensitive(msgs[x['id']], sens))):
            x['sens'] = True


def record(msgs, res, cls, names=(), dry=False):
    """그 밤에 판정한 메시지와 지적을 모델을 부르기 전에 먼저 적는다. 멈추거나 상한에 걸린 밤도 부른다: N 으로 판정된 글은
    다시 돌려도 안 나오므로 여기서 안 적으면 영영 빠진다. 원인이 비어 있던 지적은 뒤에 나온 원인으로 채운다."""
    comps, expo = C.read_jsonl(COMPLAINTS), C.read_jsonl(EXPOSURE)
    byc, have_e, sens = {x['id']: x for x in comps}, {x['id'] for x in expo}, C.sensitive_rules()
    items = {x.get('id'): x for x in cls.get('items') or [] if isinstance(x, dict)}
    mark_sens(comps, {}, sens)
    for m in msgs:
        r = res.get(m['id']) or {}
        if r.get('label') not in ('Y', 'N'):
            continue
        if m['id'] not in have_e:
            expo.append({'id': m['id'], 'day': m['day'], 'sid': (m.get('sid') or '')[:8], 'k': []})
        if r['label'] != 'Y':
            continue
        it = items.get(m['id']) or {}
        old = byc.get(m['id'])
        if old:
            if it.get('cause') and not old.get('cause'):
                old.update(cause=it['cause'], rule_ref=it.get('rule_ref') or '')
            continue
        comps.append(complaint_row(m['id'], m['day'], m.get('proj'), r.get('kind'), it.get('cause') or '', it.get('rule_ref') or '',
                                   C.mask_names(brief_of(m, r, it), names), C.is_sensitive(m, sens)))
    if not dry:
        save(COMPLAINTS, comps)
        save(EXPOSURE, expo)
    return comps, expo


def night_step(day, msgs, res, cls, budget, log, names=(), dry=False):
    """밤 실행 끝에: 새로 정해진 안을 장부에 넣고, 오늘 지적과 노출을 더하고, 판정한다. 장부 줄 목록을 돌려준다."""
    comps, expo = record(msgs, res, cls, names, dry)
    rows = C.read_jsonl(LEDGER)
    fresh = new_rows(rows)
    rows += fresh
    days = {day_add(day, -k) for k in range(crit()['before_days'] + 3)}
    try:
        derive(rows, {x['id']: x['brief'] for x in comps if not x.get('sens')}, budget, log)
        fill(rows, comps, expo, {m['id']: m for m in msgs}, budget, log, day, lambda need: fetch(need, days, log))
        locate(rows, budget, log)
        evaluate(rows, comps, expo)
        settle(rows, day)
    finally:  # 중간에 잘못돼도 여기까지 한 것은 남긴다(빠진 칸은 u 로 알아 다음 밤에 채움)
        if not dry:
            save(LEDGER, rows)
            save(COMPLAINTS, comps)
            save(EXPOSURE, expo)
    s = summary(rows)
    log('장부: 규칙 {} · {} · 새 줄 {} · 100개당 재발 앞 {:.2f} → 뒤 {:.2f}(거절한 안 {:.2f} → {:.2f})'.format(
        s['rules'], ' · '.join(f'{v} {s["counts"].get(v, 0)}' for v in (*VERDICTS, NOT_FOUND)), len(fresh),
        s['pool']['r0'], s['pool']['r1'], s['control']['r0'], s['control']['r1']))
    return rows, comps, expo


# ---------- 효과 없는 규칙을 다시 고치는 안 · 파일 줄이는 안 ----------

ACTS = {'고쳐쓰기': '줄고침', '지우기': '지우기', '검사로': '훅으로', '되돌리기': '되돌리기', '합치기': '합치기'}


def numbered(path, cap=60000):
    try:
        with open(os.path.expanduser(str(path).strip()), errors='ignore') as f:
            return C.cut(f.read(), 0, cap).split('\n')
    except OSError:
        return []


def weak_rules(rows, day):
    """그대로 · 늘었음이고 반영 뒤 revise_min 번 넘게 다시 나온 규칙. 한 번 안을 냈으면 revise_gap_days 동안(재발이 둘 더 늘면 다시)."""
    c = crit()
    out = []
    for r in rows:
        if r['group'] != 'rule' or r.get('settled') or r.get('verdict') not in ('그대로', '늘었음') or r['stat']['k1'] < c['revise_min']:
            continue
        v = r.get('revised') or {}
        if v and day < day_add(v['day'], c['revise_gap_days']) and r['stat']['k1'] < v['k1'] + 2:
            continue
        out.append(r)
    return sorted(out, key=lambda r: (r['verdict'] != '늘었음', -r['stat']['k1'], r['seq']))[:c['revise_max']]


def revise(rows, comps, day, budget, log, grown=()):
    """효과 없는 규칙마다 고쳐 쓰기 · 지우기 · 자동 검사 · 되돌리기 가운데 하나, 글이 는 파일(grown)마다 합치기 · 지우기 하나까지.
    안 형식은 분류 단계와 같고(파일 · 줄 · 옛 글 · 새 글), 정하는 것은 사람이다."""
    weak = weak_rules(rows, day)
    grown = list(grown)[:1]
    if not weak and not grown:
        return []
    brief = {x['id']: x for x in comps if not x.get('sens')}
    files = []
    for f in [r['file'] for r in weak if (r.get('loc') or {}).get('st') == '있음'] + grown:
        if C.file_id(f) not in [C.file_id(x) for x in files]:
            files.append(f)
    parts = ['# 규칙 파일(줄 번호 붙음)'] + [f'===== {f} =====\n' + '\n'.join(f'{n}: {l}' for n, l in enumerate(numbered(f), 1)) for f in files]
    parts.append('# 효과가 없는 규칙')
    for r in weak:
        t, loc = r['stat'], r.get('loc') or {}
        parts.append(f'## key {r["key"]} · 판정 {r["verdict"]}{TAG[C.tier(r["new"], r.get("guard"))]}\n자리: {r["file"]}:{loc.get("line") or "(파일에 글 없음, 검사로 넣음)"}\n'
                     f'막으려던 지적: {r["target"]}\n쓰일 상황: {r["when"]}\n'
                     + (f'이 규칙을 넣기 전 줄: {C._head(r["old"], 600)}\n' if r.get('old') else '이 규칙은 새로 더한 줄이었음\n')
                     + f'재발: 반영 앞 {t["k0"]}번(글 {t["n0"]}개) → 뒤 {t["k1"]}번(글 {t["n1"]}개), 쓰일 상황 뒤 {t["e1"]}번\n다시 나온 지적:\n'
                     + '\n'.join(f'  - {brief[i]["day"]} `{i}` [{brief[i].get("cause") or "?"}] {brief[i]["brief"]}' for i in [i for i in t['ids1'] if i in brief][-6:]))
    if grown:
        ok = [r for r in rows if r['group'] == 'rule' and C.file_id(r['file']) == C.file_id(grown[0]) and (r.get('loc') or {}).get('st') == '있음' and r.get('stat')]
        parts.append(f'# 줄일 파일\n{grown[0]} (오늘 밤 안으로 글이 늘어남)\n이 파일의 장부 규칙(지우거나 합칠 때 참고):\n'
                     + '\n'.join(f'- {r["loc"]["line"]}줄: 판정 {r["verdict"]}, 재발 {r["stat"]["k0"]} → {r["stat"]["k1"]}, 쓰일 상황 뒤 {r["stat"]["e1"]}번{TAG[C.tier(r["new"], r.get("guard"))]}' for r in ok))
    try:
        text, _ = C.call_claude(C.load_prompt('revise.md'), '\n\n'.join(parts), P.MODELS['classify'], budget, 'ledger-revise', timeout=1200)
        got = [x for x in C.parse_json(text) if isinstance(x, dict)]
    except Exception as e:
        log(f'장부: 다시 고칠 안 만들기 실패: {e}')
        return []
    byk, out = {r['key']: r for r in weak}, []
    for x in got:
        r, act = byk.get(str(x.get('key') or '')), ACTS.get(str(x.get('action') or ''))
        if not act:  # 「둔다」: 까닭만 남기고 쉼
            if r:
                r['revised'] = {'day': day, 'k1': r['stat']['k1'], 'keep': C._head(str(x.get('why') or ''), 200)}
            continue
        f = r['file'] if r else str(x.get('file') or '')
        L = numbered(f)
        n = x.get('line') if isinstance(x.get('line'), int) else 0
        old = L[n - 1] if 0 < n <= len(L) else ''
        new = str(x.get('new') or '').strip()
        drop = x.get('drop') if isinstance(x.get('drop'), int) else 0
        gone = L[drop - 1] if 0 < drop <= len(L) and drop != n else ''
        if not r and (act not in ('지우기', '합치기') or not grown or C.file_id(f) != C.file_id(grown[0])):
            continue
        if (act != '훅으로' and not old.strip()) or (act in ('줄고침', '훅으로', '합치기') and not new) or (act == '합치기' and not gone.strip()):
            log(f'장부: 다시 고칠 안 하나 버림({act} {f}:{n}, 줄이 없거나 글이 빔)')
            continue
        size = len(new) - len(old) - len(gone) if act != '훅으로' else 0
        if act in ('지우기', '합치기', '되돌리기') and size >= 0 and not (act == '되돌리기' and new):
            log(f'장부: 줄지 않는 {act} 안 버림({f}:{n})')
            continue
        if act == '줄고침' and size > 0:  # 효과 없는 규칙에 글을 더 쓰지 않는다
            log(f'장부: 글이 느는 고쳐 쓰기 안 버림({f}:{n} {size:+}자)')
            continue
        held = {(q.get('loc') or {}).get('line') for q in rows if q['group'] == 'rule' and q.get('guard') and C.file_id(q['file']) == C.file_id(f)}
        gd = bool(r and r.get('guard')) or n in held
        why = C.guard_cut({'action': act, 'old': old, 'held': gd, 'guard_gone': drop in held, 'trim': {'old': gone}})
        if why:  # 지키는 규칙은 루프가 없애지 못한다: 안을 내지 않고 기록만(장부 revised.keep · 보고서에 수)
            log(f'장부: 안 버림({why}): {act} {f}:{n}')
            if r:
                r['revised'] = {'day': day, 'k1': r['stat']['k1'], 'keep': f'{act} 안을 버림: {why}', 'cut': True}
            continue
        t = r['stat'] if r else {}
        out.append({'pid': '', 'ids': [i for i in t.get('ids1') or [] if i in brief][-6:], 'cause': '효과없음' if r else '파일 정리', 'action': act, 'file': f, 'line': n,
                    'old': old if act != '훅으로' else '', 'new': new, 'why': str(x.get('why') or ''), 'directive': '',
                    'trim': {'line': drop, 'old': gone, 'new': '', 'to': ''} if gone else {}, 'size': size,
                    **({'parent': r['key'], 'effect': {k: t[k] for k in ('k0', 'k1', 'n0', 'n1', 'e0', 'e1')} | {'verdict': r['verdict'], 'from': f'{r["night"]} {r["pid"]}'}} if r else {}),
                    **({'guard': True} if gd or C.tier(gone, drop in held) or C.gate({'action': act, 'file': f, 'old': old, 'new': new, 'trim': {'old': gone}})[0] else {}),  # 새 안과 같은 기준(common.gate)
                    **({'held': True} if gd else {}), **({'guard_gone': True} if drop in held else {}),  # held: 장부가 보호로 표시한 줄
                    'note': (f'이 안은 이미 있는 규칙이 효과가 없어서 낸 것임. 막으려던 지적: {r["target"]}. 반영 앞 {t["k0"]}번 → 뒤 {t["k1"]}번 다시 나옴. 다시 나온 지적: '
                             + ' | '.join(C._head(brief[i]['brief'], 220) for i in [i for i in t['ids1'] if i in brief][-4:])) if r else
                             f'파일이 길어지지 않게 겹치거나 안 쓰이는 줄을 줄이는 정리 안이라 근거 대화가 없는 것이 맞음. 쓸모는 두 줄에 있던 지킬 행동이 새 글에 그대로 남고 글이 줄었는지로 봄. '
                             f'지금 {len(old) + len(gone)}자 → {len(new)}자({size:+}자)' + (f'. 함께 지울 줄: {gone.strip()}' if gone else '')})
        if r:
            r['revised'] = {'day': day, 'k1': r['stat']['k1']}
    log(f'장부: 효과 없는 규칙 {len(weak)}개 · 줄일 파일 {len(grown)}개 → 안 {len(out)}개(' + ' · '.join(p['action'] for p in out) + ')')
    return out


# ---------- 보고서 ----------

def report_lines(rows, top=8):
    s = summary(rows)
    if not s['rules']:
        return ['- 아직 반영한 규칙이 없음']
    p, q = s['pool'], s['control']
    L = [f'- 반영한 규칙 {s["rules"]}개: ' + ' · '.join(f'{v} {s["counts"].get(v, 0)}' for v in (*VERDICTS, NOT_FOUND)),
         f'- 사용자 글 100개당 재발(규칙마다 센 것을 더함): 반영 앞 {p["r0"]:.2f} → 뒤 {p["r1"]:.2f}. '
         f'규칙을 넣지 않은 안 {q["rows"]}개(아니오)는 {q["r0"]:.2f} → {q["r1"]:.2f}',
         f'- 판정자는 반영 뒤 재발을 앞의 {crit().get("recall_ratio", 1.0):.0%} 만큼만 알아챈다(시험). 그만큼 더 엄하게 「줄었음」을 매기고, 위 「뒤」 숫자도 그만큼 덜 센 값으로 읽는다',
         '- 읽는 법: 원래 드문 지적은 가만히 둬도 줄어 보인다(안은 지적이 몰린 뒤에 나오므로 그 뒤는 대개 준다). '
         '그래서 규칙을 넣지 않은 안과 견주고, 줄어든 폭이 그쪽과 비슷하면 규칙 덕으로 보지 않는다']
    if p['r0'] and q['r0'] and p['k0'] + p['k1'] >= 30 and q['k0'] + q['k1'] >= 30:
        a, b = p['r1'] / p['r0'], q['r1'] / q['r0']
        L.insert(0, f'- **{"규칙을 넣은 쪽이 넣지 않은 쪽보다 더 줄었다" if a < 0.8 * b else "규칙을 넣은 쪽이 넣지 않은 쪽보다 더 줄지 않았다. 규칙 글이 지적을 줄였다는 증거는 아직 없다"}**'
                    f'(앞의 몇 % 가 남았나: 넣은 쪽 {a:.0%}, 넣지 않은 쪽 {b:.0%})')
    yes, no = s['counts'], s['control_counts']
    n1, n2 = sum(yes.get(v, 0) for v in DECIDED), sum(no.get(v, 0) for v in DECIDED)
    if n1 and n2:
        L.append(f'- 판정이 난 것 가운데 「줄었음」: 넣은 쪽 {n1}개 중 {yes.get("줄었음", 0)}개({yes.get("줄었음", 0) / n1:.0%}), '
                 f'넣지 않은 쪽 {n2}개 중 {no.get("줄었음", 0)}개({no.get("줄었음", 0) / n2:.0%}). 두 비율이 비슷하면 줄어든 것을 규칙 덕으로 보지 않는다')
    cut = [r for r in rows if (r.get('revised') or {}).get('cut')]
    if cut:
        L.append(f'- 지키는 규칙(보안 · 권한 · 돈 등)이라 지우기 · 되돌리기 · 합치기 안을 버린 것 {len(cut)}개: ' + ' · '.join(f'{r["night"][5:]} {r["pid"]}' for r in cut[:12]))
    L.append('')
    bad = sorted([r for r in rows if r['group'] == 'rule' and r.get('verdict') in ('그대로', '늘었음')],
                 key=lambda r: (-r['stat']['k1'], r['key']))
    if bad:
        L += ['| 규칙 | 막으려던 지적 | 판정 | 재발 앞 → 뒤 | 100개당 | 노출 앞 → 뒤 |', '|---|---|---|---|---|---|']
        for r in bad[:top]:
            t = r['stat']
            loc = r.get('loc') or {}
            what = '(민감 대화에서 나온 규칙이라 글은 안 보임)' if r.get('sens') else r['target'].replace('|', '/')
            L.append(f'| {r["night"][5:]} {r["pid"]} `{str(r["file"]).replace("~/.claude/", "")}:{loc.get("line") or "?"}`{" (보호)" if r.get("guard") else ""} '
                     f'| {what} | {r["verdict"]} | {t["k0"]} → {t["k1"]} | {per100(t["k0"], t["n0"]):.2f} → {per100(t["k1"], t["n1"]):.2f} '
                     f'| {t["e0"]} → {t["e1"]} |')
        if len(bad) > top:
            L.append(f'\n- 그 밖에 그대로 · 늘었음 {len(bad) - top}개는 state/ledger.jsonl')
    lost = [r for r in rows if r['group'] == 'rule' and r.get('verdict') == NOT_FOUND]
    wait = [r for r in rows if r['group'] == 'rule' and r.get('verdict') == HOOK_WAIT]
    if wait:
        L += ['', f'- 훅으로 하기로 했으나 등록한 날이 없어 세지 않는 것 {len(wait)}개: ' + ' · '.join(f'{r["night"][5:]} {r["pid"]}' for r in wait[:20])
              + '. 검사 안은 `checks.py --on <밤> <P번호>` 로 켜고, 다른 장치로 넣은 것은 `ledger.py --live <밤> <P번호> <넣은 날>`']
    if lost:
        L += ['', f'- 예로 정했는데 지금 파일에서 글을 못 찾은 규칙 {len(lost)}개: ' + ' · '.join(f'{r["night"][5:]} {r["pid"]}' for r in lost[:20])]
    return L


# ---------- 거슬러 채우기 ----------

def backfill(a, log):
    b = C.Budget(a.max_weight, os.path.join(C.STATE, 'usage.jsonl'), 'ledger-backfill')
    rows, comps, expo = C.read_jsonl(LEDGER), C.read_jsonl(COMPLAINTS), C.read_jsonl(EXPOSURE)
    seen, conf = night_records()
    rep = {}
    for f in sorted(glob.glob(os.path.join(a.replay, '*.json'))) if a.replay else []:
        with open(f, encoding='utf-8') as h:
            d = json.load(h)
        its = {x['id']: x for x in d['items']}
        for c in d['conf']:
            rep[c['id']] = {'id': c['id'], 'day': d['day'], 'proj': c['proj'], 'kind': c['kind'], 'cause': (its.get(c['id']) or {}).get('cause', ''),
                            'rule_ref': (its.get(c['id']) or {}).get('rule_ref', ''), 'v': c, 'it': its.get(c['id'])}
    M = {}
    if a.msgs:  # 미리 모아 둔 메시지(시험용)
        with open(a.msgs, encoding='utf-8') as h:
            for l in h:
                m = json.loads(l)
                M[m['id']] = m
    else:
        days = sorted(set(seen.values()))
        M = fetch({**{i: '' for i in seen}, **{i: '' for i in conf}}, [day_add(days[0], -3), *days], log)
    rep_days = {c['day'] for c in rep.values()}
    ids = set(seen) | {i for i, m in M.items() if m['day'] in rep_days and m.get('via') != 'slack'}
    have = {x['id'] for x in expo}
    expo += [{'id': i, 'day': M[i]['day'] if i in M else seen[i], 'sid': (M[i].get('sid') or '')[:8] if i in M else '', 'k': []} for i in sorted(ids - have)]
    have, sens = {x['id'] for x in comps}, C.sensitive_rules()
    mark_sens(comps, M, sens)
    for i, c in {**rep, **conf}.items():
        if i in have:
            continue
        m = M.get(i)
        br = brief_of(m, c['v'], c['it'])
        comps.append(complaint_row(i, m['day'] if m else c['day'], c['proj'], c['kind'], c['cause'], c['rule_ref'], C.mask_text(br), C.is_sensitive(m or {'text': br, 'proj': c['proj']}, sens)))
    rows += new_rows(rows)
    log(f'거슬러 채우기: 규칙 줄 {len(rows)} · 지적 {len(comps)} · 본 메시지 {len(expo)}(글 있음 {sum(x["id"] in M for x in expo)})')
    save(LEDGER, rows); save(COMPLAINTS, comps); save(EXPOSURE, expo)  # noqa: E702
    derive(rows, {x['id']: x['brief'] for x in comps if not x.get('sens')}, b, log)
    save(LEDGER, rows)
    log(f'막으려던 지적 붙임 {sum(bool(r.get("target")) for r in rows)}/{len(rows)} · 가중 {b.used / 1e6:.2f}M')
    if not a.targets_only:
        fill(rows, comps, expo, M, b, log, dt.datetime.now(C.KST).date().isoformat(), None)
        locate(rows, b, log)
        evaluate(rows, comps, expo)
        save(LEDGER, rows); save(COMPLAINTS, comps); save(EXPOSURE, expo)  # noqa: E702
    log(f'끝 · 가중 {b.used / 1e6:.2f}M · 부르기 {b.calls}번')
    return rows, comps, expo


def main():
    C.utf8_or_rerun()
    ap = argparse.ArgumentParser(allow_abbrev=False)
    ap.add_argument('--backfill', action='store_true')
    ap.add_argument('--targets-only', action='store_true', help='막으려던 지적까지만(판정자 시험 앞 단계)')
    ap.add_argument('--replay', default='', help='옛 재생 시험 결과 폴더(반영 앞 기간을 넓힘)')
    ap.add_argument('--msgs', default='', help='미리 모아 둔 메시지 jsonl')
    ap.add_argument('--max-weight', type=float, default=3_000_000)
    ap.add_argument('--report', action='store_true')
    ap.add_argument('--dropped', nargs=3, metavar=('밤', 'P번호', '날짜'), help='예로 정했지만 시험에서 떨어져 넣지 않은 안: 넣지 않은 쪽(견줄 기준)으로 옮김')
    ap.add_argument('--live', nargs=3, metavar=('밤', 'P번호', '날짜'), help='훅으로 하기로 한 안을 실제로 등록한 날: 그 이튿날부터 집계')
    a = ap.parse_args()

    def log(s):
        print(f'{dt.datetime.now():%H:%M:%S} {s}', flush=True)
    if a.dropped:
        rows = C.read_jsonl(LEDGER)
        r = next((r for r in rows if r['night'] == a.dropped[0] and r['pid'] == a.dropped[1] and r['group'] == 'rule'), None)
        if not r:
            sys.exit('그 밤 그 번호의 반영한 안이 장부에 없음')
        reopen(r)
        r.update(group='control', moved='yes', at=a.dropped[2], after=day_add(a.dropped[2], 1))
        save(LEDGER, rows)
        print(f'{r["night"]} {r["pid"]}: 넣지 않은 쪽으로 옮김, {r["after"]} 부터 집계')
        return
    if a.live:
        rows = C.read_jsonl(LEDGER)
        r = next((r for r in rows if r['night'] == a.live[0] and r['pid'] == a.live[1] and r['action'] == '훅으로'), None)
        if not r:
            sys.exit('그 밤 그 번호의 훅 안이 장부에 없음')
        reopen(r)
        r.update(live=day_add(a.live[2], 0), after=day_add(a.live[2], 1))
        save(LEDGER, rows)
        print(f'{r["night"]} {r["pid"]}: {r["after"]} 부터 집계')
        return
    if a.backfill:
        t = time.time()
        rows, _, _ = backfill(a, log)
        log(f'{time.time() - t:.0f}초')
    else:
        rows = evaluate(C.read_jsonl(LEDGER), C.read_jsonl(COMPLAINTS), C.read_jsonl(EXPOSURE))
    if a.report or (a.backfill and not a.targets_only):
        print('\n'.join(report_lines(rows, 40)))


if __name__ == '__main__':
    main()
