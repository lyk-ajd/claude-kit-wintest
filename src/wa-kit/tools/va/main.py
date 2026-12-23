"""voice-archive 실행 진입점: python -m va <명령>
  init | process | nightly | morning | weekly | eval | regress | demo
  engines | engine-setup <이름> | engine-try <이름> <작업 폴더> [시작초 길이초]   (받아쓰기 엔진, asr.py)"""
import json, os, re, shutil, subprocess, sys, time, traceback
from datetime import date, datetime, timedelta
from pathlib import Path

import numpy as np

from . import core, evaluate, flow, llm
from .core import log
from .kb import KB, Voices, slug, SOURCE_KO, ENTITY_DIRS
from .todo import Todo
from . import minutes as minutes_md

AUDIO = {'.m4a', '.mp3', '.wav', '.aac', '.amr', '.3gp', '.ogg', '.opus', '.flac', '.mp4'}
CALL_NAME = re.compile(r'(?:통화\s*녹음|Call\s*recording)\s*(.+?)_(\d{6})_(\d{6})', re.I)
STAMP = re.compile(r'(?<!\d)(\d{6})_(\d{6})(?!\d)')   # 11-11: '통화 녹음 <전화번호>_261110_220259' 에서 전화번호 뒤 6자리를 날짜로 잡아 처리가 멈췄다


class NoSpeech(Exception):
    """말이 없는 녹음(잘못 누른 녹음·몇 초짜리 ARS 등), 실패가 아니라 조용히 건너뛴다."""
DRY = bool(os.environ.get('VA_DRY'))


def notify(title, msg):
    if DRY or os.environ.get('VA_QUIET'):
        log(f'(알림 생략) {title}: {msg}'); return
    if core.IS_WIN:     # 윈도우: 알림 센터 토스트(win/notify.ps1, Windows PowerShell 5.1 의 WinRT). 못 띄우면 기록만
        ps = core.AGENT_HOME / 'win' / 'notify.ps1'
        try:
            r = subprocess.run(['powershell.exe', '-NoProfile', '-NonInteractive', '-ExecutionPolicy', 'Bypass', '-WindowStyle', 'Hidden', '-File', str(ps)],
                               env=dict(os.environ, VA_NOTE_TITLE=title, VA_NOTE_TEXT=msg), capture_output=True, timeout=30,
                               creationflags=getattr(subprocess, 'CREATE_NO_WINDOW', 0))
            if r.returncode != 0:
                log(f'(알림 못 띄움) {title}: {msg}')
        except Exception as e:
            log(f'(알림 못 띄움: {type(e).__name__}) {title}: {msg}')
        return
    subprocess.run(['osascript', '-e', f'display notification {json.dumps(msg)} with title {json.dumps(title)}'], capture_output=True)


def parse_name(f):
    m = CALL_NAME.search(f.stem); contact = m.group(1).strip() if m else None
    if contact and re.fullmatch(r'[\d\-+ ]+', contact):
        contact = None                      # 저장 안 된 번호
    st = STAMP.search(f.stem)
    try:
        dt = datetime.strptime(''.join(st.groups()), '%y%m%d%H%M%S') if st else None
    except ValueError:                      # 이름 하나가 이상해도 받은 편지함 전체가 멈추지 않게 파일 시각으로
        dt = None
    dt = dt or datetime.fromtimestamp(f.stat().st_mtime)
    return dt, contact


# ── Claude 에게 줄 맥락 ─────────────────────────────────────
def made_at(it):
    """내 할 일이 처음 나온 때 'YYYY-MM-DD HH:MM'(근거 기록 id 앞부분). 근거가 없으면(직접 쓴 것) 만든 날의 끝."""
    ev = sorted(e['record'] for e in it.get('evidence') or [] if isinstance(e, dict) and re.match(r'\d{4}-\d\d-\d\d-\d{4}', e.get('record') or ''))
    return f'{ev[0][:10]} {ev[0][11:13]}:{ev[0][13:15]}' if ev else f"{it.get('created', '')} 23:59"


def context(kb, todo, ents, before=None):
    """before('YYYY-MM-DD HH:MM'): 늦게 받은 녹음이면 그 시각 전에 있던 할 일 · 미결 · 결정만 준다
    (사용자 11-08 "녹음 시간이랑 다 따져보고 그 위치에 맞게": 옛 회의로 나중 할 일을 끝냄 처리하거나 나중 결정을 뒤집지 않게)."""
    tax = kb.taxonomy()
    ent_lines = '\n'.join(f"- {eid}: {e['type']} · " + ', '.join(a for a in e['aliases'] if a != eid)[:120]
                          + (f" · 받아쓰기 오기: {', '.join(e['mishear'])[:80]}" if e.get('mishear') else '') for eid, e in ents.items())
    row = lambda k, it: (f"- {k} | {it.get('project') or '-'} | {it['text']}" + (f" | 기한 {it['due']}" if it.get('due') else '')
                         + (f" | 요청 {it['requested_by']}" if it.get('requested_by') else ''))
    by_new = lambda xs: sorted(xs, key=lambda t: t[1].get('created', ''), reverse=True)
    opn = todo.open_items().items()
    mine = by_new([(k, it) for k, it in opn if not before or made_at(it) < before])[:120]
    my = '\n'.join(row(k, it) for k, it in mine) or '- 없음'
    after = by_new([(k, it) for k, it in opn if before and made_at(it) >= before])[:60]
    if after:     # 11-08: 숨기면 나중 회의에서 이미 잡힌 같은 일이 새 할 일로 또 생겼다(기능개발소통 6건 중 2~3건). 보여 주고 잇기만 하게 한다
        my += ('\n\n(아래는 이 녹음 뒤 기록에서 생긴 내 할 일. 같은 일이면 match 에 그 id 로 잇기만 한다. 이 녹음을 근거로 closes 에 넣지 않는다)\n'
               + '\n'.join(row(k, it) for k, it in after))
    frag = kb.j('fragments.json', {}); opened, decs = [], []
    for r in reversed([r for r in kb.all_records() if not before or r['date'] < before][-80:]):
        for a in r['actions']:
            if not a.get('mine') and frag.get(a['id'], {}).get('status', '열림') == '열림' and len(opened) < 60:
                opened.append(f"- {a['id']} | {a.get('owner') or '미정'} | {a['text']}")
        for q in r['open_questions']:
            if frag.get(q['id'], {}).get('status', '열림') == '열림' and len(opened) < 60:
                opened.append(f"- {q['id']} | 미결 | {q['text']}")
        for d in r['decisions']:
            if not frag.get(d['id'], {}).get('superseded_by') and len(decs) < 40:
                decs.append(f"- {d['id']} | {d.get('project') or '-'} | {r['date'][:10]} | {d['text']}")
    rules = (kb.root / 'rules/할일-아님.md').read_text().splitlines()[2:][-40:] if (kb.root / 'rules/할일-아님.md').exists() else []
    return {'taxonomy': json.dumps(tax, ensure_ascii=False), 'entities': ent_lines, 'my_todos': my,
            'open_items': '\n'.join(opened) or '- 없음', 'decisions': '\n'.join(decs) or '- 없음', 'rules': '\n'.join(rules) or '- 없음'}


def late_guard(kb, todo, res, at):
    """늦게 받은 녹음: 이 녹음 뒤에 생긴 할 일 · 조각을 옛 녹음 근거로 끝냄 · 풀림 · 뒤집힘 처리하지 않는다. 뺀 개수를 돌려준다."""
    newer = {x['id'] for r in kb.all_records() if r['date'] > at for k in ('decisions', 'actions', 'open_questions') for x in r[k]}
    items = todo.s['items']
    ok = lambda i: (i not in items or made_at(items[i]) < at) and i not in newer
    n = len(res['closes']) + len(res['resolves'])
    res['closes'] = [c for c in res['closes'] if not isinstance(c, dict) or ok(c.get('id'))]
    res['resolves'] = [q for q in res['resolves'] if not isinstance(q, dict) or ok(q.get('id'))]
    n -= len(res['closes']) + len(res['resolves'])
    for d in res['decisions']:
        if d.get('supersedes') and not ok(d['supersedes']):
            d['supersedes'] = None; n += 1
    if n:
        log(f'  늦게 받은 녹음: 나중 할 일 · 조각을 건드리려던 것 {n}개 뺌')
    return n


def validate(res, tax, ents, labels):
    if not isinstance(res, dict) or not isinstance(res.get('title'), str) or not isinstance(res.get('summary'), list):
        raise ValueError('JSON 형식이 어긋남 (title·summary)')
    for k in ['decisions', 'actions', 'facts', 'ideas', 'open_questions', 'resolves', 'entities', 'closes', 'candidates', 'areas', 'projects', 'speakers']:
        v = res.get(k) or []
        res[k] = [x for x in v if isinstance(x, (dict, str))] if isinstance(v, list) else []
    res['kind'] = res.get('kind') if res.get('kind') in tax['kinds'] else '기타'
    bad_areas = [a for a in res['areas'] if a not in tax['areas']]
    res['areas'] = [a for a in res['areas'] if a in tax['areas']]
    res['candidates'] += [{'kind': 'area', 'value': a, 'target': None, 'quote': '분류 밖 영역'} for a in bad_areas if isinstance(a, str)]
    res['projects'] = [p for p in res['projects'] if p in ents and ents[p]['type'] == 'project']
    for key in ('decisions', 'actions', 'open_questions'):
        for f in res[key]:
            if f.get('project') not in ents:
                f['project'] = None
    for a in res['actions']:
        if a.get('type') not in tax['work_types']:
            a['type'] = '회신·확인'
        if a.get('due') and not re.fullmatch(r'\d{4}-\d\d-\d\d', str(a['due'])):
            a['due'] = None
        a['mine'] = bool(a.get('mine')) or a.get('owner') == '나'
    for f in [x for k in ('decisions', 'actions', 'facts', 'ideas', 'open_questions') for x in res[k]]:
        f['text'] = str(f.get('text', '')).strip()
    for k in ('decisions', 'actions', 'facts', 'ideas', 'open_questions'):
        res[k] = [f for f in res[k] if f['text']]
    sp = {s['label']: s for s in res['speakers'] if isinstance(s, dict) and s.get('label') in labels}
    res['speakers'] = {lab: {'name': (sp.get(lab) or {}).get('name') or '미상', 'confidence': (sp.get(lab) or {}).get('confidence') or '미상',
                             'basis': (sp.get(lab) or {}).get('basis') or ''} for lab in labels}
    for v in res['speakers'].values():
        if v['name'] == '미상':
            v['confidence'] = '미상'
    return res


def process_one(kb, f, folder, s, voices, todo, reuse=False):
    """reuse=True: 잠깐 실패 뒤 다시 하는 중 → 지난번 받아쓰기 · 화자 구분(analysis.json)을 그대로 쓴다(긴 회의면 약 25분 절약)."""
    dt, contact = parse_name(f)
    work = core.STATE / 'work' / f'{dt:%Y%m%d-%H%M%S}-{slug(f.stem, 20)}'
    aj = work / 'analysis.json'
    if reuse and aj.exists():
        a = json.loads(aj.read_text()); log(f'  {f.name}: 받아쓰기 · 화자 구분은 지난번 결과를 그대로 씀')
    else:
        a = core.analyze(f, folder, work, s, prompt=kb.vocab())
        aj.write_text(json.dumps(a, ensure_ascii=False))
    talk = a['talk_sec']; total = sum(talk.values()) or 1
    second = sorted(talk.values())[-2] / total if len(talk) > 1 else 0
    source = 'call' if folder == 'call' else ('meeting' if folder == 'meeting' or second >= 0.15 else 'memo')
    guess, hint = voices.hints(a['voices'], talk, source, contact, s['voice_match'])
    labels = sorted({u['spk'] for u in a['utts']})
    at = f'{dt:%Y-%m-%d %H:%M}'
    late = any(r['date'] > at for r in kb.all_records())        # 늦게 받은 녹음(이 뒤 시각의 기록이 이미 있음)
    ents = kb.entities(); ctx = context(kb, todo, ents, before=at if late else None)
    meta = (f"- 종류: {SOURCE_KO[source]} · 날짜: {when(dt)} · 길이: {core.fmt_ts(a['duration'])} · 파일: {f.name}"
            + (f"\n- 통화 상대(연락처): {contact}" if contact else '') + (f"\n- 화자 구분: 스테레오 채널" if a['diar'] == 'channel' else '')
            + ("\n- 늦게 받은 녹음: 이 녹음보다 뒤 시각의 기록이 이미 있다. 다른 열린 항목 · 결정은 이 녹음 전에 있던 것만 줬고, 내 할 일은 뒤에 생긴 것을 따로 표시했다(같은 일이면 그 id 로 잇기만). "
               "'내일' 같은 날짜는 녹음 날짜 기준으로 쓴다." if late else ''))
    if late:
        log(f'  {f.name}: 늦게 받은 녹음({at}) → 미결 · 결정은 그 전 것만, 뒤에 생긴 내 할 일은 잇기용으로만')
    sh = '\n'.join(f"- {lab}: 말한 시간 {talk.get(lab, 0):.0f}초 · {hint.get(lab, '')}"
                   + (f" → **{guess[lab]['name']} ({guess[lab]['confidence']}, {guess[lab]['basis']})**" if lab in guess else '') for lab in labels)
    tr = '\n'.join(f"[{core.fmt_ts(u['s'])}] {u['spk']}: {u['t']}" + (' (환각 의심)' if u['suspect'] else '') for u in a['utts'])
    if not a['utts']:
        raise NoSpeech('받아쓴 말이 없음')
    res, sid = llm.ask_json(llm.prompt('record', meta=meta, speaker_hints=sh, transcript=tr, **ctx), s,
                            keep=a['duration'] >= s.get('minutes_min_sec', 60), pair=True)   # 회의록을 이어 쓰려고 대화를 남김
    res = validate(res, kb.taxonomy(), ents, labels)
    if late:
        late_guard(kb, todo, res, at)
    for lab, g in guess.items():               # 도구가 목소리로 확정한 것은 Claude 보다 우선
        if g['confidence'] == '확정' or res['speakers'][lab]['confidence'] == '미상':
            res['speakers'][lab] = dict(g)
    minutes = minutes_data = None
    if a['duration'] >= s.get('minutes_min_sec', 60):
        try:
            minutes_data, minutes = write_minutes(a, res, source, dt, f, contact, s, sid)
        except Exception as e:                  # 회의록이 실패해도 기록은 남긴다. 단 인터넷 끊김 같은 잠깐 실패면 파일째 다시(회의록 없는 기록을 남기지 않게)
            if core.transient(e):
                raise
            log(f'회의록 실패 {f.name}: {type(e).__name__}: {str(e)[:120]}')
    rid = f"{dt:%Y-%m-%d-%H%M}-{slug(res['title'], 30)}"
    # 다시 정리면 제목이 바뀌어도 옛 id 를 그대로 쓴다(11-11: 새 id 로 바뀌어 할 일 리포트 링크 · 캐시가 끊기고,
    # 같은 녹음이 옛 id · 새 id 두 기록으로 세어져 이름 후보가 '서로 다른 기록 2건' 으로 사전에 들어가고 목소리 묶음이 '확정' 이 됨)
    pin = kb.j('reprocess_ids.json', {}).get(f.name)
    if pin and pin.startswith(f'{dt:%Y-%m-%d-%H%M}-') and not kb.load(pin):
        rid = pin
    while kb.load(rid):
        rid += '-2'
    frag = kb.j('fragments.json', {})
    for key, p in [('decisions', 'd'), ('actions', 'a'), ('facts', 'f'), ('ideas', 'i'), ('open_questions', 'q')]:
        for x in res[key]:
            x['id'] = kb.next_id(p)
    for d in res['decisions']:
        if d.get('supersedes') in frag or str(d.get('supersedes', '')).startswith('d-'):
            frag.setdefault(d['supersedes'], {})['superseded_by'] = d['id']
    for q in res['resolves']:
        if isinstance(q, dict) and str(q.get('id', '')).startswith('q-'):
            frag.setdefault(q['id'], {})['status'] = '풀림'
    for c in res['closes']:
        if isinstance(c, dict) and str(c.get('id', '')).startswith('a-'):
            frag.setdefault(c['id'], {})['status'] = '끝남' if c.get('how') != '취소' else '취소'
    kb.wj('fragments.json', frag)
    ext = f.suffix.lower(); audio_rel = f'audio/{dt:%Y/%m}/{rid}{ext}'
    (kb.root / audio_rel).parent.mkdir(parents=True, exist_ok=True)
    (shutil.copy2 if DRY else shutil.move)(str(f), kb.root / audio_rel)
    rec = {'id': rid, 'date': f'{dt:%Y-%m-%d %H:%M}', 'source': source, 'filename': f.name, 'audio': audio_rel, 'contact': contact,
           'duration': a['duration'], 'diar': a['diar'], 'models': a['models'], 'timing': a['timing'], 'minutes': minutes, 'minutes_data': minutes_data,
           **{k: res[k] for k in ['title', 'kind', 'areas', 'projects', 'speakers', 'summary', 'decisions', 'actions', 'facts', 'ideas',
                                   'open_questions', 'entities', 'sensitive']},
           'utts': [{k: u[k] for k in ('s', 'e', 'spk', 't', 'suspect')} for u in a['utts']]}
    rec_path = kb.rec_path(rid).relative_to(kb.root).with_suffix('').as_posix()   # 할 일 근거 경로: 윈도우에서도 / 로
    new_todos = todo.merge(rec, rec_path)
    closed = todo.close(rec, rec_path, [c for c in res['closes'] if isinstance(c, dict) and str(c.get('id', '')).startswith('t-')])
    for c in res['candidates']:
        if isinstance(c, dict) and c.get('value') and c.get('kind') in ('alias', 'area', *ENTITY_DIRS):
            kb.add_candidate(c['kind'], str(c['value']), c.get('target'), rid, c.get('evidence_ts'), c.get('quote'),
                             strong=(c['kind'] == 'person' and contact and c['value'] == contact))
    for m in res['entities']:                  # 사전 id 로 이어졌지만 별칭에 없는 표현 → 별칭 후보 (근거가 쌓이면 자동 편입)
        if isinstance(m, dict) and m.get('id') in ents and m['id'] != '나' and m.get('mention') and not kb.resolve(m['mention'], None, ents):
            kb.add_candidate('alias', f"{m['mention']} → {m['id']}", m['id'], rid, (m.get('ts') or [None])[0], m['mention'])
    for lab, sp in rec['speakers'].items():    # 확정된 사람 이름은 바로 엔티티로 (통화 연락처 등)
        if sp['name'] not in ('나', '미상') and sp['confidence'] == '확정':
            kb.add_entity('person', sp['name'], why=f"{rid} {sp['basis']}")
        elif sp['name'] not in ('나', '미상') and not kb.resolve(sp['name'], 'person'):
            kb.add_candidate('person', sp['name'], None, rid, None, sp['basis'])
    named = voices.learn(rid, a['voices'], rec['speakers'], source, contact, s['voice_match'])
    kb.save(rec)
    if pin:
        pins = kb.j('reprocess_ids.json', {}); pins.pop(f.name, None); kb.wj('reprocess_ids.json', pins)
    for c in named:
        if c['id'] == 'me':                    # 통화 두 건으로 내 목소리를 찾았다 → 그 통화의 다른 화자 = 연락처
            for r_id, lab in c['records']:
                r = kb.load(r_id)
                r['speakers'][lab].update(name='나', confidence='확정', basis='통화 두 건에 공통인 목소리')
                for ol, osp in r['speakers'].items():
                    if ol != lab and r.get('contact'):
                        osp.update(name=r['contact'], confidence='확정', basis='통화 연락처')
                kb.save(r)
            kb.grow('내 목소리 지문 만듦', records=[x[0] for x in c['records']])
    retro = kb.retro_names(voices, [c for c in named if c['id'] != 'me'])
    vdir = kb.root / 'voices/records'; vdir.mkdir(parents=True, exist_ok=True)      # 주간 기준값 조정용
    (vdir / f'{rid}.json').write_text(json.dumps({lab: {'emb': v['emb'], 'name': rec['speakers'][lab]['name'],
                                                         'conf': rec['speakers'][lab]['confidence']} for lab, v in a['voices'].items()}))
    if source == 'call' and a['diar'] == 'channel':
        try:
            rescore(work, rid, kb)
        except Exception as e:      # 기준값을 다시 고르는 덤이라 실패해도 이 기록은 끝까지 간다
            log(f'  통화 재채점 실패({rid}): {type(e).__name__}: {str(e)[:160]}')
    freeze(work, rec)
    with open(core.STATE / 'timing.csv', 'a') as t:
        t.write(f"{datetime.now():%F %T},{rid},{a['duration']},{a['timing']['stt']},{a['timing']['diar'] + a['timing'].get('long', 0)}\n")
    finish_wavs(work, kb.root / audio_rel, f.name)     # 원본에서 다시 만들 수 있는 변환 wav 는 지운다(작성자 맥: state/work 14G 중 wav 12.6G)
    return rec, new_todos, closed, retro


def write_minutes(a, res, source, dt, f, contact, s, sid=None):
    """회의록: Claude 가 회의 구조(안건·결정·할 일·이슈)를 JSON 으로 뽑고(prompts/minutes.md), 양식은 minutes.py 가 그린다.
    대화 순서를 따라가는 서술형·속기록이 되지 않게 구조를 먼저 뽑는다.
    sid 가 있으면 기록 정리 대화를 이어서 쓴다(전문을 다시 보내지 않음, 토큰 절약). 안 되면 전문을 넣어 새로.
    돌려주는 것: (구조, 마크다운)"""
    sp = res['speakers']
    name = lambda lab: (sp.get(lab) or {}).get('name') or '미상'
    label = lambda lab: f"{lab}·{name(lab)}" if name(lab) != '미상' else f"화자 {lab}"
    talk = a['talk_sec']; total = sum(talk.values()) or 1
    speakers = '\n'.join(f"- {lab}: {name(lab)} ({(sp.get(lab) or {}).get('confidence', '미상')}) · 말한 시간 {100 * talk.get(lab, 0) / total:.0f}%"
                          for lab in sorted(sp))
    meta = (f"- 종류: {SOURCE_KO[source]} · 날짜: {when(dt)} · 길이: {int(a['duration'] // 60)}분"
            + (f"\n- 통화 상대(연락처): {contact}" if contact else '') + f"\n- 정리 단계 제목: {res['title']}")
    model = s.get('minutes_model') or s['claude_model']
    d = None
    if sid:
        try:
            same = ('(앞 메시지의 "받아쓰기" 와 같다. 다시 보내지 않는다. 앞의 출력 형식은 잊고 이번에는 아래 형식의 JSON 만 낸다. '
                    '화자 라벨 A·B… 의 이름은 아래 화자 표를 따른다.)')
            d = llm.ask_json(llm.prompt('minutes', transcript=same, meta=meta, speakers=speakers), s, resume=sid, model=model)
        except Exception as e:
            log(f'회의록 이어 쓰기 실패 → 전문을 넣어 새로: {str(e)[:120]}')
    if d is None:
        tr = '\n'.join(f"{label(u['spk'])}: {u['t']}" + (' (환각 의심)' if u['suspect'] else '') for u in a['utts'])
        d = llm.ask_json(llm.prompt('minutes', transcript=tr, meta=meta, speakers=speakers), s, model=model)
    return d, minutes_md.to_markdown(d, s.get('minutes_layout', 'B'))


def ensure_eval():
    """설치 위치에 합성 채점 자료가 없으면 한 번 만든다(약 3분, Claude 안 씀). 재채점·회귀 시험의 기준."""
    out = core.STATE / 'eval'
    if not (out / 'eval.json').exists():
        out.mkdir(parents=True, exist_ok=True); log('합성 채점 자료가 없어 새로 만든다 (약 3분)')
        res = evaluate.run_eval(core.STATE / 'synth', out); pick = evaluate.choose(res)
        vi = evaluate.voice_threshold(core.STATE / 'synth', pick['emb_model'])
        (out / 'pick.json').write_text(json.dumps({'pick': pick, 'voice': vi}, ensure_ascii=False))
        (out / 'report.md').write_text(evaluate.report_md(res, pick, vi))


def rescore(work, rid, kb):
    """실제 스테레오 통화 첫 3건: 채널을 정답으로 화자 모델·기준값을 다시 채점해 설정을 바로잡는다(7.7)."""
    real_dir = core.STATE / 'eval/real'
    if not (evaluate.can_synth() or (core.STATE / 'eval/eval.json').exists()):      # 합성 채점 기준을 만들 수 없는 PC(윈도우)
        return
    if len(list(real_dir.glob('*.json'))) >= 3 or not (work / 'stereo.wav').exists():   # 지난번 받아쓰기를 다시 쓰는 처리는 wav 가 지워졌을 수 있음
        return
    ensure_eval()
    if evaluate.rescore_real(work, rid, real_dir) is None:
        return
    res = json.loads((core.STATE / 'eval/eval.json').read_text())
    pick = evaluate.choose(res, [json.loads(p.read_text()) for p in real_dir.glob('*.json')])
    ch = core.save_settings({'emb_model': pick['emb_model'], 'cluster_threshold': pick['cluster_threshold']},
                            f'실제 통화 {rid} 재채점 (채널 = 정답)', kb.root)
    if ch:
        kb.grow('설정 조정', changes=ch, why='실제 통화 재채점')


def freeze(work, rec):
    """회귀 시험 묶음: 처음 들어온 실제 기록 5건의 입력과 결과를 고정한다(7.7 안전장치)."""
    d = core.STATE / 'regress'
    if DRY or len(list(d.glob('*/rec.json'))) >= 5 or not (work / 'mono.wav').exists():   # 회귀 시험은 mono.wav 를 다시 받아쓴다
        return
    t = d / rec['id']; t.mkdir(parents=True, exist_ok=True)
    for n in ('mono.wav', 'stereo.wav', 'analysis.json'):
        if (work / n).exists():
            shutil.copy2(work / n, t / n)
    (t / 'rec.json').write_text(json.dumps(rec, ensure_ascii=False))


# ── 작업 폴더의 변환 wav 정리 (작성자 맥: state/work 14G 중 wav 12.6G) ──────────
# 지우는 것은 원본에서 다시 만들 수 있는 변환본(mono.wav · stereo.wav · 긴 엔진 조각 long-*/c*.wav)뿐이다.
# 받아쓰기(stt.json) · 분석(analysis.json) · 엔진 결과(out.json · job.json) · 원본은 지우지 않는다.
def work_wavs(work):
    return [work / n for n in ('mono.wav', 'stereo.wav') if (work / n).is_file()] + sorted(work.glob('long-*/c*.wav'))


def bench_keep():
    """시험 · 평가 도구(tools/va/bench)가 이름으로 쓰는 작업 폴더. 그 폴더의 wav 는 남긴다(chain.sh 가 mono.wav 를 바로 읽음)."""
    names = set()
    for p in (Path(__file__).resolve().parent / 'bench').glob('*'):
        if p.is_file():
            names |= set(re.findall(r'\d{8}-\d{6}-[^\s/"\'$`]+', p.read_text(errors='ignore')))
    return names


def work_name(fname, dt=None):
    """process_one 이 그 녹음에 쓰는 작업 폴더 이름. 파일 이름에 녹음 시각이 없고 dt 도 안 주면 None.
    기록 date 는 분까지라 초를 모르고, 통화는 이름 앞 20자에 시각이 안 들어가 같은 분 · 같은 상대 두 통화가 갈리지 않는다."""
    stem = Path(fname).stem; st = STAMP.search(stem)
    try:
        dt = datetime.strptime(''.join(st.groups()), '%y%m%d%H%M%S') if st else dt
    except ValueError:
        pass
    return f'{dt:%Y%m%d-%H%M%S}-{slug(stem, 20)}' if dt else None


def work_key(name):
    """작업 폴더 이름 'YYYYMMDD-HHMMSS-<파일 이름 앞 20자>' → (분까지, 파일 이름 부분). 시각 없는 파일 이름의 기록과 맞출 때만."""
    m = re.match(r'(\d{8}-\d{4})\d{2}-(.+)$', name)
    return (m[1], m[2]) if m else None


def work_index(kb):
    """기록을 작업 폴더 이름으로 찾는 표: (이름 → 기록들, 시각 없는 파일 이름이면 (분, 이름 앞 20자) → 기록들)."""
    exact, loose = {}, {}
    for r in kb.all_records():
        if not (r.get('filename') and r.get('audio') and r.get('date')):
            continue
        n = work_name(r['filename'])
        if n:
            exact.setdefault(n, []).append(r)
        else:
            loose.setdefault((r['date'].replace('-', '').replace(' ', '-').replace(':', ''), slug(Path(r['filename']).stem, 20)), []).append(r)
    return exact, loose


def match_records(w, idx, folders):
    """그 작업 폴더의 기록들. 이름이 정확히 같은 것, 시각 없는 이름은 분 열쇠로. 그 열쇠의 폴더나 기록이 둘 이상이면 못 정함(None)."""
    exact, loose = idx
    if w.name in exact:
        return exact[w.name]
    k = work_key(w.name)
    if not k or k not in loose:
        return []
    return loose[k] if len(loose[k]) == 1 and sum(1 for f in folders if work_key(f.name) == k) == 1 else None


def analysis_of(work):
    try:
        return json.loads((work / 'analysis.json').read_text())
    except (OSError, ValueError):
        return None


def same_audio(audio, work):
    """원본이 있고 그 작업 폴더 analysis.json 의 녹음 길이와 같은지(다시 만들 수 있는지). 없거나 못 읽으면 False."""
    a = analysis_of(work)
    if not a or a.get('duration') is None or not audio.is_file() or audio.stat().st_size == 0:
        return False
    try:
        dur = core.probe(audio)[1]
    except Exception:
        return False
    want = float(a['duration'])
    return abs(dur - want) <= max(2.0, want * 0.02)


def drop_wavs(work, audio, keep=None, dry=None):
    """처리가 끝난 녹음 하나: 원본이 있으면 변환 wav 를 지운다. (지운 개수, 바이트) 또는 남긴 까닭(글). dry 면 세기만."""
    fs = work_wavs(work)
    if not fs:
        return 0, 0
    if work.name in (bench_keep() if keep is None else keep) or (work / '.keep').exists():
        return '시험 · 평가가 씀'
    a = analysis_of(work)
    if not a:
        return '분석 파일 없음'
    if (a.get('models') or {}).get('long_failed'):
        return '긴 엔진 실패(다시 정리 대상)'
    if not same_audio(audio, work):
        return '원본 없음'
    size = sum(f.stat().st_size for f in fs)
    if not (DRY if dry is None else dry):
        for f in fs:
            f.unlink(missing_ok=True)
    return len(fs), size


def finish_wavs(work, audio, name):
    """처리 끝(process_one 맨 끝, 받아쓰기 · 화자 구분 · 정리가 다 끝남): 그 녹음의 변환 wav 를 지우고 로그 한 줄. 예외를 내지 않는다
    (지우기가 실패해도 기록은 이미 끝났다. failed/ 로 보내지 않게)."""
    try:
        got = drop_wavs(work, audio)
    except Exception as e:
        got = f'지우기 실패 {type(e).__name__}: {str(e)[:120]}'
    if not isinstance(got, tuple):
        log(f'  {name}: 변환 wav 남김 ({got})')
    elif got[0]:
        log(f'  {name}: 변환 wav {got[0]}개 {gb(got[1])} 지움' + (' (시험이라 안 지움)' if DRY else ''))
    return got


def gb(n):
    return f'{n / 1e9:.1f}G' if n >= 1e8 else f'{n / 1e6:.0f}M'


def clean_work(kb, days=0, dry=False, keep=None):
    """쌓인 작업 폴더 정리: 기록이 있고(처리 성공) 원본이 같은 길이로 있는 녹음의 변환 wav 만 지운다. days 일 안에 손댄 폴더는 건너뜀.
    받은편지함(처리 전 · 실패 · 말 없음 · 보류 · 다시 정리)이나 다시 할 목록 · 처리 중 죽은 목록에 있는 녹음, 기록이 없거나 짝을 못 정한 녹음은 남긴다."""
    root = core.STATE / 'work'; keep = bench_keep() if keep is None else keep; now = time.time()
    idx = work_index(kb); folders = sorted(p for p in root.iterdir() if p.is_dir()) if root.exists() else []
    busy, busy_slug = set(), set()
    for p in (kb.root / 'inbox').rglob('*'):           # duplicates/ = 이미 처리한 것이 다시 올라온 것이라 뺌
        if p.is_file() and p.suffix.lower() in AUDIO and 'duplicates' not in p.relative_to(kb.root / 'inbox').parts:
            busy.add(work_name(p.name, parse_name(p)[0]))
            if not work_name(p.name):                   # 이름에 시각이 없으면 처리 때 파일 시각과 다를 수 있다 → 이름 앞 20자로 넓게
                busy_slug.add(slug(p.stem, 20))
    cp = core.STATE / 'crash.json'
    for n in set(retry_state()) | (set(json.loads(cp.read_text())) if cp.exists() else set()):
        if work_name(n):
            busy.add(work_name(n))
        else:
            busy_slug.add(slug(Path(n).stem, 20))
    out = {'지움': [], '남김': {}, '바이트': 0, '파일': 0}
    for w in folders:
        fs = work_wavs(w)
        if not fs:
            continue
        if days and now - max(f.stat().st_mtime for f in [w, *w.iterdir()]) < days * 86400:
            continue
        k = work_key(w.name); rs = None
        if w.name in busy or (k and k[1] in busy_slug):
            why = '받은편지함 · 다시 할 목록에 있음'
        else:
            rs = match_records(w, idx, folders)
            why = '기록 짝을 못 정함' if rs is None else '기록 없음'
        for r in rs or []:
            got = drop_wavs(w, kb.root / r['audio'], keep, dry or DRY)
            if isinstance(got, tuple):
                out['지움'].append(w.name); out['파일'] += got[0]; out['바이트'] += got[1]
                break
            why = got
        else:
            out['남김'].setdefault(why, []).append((w.name, sum(f.stat().st_size for f in fs if f.exists())))
    return out


def restore_wav(kb, work, idx=None):
    """지운 mono.wav 를 원본에서 다시 만든다(engine-try · bench/vo_test 처럼 작업 폴더 wav 를 읽는 일에 앞서). 만든 경로 또는 None.
    짝이 정확한 기록이고 원본 길이가 analysis.json 과 같을 때만(다른 통화의 원본으로 만들지 않게)."""
    work = Path(work)
    if (work / 'mono.wav').exists():
        return work / 'mono.wav'
    for r in match_records(work, idx or work_index(kb), [p for p in work.parent.iterdir() if p.is_dir()]) or []:
        if same_audio(kb.root / r['audio'], work):
            tmp = work / 'mono.part.wav'          # 끊기거나 디스크가 차도 잘린 mono.wav 가 남지 않게 다 쓴 뒤 이름을 바꾼다
            try:
                core.to_wav(kb.root / r['audio'], tmp, 1); os.replace(tmp, work / 'mono.wav')
            finally:
                tmp.unlink(missing_ok=True)
            return work / 'mono.wav'
    return None


def vocab_selftest():
    """받아쓰기 힌트(kb.vocab) · 이름 바로잡기 시험(임시 저장소, 실제 저장소는 안 건드림). 12-07 '서브 ITB 클리어' → 'submit DB clear' 와 그 검토에서 나온 경우들:
    바로잡은 말이 내 이름 바로 뒤(최근에 바로잡은 것부터)이고 한도의 1/4 을 넘지 않는지, 오기는 별칭에 남아 있어도 안 들어가는지,
    소문자 꼴 바로잡은 말(n8n)은 들어가는지, 사람은 최근 2주 기록에 자주 나온 것부터 · 이름을 다 넣은 뒤 별칭인지, 낱말 중간에서 안 잘리는지,
    whisper 에는 뒤집어 넘기는지, 바른 이름과 같은 꼴을 바로잡으라 하면 글을 안 건드리는지(전에는 빈 정규식이 글자마다 이름을 끼워 넣음)."""
    import tempfile
    from datetime import datetime as dt
    P = lambda n, al=None, mh=None, t='person': {'type': t, 'name': n, 'aliases': al or [n], 'area': None, **({'mishear': mh} if mh else {})}
    today = dt(2026, 12, 7)
    bad = []
    with tempfile.TemporaryDirectory() as d:
        kb = KB(d); (kb.va / 'records').mkdir(parents=True, exist_ok=True)
        ents = {'나': P('나', ['나', '저', '제가', '시험나'])}
        for i in range(120):        # 사람 이름만으로 500자를 넘김. 앞쪽(오래전에 들어온) 사람은 자리가 없다
            ents[f'사람{i:03d}'] = P(f'사람{i:03d}')
        ents.update({'옛사람': P('옛사람', mh=['엣사람']), '그냥 주제': P('그냥 주제', t='topic'),
                     'submit DB clear': P('submit DB clear', mh=['서브 ITB 클리어'], t='topic'),
                     'n8n': P('n8n', mh=['엔에이트엔'], t='system'), 'pseo-x': P('pseo-x', t='project'),
                     '겹침': P('겹침', ['겹침', '겹친오기'], ['겹친오기']), '머리말오기': P('머리말오기', mh=['머리말엣말'])})
        kb.wj('entities.json', ents)
        (kb.va / 'growth.jsonl').write_text('\n'.join(json.dumps({'at': a, 'what': '받아쓰기 오기 바로잡음', 'entity': e, 'wrong': '-'}, ensure_ascii=False)
                                                       for a, e in [('2026-11-11 01:14', '옛사람'), ('2026-12-07 12:33', 'submit DB clear'),
                                                                    ('2026-12-01 10:00', 'n8n'), ('2026-11-20 09:00', '겹침')]) + '\n')
        rec = lambda day, eid, k: (kb.va / 'records' / f'{day}-1000-{k}.json').write_text(json.dumps({'id': f'{day}-1000-{k}', 'date': f'{day}T10:00', 'entities': [{'id': eid}], 'projects': [], 'speakers': {}}))
        ents['사람000']['aliases'] = ['사람000'] + [f'사람공공공별칭{k:02d}' for k in range(30)]   # 자주 나온 사람의 별칭이 다른 사람 이름 자리를 먹지 않는지
        kb.wj('entities.json', ents)
        for k in range(3):
            rec('2026-12-0' + str(k + 1), '사람000', k)     # 최근 2주에 3건 → 오래전에 들어왔어도 사람 맨 앞
            rec('2026-11-0' + str(k + 1), '사람001', k)     # 2주보다 전 → 올리지 않음
        h = kb.vocab(today=today); v = h.split(', ')
        if v[:1] != ['시험나']:
            bad.append(f'내 이름이 맨 앞이 아님({v[:1]})')
        if v[1:6] != ['submit DB clear', 'n8n', '겹침', '옛사람', '머리말오기']:
            bad.append(f'바로잡은 말이 내 이름 바로 뒤 · 최근에 바로잡은 것부터가 아님({v[1:6]})')
        if any(w in v for w in ('서브 ITB 클리어', '엣사람', '겹친오기', '엔에이트엔', '머리말엣말')):
            bad.append('오기가 힌트에 들어감(별칭에 남은 오기 포함)')
        if 'pseo-x' in v:
            bad.append('바로잡지 않은 소문자 꼴이 들어감')
        if v[6:7] != ['사람000'] or '사람001' in v or '사람119' not in v:
            bad.append(f'사람 순서가 최근 2주 기록 수 → 최근에 들어온 것이 아님({v[6:8]})')
        if any(w.startswith('사람공공공별칭') for w in v):
            bad.append('사람 이름이 다 안 들어갔는데 별칭이 들어감(이름 먼저 → 별칭)')
        if '그냥 주제' in v:
            bad.append('바로잡지 않은 주제가 사람보다 앞')
        if len(h) > 500 or not set(v) <= {w for e in ents.values() for w in [e['name']] + e['aliases']}:
            bad.append(f'500자를 넘거나 낱말 중간에서 잘림({len(h)}자, 끝 {v[-1:]})')
        if kb.vocab(limit=80, today=today).split(', ')[:2] != ['시험나', 'submit DB clear']:
            bad.append('짧은 한도에서 바로잡은 말이 안 남음')
        if core.whisper_prompt(h).split(', ')[-2:] != ['submit DB clear', '시험나']:
            bad.append('whisper 힌트가 뒤집히지 않음(whisper.cpp 는 끝만 씀)')
        for i in range(60):         # 바로잡은 말이 쌓여도 한도의 1/4 까지만 앞자리
            ents[f'오래 바로잡은 말{i:02d}'] = P(f'오래 바로잡은 말{i:02d}', mh=[f'오기{i:02d}'], t='topic')
        kb.wj('entities.json', ents)
        h = kb.vocab(today=today); v = h.split(', ')
        front = h[:h.index('사람000')] if '사람000' in v else h
        if len(front) > 125 + 12 or sum(w.startswith('사람') for w in v) < 20 or v[1] != 'submit DB clear':
            bad.append(f'바로잡은 말이 한도의 1/4 을 넘어 사람 자리를 먹음(앞 {len(front)}자, 사람 {sum(w.startswith("사람") for w in v)})')
        for f in (kb.va / 'records').glob('*.json'):
            f.unlink()
        ents = {'나': P('나', ['나', '시험나']), 'CSO님': P('CSO님', ['CSO님', 'CSO', '시엑손'])}   # '시엑손' 은 별칭 후보로 편입된 오기
        kb.wj('entities.json', ents)
        r = {'id': '2026-12-07-0900-시험', 'date': '2026-12-07 09:00', 'source': 'memo', 'filename': 'x.m4a', 'audio': '', 'contact': None, 'duration': 10.0,
             'diar': {}, 'models': {}, 'timing': {}, 'minutes': '', 'minutes_data': None, 'title': '시험', 'kind': 'memo', 'areas': [], 'projects': [],
             'speakers': {}, 'summary': ['CSO 가 말함', '시엑손 이 정함'], 'decisions': [], 'actions': [], 'facts': [], 'ideas': [], 'open_questions': [],
             'entities': [], 'sensitive': False, 'utts': []}
        rp = kb.va / 'records' / f"{r['id']}.json"
        rp.write_text(json.dumps(r, ensure_ascii=False))
        kb.wj('candidates.json', [{'key': 'k1', 'kind': 'person', 'value': 'CSO님', 'target': None, 'evidence': [], 'status': '편입'}])
        was = core.STATE; core.STATE = Path(d) / 'state'     # 바로잡기 기록 줄이 실제 run.log 에 안 남게
        try:
            out = fix_name(kb, 'CSO', 'CSO님')
            if out.get('오기') or json.loads(rp.read_text())['summary'] != r['summary']:
                bad.append(f'바른 이름과 같은 꼴을 바로잡으라 하면 글이 바뀜({out})')
            kb.rebuild()            # 쪽 파일이 있는 상태에서(머리말 별칭이 다시 합쳐지는지)
            out = fix_name(kb, '시엑손', 'CSO님')
        finally:
            core.STATE = was
        e, sm = kb.entities()['CSO님'], json.loads(rp.read_text())['summary']
        if kb.j('candidates.json', [])[0]['status'] != '편입':
            bad.append('바른 이름의 편입 후보가 거절됨')
        if '시엑손' in e['aliases'] or '시엑손' in kb.j('entities.json', {})['CSO님']['aliases'] or '시엑손' not in e.get('mishear', []) or not sm[1].startswith('CSO님') or '시엑손' in kb.vocab(today=today).split(', '):
            bad.append(f'별칭에 들어간 오기를 바로잡아도 별칭 · 글 · 힌트에 남음({e["aliases"]}, {sm[1]})')
    return (not bad, '통과 (바로잡은 말이 내 이름 바로 뒤 · 최근 것부터 · 1/4 까지, 오기 안 넣음, 사람은 최근 2주 자주 나온 것부터 · 이름 먼저, '
                     '낱말 안 자름, whisper 는 뒤집음, 같은 꼴 바로잡기는 그대로)' if not bad else ' / '.join(bad))


def clean_selftest():
    """변환 wav 정리 시험(임시 폴더, 실제 저장소 · 작업 폴더는 안 건드림): 성공한 녹음만 지워지고 실패 · 원본 없음 · 시험용은 남는지."""
    import tempfile
    global DRY
    was = core.STATE, DRY; bad = []
    with tempfile.TemporaryDirectory() as tmp:
        tmp = Path(tmp); core.STATE, DRY = tmp / 'state', False
        try:
            kb = KB(tmp / 'kb'); (kb.va / 'records').mkdir(parents=True); src = tmp / 'tone.m4a'
            core.sh([core.tool('ffmpeg'), '-nostdin', '-y', '-v', 'error', '-f', 'lavfi', '-i', 'sine=frequency=440:duration=2', '-c:a', 'aac', src])

            def case(hms, stem=None, rec=True, audio=True, dur=2.0, inbox=None, analysis=True, models=None):
                stem = stem or f'음성 261101_{hms}'; w = core.STATE / 'work' / f'20261101-{hms}-{slug(stem, 20)}'
                (w / 'long-vibevoice').mkdir(parents=True)
                for n in ('mono.wav', 'long-vibevoice/c0.wav', 'long-vibevoice/c1.wav'):
                    core.to_wav(src, w / n)
                for n in ('stt.json', 'long-vibevoice/out.json', 'long-vibevoice/job.json'):
                    (w / n).write_text('{}')
                if analysis:
                    (w / 'analysis.json').write_text(json.dumps({'duration': dur, 'models': models or {}}))
                rid = f'2026-11-01-{hms[:4]}-시험-{hms}'; rel = f'audio/2026/11/{rid}.m4a'
                if rec:
                    kb.wj(f'records/{rid}.json', {'id': rid, 'date': f'2026-11-01 {hms[:2]}:{hms[2:4]}', 'filename': f'{stem}.m4a', 'audio': rel})
                if audio:
                    (kb.root / rel).parent.mkdir(parents=True, exist_ok=True); shutil.copy2(src, kb.root / rel)
                if inbox:
                    (kb.root / 'inbox' / inbox).mkdir(parents=True, exist_ok=True); shutil.copy2(src, kb.root / 'inbox' / inbox / f'{stem}.m4a')
                return w, kb.root / rel

            C = {}
            C['ok'], _ = case('090000')                                       # 성공
            C['failed'], _ = case('091000', rec=False, inbox='failed')         # 실패해서 failed/ 에 있음(기록 없음)
            C['noaud'], _ = case('092000', audio=False)                        # 기록은 있는데 원본 없음
            C['other'], _ = case('093000', dur=60.0)                           # 원본 길이가 다름(다른 녹음)
            C['again'], _ = case('094000', inbox='meeting')                    # 다시 정리하려고 받은편지함에 돌려 둠
            C['mark'], _ = case('095000'); (C['mark'] / '.keep').touch()       # 시험 · 평가가 쓴다고 표시
            C['bench'], _ = case('095500')                                     # bench 스크립트가 이름으로 씀
            C['fresh'], _ = case('100000')                                     # 방금 처리(14일 안)
            C['call_ok'], _ = case('110005', '통화 녹음 홍길동_261101_110005')   # 같은 분 · 같은 상대 통화 둘: 하나는 성공
            C['call_bad'], _ = case('110050', '통화 녹음 홍길동_261101_110050', rec=False, audio=False, inbox='failed', analysis=False)  # 하나는 받아쓰다 실패
            C['call_lost'], _ = case('110030', '통화 녹음 홍길동_261101_110030', rec=False, audio=False)  # 정리 중 실패, failed/ 에서도 치움(분석 · 길이는 같음)
            C['retry'], _ = case('111000')                                     # 잠깐 실패로 다시 할 목록에 있음
            C['crash'], _ = case('112000')                                     # 처리 중 죽은 목록에 있음
            C['longf'], _ = case('113000', models={'long_failed': 'vibevoice'})  # 긴 엔진 실패 → whisper 로 대신(다시 정리 대상)
            C['noana'], _ = case('114000', analysis=False)                     # 분석 파일 없음
            C['loose'], _ = case('120007', '회의 메모')                         # 이름에 시각 없음, 짝 하나 → 분 열쇠로
            C['amb1'], _ = case('121003', '통화 메모')                          # 이름에 시각 없음, 같은 분 폴더 둘 → 못 정함
            C['amb2'], _ = case('121044', '통화 메모', rec=False)
            (core.STATE / 'retry.json').write_text(json.dumps({'음성 261101_111000.m4a': {'tries': 1}}))
            (core.STATE / 'crash.json').write_text(json.dumps({'음성 261101_112000.m4a': 1}))
            keep = {C['bench'].name}; nm = {k: w.name for k, w in C.items()}
            n = clean_work(kb, days=0, dry=True, keep=keep)
            want = {nm[k] for k in ('ok', 'fresh', 'call_ok', 'loose')}
            if set(n['지움']) != want or not all(len(work_wavs(w)) == 3 for w in C.values()):
                bad.append(f"미리 보기(-n)가 지웠거나 셈이 틀림: {sorted(set(n['지움']) ^ want)}")
            n = clean_work(kb, days=14, keep=keep)
            if n['지움']:
                bad.append(f"14일 기준인데 오늘 손댄 폴더를 지움: {n['지움']}")
            for f in [C['ok'], *C['ok'].rglob('*')]:
                os.utime(f, (time.time() - 15 * 86400,) * 2)
            n = clean_work(kb, days=14, keep=keep)
            if n['지움'] != [nm['ok']]:
                bad.append(f"14일 넘은 성공 녹음만 지워야 함: {n['지움']}")
            n = clean_work(kb, keep=keep)
            if set(n['지움']) != {nm[k] for k in ('fresh', 'call_ok', 'loose')}:
                bad.append(f"남은 성공 녹음(14일 안)만 지워야 함: {n['지움']}")
            for k in ('ok', 'fresh', 'call_ok', 'loose'):
                if work_wavs(C[k]):
                    bad.append(f'{k}: wav 가 남음')
                if not all((C[k] / x).exists() for x in ('stt.json', 'analysis.json', 'long-vibevoice/out.json', 'long-vibevoice/job.json')):
                    bad.append(f'{k}: 받아쓰기 · 분석 파일이 지워짐')
            busy = '받은편지함 · 다시 할 목록에 있음'
            for k, why in (('failed', busy), ('noaud', '원본 없음'), ('other', '원본 없음'), ('again', busy), ('mark', '시험 · 평가가 씀'),
                           ('bench', '시험 · 평가가 씀'), ('call_bad', busy), ('call_lost', '기록 없음'), ('retry', busy), ('crash', busy),
                           ('longf', '긴 엔진 실패(다시 정리 대상)'), ('noana', '분석 파일 없음'), ('amb1', '기록 짝을 못 정함'), ('amb2', '기록 짝을 못 정함')):
                if len(work_wavs(C[k])) != 3 or nm[k] not in [x for x, _ in n['남김'].get(why, [])]:
                    bad.append(f'{k}: {why} 로 남아야 함')
            if not (kb.root / 'audio/2026/11/2026-11-01-0900-시험-090000.m4a').exists():
                bad.append('원본이 지워짐')
            w, a = case('130000')                                              # 처리 끝 단계(process_one 끝): 원본이 있으면 지움
            got = finish_wavs(w, a, '시험')
            if got != (3, got[1] if isinstance(got, tuple) else None) or work_wavs(w):
                bad.append(f'처리 끝 단계가 wav 를 안 지움: {got}')
            w, a = case('131000', audio=False)                                 # 원본 없으면 남김
            if finish_wavs(w, a, '시험') != '원본 없음' or len(work_wavs(w)) != 3:
                bad.append('처리 끝 단계가 원본 없는 녹음의 wav 를 지움')
            w, a = case('132000', models={'long_failed': 'vibevoice'})
            if finish_wavs(w, a, '시험') != '긴 엔진 실패(다시 정리 대상)' or len(work_wavs(w)) != 3:
                bad.append('처리 끝 단계가 긴 엔진 실패 녹음의 wav 를 지움')
            if not restore_wav(kb, C['ok']) or not (C['ok'] / 'mono.wav').exists():
                bad.append('지운 mono.wav 를 원본에서 못 되살림')
            (C['other'] / 'mono.wav').unlink()
            if restore_wav(kb, C['other']) or (C['other'] / 'mono.wav').exists():
                bad.append('길이가 다른 원본으로 mono.wav 를 만듦')
        except Exception as e:
            bad.append(f'{type(e).__name__}: {e}')
        finally:
            core.STATE, DRY = was
    return not bad, ('통과 (성공 4 지움 · 실패 · 같은 분 통화 · 원본 없음 · 길이 다름 · 받은편지함 · 다시 할 목록 · 시험용 · 긴 엔진 실패 · 분석 없음 · 짝 못 정함 남김 · 14일 · 미리 보기 · 처리 끝 · 되살리기)'
                     if not bad else ' / '.join(bad))


def clean_work_md(out, dry):
    lines = [f"{'지울 것(시험)' if dry else '지움'}: 작업 폴더 {len(out['지움'])}곳 wav {out['파일']}개 {gb(out['바이트'])}"]
    for why, xs in out['남김'].items():
        lines.append(f"남김 · {why}: {len(xs)}곳 {gb(sum(b for _, b in xs))}")
        lines += [f'  - {n} ({gb(b)})' for n, b in xs]
    return '\n'.join(lines)


def inbox_files(kb):
    """처리할 파일. 이미 처리한 파일(이름+크기)이 다시 올라오면(폰 동기화 앱이 다시 올린 경우) duplicates/ 로 비켜 둔다."""
    seen = set(map(tuple, kb.j('seen.json', [])))
    start = core.settings(kb.root).get('start_after') or ''
    out, known = [], None
    for folder in ('call', 'memo', 'meeting'):
        for f in (kb.root / 'inbox' / folder).glob('*'):
            if not (f.is_file() and f.suffix.lower() in AUDIO and time.time() - f.stat().st_mtime > 30):
                continue
            if (f.name, f.stat().st_size) in seen:
                # 처리 표시는 처리 시작 때 붙는다. 기록도 없고 empty/ · failed/ 에도 없으면 지난 처리가 중간에 끊긴 것이라 다시 처리
                # (11-11: 재처리 중 Claude 세션이 닫혀 회의 녹음이 '중복' 으로 비켜 가고 기록 · 할 일만 지워진 채 남음)
                if known is None:
                    known = {r.get('filename') for r in kb.all_records()} | {p.name for d in ('empty', 'failed') for p in (kb.root / 'inbox' / d).glob('*')}
                if f.name not in known:
                    n = crash_count(f.name, 0)     # 처리를 시작하고 끝을 못 본 횟수(process 가 처리 표시 때 더하고 끝날 때 지움)
                    if n >= CRASH_MAX:
                        # 처리하다 프로그램이 통째로 죽는 녹음(파이썬이 못 잡는 C++ 종료 등)은 몇 번 다시 해도 같다. 줄을 막지 않게 failed/ 로
                        # (작성자 맥에서 녹음 하나가 1분마다 2,593번 다시 죽어 뒤 녹음 9개가 이틀 넘게 멈췄음)
                        fd = kb.root / 'inbox/failed'; fd.mkdir(parents=True, exist_ok=True)
                        shutil.move(str(f), fd / f.name)
                        (fd / f'{f.name}.log').write_text(f'{datetime.now():%F %T}\n처리 중 프로그램이 {n}번 연속 통째로 죽음(파이썬 밖 종료).'
                                                          ' 오류는 state/run.log 에서 "시작 표시만 있고 기록이 없음 (이 파일 이름)" 줄 바로 다음 줄.\n')
                        crash_count(f.name, None)
                        log(f'실패 {f.name}: 프로그램이 {n}번 연속 통째로 죽음 → inbox/failed (다음 녹음으로 넘어감)')   # 앱이 " 처리 " 든 줄을 정리 건수로 센다(Store.swift)
                        notify('업무 비서 처리 실패', f'{f.name}: 처리 중 {n}번 연속 멈춤, 실패 폴더로 뺌')
                        continue
                    log(f'시작 표시만 있고 기록이 없음 {f.name} → 다시 시도 (지난 처리가 중간에 끊김' + (f', 끊긴 횟수 {n})' if n else ')'))   # " 처리 " 를 넣지 않음: 앱이 정리 건수로 셈
                    unmark_seen(kb, f.name)
                    seen.discard((f.name, f.stat().st_size))
                else:
                    d = kb.root / 'inbox/duplicates'; d.mkdir(parents=True, exist_ok=True)
                    shutil.move(str(f), d / f.name); log(f'중복 {f.name} → inbox/duplicates (이미 처리함)')
                    continue
            dt = parse_name(f)[0]
            if start and f'{dt:%Y-%m-%d %H:%M}' < start:      # 설정한 날 이전 녹음 → 처리하지 않고 비켜 둔다
                d = kb.root / 'inbox/old'; d.mkdir(parents=True, exist_ok=True)
                shutil.move(str(f), d / f.name); log(f'예전 녹음 {f.name} ({dt:%F}) → inbox/old (start_after {start} 이전)')
                continue
            out.append((dt, folder, f))
    crash_keep({f.name for _, _, f in out})
    return sorted(out)


def mark_seen(kb, f):
    seen = kb.j('seen.json', []); seen.append([f.name, f.stat().st_size]); kb.wj('seen.json', seen)


def reprocess(kb, ids, keep_asr=False):
    """기록을 원본 음성으로 처음부터 다시 정리한다(화자 구분 같은 처리 방식이 바뀌었을 때).
    옛 기록·지문·처리 표시를 지우고 원본을 inbox 로 되돌린 뒤 바로 process. 기록 id 는 그대로 둔다(.va/reprocess_ids.json, 끊겨도 다음 처리가 씀).
    사용자가 화자 이름을 고친 기록은 건너뛴다
    (새 기록의 화자 이름표가 달라져 그 수정을 옮길 수 없음). 할 일은 근거만 떼고, 사용자가 손대지 않았고 이 기록에서만
    나온 할 일은 지운다(다시 정리하면서 새로 생김)."""
    seen = kb.j('seen.json', []); voices = Voices(kb); todo = Todo(kb); done = []; names = set()
    pins = kb.j('reprocess_ids.json', {}); cands = kb.j('candidates.json', []); night = kb.j('nightly.json', None)
    for rid in ids:
        rec = kb.load(rid)
        if not rec:
            log(f'다시 정리: {rid} 없음'); continue
        if any(sp.get('basis') == '사용자 수정' for sp in rec['speakers'].values()):
            log(f'다시 정리: {rid} 건너뜀 (사용자가 화자 이름을 고친 기록)'); continue
        src = kb.root / rec['audio']
        if not src.exists():
            log(f'다시 정리: {rid} 원본 음성 없음'); continue
        folder = rec['source'] if rec['source'] in ('call', 'meeting') else 'memo'   # 회의는 meeting 으로 되돌려야 long_engine 이 확실히 붙는다
        dst = kb.root / 'inbox' / folder / rec['filename']
        dst.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(src, dst)
        old = datetime.strptime(rec['date'], '%Y-%m-%d %H:%M').timestamp()
        os.utime(dst, (old, old))                       # 막 올라온 파일로 보고(30초 규칙) 건너뛰지 않게 녹음 시각으로
        for p in (kb.rec_path(rid), kb.va / 'records' / f'{rid}.json', kb.root / 'voices/records' / f'{rid}.json', src):
            p.unlink(missing_ok=True)
        # 지난 정리가 남긴 근거도 뗀다. 남겨 두면 같은 녹음이 다시 정리되며 한 번 더 세어진다(11-11: 이 녹음 하나뿐인
        # 목소리 묶음이 옛 추정 + 새 추정 = 기록 2건으로 '확정', 이름 후보도 같은 식으로 사전에 들어감)
        for c in voices.d.get('clusters', []):
            had = any(r[0] == rid for r in c['records'])
            c['records'] = [r for r in c['records'] if r[0] != rid]
            g = c.get('guesses') or {}
            for n in list(g):
                g[n] = [x for x in g[n] if x != rid]
                if not g[n]:
                    del g[n]
            if had and not c['records']:    # 이 녹음에서만 나온 묶음: 이름 · 지문을 비워 다시 정리한 녹음이 자기 자신과 맞춰지지 않게(id 는 번호 매김 때문에 남김)
                c.update(name=None, conf=None, guesses={}, sec=0, emb=[0.0] * len(c['emb']), retired=f'다시 정리 {rid[:16]}')
        voices.d['call_pairs'] = [p for p in voices.d.get('call_pairs', []) if p.get('rid') != rid]
        for c in cands:
            c['evidence'] = [e for e in c['evidence'] if e.get('record') != rid]
        cands = [c for c in cands if c['evidence'] or c['status'] != '대기']
        if night:
            night['seen'] = [x for x in night.get('seen', []) if x != rid]   # 밤 정리가 다시 정리된 기록을 새 기록처럼 다시 본다
        pins[rec['filename']] = rid
        seen = [x for x in seen if x[0] != rec['filename']]
        for tid in list(todo.s['items']):
            it = todo.s['items'][tid]
            it['evidence'] = [e for e in it['evidence'] if e.get('record') != rid]
            if not it['evidence'] and it.get('source') == rid and not it.get('locked'):
                del todo.s['items'][tid]
        done.append(rid); names.add(rec['filename']); log(f'다시 정리: {rid} → inbox/{folder}/{rec["filename"]}')
    voices.save(); kb.wj('seen.json', seen); todo.save()
    kb.wj('reprocess_ids.json', pins); kb.wj('candidates.json', cands)
    if night:
        kb.wj('nightly.json', night)
    if done:       # keep_asr: 받아쓰기 · 화자 구분은 지난번 것(state/work/.../analysis.json)을 쓰고 Claude 정리부터 다시(긴 회의면 약 25분 절약)
        process(kb, reuse=names if keep_asr else set())


RETRY_WAIT = [2, 5, 10, 20, 40, 60, 60, 60, 60]   # 분. 잠깐 실패가 10번째면 failed/ (모두 약 5시간: Claude 사용량 한도 5시간도 넘김)


def retry_state():
    p = core.STATE / 'retry.json'
    return json.loads(p.read_text()) if p.exists() else {}


def save_retry(d):
    p = core.STATE / 'retry.json'
    if d:
        p.write_text(json.dumps(d, ensure_ascii=False, indent=1) + '\n')
    else:
        p.unlink(missing_ok=True)


CRASH_MAX = 3   # 같은 녹음을 처리하다 프로그램이 이만큼 연속으로 죽으면 failed/


def crash_count(name, step):
    """녹음마다 처리를 시작하고 끝(성공 · 말 없음 · 실패 · 잠깐 실패)을 못 본 횟수 = 처리 중 통째로 죽은 횟수.
    step=+1 처리 시작 때, 0 읽기만, None 끝났을 때 지우기. 시험 실행(DRY)은 운영 상태를 건드리지 않는다."""
    if DRY:
        return 0
    p = core.STATE / 'crash.json'
    d = json.loads(p.read_text()) if p.exists() else {}
    if step == 0:
        return d.get(name, 0)
    if step is None:
        if d.pop(name, None) is None:
            return 0
    else:
        d[name] = d.get(name, 0) + step
    if d:
        p.write_text(json.dumps(d, ensure_ascii=False, indent=1) + '\n')
    else:
        p.unlink(missing_ok=True)
    return d.get(name, 0)


def crash_keep(names):
    """받은편지함에 없는 녹음의 죽은 횟수는 버린다(손으로 비켜 두었다 되돌린 녹음이 옛 횟수부터 세지 않게, retry.json 과 같은 규칙)."""
    p = core.STATE / 'crash.json'
    if DRY or not p.exists():
        return
    d = json.loads(p.read_text()); k = {n: v for n, v in d.items() if n in names}
    if k != d:
        if k:
            p.write_text(json.dumps(k, ensure_ascii=False, indent=1) + '\n')
        else:
            p.unlink(missing_ok=True)


def unmark_seen(kb, name):
    kb.wj('seen.json', [x for x in kb.j('seen.json', []) if x[0] != name])


def process(kb, reuse=()):
    s = core.settings(kb.root)
    files = inbox_files(kb)
    retry = {k: v for k, v in retry_state().items() if k in {f.name for _, _, f in files}}   # 받은편지함에서 없어진 파일은 잊는다
    files = [x for x in files if retry.get(x[2].name, {}).get('next', 0) <= time.time()]       # 다시 할 때가 안 된 파일은 건너뜀
    if files and not DRY and not core.online():      # 인터넷이 끊겼으면 손대지 않고 미룬다(Claude 를 못 부름). 기록은 30분에 한 번만
        mark = core.STATE / 'offline'
        if not mark.exists() or time.time() - mark.stat().st_mtime > 1800:
            log(f'인터넷 끊김(이름 풀이 실패): 녹음 {len(files)}건 처리를 미룸'); mark.touch()
        files = []
    voices, todo = Voices(kb), Todo(kb)
    edits = todo.sync_user_edits(); fixed = kb.sync_speaker_edits(voices)
    if not files and not edits and not fixed:
        return
    titles, new_todos, closed, new_recs = [], [], [], []
    for _, folder, f in files:
        t0 = time.time(); core.heartbeat()
        try:
            mark_seen(kb, f); crash_count(f.name, +1)
            try:
                rec, nt, cl, retro = process_one(kb, f, folder, s, voices, todo, reuse=f.name in retry or f.name in reuse)
            finally:
                llm.forget_sessions()
            titles.append(rec['title']); new_todos += nt; closed += cl; new_recs.append(rec)
            todo.checkpoint()
            log(f"처리 {f.name} → {rec['id']} ({time.time() - t0:.0f}초, 할 일 {len(nt)}, 끝남 {len(cl)}, 소급 {retro})"
                + (f" ({retry[f.name]['tries'] + 1}번째 시도)" if f.name in retry else ''))
            if retry.pop(f.name, None):
                save_retry(retry)
            crash_count(f.name, None)
        except NoSpeech:            # 말 없는 녹음은 empty/ 로 비켜 두고 알림 없이 넘어간다
            crash_count(f.name, None)
            fd = kb.root / 'inbox/empty'; fd.mkdir(parents=True, exist_ok=True)
            (shutil.copy2 if DRY else shutil.move)(str(f), fd / f.name)
            log(f'말 없음 {f.name} → inbox/empty (건너뜀)')
        except Exception as e:
            r = retry.get(f.name) or {'tries': 0, 'first': f'{datetime.now():%F %T}'}
            r['tries'] += 1
            if not DRY and core.transient(e) and r['tries'] <= len(RETRY_WAIT) and f.exists():
                # 잠깐 실패(인터넷 끊김 · 서버 과부하 등): 받은편지함에 그대로 두고 조금 뒤 다시. 처리 표시를 지워야 중복으로 비켜 두지 않는다
                wait = RETRY_WAIT[r['tries'] - 1]
                r.update(next=time.time() + wait * 60, err=f'{type(e).__name__}: {str(e)[:200]}')
                retry[f.name] = r; save_retry(retry); unmark_seen(kb, f.name); crash_count(f.name, None)
                log(f'잠깐 실패 {f.name} ({r["tries"]}번째): {type(e).__name__}: {str(e)[:160]} → {wait}분 뒤 다시')
                continue
            if retry.pop(f.name, None):     # 진짜 실패이거나 잠깐 실패가 너무 오래 계속됨 → 지금처럼 failed/ 에 로그와 남기고 알림
                save_retry(retry)
            crash_count(f.name, None)
            fd = kb.root / 'inbox/failed'; fd.mkdir(parents=True, exist_ok=True)
            if f.exists():          # 원본을 저장소로 옮긴 뒤에 난 오류면 이미 없다(여기서 또 터지면 뒤 녹음까지 멈춤)
                (shutil.copy2 if DRY else shutil.move)(str(f), fd / f.name)
            (fd / f'{f.name}.log').write_text(f'{datetime.now():%F %T}\n{type(e).__name__}: {e}\n' + (f'(잠깐 실패로 {r["tries"]}번 시도, 처음 {r["first"]})\n' if r['tries'] > 1 else '')
                                              + '\n' + traceback.format_exc()[-3000:])     # 어디서 났는지(11-10 UnicodeDecodeError 는 마지막 줄만 남아 찾기 어려웠음)
            log(f'실패 {f.name}: {type(e).__name__}: {e}' + (f' ({r["tries"]}번 시도 끝)' if r['tries'] > 1 else ''))
            notify('업무 비서 처리 실패', f'{f.name}: {str(e)[:80]}')
    if kb.promote_candidates():
        for r in kb.all_records():          # 새로 들어간 별칭·엔티티로 지난 기록 다시 연결
            kb.save(r)
    if new_recs:
        flow_new(kb, s, new_recs)
    edits += todo.sync_user_edits()    # 처리하는 동안(윈도우 CPU 는 한 시간도) 사용자가 고친 할 일을 다시 쓰면서 덮지 않게 한 번 더 읽는다
    todo.render(); kb.rebuild()
    msg = f"기록 {len(titles)}건: " + ', '.join(titles) if titles else f"사용자 수정 반영 {len(edits) + len(fixed)}건"
    kb.commit(msg)
    if titles:
        mine = [todo.s['items'][t]['text'] for t in dict.fromkeys(new_todos)]
        hide = {r['title'] for r in new_recs if r.get('sensitive')} if core.IS_WIN else set()      # 윈도우 알림은 잠금 화면 · 알림 센터에 남는다 → 민감 기록은 건수만
        notify(f'새 기록 {len(titles)}건', ' · '.join('민감 기록' if t in hide else t for t in titles)[:120])
        if mine:
            notify(f'내 할 일 {len(mine)}개', '' if hide else ' · '.join(mine)[:120])


def flow_shorten_all(kb):
    d = flow.load(kb); n = flow.shorten(kb, d['flows']); flow.save(kb, d); print(f'줄인 글 {n}개')


def flow_new(kb, s, recs):
    """새 기록의 조각을 업무 흐름에 넣는다(기록 1건에 Claude 1번). 실패해도 녹음 처리는 그대로 끝나고, 밤 정리(flow.catchup)가 다시 한다."""
    if not s.get('flows', True):
        return
    try:
        d = flow.load(kb); recs_all = kb.all_records(); F = flow.fragments(kb, recs_all)
        flow.prune(d, F, {r['id'] for r in recs_all})       # 다시 정리로 없어진 조각을 먼저 뺀다
        V = flow.vectors(F, s)
    except Exception as e:
        log(f'흐름 준비 실패(밤 정리에서 다시): {type(e).__name__}: {str(e)[:160]}'); return
    for rec in recs:
        core.heartbeat()
        try:
            flow.assign(kb, rec, d, F, V, s)
        except Exception as e:
            log(f"흐름 넣기 실패 {rec['id'][:40]}(밤 정리에서 다시): {type(e).__name__}: {str(e)[:160]}")
            if core.transient(e):
                break
        finally:
            flow.save(kb, d)


# ── 밤 정리 (⑧) ───────────────────────────────────────────
def reminutes(kb, ids):
    """저장된 기록(받아쓰기·화자)으로 회의록만 새로 만든다. 받아쓰기·화자 구분·기록 정리는 다시 하지 않는다(Claude 1번/건)."""
    s = core.settings(kb.root)
    for rid in ids:
        r = kb.load(rid)
        if not r:
            log(f'회의록 다시: {rid} 없음'); continue
        talk = {}
        for u in r['utts']:
            talk[u['spk']] = talk.get(u['spk'], 0) + u['e'] - u['s']
        a = {'duration': r['duration'], 'utts': r['utts'], 'talk_sec': talk}
        dt = datetime.strptime(r['date'], '%Y-%m-%d %H:%M')
        try:
            r['minutes_data'], r['minutes'] = write_minutes(a, r, r['source'], dt, Path(r.get('filename') or rid), r.get('contact'), s)
            kb.save(r); log(f'회의록 다시: {rid}')
        except Exception as e:
            log(f'회의록 다시 실패 {rid}: {type(e).__name__}: {str(e)[:120]}')
    kb.rebuild(); kb.commit('회의록 다시 만들기: ' + ', '.join(ids)[:200])


def relayout(kb):
    """설정의 회의록 양식(minutes_layout)으로 모든 회의록을 다시 그린다. Claude 안 씀."""
    lay = core.settings(kb.root).get('minutes_layout', 'B'); n = 0
    for r in kb.all_records():
        if r.get('minutes_data'):
            r['minutes'] = minutes_md.to_markdown(r['minutes_data'], lay); kb.save(r); n += 1
    kb.commit(f'회의록 양식 {lay} 로 다시 그림'); log(f'회의록 양식 {lay}: {n}건 다시 그림')


def when(dt):
    """'2026-11-05 (목) 16:08'. 요일은 늘 한글(%a 는 셸 언어 설정을 따라 영어로 나올 수 있음)."""
    return f"{dt:%Y-%m-%d} ({'월화수목금토일'[dt.weekday()]}) {dt:%H:%M}"


def share(kb, rid, layout=None):
    """공유용 회의록 HTML 한 파일 → ~/VoiceArchive/share/ (git 밖). 경로를 출력한다."""
    r = kb.load(rid)
    if not r or not r.get('minutes_data'):
        print('회의록 구조가 없는 기록입니다 (1분 미만이거나 예전 방식)'); return
    lay = layout or core.settings(kb.root).get('minutes_layout', 'B')
    d = r['minutes_data']; title = d.get('title') or r['title']
    out = kb.root / 'share' / f"{r['date'][:10]} {slug(title, 40)}.html"
    out.parent.mkdir(parents=True, exist_ok=True)
    dt = datetime.strptime(r['date'], '%Y-%m-%d %H:%M')
    out.write_text(minutes_md.to_html(d, lay, title, f"{when(dt)}", f"{int(r['duration'] // 60)}분"))
    print(out)


def tidy(kb):
    """한 번 정리: 이미 만든 기록·할 일·엔티티 글에서 긴 줄표를 없애고(작성자 규칙) 문서를 다시 그린다. Claude 안 씀."""
    n = 0
    for r in kb.all_records():
        c = core.nodash({k: v for k, v in r.items() if k not in ('utts', 'audio', 'filename', 'id', 'date')})
        if any(c[k] != r[k] for k in c):
            r.update(c); n += 1
        kb.save(r)
    ents = kb.j('entities.json', {})
    kb.wj('entities.json', core.nodash(ents))
    todo = Todo(kb)
    for it in todo.s['items'].values():
        it['text'] = core.nodash(it['text'])
    todo.save(); todo.render()
    kb.rebuild()
    kb.commit('정리: 긴 줄표 없애기 · 엔티티 페이지 다시 그리기')
    log(f'정리: 기록 {n}건 글 고침, 문서 다시 그림')


def nightly(kb):
    """밤 정리: 후보 편입, 새 결정이 있으면 결정 충돌 찾기(Claude), 페이지 다시 쓰기.
    사람 · 프로젝트 '현재 상태' 를 매일 Claude 로 다시 쓰던 것은 뺐다(11-06: 앱에서 그 메뉴를 없앴고, 볼 곳 없는 글에 매일 Opus 를 쓸 까닭이 없음)."""
    s = core.settings(kb.root); st = kb.j('nightly.json', {'last': '1970-01-01 00:00'})
    kb.promote_candidates()
    recs = kb.all_records(); new = [r for r in recs if r['date'] > st['last'] or r['id'] not in st.get('seen', [])]
    if any(r['decisions'] for r in new):
        frag = kb.j('fragments.json', {})
        decs = [f"- {d['id']} | {d.get('project') or '-'} | {r['date'][:10]} | {r['title']} | {d['text']}" for r in recs[-80:] for d in r['decisions']
                if not frag.get(d['id'], {}).get('superseded_by')]
        try:
            out = llm.ask_json(llm.prompt('nightly', decisions='\n'.join(decs[-60:]) or '- 없음'), s)
            conf = [c for c in out.get('conflicts') or [] if isinstance(c, dict)]
            if conf:
                kb.wj('conflicts.json', kb.j('conflicts.json', []) + [{**c, 'at': f'{date.today()}'} for c in conf])
                notify('결정 충돌 확인', f'{len(conf)}건' if core.IS_WIN else ' · '.join(c.get('note', '') for c in conf)[:120])
            log(f'밤 정리: 결정 충돌 {len(conf)}건')
        except Exception as e:
            log(f'밤 정리 실패: {e}')
    try:                                       # 업무 흐름: 낮에 못 넣은 기록 보충 → 오늘 바뀐 흐름 · 보류 다시 보기(볶기)
        n = flow.catchup(kb)
        if n:
            log(f'밤 정리: 흐름에 늦게 넣은 기록 {n}건')
        flow.roast(kb)
    except Exception as e:
        log(f'밤 정리 흐름 실패: {type(e).__name__}: {str(e)[:160]}')
    try:                                       # 처리 뒤 지우기에서 빠진 변환 wav(14일 넘은 작업 폴더, 기준은 clean_work)
        out = clean_work(kb, days=14)
        if out['지움']:
            log(f"밤 정리: 14일 넘은 작업 폴더 {len(out['지움'])}곳 변환 wav {out['파일']}개 {gb(out['바이트'])} 지움" + (' (시험이라 안 지움)' if DRY else ''))
    except Exception as e:
        log(f'밤 정리 작업 폴더 정리 실패: {type(e).__name__}: {str(e)[:160]}')
    kb.wj('nightly.json', {'last': f'{datetime.now():%F %H:%M}', 'seen': [r['id'] for r in recs]})
    kb.rebuild(); kb.commit('밤 정리')


# ── 아침 리포트 ─────────────────────────────────────────────
def morning(kb, today=None):
    todo = Todo(kb); todo.sync_user_edits(); todo.render(today)
    p, n = todo.report(today)
    if (today or date.today()).weekday() == 0:
        with open(p, 'a') as f:
            f.write('\n' + growth_md(kb, 7))
    kb.commit(f'할 일 리포트 {p.stem}')
    notify('오늘 할 일', f"기한 지남 {n['기한 지남']} · 이번 주 {n['오늘·이번 주 기한']} · 새로 {n['새로 생김']} · 자동 완료 {n['자동 완료됨']}")
    return p


def growth_md(kb, days):
    since = f'{datetime.now() - timedelta(days=days):%F}'; ev = []
    p = kb.va / 'growth.jsonl'
    for line in (p.read_text().splitlines() if p.exists() else []):
        e = json.loads(line)
        if e['at'] >= since:
            ev.append(e)
    by = {}
    for e in ev:
        by.setdefault(e['what'], []).append(e)
    lines = [f'## 이번 주에 자란 것 (읽기만 하면 됨, 승인 아님)']
    for what, es in by.items():
        ex = ', '.join(str(e.get('name') or e.get('alias') or e.get('todo') or e.get('changes') or e.get('count') or '') for e in es[:6])
        lines.append(f'- {what} {len(es)}건' + (f': {ex}' if ex.strip(', ') else ''))
    return '\n'.join(lines if ev else lines + ['- 없음']) + '\n'


# ── 주간 자기 점검 (7.7) ───────────────────────────────────
def weekly(kb):
    s = core.settings(kb.root); since = f'{datetime.now() - timedelta(days=7):%F}'
    recs = kb.all_records(); week = [r for r in recs if r['date'] >= since]
    spk = [sp for r in week for sp in r['speakers'].values()]
    low = sum(1 for sp in spk if sp['confidence'] != '확정') / max(len(spk), 1)
    utts = [u for r in week for u in r['utts']]
    suspect = sum(1 for u in utts if u.get('suspect')) / max(len(utts), 1)
    audio_h = sum(r['duration'] for r in week) / 3600
    proc = sum(r['timing']['stt'] + r['timing']['diar'] + r['timing'].get('long', 0) for r in week) / 60
    failed = len(list((kb.root / 'inbox/failed').glob('*.log')))
    todo = Todo(kb); items = todo.s['items'].values()
    stats = {'기록': len(week), '녹음 시간(시간)': round(audio_h, 2), '1시간당 처리(분)': round(proc / audio_h, 1) if audio_h else None,
             '확정 아닌 화자 비율': round(low, 2), '환각 의심 문장 비율': round(suspect, 3), '실패 파일': failed,
             '열린 내 할 일': sum(1 for i in items if i['status'] == '열림'), '사용자가 고친 할 일': sum(1 for i in items if i['locked'])}
    sp = kb.root / 'settings.json'; was = sp.read_bytes() if sp.exists() else None
    vnotes = []; changes = tune_voice(kb, s, vnotes)
    if suspect > 0.05 and s['vad_threshold'] < 0.6:
        changes.update(core.save_settings({'vad_threshold': round(s['vad_threshold'] + 0.05, 2)}, f'환각 의심 {suspect:.1%} > 5%', kb.root))
    if changes:
        ok, detail = regress(kb, s)      # s = 바꾸기 직전 설정
        if not ok:      # 회귀 시험이 나빠지면 되돌린다
            if shutil.which('git'):
                subprocess.run(['git', '-C', str(kb.root), 'checkout', '--', 'settings.json'])
            elif was is not None:       # git 이 없는 PC(윈도우)는 바꾸기 전 내용을 되쓴다
                sp.write_bytes(was)
            changes = {'되돌림': detail}
        kb.grow('설정 조정', changes=changes, why='주간 자기 점검')
    tax_out = {}
    if len(week) >= 3:
        usage = {}
        for r in recs[-200:]:
            for a in r['areas']:
                usage[a] = usage.get(a, 0) + 1
        try:
            tax_out = llm.ask_json(llm.prompt('weekly', stats=json.dumps(stats, ensure_ascii=False), taxonomy=json.dumps(kb.taxonomy(), ensure_ascii=False),
                                              usage=json.dumps(usage, ensure_ascii=False), titles='\n'.join(f"- {r['title']} {r['areas']}" for r in week[-40:]),
                                              entities='\n'.join(f"- {k}: {e['type']} {e['aliases'][:4]}" for k, e in kb.entities().items()),
                                              growth=growth_md(kb, 7)), s)
            apply_taxonomy(kb, tax_out)
        except Exception as e:
            log(f'주간 점검 Claude 실패: {e}')
    kb.rebuild(); kb.commit('주간 자기 점검')
    rep = core.AGENT_HOME / 'reports' / f'{date.today()}-주간.md'; rep.parent.mkdir(parents=True, exist_ok=True)
    imp = tax_out.get('improvements') or []
    rep.write_text('\n'.join([f'# 업무 비서 주간 자기 점검 {date.today()}', '', '## 이번 주 숫자'] + [f'- {k}: {v}' for k, v in stats.items()]
                             + ['', growth_md(kb, 7), '## 자동 조정한 설정', f'- {changes or "없음"}'] + [f'- 제안만(안 바꿈): {x}' for x in vnotes] + ['', '## 분류 정리', f"- {tax_out.get('summary') or '없음'}", '',
                                '## 에이전트 개선 제안'] + ([f"{i + 1}. {x.get('problem')}, 근거: {x.get('evidence')} → 제안: {x.get('proposal')}" for i, x in enumerate(imp[:2]) if isinstance(x, dict)] or ['- 없음']) + ['']))
    return rep


def tune_voice(kb, s, notes=None):
    """확정된 이름끼리 목소리 유사도를 모아 '같은 사람' 기준값을 실제 자료로 맞춘다."""
    prints = []
    for p in (kb.root / 'voices/records').glob('*.json'):
        for lab, v in json.loads(p.read_text()).items():
            if v['conf'] == '확정' and v['name'] != '미상':
                prints.append((v['name'], p.stem, np.array(v['emb'])))
    same, diff = [], []
    for i in range(len(prints)):
        for j in range(i + 1, len(prints)):
            if prints[i][1] != prints[j][1]:
                (same if prints[i][0] == prints[j][0] else diff).append(float(prints[i][2] @ prints[j][2]))
    if len(same) < 5 or len(diff) < 5:
        return {}
    p_same, p_diff = float(np.percentile(same, 10)), float(np.percentile(diff, 90))
    if p_same <= p_diff:    # 같은 사람 쌍 아래쪽이 다른 사람 쌍 위쪽보다 낮으면 가운데 값은 뜻이 없음(11-28 0.435 · 0.517 → 0.48)
        msg = f'목소리 기준을 자료로 못 정함: 같은 사람 아래 10% {p_same:.2f} 가 다른 사람 위 10% {p_diff:.2f} 보다 낮음(지금 {s["voice_match"]} 그대로)'
        log(f'  주간 점검 제안: {msg}')
        if notes is not None:
            notes.append(msg)
        return {}
    th = round((p_same + p_diff) / 2, 2)
    lo = core.BOUNDS['voice_match'][0]
    if th < lo:     # 안전 바닥 아래로는 스스로 내리지 않고 제안만(11-23 에 0.45 로 내려 남을 '나 확정' 으로 붙였음)
        msg = f'목소리 기준 {th} (바닥 {lo} 아래라 안 바꿈, 확정 화자 같은 사람 {len(same)}쌍 · 다른 사람 {len(diff)}쌍)'
        log(f'  주간 점검 제안: {msg}')
        if notes is not None:
            notes.append(msg)
        return {}
    return core.save_settings({'voice_match': th}, f'확정 화자 같은 사람 {len(same)}쌍 · 다른 사람 {len(diff)}쌍', kb.root)


def apply_taxonomy(kb, out):
    t = kb.taxonomy(); recs = kb.all_records(); n = 0
    used = {a for r in recs[-200:] if r['date'] >= f'{datetime.now() - timedelta(days=28):%F}' for a in r['areas']}
    for m in out.get('merge_areas') or []:
        if isinstance(m, list) and len(m) == 2 and m[0] in t['areas'] and m[1] in t['areas'] and m[0] != m[1]:
            t['areas'].remove(m[0]); n += 1
            for r in recs:
                if m[0] in r['areas']:
                    r['areas'] = list(dict.fromkeys(m[1] if a == m[0] else a for a in r['areas'])); kb.save(r)
            kb.grow('업무 영역 합침', name=f'{m[0]} → {m[1]}')
    for a in out.get('retire_areas') or []:
        if a in t['areas'] and a not in used and len(t['areas']) > 4:
            t['areas'].remove(a); t.setdefault('retired_areas', []).append(a); kb.grow('업무 영역 은퇴', name=a); n += 1
    for a in out.get('add_areas') or []:
        if isinstance(a, str) and a not in t['areas']:
            t['areas'].append(a); kb.grow('새 업무 영역', name=a); n += 1
    kb.save_taxonomy(t)
    ents = kb.j('entities.json', {})
    for m in out.get('merge_entities') or []:
        if isinstance(m, list) and len(m) == 2 and m[0] in ents and m[1] in ents and m[0] != m[1] and m[0] != '나':
            dup = ents.pop(m[0]); ents[m[1]]['aliases'] = list(dict.fromkeys(ents[m[1]]['aliases'] + [m[0]] + dup['aliases']))
            if dup.get('mishear'):
                ents[m[1]]['mishear'] = list(dict.fromkeys(ents[m[1]].get('mishear', []) + dup['mishear']))
            kb.wj('entities.json', ents); kb.grow('엔티티 합침', name=f'{m[0]} → {m[1]}'); n += 1
    return n


# ── 받아쓰기 이름 오기 바로잡기 ────────────────────────────────
NAME_KEEP = {'utts', 'id', 'audio', 'filename', 'diar', 'models', 'timing', 'entities', 'speakers', '_rendered_speakers',
             'quote', 'quotes', 'basis', 'evidence', 'voices'}   # 받아쓰기 원문 · 인용 · id · 경로는 그대로(링크가 깨지지 않게)


def fix_name(kb, wrong, right, only=None, etype='person'):
    """받아쓰기가 사람 · 직함을 잘못 적은 이름을 바로잡는다(11-11, 예: '홍길덩' 은 홍길동, 내 이름 · 직함 오기는 '나').
    right 가 이미 있는 엔티티면 wrong 을 그 엔티티의 받아쓰기 오기(mishear)로 묶고, wrong 이 따로 등록돼 있었으면 합친다.
    없으면 wrong 엔티티의 이름을 right 로 바꾸고 옛 이름 · 별칭은 오기로 옮긴다. 오기는 이름 맞추기에만 쓰이고 받아쓰기 힌트에는 안 들어간다.
    기록 글 · 화자 이름 · 엔티티 연결 · 흐름 · 할 일의 wrong 을 right 로 바꾸고, 기록마다 요약에 처음 나오는 곳에 '(받아쓰기 wrong)' 를 단다.
    only: 이 기록 id 들과 거기서 나온 흐름 · 할 일만 바꾼다(같은 오기가 다른 회의에서는 다른 말일 수 있을 때). 오기 등록은 그대로라 다음 받아쓰기부터 맞춘다.
    etype: right 를 새로 만들 때 종류(사람이 아닌 낱말이면 topic 등)."""
    from .kb import norm, person_aliases
    ents = kb.j('entities.json', {})
    old_id, new_id = kb.resolve(wrong, None, ents), kb.resolve(right, None, ents)
    title_al = lambda x: [x, x[:-1]] if x.endswith('님') else person_aliases(x)
    # '님' 을 떼고 붙인 꼴도 오기. 띄어 쓴 오기에서 뗀 꼴은 뒤 낱말이 짧아('… 손') '손해' 같은 다른 말과 겹쳐 넣지 않는다
    base = wrong[:-1].rstrip() if wrong.endswith('님') else wrong
    forms = {wrong} | ({base, base + '님'} if ' ' not in base else set())
    gone = None
    if old_id and old_id != new_id:
        e = ents.pop(old_id)
        forms |= {old_id, *e['aliases'], *e.get('mishear', [])}
        gone = kb.root / ENTITY_DIRS[e['type']] / f'{slug(old_id, 60)}.md'
        if not new_id:
            new_id = right
            ents[right] = {'type': e['type'], 'name': right, 'aliases': title_al(right) if e['type'] == 'person' else [right], 'area': e.get('area')}
    elif not new_id:
        new_id = right
        ents[right] = {'type': etype, 'name': right, 'aliases': title_al(right) if etype == 'person' else [right], 'area': None}
    tgt = ents[new_id]
    named = {norm(x) for x in ([new_id, right] + (title_al(new_id) + title_al(right) if tgt['type'] == 'person' else []))}
    ok = {norm(a) for a in tgt['aliases']} | named
    # 바른 이름과 같은 꼴은 오기가 아니다. 다만 사용자가 틀렸다고 한 말(wrong · 님 붙이고 뗀 꼴)은 바른 엔티티의 별칭에 들어가 있어도
    # (별칭 후보가 편입된 것) 오기로 옮긴다: 별칭에 남으면 받아쓰기 힌트 앞자리에 오기가 실리고 기록 글도 안 바뀜(12-07 검토)
    said = {f for f in {wrong, base, base + '님'} if f in forms}
    forms = sorted({f for f in forms if f and norm(f) not in ok} | {f for f in said if f and norm(f) not in named}, key=len, reverse=True)
    if not forms:   # 빈 꼴이면 아래 정규식이 빈 문자열에 맞아 모든 글자 사이에 바른 이름을 끼워 넣는다
        core.log(f'이름 오기 바로잡기 건너뜀: {wrong} 는 {new_id} 의 바른 이름과 같은 꼴')
        return {'엔티티': new_id, '오기': [], '바꾼 곳': '없음(바른 이름과 같은 꼴)'}
    if gone:
        gone.unlink(missing_ok=True)
    wrongset = {norm(f) for f in forms}
    tgt['aliases'] = [a for a in tgt['aliases'] if norm(a) not in wrongset]
    tgt['mishear'] = list(dict.fromkeys(tgt.get('mishear', []) + forms))
    kb.wj('entities.json', ents)
    kb.grow('받아쓰기 오기 바로잡음', entity=new_id, wrong=wrong)
    fn = {norm(f) for f in forms} | ({norm(old_id)} if old_id and old_id != new_id else set())   # 같은 엔티티면 바른 이름은 오기가 아님(후보가 거절되지 않게)
    # 따옴표 안은 받아쓰기를 일부러 인용한 것이라 그대로(11-11 시험: "(받아쓰기 '<오기>')" 의 오기가 바른 이름으로 바뀜)
    # 뒤에 영문 · 숫자가 이어지면 다른 낱말의 앞부분('CISO' 안의 'CIS')이라 그대로
    pat = re.compile(r'(?<![가-힣A-Za-z0-9\-\'"‘“])(?:' + '|'.join(map(re.escape, forms)) + r')(?![A-Za-z0-9])(\((?:이름 )?확인 필요\)|\(받아쓰기 그대로\))?')
    mark = '' if new_id == '나' else f'(받아쓰기 {wrong})'
    sub = lambda s: pat.sub(lambda m: new_id + (mark if m.group(1) else ''), s)

    def fix(o):
        if isinstance(o, str):
            return sub(o)
        if isinstance(o, list):
            return [fix(x) for x in o]
        if isinstance(o, dict):
            return {k: (v if k in NAME_KEEP else fix(v)) for k, v in o.items()}
        return o
    n = {'기록': 0, '흐름': 0, '할 일': 0, '후보': 0}
    only = set(only or [])
    for r in kb.all_records():
        if only and r['id'] not in only:
            continue
        before = json.dumps({k: v for k, v in r.items() if k != 'utts'}, ensure_ascii=False)
        had = [bool(pat.search(x)) for x in r.get('summary') or []]
        r = fix(r)
        for m in r.get('entities') or []:
            if isinstance(m, dict) and ((old_id and m.get('id') == old_id) or (not m.get('id') and norm(m.get('mention') or '') in fn)):
                m['id'] = new_id
        for sp in r['speakers'].values():
            if norm(sp.get('name') or '') in fn:
                sp['name'] = new_id
            if isinstance(sp.get('basis'), str):      # 근거 글(회의록에 보임)도. 이름표는 위에서만 바꾼다
                sp['basis'] = sub(sp['basis'])
        if mark and any(had) and not any(mark in x for x in r['summary']):
            i = had.index(True); r['summary'][i] = r['summary'][i].replace(new_id, new_id + mark, 1)
        if json.dumps({k: v for k, v in r.items() if k != 'utts'}, ensure_ascii=False) != before:
            kb.save(r); n['기록'] += 1
    fl = kb.j('flows.json', None)
    if fl and only:      # 그 기록에서 생겼거나 그 기록 조각이 든 흐름, 그 기록 조각의 자리 이유만
        F = flow.fragments(kb)
        mine = lambda fid: F.get(fid, {}).get('rec') in only
        fixed = {**fl, 'flows': {k: (fix(t) if t.get('born') in only or any(mine(m) for m in t.get('members') or []) else t) for k, t in fl['flows'].items()},
                 'place': {k: (fix(p) if mine(k) else p) for k, p in fl.get('place', {}).items()}}
    elif fl:
        fixed = fix(fl)
    if fl and fixed != fl:
        kb.wj('flows.json', fixed); n['흐름'] = 1
    tp = kb.root / 'todo/todo.md'
    if tp.exists():
        lines = tp.read_text().split('\n')
        items = Todo(kb).s['items']

        def ok_line(x):
            m = re.search(r'<!-- (t-\d+) -->', x)
            if not m or not only:
                return bool(m)
            it = items.get(m.group(1)) or {}
            return it.get('source') in only or any(e.get('record') in only for e in it.get('evidence') or [])
        new = [sub(x) if ok_line(x) else x for x in lines]
        n['할 일'] = sum(a != b for a, b in zip(lines, new))
        if n['할 일']:
            tp.write_text('\n'.join(new))
    todo = Todo(kb); todo.sync_user_edits()   # 문구를 사용자가 고친 것처럼 반영하고 잠근다(다시 정리해도 옛 이름으로 돌아가지 않게)
    for it in todo.s['items'].values():
        if norm(it.get('requested_by') or '') in fn:
            it['requested_by'] = new_id
    todo.save()
    cands = kb.j('candidates.json', [])
    for c in cands:
        left = c['value'].partition('→')[0].strip() if c['kind'] == 'alias' else c['value']
        if norm(left) in fn and c['status'] == '대기' or (c['kind'] in ENTITY_DIRS and norm(c['value']) in fn and c['status'] == '편입'):
            c['status'] = '편입' if c['kind'] == 'alias' and (c.get('target') or '') == new_id else '거절'
            c['at'] = f'{date.today()}'; c['why'] = f'받아쓰기 오기 → {new_id}'; n['후보'] += 1
    kb.wj('candidates.json', cands)
    voices = Voices(kb)
    for c in voices.d.get('clusters', []):
        if norm(c.get('name') or '') in fn:
            c['name'] = new_id
    voices.save()
    flow.render(kb); todo.render(); kb.rebuild()
    kb.commit(f'받아쓰기 이름 오기 바로잡음: {wrong} → {new_id} (기록 {n["기록"]}건' + (f', {len(only)}건만' if only else '') + ')')
    log(f'이름 오기 바로잡음: {wrong} → {new_id}, 오기 {forms}, {n}' + (f', 기록 {sorted(x[:16] for x in only)} 만' if only else ''))
    return {'엔티티': new_id, '오기': forms, **n}


# ── 기록 id 바꾸기 · 끊긴 참조 잇기 (11-11) ───────────────────
# 다시 정리가 제목으로 새 id 를 만들던 옛 판(전달 키트 6판까지) 할 일 리포트 · 이름 후보 · 흐름 · 목소리 지문이 옛 id 를 가리킨 채 남았다.
# 이제 다시 정리는 id 를 지키고(reprocess_ids.json), 이미 끊긴 것은 relink-stale 로, id 를 되돌릴 때는 rename-record 로 고친다.
TEXT_EXT = {'.md', '.json', '.jsonl', '.yaml', '.yml', '.html', '.txt', '.csv'}


def relink(kb, pairs):
    """저장소 글 · json 안 기록 id 참조를 옛 id → 새 id 로 바꾼다(목소리 지문처럼 ASCII 로 저장한 json 도). 바뀐 파일 수."""
    forms = []
    for o, n in pairs:
        for a, b in {(o, n), (json.dumps(o)[1:-1], json.dumps(n)[1:-1])}:
            # 뒤에 id 글자가 이어지면 다른 기록 id(옛 id 가 '…-논의', 다른 기록이 '…-논의-2' 같은 경우)라 그대로
            forms.append((re.compile(re.escape(a) + r'(?![0-9A-Za-z가-힣\-]|\\u)'), b))
    changed = 0
    for p in kb.root.rglob('*'):
        if not p.is_file() or p.relative_to(kb.root).parts[0] == '.git' or p.suffix.lower() not in TEXT_EXT:
            continue
        try:
            s = p.read_text()
        except UnicodeDecodeError:
            continue
        t = s
        for a, b in forms:
            t = a.sub(lambda _, b=b: b, t)
        if t != s:
            p.write_text(t); changed += 1
    dedupe_refs(kb)
    return changed


def dedupe_refs(kb):
    """같은 녹음이 옛 id · 새 id 두 기록으로 세어져 생긴 겹침을 한 건으로(이름 후보 근거 · 목소리 추정 · 흐름 · 밤 정리)."""
    cands = kb.j('candidates.json', [])
    for c in cands:
        ev = {}
        for e in c['evidence']:
            ev[e['record']] = e                 # 같은 기록이면 나중(다시 정리한 쪽) 근거를 남긴다
        c['evidence'] = list(ev.values())
    kb.wj('candidates.json', cands)
    fl = kb.j('flows.json', None)
    if fl:
        for k in ('done', 'touched'):
            fl[k] = list(dict.fromkeys(fl.get(k, [])))
        kb.wj('flows.json', fl)
    night = kb.j('nightly.json', None)
    if night:
        night['seen'] = list(dict.fromkeys(night.get('seen', []))); kb.wj('nightly.json', night)
    voices = Voices(kb)
    for c in voices.d.get('clusters', []):
        c['records'] = [list(x) for x in dict.fromkeys(tuple(r) for r in c['records'])]
        for n in c.get('guesses') or {}:
            c['guesses'][n] = list(dict.fromkeys(c['guesses'][n]))
    # 묶음 '확정' 은 서로 다른 기록 2건의 같은 추정, 또는 목소리가 아닌 근거(통화 연락처 · 사용자 수정 · 본인 소개)의 확정이 있어야 한다.
    # 겹침을 한 건으로 줄여 모자라면 추정으로 되돌리고, 그 확정을 받아 간 화자도 추정으로(11-11)
    recs = {r['id']: r for r in kb.all_records()}; down = set()
    for c in voices.d.get('clusters', []):
        if c.get('conf') != '확정' or not c.get('name') or len((c.get('guesses') or {}).get(c['name'], [])) >= 2:
            continue
        sps = [(rid, ((recs.get(rid) or {}).get('speakers') or {}).get(lab)) for rid, lab in c['records']]
        same = [(rid, sp) for rid, sp in sps if sp and sp.get('name') == c['name'] and sp.get('confidence') == '확정']
        if any(not str(sp.get('basis') or '').startswith('목소리 일치') for _, sp in same):
            continue
        c['conf'] = '추정'
        for rid, sp in same:
            sp['confidence'] = '추정'; down.add(rid)
    voices.save()
    for rid in down:
        kb.save(recs[rid])
    if down:
        log(f'목소리 확정 되돌림: 근거가 한 녹음뿐인 묶음의 화자 → 추정 (기록 {len(down)}건)')


def rename_record(kb, old, new):
    """기록 id 를 바꾸고(기록 · 음성 · 목소리 지문 파일 이름) 저장소 안 모든 참조를 같이 바꾼다. 날짜 · 시각(앞 16자)은 같아야 한다."""
    ids = {r['id'] for r in kb.all_records()}
    if old not in ids or new in ids or old[:16] != new[:16] or any(i != old and i.startswith(old) for i in ids):
        raise SystemExit(f'못 바꿈: {old} → {new} (옛 id 가 없거나 새 id 가 있거나 시각이 다르거나 옛 id 로 시작하는 다른 기록이 있음)')
    moved = 0
    for p in sorted(kb.root.rglob(f'*{old}*')):
        if p.relative_to(kb.root).parts[0] != '.git' and p.is_file():
            p.rename(p.with_name(p.name.replace(old, new))); moved += 1
    changed = relink(kb, [(old, new)])
    kb.save(kb.load(new))
    flow.render(kb); Todo(kb).render(); kb.rebuild()
    kb.commit(f'기록 id 바꿈: {old} → {new} (파일 {moved}개 · 참조 고친 파일 {changed}개)')
    log(f'기록 id 바꿈 {old[:16]}…: 파일 {moved}개 · 참조 고친 파일 {changed}개')
    return {'파일': moved, '참조 고친 파일': changed}


def relink_stale(kb):
    """한때 있었다 없어진 기록 id(git 기록 · 캐시)를 같은 날짜 · 시각의 지금 기록으로 잇는다(그 시각 기록이 하나일 때만)."""
    cur = {r['id'] for r in kb.all_records()}
    out = subprocess.run(['git', '-C', str(kb.root), '-c', 'core.quotepath=off', 'log', '--format=', '--name-only', '--', '.va/records/'],
                         capture_output=True, text=True).stdout
    ever = {Path(x).stem for x in out.split('\n') if x.endswith('.json')}
    pat = re.compile(r'"(20\d\d-\d\d-\d\d-\d{4}-[^"\\]+)"')
    for name in ('candidates.json', 'flows.json', 'nightly.json'):
        p = kb.va / name
        if p.exists():
            ever |= set(pat.findall(p.read_text()))
    pairs, skip = [], []
    for o in sorted(ever - cur):
        same = [c for c in cur if c[:16] == o[:16]]
        (pairs.append((o, same[0])) if len(same) == 1 else skip.append(o))
    changed = relink(kb, pairs) if pairs else 0
    if pairs:
        flow.render(kb); Todo(kb).render(); kb.rebuild()
        kb.commit(f'끊긴 기록 참조 이음: 옛 id {len(pairs)}개 → 지금 기록 (고친 파일 {changed}개)')
    log(f'끊긴 기록 참조 이음: 옛 id {len(pairs)}개, 고친 파일 {changed}개, 짝 없음 {len(skip)}개')
    return {'옛 id': len(pairs), '고친 파일': changed, '짝 없음': [x[:16] for x in skip]}


def _voice_secs():
    """작업 폴더 analysis.json 의 화자별 말한 길이(초). 지문 앞 6개 값으로 찾는다(voices/records 에는 길이가 없음)."""
    out = {}
    for a in (core.STATE / 'work').glob('*/analysis.json'):
        for v in (json.loads(a.read_text()).get('voices') or {}).values():
            out[tuple(round(float(x), 5) for x in v['emb'][:6])] = v.get('sec', 1)
    return out


def _nz(v):
    v = np.asarray(v, float)
    return v / (np.linalg.norm(v) + 1e-9)


def demote_voice(kb, since, dry=False):
    """목소리로만 '확정' 된 화자 중 지금 기준(voice_match) 아래 것을 '추정' 으로 되돌린다(주간 점검이 기준을 낮춘 동안 붙은 것).
    since: 기준을 내린 시각('YYYY-MM-DD HH:MM'). 이름은 그대로 두고 확신만 내린다.
    1) 점수가 적힌 확정(날짜 무관): 내 지문 '목소리 지문 x' 는 기준, 묶음 '목소리 일치 v-… x' 는 기준 + 0.05 (hints 와 같은 규칙)
    2) 묶음 이름을 거슬러 받아 확정된 것('목소리 일치 (v-…)', since 전 저장소 판에서는 확정이 아니던 것, 날짜 무관):
       지금 묶음 중심과 기준 + 0.05 미만이거나 묶음 안 다른 기록 지문 누구와도 기준 미만(그 기준이면 한 묶음이 안 됨)
    내린 화자는 묶음 구성원 · 추정 기록에서 빼고, 건드린 묶음 중심 · 확신과 내 지문은 남은 확정 구성원으로 다시 만든다(무게는 말한 길이).
    기록 json · 회의록은 저장소 커밋 하나로, voices/ 는 git 밖이라 고치기 전 파일을 state/backup 에 둔다."""
    thr = core.settings(kb.root)['voice_match']; need2 = round(thr + 0.05, 2)
    base = subprocess.run(['git', '-C', str(kb.root), 'rev-list', '-1', f'--before={since}', 'HEAD'],
                          capture_output=True, text=True).stdout.strip()
    if not base:
        return f'멈춤: {since} 전 저장소 판이 없음'
    vd = kb.root / 'voices/records'
    vrec = {p.stem: json.loads(p.read_text()) for p in vd.glob('*.json')}
    V = Voices(kb); cl = {c['id']: c for c in V.d['clusters']}
    recs = {r['id']: r for r in kb.all_records()}
    emb = lambda rid, lab: _nz(vrec[rid][lab]['emb']) if lab in vrec.get(rid, {}) else None
    hits, unmeasured = [], []
    for rid, rec in recs.items():
        old = None
        for lab, sp in (rec.get('speakers') or {}).items():
            b = sp.get('basis') or ''
            if sp.get('confidence') != '확정':
                continue
            m = re.fullmatch(r'목소리 (지문|일치 v-\d+) ([\d.]+)', b)
            if m:
                need = thr if m.group(1) == '지문' else need2
                if float(m.group(2)) < need:     # 날짜는 보지 않음(늦게 넣은 옛 녹음도 0.45 기간에 처리될 수 있음)
                    hits.append((rid, lab, f'기준 {need} 미만', 'me' if m.group(1) == '지문' else m.group(1).split()[1]))
                continue
            m = re.fullmatch(r'목소리 일치 \((v-\d+)\)', b)
            if not m:
                continue
            if old is None:
                g = subprocess.run(['git', '-C', str(kb.root), 'show', f'{base}:.va/records/{rid}.json'], capture_output=True, text=True)
                old = (json.loads(g.stdout).get('speakers') or {}) if g.returncode == 0 else {}
            o = old.get(lab) or {}
            if o.get('confidence') == '확정' and o.get('name') == sp.get('name'):
                continue                                  # 기준을 내리기 전부터 확정
            c, e = cl.get(m.group(1)), emb(rid, lab)
            if not c or e is None:
                unmeasured.append(f'{rid} {lab}'); continue
            cen = float(e @ _nz(c['emb']))
            oth = [float(e @ x) for r2, l2 in c['records'] if r2 != rid and (x := emb(r2, l2)) is not None]
            top = max(oth) if oth else None
            if cen < need2 or top is None or top < thr:
                hits.append((rid, lab, f"묶음 중심 {cen:.2f}(기준 {need2}) · 다른 기록 최고 {'없음' if top is None else f'{top:.2f}'}(기준 {thr})", c['id']))
    lines = [f"{rid} {lab} {recs[rid]['speakers'][lab]['name']} {recs[rid]['speakers'][lab]['basis']} → {why}" for rid, lab, why, _ in hits]
    n_me = sum(1 for *_, cid in hits if cid == 'me')
    head = (f'확정 → 추정 {len(hits)}건(점수 적힌 내 지문 {n_me} · 묶음 {sum(1 for _, _, w, _ in hits if w.startswith("기준"))- n_me}'
            f' · 거슬러 확정 {sum(1 for _, _, w, _ in hits if w.startswith("묶음"))}), 기록 {len({h[0] for h in hits})}개'
            + (f', 못 잰 거슬러 확정 {len(unmeasured)}건' if unmeasured else ''))
    if dry or not hits:
        return '\n'.join([head] + lines + [f'못 잼: {x}' for x in unmeasured])
    dirty = subprocess.run(['git', '-C', str(kb.root), 'status', '--porcelain'], capture_output=True, text=True).stdout.strip()
    if dirty:       # 사용자가 막 고친 회의록 머리말을 덮거나 다른 변경이 이 커밋에 섞이지 않게(되돌리기는 이 커밋 하나로)
        return f'멈춤: 저장소에 커밋 안 된 변경이 있음({len(dirty.splitlines())}개). 처리 한 번 돈 뒤 다시'
    bk = core.STATE / 'backup' / f'voices-{datetime.now():%Y%m%d-%H%M%S}'
    bk.mkdir(parents=True, exist_ok=False)
    shutil.copy2(V.p, bk / 'prints.json')
    for rid in sorted({h[0] for h in hits}):
        if (vd / f'{rid}.json').exists():
            shutil.copy2(vd / f'{rid}.json', bk / f'{rid}.json')
    touched = set()
    for rid, lab, why, cid in hits:
        sp = recs[rid]['speakers'][lab]
        sp.update(confidence='추정', basis=f"{sp['basis']}, {why}, 다시 매김으로 추정")
        if lab in vrec.get(rid, {}):
            vrec[rid][lab]['conf'] = '추정'
        sp.pop('voice', None)    # 묶음 id 가 남으면 사용자가 이 화자 이름을 고칠 때 sync_speaker_edits 가 그 묶음 전체를 그 이름 확정으로 바꿈
        for c in V.d['clusters']:
            if [rid, lab] in c['records']:
                c['records'].remove([rid, lab]); touched.add(c['id'])
                if not any(r2 == rid for r2, _ in c['records']):
                    for g in (c.get('guesses') or {}).values():
                        if rid in g:
                            g.remove(rid)
    secs = _voice_secs(); key = lambda rid, lab: tuple(round(float(x), 5) for x in vrec[rid][lab]['emb'][:6])
    w = lambda rid, lab: secs.get(key(rid, lab), 30)
    for c in V.d['clusters']:
        if c['id'] not in touched:
            continue
        if not c['records']:     # 구성원이 다 빠진 묶음: 다시 정리(reprocess)처럼 이름 · 지문을 비움(id 는 번호 매김 때문에 남김)
            c.update(name=None, conf=None, guesses={}, sec=0, emb=[0.0] * len(c['emb']), retired='다시 매김'); continue
        spk = lambda r2, l2: ((recs.get(r2) or {}).get('speakers') or {}).get(l2) or {}
        sure = [(r2, l2) for r2, l2 in c['records'] if spk(r2, l2).get('confidence') == '확정' and spk(r2, l2).get('name') == c.get('name')]
        mem = [(r2, l2) for r2, l2 in (sure or c['records']) if l2 in vrec.get(r2, {})]
        if mem:
            c['emb'] = _nz(sum(_nz(vrec[r2][l2]['emb']) * w(r2, l2) for r2, l2 in mem)).tolist(); c['sec'] = sum(w(r2, l2) for r2, l2 in mem)
        if c.get('name'):
            c['conf'] = '확정' if sure else '추정'
    me_note = ''
    if n_me and V.d.get('me'):
        mine = [(rid, lab) for rid, v in vrec.items() for lab in v
                if ((recs.get(rid) or {}).get('speakers') or {}).get(lab, {}).get('name') == '나'
                and recs[rid]['speakers'][lab].get('confidence') == '확정']
        old_sec = V.d['me']['sec']
        V.d['me'] = {'emb': _nz(sum(_nz(vrec[r][l]['emb']) * w(r, l) for r, l in mine)).tolist(), 'sec': sum(w(r, l) for r, l in mine)}
        me_note = f", 내 지문 다시 만듦(확정 나 {len(mine)}개, 무게 {old_sec:.0f} → {V.d['me']['sec']:.0f}초)"
    for rid in {h[0] for h in hits}:
        if rid in vrec:
            (vd / f'{rid}.json').write_text(json.dumps(vrec[rid], ensure_ascii=False))
        kb.save(recs[rid])
    V.save()
    out = (f"{head}, 고친 묶음 {len(touched)}개(그중 확정이 아니게 된 것 {sum(1 for c in V.d['clusters'] if c['id'] in touched and c.get('conf') != '확정')},"
           f" 비운 것 {sum(1 for c in V.d['clusters'] if c['id'] in touched and c.get('retired') == '다시 매김')}){me_note}."
           f' voices 고치기 전 파일: {bk}')
    kb.rebuild(); kb.commit(f'화자 다시 매김: 목소리 유사도가 기준 아래인 확정 {len(hits)}건 → 추정\n\n{out}')
    log(out)
    return out


def demote_double(kb, rev):
    """같은 녹음이 옛 id · 새 id 두 기록으로 세어져 '서로 다른 기록 2건' 으로 사전에 들어간 후보를 대기로 되돌린다(11-11).
    rev: 겹침을 줄이기 전 저장소 판. 그때 근거 2건 이상이었는데 지금 1건 이하인 편입 후보만 본다. 그중 둔다:
    지금 서로 다른 기록 2건 이상에 이어진 것(다른 회의 · 다른 표기로 또 나옴), 후보가 아닌 길(화자 확정 등)로 들어온 것,
    근거 2건 이상으로 편입된 다른 별칭이 가리키는 것. 엔티티는 사전 · 페이지에서 빼고, 별칭은 대상의 별칭에서 뺀다."""
    from .kb import linked_entities, norm
    out = subprocess.run(['git', '-C', str(kb.root), 'show', f'{rev}:.va/candidates.json'], capture_output=True, text=True)
    before = {c['key']: c for c in json.loads(out.stdout)}
    nrec = lambda c: len({e['record'] for e in c['evidence']})
    cands = kb.j('candidates.json', []); ents = kb.j('entities.json', {}); recs = kb.all_records()
    hit = [c for c in cands if c['status'] == '편입' and nrec(c) < 2 and not any(e.get('strong') for e in c['evidence'])
           and c['key'] in before and nrec(before[c['key']]) >= 2]
    link = {}
    for r in recs:
        for eid in linked_entities(r, kb, ents):
            link.setdefault(eid, set()).add(r['id'])
    grown = [json.loads(x) for x in (kb.va / 'growth.jsonl').read_text().splitlines() if x.strip()] if (kb.va / 'growth.jsonl').exists() else []
    other = {g.get('name') for g in grown if g.get('what') == '새 엔티티' and not str(g.get('why', '')).startswith('근거')}
    held = {c.get('target') for c in cands if c['kind'] == 'alias' and c['status'] == '편입' and c not in hit}
    n = {'되돌림 엔티티': 0, '되돌림 별칭': 0, '둠: 기록 2건 이상': 0, '둠: 다른 길': 0}
    for c in hit:
        if c['kind'] == 'alias':
            left, _, _ = c['value'].partition('→'); left = left.strip()
            seen = {r['id'] for r in recs for m in r.get('entities') or [] if isinstance(m, dict) and norm(m.get('mention') or '') == norm(left)}
            if len(seen) >= 2:
                n['둠: 기록 2건 이상'] += 1; continue
            t = ents.get(c.get('target') or '')
            if t:
                t['aliases'] = [a for a in t['aliases'] if a != left]
            n['되돌림 별칭'] += 1
        else:
            eid = c['value']
            if eid in other or eid in held:
                n['둠: 다른 길'] += 1; continue
            if len(link.get(eid, ())) >= 2:
                n['둠: 기록 2건 이상'] += 1; continue
            e = ents.pop(eid, None)
            if e:
                (kb.root / ENTITY_DIRS[e['type']] / f'{slug(eid, 60)}.md').unlink(missing_ok=True)
            n['되돌림 엔티티'] += 1
        c['status'] = '대기'; c.pop('at', None); c['why'] = '같은 녹음이 두 번 세어져 편입됐던 것을 되돌림, 다른 기록에 또 나오면 다시 들어감'
    kb.wj('entities.json', ents); kb.wj('candidates.json', cands)
    kb.promote_candidates()                     # 후보 표(candidates.md) 다시 쓰기. 근거 1건이라 다시 들어가지 않는다
    for r in recs:                              # 빠진 엔티티로 가던 기록 페이지 링크 다시 그림
        kb.save(r)
    Todo(kb).render(); kb.rebuild()
    kb.commit(f"한 녹음만 근거였던 사전 항목 되돌림: 엔티티 {n['되돌림 엔티티']} · 별칭 {n['되돌림 별칭']} → 후보")
    log(f'한 녹음만 근거였던 사전 항목 되돌림: {n}')
    return n


# ── 회귀 시험 (설정을 바꾸기 전에) ────────────────────────────
def voice_check(kb, thr):
    """아는 다른 사람(목소리 아닌 근거로 확정된 지문)이 '확정' 으로 붙을 길이 있는지: 이름이 다른 지문끼리 · 그 남과 내 지문은 기준,
    이름이 다른 확정 묶음 중심은 기준 + 0.05 (hints 와 같은 규칙). 이름 · 확신 · 근거는 기록 speakers 에서, 지문만 voices/records 에서."""
    A = []
    for p in (kb.root / 'voices/records').glob('*.json'):
        rp = kb.root / '.va/records' / p.name
        sps = (json.loads(rp.read_text()).get('speakers') or {}) if rp.exists() else {}
        for lab, v in json.loads(p.read_text()).items():
            sp = sps.get(lab) or {}
            if sp.get('confidence') == '확정' and sp.get('name') not in (None, '미상') and not (sp.get('basis') or '').startswith(('목소리', '내 목소리와')):
                A.append((sp['name'], _nz(v['emb'])))
    V = Voices(kb).d; got = []         # (유사도, 기준, 설명)
    for i, a in enumerate(A):
        got += [(float(a[1] @ b[1]), thr, f'{a[0]}·{b[0]}') for b in A[i + 1:] if a[0] != b[0]]
    if V.get('me'):
        got += [(float(_nz(V['me']['emb']) @ e), thr, f'{n}·내 지문') for n, e in A if n != '나']
    for c in V.get('clusters') or []:
        if c.get('conf') == '확정' and c.get('name') and any(c['emb']):
            got += [(float(_nz(c['emb']) @ e), round(thr + 0.05, 2), f"{n}·{c['id']} {c['name']}") for n, e in A if n != c['name']]
    if not got:
        return True, f'아는 다른 사람 지문 부족({len(A)}개)'
    s, need, who = max(got, key=lambda t: t[0] - t[1])
    bad = [x for x in got if x[0] >= x[1]]
    return not bad, (f'아는 다른 사람과 가장 가까운 쌍 {who} {s:.2f}(기준 {need}), 기준 넘은 쌍 {len(bad)}개 (지문 {len(A)}개 · 기준 {thr},'
                     f' 묶음 중심은 기준 + 0.05)')


def synth_score(out, s):
    """합성 녹음의 평균 화자 정확도. 저장된 받아쓰기 글과 화자 설정(emb_model · cluster_threshold)으로만 나온다."""
    accs = []
    for d in evaluate.build(core.STATE / 'synth'):
        tr = json.loads((d / 'truth.json').read_text())
        words = core.parse_whisper(out / d.name / f"stt-{core.WHISPER_MODELS[0]}.json")
        x = core.read_wav(out / d.name / 'mono.wav')
        segs = core.diarize(x, s, -1)
        accs.append(evaluate.speaker_score(core.assign_speakers(words, segs), tr['segments'])[0])
    return sum(accs) / len(accs)


def regress(kb, was=None):
    """회귀 시험: 지금 설정이 바꾸기 직전 설정(was)보다 나빠졌나. 손으로 부를 때(was 없음)는 처음 기본 설정 · 지금 설정의 채점 기록 중 높은 쪽과 견준다.
    모든 설정 가운데 최고 점수와 견주면, 화자 점수에 안 들어가는 설정(voice_match · vad_threshold)만 바꿔도 처음부터 최고가 아니던 PC 는 늘 떨어졌다."""
    out = core.STATE / 'eval'
    synth = evaluate.can_synth() or (out / 'eval.json').exists()   # 합성 목소리가 없는 PC(윈도우)는 합성 화자 채점을 건너뛴다
    if synth:
        ensure_eval()
    s = core.settings(kb.root)
    base = json.loads((out / 'eval.json').read_text()) if synth and (out / 'eval.json').exists() else None
    detail, ok = {}, True
    if not synth:
        detail['합성 화자 정확도'] = '건너뜀(이 PC 에 합성 목소리 없음)'
    if base:
        now = synth_score(out, s)
        key = lambda c: f"{c['emb_model']}|{float(c['cluster_threshold'])}"
        rec = {k: sum(r['acc'] for r in v.values()) / len(v) for k, v in base['diar'].items() if '|' in k and not k.endswith('n2')}
        # 채점 기록에 없는 설정(예: 0.55)이면 그 설정으로 한 번 계산한다
        ref = max(rec[key(c)] if key(c) in rec else synth_score(out, c) for c in ([was] if was else [{**s, **{k: core.DEFAULTS[k] for k in ('emb_model', 'cluster_threshold')}}, s]))
        detail['합성 화자 정확도'] = f'{now:.1f} ({"바꾸기 전" if was else "기준"} {ref:.1f}, 참고: 모든 설정 최고 {max(rec.values()):.1f})'
        ok = now >= ref - 3
    for t in sorted((core.STATE / 'regress').glob('*/rec.json')):
        rec = json.loads(t.read_text()); a = json.loads((t.parent / 'analysis.json').read_text())
        words = core.transcribe(t.parent / 'mono.wav', t.parent / 'stt-now', s)
        c = evaluate.cer(' '.join(w['w'] for w in a['words']), ' '.join(w['w'] for w in words))
        detail[rec['id']] = f'받아쓰기 차이 {c}%'
        ok = ok and c < 15
    # 목소리 기준: 목소리가 아닌 근거(혼잣말 메모 · 통화 연락처 등)로 확정된 지문 가운데 이름이 다른 쌍, 그 남과 내 지문이
    # 기준 이상이면 남이 '확정' 으로 붙는다(11-23 기준 0.45 사고, 11-28). 합성 시험은 voice_match 를 쓰지 않아 이것만이 기준을 본다
    vk = voice_check(kb, s['voice_match']); detail['목소리 기준'] = vk[1]; ok = ok and vk[0]
    ck = clean_selftest(); detail['변환 wav 정리'] = ck[1]; ok = ok and ck[0]      # 처리 뒤 · 밤 정리가 성공한 녹음의 wav 만 지우는지
    vt = vocab_selftest(); detail['받아쓰기 힌트'] = vt[1]; ok = ok and vt[0]      # 사용자가 바로잡은 말이 힌트 글자 수 제한에 안 잘리는지
    # 회의록 틀 MD(업무 비서 연결 doc_guide · doc-ds 스킬이 읽음)가 지금 회의록 마크업과 같은지. 다르면 tools/doc-ds/gen.py 를 다시 돌린다
    tf = Path(__file__).resolve().parent / 'minutes_template.md'
    same = tf.exists() and tf.read_text() == minutes_md.template_md('B')
    detail['회의록 틀 MD'] = '최신' if same else 'gen.py 다시 돌릴 것'
    return ok and same, detail


# ── 시험 데모: 합성 녹음을 처음부터 끝까지 (VA_DRY 전용 저장소) ─────────
def demo():
    kb = KB(core.STATE / 'dry-kb')
    if kb.root.exists():
        core.rmtree(kb.root)
    kb.init()
    pick = json.loads((core.STATE / 'eval/pick.json').read_text())['pick'] if (core.STATE / 'eval/pick.json').exists() else {}
    pj = json.loads((core.STATE / 'eval/pick.json').read_text()) if (core.STATE / 'eval/pick.json').exists() else {}
    core.save_settings({**{k: pick[k] for k in ('emb_model', 'cluster_threshold', 'whisper_model') if k in pick},
                        **({'voice_match': pj['voice'][0]} if pj.get('voice') else {})}, '합성 시험 선택', kb.root)
    root = core.STATE / 'synth'
    for d in evaluate.build(root):
        tr = json.loads((d / 'truth.json').read_text())
        if d.name == 'meeting-guest':
            continue
        src = d / ('audio-stereo.m4a' if d.name == 'call-kim' else 'audio.m4a')
        dst = kb.root / 'inbox' / ('call' if tr['kind'] == 'call' else 'memo') / tr['filename']
        shutil.copy2(src, dst); os.utime(dst, (time.time() - 60, time.time() - 60))
    process(kb)
    return kb


def opt_list(flag):
    """명령 줄의 '--only a b --type topic' 에서 flag 뒤 값들(다음 --옵션 전까지)."""
    a = sys.argv
    if flag not in a:
        return None
    i = a.index(flag) + 1; out = []
    while i < len(a) and not a[i].startswith('--'):
        out.append(a[i]); i += 1
    return out


def cli():
    cmd = sys.argv[1] if len(sys.argv) > 1 else 'process'
    kb = KB()
    if cmd == 'init':
        print(kb.init())
    elif cmd == 'engines':
        from . import asr
        print(f"지금 long_engine: {core.settings().get('long_engine')}\n" + asr.status())
    elif cmd == 'engine-setup':
        from . import asr
        for name in sys.argv[2:] or [core.settings().get('long_engine')]:
            print(asr.setup(name))
    elif cmd == 'engine-try':
        from . import asr
        a = sys.argv[2:]
        if not (Path(a[1]) / 'mono.wav').exists() and restore_wav(kb, a[1]):    # 처리 뒤 지운 변환본은 원본에서 다시
            print('mono.wav 를 원본에서 다시 만듦')
        path, info = asr.try_engine(a[0], a[1], float(a[2]) if len(a) > 2 else 0.0, float(a[3]) if len(a) > 3 else None)
        print(path, info)
    elif cmd == 'demo':
        demo()
    elif cmd == 'flow-setup':                  # 흐름 후보용 한국어 임베딩(전용 venv · 모델). 없어도 흐름은 돈다
        print(flow.setup())
    elif cmd == 'eval':
        root, out = core.STATE / 'synth', core.STATE / 'eval'; out.mkdir(parents=True, exist_ok=True)
        res = evaluate.run_eval(root, out); pick = evaluate.choose(res); vi = evaluate.voice_threshold(root, pick['emb_model'])
        (out / 'pick.json').write_text(json.dumps({'pick': pick, 'voice': vi}, ensure_ascii=False))
        (out / 'report.md').write_text(evaluate.report_md(res, pick, vi)); print(out / 'report.md')
    else:
        if not (kb.root / '.git').exists() and (shutil.which('git') or not (kb.root / 'taxonomy.yaml').exists()):   # git 없는 PC 에서 1분마다 다시 깔지 않게
            kb.init()
        {'process': process, 'nightly': nightly, 'morning': morning, 'weekly': weekly,
         'regress': lambda k: print(regress(k)), 'reprocess': lambda k: reprocess(k, [a for a in sys.argv[2:] if a != '--keep-asr'], '--keep-asr' in sys.argv[2:]), 'tidy': tidy,
         'clean-work-test': lambda k: print(clean_selftest()),
         'vocab-test': lambda k: print(vocab_selftest()),
         'restore-wav': lambda k: print('\n'.join(f'{w}: {restore_wav(k, w) or "못 만듦(짝 · 원본 길이 확인)"}' for w in sys.argv[2:])),
         'clean-work': lambda k: print(clean_work_md(clean_work(k, int((opt_list('--days') or ['0'])[0]), '-n' in sys.argv[2:]), '-n' in sys.argv[2:])),
         'reminutes': lambda k: reminutes(k, sys.argv[2:]), 'relayout': relayout,
         'fix-name': lambda k: print(fix_name(k, sys.argv[2], sys.argv[3], only=opt_list('--only'), etype=(opt_list('--type') or ['person'])[0])),
         'rename-record': lambda k: print(rename_record(k, sys.argv[2], sys.argv[3])),
         'relink-stale': lambda k: print(relink_stale(k)),
         'demote-double': lambda k: print(demote_double(k, sys.argv[2])),
         'demote-voice': lambda k: print(demote_voice(k, [x for x in sys.argv[2:] if x != '-n'][0], '-n' in sys.argv[2:])),
         'share': lambda k: share(k, sys.argv[2], sys.argv[3] if len(sys.argv) > 3 else None),
         'flow-seed': lambda k: (print(flow.seed(k, sys.argv[2])), k.rebuild(), k.commit('업무 흐름 처음 깔기')),
         'flow-catchup': lambda k: (print(f'흐름에 넣은 기록 {flow.catchup(k)}건'), k.rebuild(), k.commit('업무 흐름: 늦게 넣기')),
         'flow-roast': lambda k: (print(flow.roast(k)), k.rebuild(), k.commit('업무 흐름: 볶기')),
         'flow-render': lambda k: (k.rebuild(), k.commit('업무 흐름 페이지 다시 그림')),
         'flow-shorten': lambda k: (flow_shorten_all(k), k.rebuild(), k.commit('업무 흐름: 지금 상태 글 줄이기'))}[cmd](kb)


if __name__ == '__main__':
    cli()
