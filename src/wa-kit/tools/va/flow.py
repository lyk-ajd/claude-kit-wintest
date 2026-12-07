"""업무 흐름: 쌓인 지식을 일 단위로 다시 분류해 두고, 새 회의가 생기면 맞는 흐름에 넣는다. 판단은 Claude, 기계는 후보만.

기록(회의 1건)은 그대로 두고, 기록의 지식 조각(결정 · 할 일 · 사실 · 아이디어 · 미결)을 여러 회의에 걸친 '일' 단위 흐름으로 묶는다.
판단은 Claude(설정의 claude_model · claude_effort), 기계(한국어 임베딩, 이 맥 안에서)는 후보 고르기만, 쓰기는 이 모듈.
  assign(kb, rec)  새 기록 1건의 조각을 흐름에 넣는다. Claude 1번. 녹음 처리 끝에 부른다.
  catchup(kb)      아직 안 넣은 기록을 날짜 순으로 assign (밤 정리: 처리 중 실패한 것 보충).
  roast(kb)        밤 정리: 그날 바뀐 흐름과 보류를 다시 본다(합치기 · 나누기 · 옮기기 · 보류 풀기 · 상태 · 끝남 · 공유본 이름). Claude 1번.
  render(kb)       flows/<이름>.md · views/흐름.md (kb.rebuild 가 부른다. Claude 안 씀)
  seed(kb, path)   흐름 시험 결과(result.json)로 처음 깔기 (작성자가 쓰던 시험 도구 tools/flow/ 는 이 사본에서 뺐다. 보통 안 쓴다)
  setup()          임베딩 전용 venv(VA_HOME/engines/st) · 모델(VA_HOME/models/bge-m3-ko). 없으면 기계 후보 없이 Claude 가 흐름 목록만 보고 정한다.
저장: .va/flows.json = {flows: {T01: 흐름}, place: {조각 id: {to, why, at}}, done: [기록 id], touched: [흐름 id], fail: {기록 id: 횟수}, roast_last}
흐름 = {id, name, desc, state, status(진행 · 끝남), members: [조각 id], born, updated, name_public, desc_public, state_public, merged_into}
시험(2026-11-08, 기록 16건 조각 357개): 기계 1순위 = Claude 판단 49%, 3순위 안 77%, 8순위 안 99% → 기계는 후보만.
"""
import hashlib
import json
import os
import subprocess
import time
from datetime import datetime
from pathlib import Path

import numpy as np

from . import core, llm

KINDS = [('decisions', '결정'), ('actions', '할 일'), ('facts', '사실'), ('ideas', '아이디어'), ('open_questions', '미결')]
FULL_MAX = 60        # 진행 중 흐름이 이보다 많으면 기계 후보 흐름만 자세히 주고 나머지는 이름만(토큰 줄이기)
CAND_K = 8           # 그때 조각마다 자세히 줄 후보 수(시험: 8순위 안 99%)
RECENT_K = 15        # 그때 후보와 함께 자세히 줄 최근 흐름 수
HOLD_MAX = 60        # 볶기에 주는 보류 조각 수(최근 것부터)
FAIL_MAX = 3         # 한 기록 넣기가 이만큼 실패하면 더 부르지 않는다(로그만)
EMB_ENV, EMB_DIR, EMB_REPO = 'st', 'bge-m3-ko', 'dragonkue/BGE-m3-ko'
EMB_REVISION = '7074d66aa46562342193ca4feb3d89bf9dad71b4'   # 모델 커밋 고정(받을 때 이 판만 받는다)
EMB_PKGS = ['sentence-transformers==6.2.0', 'torch==2.15.0']
WORKER = Path(__file__).with_name('emb_worker.py')


def log(msg):
    core.log(msg)


def now():
    return f'{datetime.now():%Y-%m-%d %H:%M}'


# ── 저장 ──────────────────────────────────────────────────
def load(kb):
    d = kb.j('flows.json', {})
    for k, v in (('flows', {}), ('place', {}), ('done', []), ('touched', []), ('fail', {})):
        d.setdefault(k, v)
    return d


def save(kb, d):
    kb.wj('flows.json', d)


def fragments(kb, recs=None):
    """조각 id → {id, kind, text, ts, rec, date, sens, owner, due, x(원래 항목)}"""
    out = {}
    for r in recs if recs is not None else kb.all_records():
        for key, ko in KINDS:
            for x in r.get(key) or []:
                t = (x.get('text') or '').strip()
                if t and x.get('id'):
                    out[x['id']] = {'id': x['id'], 'kind': ko, 'text': t, 'ts': x.get('ts'), 'rec': r['id'], 'date': r['date'],
                                    'sens': bool(r.get('sensitive')), 'owner': x.get('owner') or x.get('by'), 'due': x.get('due'), 'x': x}
    return out


def live(d):
    return [t for t in d['flows'].values() if t['members'] and not t.get('merged_into')]


def follow(d, tid):
    """합쳐진 흐름 id 면 받은 흐름 id 로."""
    seen = set()
    while tid in d['flows'] and d['flows'][tid].get('merged_into') and tid not in seen:
        seen.add(tid); tid = d['flows'][tid]['merged_into']
    return tid


def new_id(d):
    n = max([int(k[1:]) for k in d['flows'] if k[1:].isdigit()] or [0]) + 1
    return f'T{n:02d}'


def prune(d, F, rec_ids):
    """다시 처리 등으로 없어진 조각 · 기록을 흐름에서 뺀다."""
    for t in d['flows'].values():
        t['members'] = [m for m in t['members'] if m in F]
    d['place'] = {f: p for f, p in d['place'].items() if f in F}
    d['done'] = [r for r in d['done'] if r in rec_ids]
    d['fail'] = {r: n for r, n in d['fail'].items() if r in rec_ids}


# ── 기계: 한국어 임베딩 (후보 고르기만) ──────────────────────
def emb_python():
    return core.venv_python(core.VA_HOME / 'engines' / EMB_ENV)


def emb_dir():
    return core.MODELS / EMB_DIR


def emb_ready():
    return emb_python().exists() and (emb_dir() / 'config.json').exists()


def setup():
    """임베딩 전용 venv · 모델. 여러 번 해도 안전(있는 것은 건너뜀). 받아쓰기 엔진과 같은 방식(asr.setup)."""
    py = emb_python()
    if not py.exists():
        py.parent.parent.parent.mkdir(parents=True, exist_ok=True)
        core.sh([core.base_python(), '-m', 'venv', py.parent.parent])
        core.sh([py, '-m', 'pip', 'install', '-q', *EMB_PKGS])
    if not (emb_dir() / 'config.json').exists():
        core.sh([py, '-I', '-c', 'import sys; from huggingface_hub import snapshot_download; snapshot_download(sys.argv[1], revision=sys.argv[3], local_dir=sys.argv[2])',
                 EMB_REPO, emb_dir(), EMB_REVISION])
    return f'흐름 임베딩 준비됨 ({emb_dir()})'


def _hash(t):
    return hashlib.md5(t.encode()).hexdigest()[:12]


def vectors(F, s=None):
    """조각 id → 단위 벡터. 계산한 것은 state/flow_emb.npz 에 둔다(글이 바뀐 조각만 다시).
    준비 안 됐거나 실패하면 빈 사전: 그러면 Claude 가 흐름 목록만 보고 정한다(흐름이 FULL_MAX 넘기 전에는 차이 없음)."""
    s = s or core.settings()
    if os.environ.get('VA_FAKE_LLM') or os.environ.get('VA_FAKE_FLOW') or not s.get('flow_emb', True) or not emb_ready():
        return {}
    p = core.STATE / 'flow_emb.npz'
    cache = {}
    if p.exists():
        try:
            z = np.load(p, allow_pickle=False)
            cache = {str(k): (str(h), v) for k, h, v in zip(z['ids'], z['hash'], z['vec'])}
        except Exception:
            cache = {}
    need = [f for f in F.values() if f['id'] not in cache or cache[f['id']][0] != _hash(f['text'])]
    if need:
        job = core.STATE / 'flow-emb'; job.mkdir(parents=True, exist_ok=True)
        (job / 'job.json').write_text(json.dumps({'model': str(emb_dir()), 'texts': [f['text'] for f in need], 'out': str(job / 'out.npy')},
                                                 ensure_ascii=False))
        t0 = time.time()
        try:
            r = subprocess.run([str(emb_python()), '-I', str(WORKER), str(job / 'job.json')], capture_output=True, text=True, errors='replace', timeout=900)
            if r.returncode:
                raise RuntimeError((r.stderr or r.stdout)[-300:])
            V = np.load(job / 'out.npy')
        except Exception as e:
            log(f'  흐름 임베딩 실패 → 기계 후보 없이 진행: {type(e).__name__}: {str(e)[:160]}')
            return {}
        for f, v in zip(need, V):
            cache[f['id']] = (_hash(f['text']), v)
        ids = list(cache)
        np.savez(p, ids=np.array(ids), hash=np.array([cache[i][0] for i in ids]), vec=np.stack([cache[i][1] for i in ids]).astype(np.float32))
        log(f'  흐름 임베딩 {len(need)}개 {time.time() - t0:.0f}초')
    return {i: cache[i][1] for i in F if i in cache}


def centroids(flows, V):
    out = {}
    for t in flows:
        M = [V[m] for m in t['members'] if m in V]
        if M:
            M = np.stack(M); c = M.mean(0)
            out[t['id']] = (M, c / (np.linalg.norm(c) or 1))
    return out


def ranking(v, cents):
    """흐름 점수(높은 순) = 0.5 · 흐름 중심과의 코사인 + 0.5 · 가장 가까운 조각과의 코사인."""
    return sorted(((tid, round(float(0.5 * (c @ v) + 0.5 * (M @ v).max()), 3)) for tid, (M, c) in cents.items()), key=lambda x: -x[1])


# ── Claude 에게 주는 모양 ─────────────────────────────────────
def label(f):
    d = f['date']
    return f"[{int(d[5:7])}/{int(d[8:10])} {d[11:16]}] {f['text']}"


def ordered(t, F):
    return sorted((F[m] for m in t['members'] if m in F), key=lambda f: (f['date'], str(f.get('ts') or '')))


def brief(t, F):
    mem = ordered(t, F)
    return {'id': t['id'], 'name': t['name'], 'desc': t.get('desc', ''), 'state': t.get('state', ''), 'status': t.get('status', '진행'),
            'n': len(mem), '결정': [[m['id'], label(m)] for m in mem if m['kind'] == '결정'][-6:],
            '예': [label(m) for m in mem if m['kind'] != '결정'][-3:]}


def full(t, F, cap=60):
    mem = ordered(t, F)
    return {'id': t['id'], 'name': t['name'], 'desc': t.get('desc', ''), 'state': t.get('state', ''), 'status': t.get('status', '진행'),
            'n': len(mem), '조각': [[m['id'], m['kind'], label(m), m['sens']] for m in mem[-cap:]]}


def ask(text, s):
    """시험: VA_FAKE_FLOW 에 준비한 답. 녹음 처리 시험(VA_FAKE_LLM)일 때는 흐름을 건너뛴다(그 답은 기록 정리용)."""
    if os.environ.get('VA_FAKE_FLOW'):
        return json.loads(Path(os.environ['VA_FAKE_FLOW']).read_text())
    if os.environ.get('VA_FAKE_LLM'):
        return None
    return llm.ask_json(text, s)


# ── 지금 상태 글 길이 ─────────────────────────────────────────
# 11-08: 프롬프트에 "200자 안쪽" 이라 해도 긴 회의 뒤에는 851자(T10) · 678자(T21)가 나왔고, 흐름 30개 중 17개가 300자를 넘었다(합계 1만 720자).
# 이 글은 넣기 · 볶기 때마다 Claude 에게 다시 가고 앱 "지금" 에도 보이므로, 넘으면 글만 따로 보내 한 번에 줄인다(글만 보내 싸다).
STATE_MAX = 300


def shorten(kb, flows, ids=None, s=None):
    """state · state_public 이 STATE_MAX 를 넘는 흐름(ids 없으면 전부)을 Claude 1번으로 줄인다. 줄인 개수."""
    s = s or core.settings(kb.root)
    items = [{'key': f"{t['id']}:{k}", 'name': t['name'], 'len': len(t[k]), 'text': t[k]}
             for t in flows.values() if (ids is None or t['id'] in ids) and t.get('members') and not t.get('merged_into')
             for k in ('state', 'state_public') if len(t.get(k) or '') > STATE_MAX]
    if not items:
        return 0
    t0 = time.time()
    res = ask(llm.prompt('flow_shorten', items=items), s)
    n = 0
    for x in (res or {}).get('state') or []:
        tid, _, k = str((x or {}).get('key', '')).partition(':')
        new = core.nodash(str(x.get('state') or '').strip())
        if tid in flows and k in ('state', 'state_public') and new and len(new) < len(flows[tid].get(k) or ''):
            flows[tid][k] = new; n += 1
    log(f"  흐름 상태 줄이기: {len(items)}개 중 {n}개({sum(i['len'] for i in items)}자 → "
        f"{sum(len(flows[i['key'].split(':')[0]].get(i['key'].split(':')[1]) or '') for i in items)}자), {time.time() - t0:.0f}초")
    return n


# ── 넣기 ──────────────────────────────────────────────────
def assign(kb, rec, d=None, F=None, V=None, s=None):
    """새 기록 1건의 조각을 흐름에 넣는다. d 를 주면 저장은 부른 쪽이 한다. 돌려주는 것: 요약 사전 또는 None(건너뜀)."""
    s = s or core.settings(kb.root)
    if not s.get('flows', True):
        return None
    own = d is None
    d = load(kb) if own else d
    F = fragments(kb) if F is None else F
    ids = [f for f, x in F.items() if x['rec'] == rec['id'] and f not in d['place']]
    if rec['id'] in d['done'] and not ids:     # 다시 정리해 id 가 같은 기록이면 done 에 있어도 새 조각은 넣는다
        return None
    if not ids:
        d['done'] += [rec['id']] if rec['id'] not in d['done'] else []
        if own:
            save(kb, d)
        return {'frags': 0, 'touched': [], 'new': 0, 'hold': 0, 'skip': 0, 'sec': 0}
    flows = d['flows']
    lv = live(d)
    active = [t for t in lv if t.get('status', '진행') != '끝남']
    V = vectors(F, s) if V is None else V
    cents = centroids(lv, V)
    rank = {f: (ranking(V[f], cents) if f in V else []) for f in ids}
    if len(active) <= FULL_MAX:
        detail = active
    else:
        pick = {tid for f in ids for tid, _ in rank[f][:CAND_K]}
        pick |= {t['id'] for t in sorted(active, key=lambda t: t.get('updated', ''))[-RECENT_K:]}
        detail = [t for t in active if t['id'] in pick]
    shown = {t['id'] for t in detail}
    other = [{'id': t['id'], 'name': t['name'], 'status': t.get('status', '진행')} for t in lv if t['id'] not in shown]
    md = rec.get('minutes_data') or {}
    later = max((t.get('updated') or '' for t in lv), default='') > rec['date']
    rv = {'id': rec['id'], '날짜': rec['date'], '종류': rec.get('source'), '제목': md.get('title') or rec.get('title'),
          **({'늦게 받은 녹음': '흐름에 이보다 나중 기록이 이미 있다'} if later else {}),
          '요약': md.get('summary') or rec.get('summary') or [], '안건': [a.get('title') for a in md.get('agenda') or [] if isinstance(a, dict)],
          '화자': {lab: (sp or {}).get('name', '미상') for lab, sp in (rec.get('speakers') or {}).items()}}
    fv = [{'id': f, 'kind': F[f]['kind'], 'text': F[f]['text'], **({'cand': rank[f][:3]} if rank[f] else {})} for f in ids]
    text = llm.prompt('flow_assign', flows=[brief(t, F) for t in detail], other=other, record=rv, frags=fv)
    t0 = time.time()
    res = ask(text, s)
    if res is None:
        return None
    sec = time.time() - t0
    keymap = {}
    for nt in res.get('new_topics') or []:
        if not isinstance(nt, dict) or not nt.get('name'):
            continue
        tid = new_id(d)
        flows[tid] = {'id': tid, 'name': nt['name'], 'desc': nt.get('desc', ''), 'state': '', 'status': '진행', 'members': [],
                      'born': rec['id'], 'updated': rec['date']}
        keymap[nt.get('key') or tid] = tid
    got = {a['id']: a for a in res.get('assign') or [] if isinstance(a, dict) and a.get('id') in rank}
    at = now()
    touched = set()
    for f in ids:
        a = got.get(f) or {'to': 'hold', 'why': '답에 없음'}
        to = follow(d, keymap.get(a.get('to'), a.get('to')))
        if to in flows:
            flows[to]['members'].append(f)
            if flows[to].get('status') == '끝남':
                flows[to]['status'] = '진행'
            touched.add(to)
            d['place'][f] = {'to': to, 'at': at}
        else:
            d['place'][f] = {'to': 'skip' if to == 'skip' else 'hold', 'why': a.get('why') or '', 'at': at}
    frag = kb.j('fragments.json', {})
    sup = 0
    for x in res.get('supersedes') or []:
        new, old = (x or {}).get('id'), (x or {}).get('old')
        # 둘 다 결정, 둘 중 하나는 이번 기록, 서로 다른 기록, 바꾼 쪽이 더 나중(늦게 받은 녹음이면 나중 결정이 이번 결정을 바꾼 것일 수 있다)
        if (new in F and old in F and F[new]['kind'] == F[old]['kind'] == '결정' and rec['id'] in (F[new]['rec'], F[old]['rec'])
                and F[new]['rec'] != F[old]['rec'] and F[new]['date'] > F[old]['date'] and not frag.get(old, {}).get('superseded_by')):
            frag.setdefault(old, {})['superseded_by'] = new
            frag[old]['superseded_how'] = x.get('how', '')
            sup += 1
    if sup:
        kb.wj('fragments.json', frag)
    for st in res.get('state') or []:
        tid = follow(d, keymap.get((st or {}).get('to'), (st or {}).get('to')))
        if tid in touched and st.get('state'):
            flows[tid]['state'] = st['state']
    for tid in touched:
        flows[tid]['updated'] = max(flows[tid].get('updated') or '', rec['date'])
    for tid in [k for k in keymap.values() if not flows[k]['members']]:
        del flows[tid]                       # 만들기만 하고 아무것도 안 넣은 새 흐름
    try:
        shorten(kb, flows, touched, s)
    except Exception as e:                   # 줄이기가 실패해도 넣은 것은 그대로(밤 볶기에서 다시 줄인다)
        if core.transient(e):
            raise
        log(f'  흐름 상태 줄이기 실패: {type(e).__name__}: {str(e)[:120]}')
    d['touched'] = sorted(set(d['touched']) | touched)
    d['done'] += [rec['id']] if rec['id'] not in d['done'] else []
    d['fail'].pop(rec['id'], None)
    if own:
        save(kb, d)
    out = {'frags': len(ids), 'touched': sorted(touched), 'new': sum(1 for k in keymap.values() if k in flows),
           'hold': sum(d['place'][f]['to'] == 'hold' for f in ids), 'skip': sum(d['place'][f]['to'] == 'skip' for f in ids),
           'sup': sup, 'sec': round(sec)}
    log(f"  흐름: {rec['id'][:40]} 조각 {out['frags']} → 흐름 {len(touched)}곳(새 {out['new']}), 보류 {out['hold']}, "
        f"흐름 아님 {out['skip']}, 바뀐 결정 {sup}, {sec:.0f}초")
    return out


def catchup(kb, recs=None):
    """아직 안 넣은 기록을 날짜 순으로. 잠깐 실패(인터넷 · 서버)면 멈추고 다음에, 다른 실패는 FAIL_MAX 번까지 다음 밤에 다시."""
    s = core.settings(kb.root)
    if not s.get('flows', True):
        return 0
    allrecs = kb.all_records()
    recs = sorted(recs if recs is not None else allrecs, key=lambda r: r['date'])
    d = load(kb)
    F = fragments(kb, allrecs)
    prune(d, F, {r['id'] for r in allrecs})
    todo = [r for r in recs if r['id'] not in d['done'] and d['fail'].get(r['id'], 0) < FAIL_MAX]
    if not todo:
        save(kb, d)
        return 0
    V = vectors(F, s)
    n = 0
    for r in todo:
        core.heartbeat()
        try:
            if assign(kb, r, d, F, V, s) is not None:
                n += 1
        except Exception as e:
            d['fail'][r['id']] = d['fail'].get(r['id'], 0) + 1
            log(f"  흐름 넣기 실패 {r['id'][:40]} ({d['fail'][r['id']]}번째): {type(e).__name__}: {str(e)[:160]}")
            save(kb, d)
            if core.transient(e):
                break
            continue
        save(kb, d)
    return n


# ── 볶기 (밤 정리) ────────────────────────────────────────────
def roast(kb):
    s = core.settings(kb.root)
    if not s.get('flows', True):
        return None
    d = load(kb)
    recs = kb.all_records()
    F = fragments(kb, recs)
    prune(d, F, {r['id'] for r in recs})
    flows = d['flows']
    last = d.get('roast_last') or ''
    touched = [flows[t] for t in dict.fromkeys(follow(d, t) for t in d['touched']) if t in flows and flows[t]['members']
               and not flows[t].get('merged_into')]
    holds = sorted((f for f, p in d['place'].items() if p['to'] == 'hold'), key=lambda f: (F[f]['date'], f))
    new_holds = [f for f in holds if (d['place'][f].get('at') or '') > last]
    if not touched and not new_holds:
        save(kb, d)
        log('흐름 볶기: 바뀐 흐름 · 새 보류 없음 → 건너뜀')
        return None
    lv = live(d)
    tids = {t['id'] for t in touched}
    others = [t for t in lv if t['id'] not in tids]
    V = vectors(F, s)
    cents = centroids(lv, V)
    near = []
    for t in touched:
        if t['id'] not in cents:
            continue
        c = cents[t['id']][1]
        sc = sorted(((o['id'], round(float(c @ cents[o['id']][1]), 3)) for o in lv if o['id'] != t['id'] and o['id'] in cents), key=lambda x: -x[1])
        near += [[t['id'], o, v] for o, v in sc[:3]]
    hv = []
    for f in holds[-HOLD_MAX:]:
        x = {'id': f, 'kind': F[f]['kind'], 'text': label(F[f]), 'why': d['place'][f].get('why', ''), 'sens': F[f]['sens']}
        if f in V:
            x['cand'] = ranking(V[f], cents)[:3]
        hv.append(x)
    text = llm.prompt('flow_roast', touched=[full(t, F) for t in touched],
                      others=[{'id': t['id'], 'name': t['name'], 'desc': t.get('desc', ''), 'state': t.get('state', ''),
                               'status': t.get('status', '진행'), 'n': len(t['members'])} for t in others],
                      near=near, holds=hv)
    t0 = time.time()
    res = ask(text, s)
    if res is None:
        return None
    sec = time.time() - t0
    ops = {'merge': 0, 'split': 0, 'move': 0, 'hold': 0, 'topics': 0}
    keymap = {}
    at = now()

    def put(f, to):
        old = (d['place'].get(f) or {}).get('to')
        if old in flows and f in flows[old]['members']:
            flows[old]['members'].remove(f)
        flows[to]['members'].append(f)
        d['place'][f] = {'to': to, 'at': at}

    for sp in res.get('split') or []:
        src = flows.get(follow(d, (sp or {}).get('from')))
        if not src or not sp.get('name'):
            continue
        tid = new_id(d)
        flows[tid] = {'id': tid, 'name': sp['name'], 'desc': sp.get('desc', ''), 'state': '', 'status': '진행', 'members': [],
                      'born': 'split:' + src['id'], 'updated': src.get('updated', '')}
        keymap[sp.get('key') or tid] = tid
        for f in sp.get('ids') or []:
            if f in src['members']:
                put(f, tid)
        if flows[tid]['members']:
            ops['split'] += 1
    for m in res.get('merge') or []:
        into = flows.get(follow(d, keymap.get((m or {}).get('into'), (m or {}).get('into'))))
        if not into:
            continue
        for sid in m.get('from') or []:
            src = flows.get(follow(d, keymap.get(sid, sid)))
            if not src or src is into:
                continue
            for f in list(src['members']):
                put(f, into['id'])
            src['merged_into'] = into['id']
            src['merge_why'] = m.get('why', '')
            into['updated'] = max(into.get('updated') or '', src.get('updated') or '')
            ops['merge'] += 1
    for kind, key in (('move', 'move'), ('hold', 'hold_resolve')):
        for mv in res.get(key) or []:
            f, to = (mv or {}).get('id'), follow(d, keymap.get((mv or {}).get('to'), (mv or {}).get('to')))
            if f not in F:
                continue
            if to in flows and not flows[to].get('merged_into'):
                put(f, to)
                flows[to]['updated'] = max(flows[to].get('updated') or '', F[f]['date'])
                ops[kind] += 1
            elif kind == 'hold' and f in d['place'] and mv.get('why'):
                d['place'][f]['why'] = mv['why']
    for tm in res.get('topics') or []:
        t = flows.get(follow(d, keymap.get((tm or {}).get('id'), (tm or {}).get('id'))))
        if not t:
            continue
        t.update({k: tm[k] for k in ('name', 'desc', 'state', 'name_public', 'desc_public', 'state_public') if isinstance(tm.get(k), str)})
        if tm.get('status') in ('진행', '끝남'):
            t['status'] = tm['status']
        ops['topics'] += 1
    for tid in [k for k in keymap.values() if not flows[k]['members']]:
        del flows[tid]
    try:
        shorten(kb, flows, None, s)          # 밤에는 오늘 안 바뀐 흐름의 긴 글까지 같이 줄인다
    except Exception as e:
        log(f'  흐름 상태 줄이기 실패: {type(e).__name__}: {str(e)[:120]}')
    d['touched'] = []
    d['roast_last'] = at
    save(kb, d)
    log(f"흐름 볶기: 바뀐 흐름 {len(touched)} · 보류 {len(hv)} → 합침 {ops['merge']}, 나눔 {ops['split']}, 옮김 {ops['move']}, "
        f"보류 풂 {ops['hold']}, 상태 {ops['topics']}, {sec:.0f}초")
    return ops


# ── 처음 깔기: 시험 결과에서 ────────────────────────────────────
def seed(kb, path):
    r = json.loads(Path(path).read_text())
    d = load(kb)
    if d['flows']:
        return f"이미 흐름 {len(d['flows'])}개가 있어 건너뜀(.va/flows.json 을 지우고 다시)"
    F = fragments(kb)
    for tid, t in r['topics'].items():
        mem = [m for m in t['members'] if m in F]
        if not mem:
            continue
        flows = d['flows']
        flows[tid] = {'id': tid, 'name': t['name'], 'desc': t.get('desc', ''), 'state': t.get('state', ''), 'status': '진행', 'members': mem,
                      'born': t.get('born', ''), 'updated': max(F[m]['date'] for m in mem)}
        for k in ('name_public', 'desc_public', 'state_public'):
            if t.get(k) is not None:
                flows[tid][k] = t[k]
    at = r.get('made') or now()
    for f, x in r['frags'].items():
        if f not in F:
            continue
        to = x.get('to')
        if to in d['flows']:
            d['place'][f] = {'to': to, 'at': at}
        elif to in ('hold', 'skip'):
            d['place'][f] = {'to': to, 'why': x.get('why') or '', 'at': at}
    d['done'] = [x['id'] for x in r['records']]
    d['roast_last'] = at
    save(kb, d)
    return f"흐름 {len(d['flows'])}개, 조각 {len(d['place'])}개를 시험 결과에서 깔았다(기록 {len(d['done'])}건)"


# ── 사람용 페이지 (Claude 안 씀) ────────────────────────────────
def page_name(t, used):
    from .kb import slug
    base = slug(t['name'], 60)
    name = base if base not in used else f"{base}-{t['id']}"
    used.add(name)
    return name


def render(kb, recs=None):
    """flows/<이름>.md(흐름 한 장) · views/흐름.md(모아 보기). 민감 조각은 '(민감)' 표시, 민감 조각이 섞인 흐름은 공유할 때 쓸 이름 · 상태도."""
    from .kb import fm
    p = kb.root / '.va/flows.json'
    if not p.exists():
        return
    d = load(kb)
    recs = recs if recs is not None else kb.all_records()
    byid = {r['id']: r for r in recs}
    F = fragments(kb, recs)
    out = kb.root / 'flows'; out.mkdir(exist_ok=True)
    frag = kb.j('fragments.json', {})
    used, rows, written = set(), [], set()

    def link(f):
        rel = kb.rec_path(f['rec']).relative_to(kb.root).as_posix()   # 윈도우에서도 기록 링크는 / 로
        return f"`{rel}`" + (f" `{f['ts']}`" if f.get('ts') else '')

    def who(f):
        o = f.get('owner')
        if o and len(o) <= 2 and o.isupper():
            n = ((byid.get(f['rec'], {}).get('speakers') or {}).get(o) or {}).get('name')
            return n if n and n != '미상' else f"{int(f['date'][5:7])}/{int(f['date'][8:10])} 회의 {o}"
        return o

    def line(f):
        tag = ' (민감)' if f['sens'] else ''
        if f['kind'] == '결정':
            sup = frag.get(f['id'], {}).get('superseded_by')
            body = f"~~{f['text']}~~ (바뀜 → {sup})" if sup else f"✅ {f['text']}"
            return f"- {body}{tag} · {link(f)}"
        if f['kind'] == '할 일':
            st = kb.status(f['x'])
            box = '[ ]' if st == '열림' else '[x]'
            meta = (f" · 담당 {who(f)}" if who(f) else '') + (f" 📅 {f['due']}" if f.get('due') else '') + ('' if st == '열림' else f' ({st})')
            return f"- {box} {f['text']}{meta}{tag} · {link(f)}"
        if f['kind'] == '미결':
            st = kb.status(f['x'])
            return f"- ❓ {f['text']}" + ('' if st == '열림' else f' ({st})') + f"{tag} · {link(f)}"
        return f"- {f['text']}{tag} · {link(f)}"

    for t in sorted(live(d), key=lambda t: (t.get('status') == '끝남', t.get('updated') or ''), reverse=False):
        mem = ordered(t, F)
        if not mem:
            continue
        rids = list(dict.fromkeys(m['rec'] for m in mem))
        n_sens = sum(m['sens'] for m in mem)
        sens = '전부' if n_sens == len(mem) else ('일부' if n_sens else '없음')
        name = page_name(t, used)
        groups = [('결정', [m for m in mem if m['kind'] == '결정']),
                  ('열린 할 일', [m for m in mem if m['kind'] == '할 일' and kb.status(m['x']) == '열림']),
                  ('못 정한 것', [m for m in mem if m['kind'] == '미결' and kb.status(m['x']) == '열림']),
                  ('사실 · 아이디어', [m for m in mem if m['kind'] in ('사실', '아이디어')]),
                  ('끝난 할 일 · 풀린 질문', [m for m in mem if m['kind'] in ('할 일', '미결') and kb.status(m['x']) != '열림'])]
        head = {'type': 'flow', 'id': t['id'], 'name': t['name'], 'status': t.get('status', '진행'), 'updated': t.get('updated', ''),
                'records': rids, 'sensitive': sens, 'state': t.get('state', ''), 'desc': t.get('desc', '')}
        if sens == '일부':                    # 공유용(민감 기록 내용을 뺀 것): 데스크톱 연결 get_flow(public) · 모아 보기가 쓴다
            head.update({k: t.get(k) or '' for k in ('name_public', 'desc_public', 'state_public')})
        body = [fm(head), f"# {t['name']}", '']
        if t.get('state'):
            body += [f"> **지금** {t['state']}", '']
        body += [f"하는 일: {t.get('desc', '')}", '',
                 f"{'끝남' if t.get('status') == '끝남' else '진행 중'} · 기록 {len(rids)}건 · 조각 {len(mem)}개"
                 + (f" (민감 기록 조각 {n_sens}개)" if n_sens else '') + f" · 마지막 {t.get('updated', '')[:10]}", '']
        for title, items in groups:
            if items:
                body += [f'## {title}', *[line(m) for m in items], '']
        body += ['## 나온 기록']
        for rid in rids:
            r = byid.get(rid) or {}
            n = sum(1 for m in mem if m['rec'] == rid)
            body.append(f"- {r.get('date', '')} [[{kb.rec_path(rid).relative_to(kb.root).with_suffix('').as_posix()}|{r.get('title', rid)}]] · 조각 {n}"
                        + (' (민감)' if r.get('sensitive') else ''))
        body.append('')
        if sens == '일부' and (t.get('name_public') or t.get('state_public')):
            body += ['## 공유할 때 (민감 기록 내용을 뺀 이름 · 설명 · 상태)', f"- 이름: {t.get('name_public') or t['name']}",
                     f"- 하는 일: {t.get('desc_public', '')}", f"- 지금: {t.get('state_public', '')}", '']
        (out / f'{name}.md').write_text(core.nodash('\n'.join(body)))
        written.add(f'{name}.md')
        rows.append((t, name, len(rids), sens))
    for f in out.glob('*.md'):
        if f.name not in written:
            f.unlink()
    holds = [F[f] for f, x in d['place'].items() if x['to'] == 'hold' and f in F]
    holds.sort(key=lambda f: (f['date'], f['id']), reverse=True)
    live_rows = [r for r in rows if r[0].get('status', '진행') != '끝남']
    done_rows = [r for r in rows if r[0].get('status') == '끝남']
    v = ['# 업무 흐름 (여러 회의에 걸친 일, 자동 생성)', '',
         f'흐름 {len(rows)}개(진행 {len(live_rows)} · 끝남 {len(done_rows)}) · 어느 흐름인지 보류 중인 조각 {len(holds)}개', '']

    def vrow(t, name, n, sens):
        # 모아 보기는 다른 views 처럼 민감 기록 내용을 넣지 않는다: 민감 조각만 있으면 이름만, 섞였으면 공유용 상태
        if sens == '전부':
            return f"- [[flows/{name}|{t['name']}]] · 기록 {n}건 · 마지막 {(t.get('updated') or '')[:10]} · 민감 기록에서만 나옴(내용은 흐름 페이지)"
        st = t.get('state_public') if sens == '일부' else t.get('state')
        return (f"- [[flows/{name}|{t['name'] if sens == '없음' else (t.get('name_public') or t['name'])}]] · 기록 {n}건 · 마지막 {(t.get('updated') or '')[:10]}"
                + (f" · {st}" if st else (' · 민감 기록이 섞여 상태는 흐름 페이지에서' if sens == '일부' else '')))
    v += ['## 진행 중', *([vrow(*r) for r in sorted(live_rows, key=lambda r: r[0].get('updated') or '', reverse=True)] or ['- 없음']), '']
    if done_rows:
        v += ['## 끝남', *[vrow(*r) for r in sorted(done_rows, key=lambda r: r[0].get('updated') or '', reverse=True)], '']
    if holds:
        v += ['## 보류 (어느 흐름인지 아직 모름, 최근 30개)']
        v += [f"- {f['text']} · {link(f)} · {d['place'][f['id']].get('why', '')}" for f in holds if not f['sens']][:30]
        if any(f['sens'] for f in holds):
            v.append(f"- 그 밖에 민감 기록 조각 {sum(f['sens'] for f in holds)}개(내용은 기록에서)")
        v.append('')
    (kb.root / 'views').mkdir(exist_ok=True)
    (kb.root / 'views/흐름.md').write_text(core.nodash('\n'.join(v)))


def index_rows(kb):
    """kb.sqlite 의 flows · flow_members 표에 넣을 줄."""
    p = kb.root / '.va/flows.json'
    if not p.exists():
        return [], []
    d = load(kb)
    fl = [(t['id'], t['name'], t.get('status', '진행'), t.get('state', ''), t.get('updated', ''), t.get('desc', '')) for t in live(d)]
    mem = [(t['id'], m) for t in live(d) for m in t['members']]
    return fl, mem
