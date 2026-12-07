"""지식 저장소(~/VoiceArchive): 엔티티·별칭 · 후보 자동 편입 · 목소리 지문 · 기록 문서 · 모아 보기 · 인덱스 · git.
기계용 원본은 .va/*.json, 사람용은 마크다운(매번 다시 그림). 사용자가 고친 것(speakers·aliases)은 읽어서 우선 반영한다."""
import json, re, shutil, sqlite3, subprocess
from datetime import datetime, timedelta
from pathlib import Path

import numpy as np

from . import core

ENTITY_DIRS = {'person': 'people', 'project': 'projects', 'org': 'orgs', 'topic': 'topics', 'system': 'systems'}
TYPE_KO = {'person': '사람', 'project': '프로젝트', 'org': '조직', 'topic': '주제', 'system': '시스템'}
SOURCE_KO = {'memo': '메모', 'call': '통화', 'meeting': '회의'}
TAXONOMY = {
    'kinds': ['의사결정', '정보공유·보고', '아이디어', '조율·협상', '1:1·피드백', '기타'],
    'areas': ['기획·전략', '개발·시스템', '운영·고객', '마케팅·영업', 'AI·자동화', '조직·사람', '개인'],   # 초안. 설치 뒤 ~/VoiceArchive/taxonomy.yaml 에서 바꾼다
    'work_types': ['회신·확인', '작성·문서', '검토·리뷰', '개발·설정', '연락·조율', '결정 필요', '개인'],
    'sensitivity': ['일반', '민감(인사·평가·개인정보·금액)'],
}
# Orca 코딩 프로젝트를 프로젝트 사전에 넣던 것(SEED_PROJECTS · sync_orca_projects)은 뺐다(11-06: 회의에 안 나오고 메뉴만 채움)
SEED_ORGS = {}   # 처음부터 넣어 둘 조직과 별칭. 예: {'마케팅실': ['마케팅팀', '마실']}
GITIGNORE = 'audio/\nvoices/\n.index/\ninbox/\nshare/\n.DS_Store\n'


def norm(s):
    return re.sub(r'[\s·_\-./]', '', str(s)).lower()


def slug(s, n=40):
    return re.sub(r'[^0-9A-Za-z가-힣]+', '-', s).strip('-')[:n] or 'record'


def person_aliases(name):
    al = [name, f'{name}님']
    if re.fullmatch(r'[가-힣]{3}', name):
        al += [f'{name[1:]}님', f'{name[1:]}씨']
    return al


def frontmatter(text):
    m = re.match(r'---\n(.*?)\n---\n', text, re.S)
    out = {}
    for line in (m.group(1).splitlines() if m else []):
        k, _, v = line.partition(': ')
        try:
            out[k.strip()] = json.loads(v)
        except ValueError:
            out[k.strip()] = v.strip()
    return out


def fm(d):
    return '---\n' + ''.join(f'{k}: {json.dumps(v, ensure_ascii=False)}\n' for k, v in d.items()) + '---\n'


class KB:
    def __init__(self, root=None):
        self.root = Path(root or core.KB); self.va = self.root / '.va'

    # ── 저장 도우미 ──
    def j(self, name, default):
        p = self.va / name
        return json.loads(p.read_text()) if p.exists() else default

    def wj(self, name, data):
        p = self.va / name; p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text(json.dumps(data, ensure_ascii=False, indent=1) + '\n')

    def grow(self, what, **kw):
        """7.7 '이번 주에 자란 것' 재료."""
        self.va.mkdir(parents=True, exist_ok=True)
        with open(self.va / 'growth.jsonl', 'a') as f:
            f.write(json.dumps({'at': f'{datetime.now():%F %H:%M}', 'what': what, **kw}, ensure_ascii=False) + '\n')

    def next_id(self, prefix):
        c = self.j('counters.json', {}); c[prefix] = c.get(prefix, 0) + 1; self.wj('counters.json', c)
        return f'{prefix}-{c[prefix]:04d}'

    # ── 처음 만들기 ──
    def init(self):
        r = self.root
        for d in ['records', 'views', 'todo/리포트', 'rules', 'audio', 'voices', '.index', 'inbox/memo', 'inbox/call', 'inbox/meeting',
                  'inbox/failed', 'flows', *ENTITY_DIRS.values()]:
            (r / d).mkdir(parents=True, exist_ok=True)
        if not (r / '.git').exists():
            if shutil.which('git'):     # 윈도우에 Git 이 없으면 이력 없이 쓴다(Claude Code 가 Git for Windows 를 요구해 보통은 있음)
                subprocess.run(['git', 'init', '-q', str(r)], check=True)
        (r / '.gitignore').write_text(GITIGNORE)
        if not (r / 'taxonomy.yaml').exists():
            (r / 'taxonomy.yaml').write_text('# 분류 사전 (JSON 형식 = 올바른 YAML). 스스로 자란다(7.7). 바뀐 이력은 git log.\n'
                                             + json.dumps(TAXONOMY, ensure_ascii=False, indent=2) + '\n')
        tpl = core.AGENT_HOME / 'kb-template'
        for f in tpl.glob('*.md'):
            (r / f.name).write_text(f.read_text())
        if not (r / 'rules/할일-아님.md').exists():
            (r / 'rules/할일-아님.md').write_text('# 할 일이 아니었던 말 (나중 기록에서 취소·이미 함으로 밝혀진 것)\n\n')
        ents = self.j('entities.json', {})
        if not ents:
            ents['나'] = {'type': 'person', 'name': '나', 'aliases': ['나', '저', '제가'], 'area': None}
            for oid, al in SEED_ORGS.items():
                ents[oid] = {'type': 'org', 'name': oid, 'aliases': [oid] + al, 'area': None}
            self.wj('entities.json', ents)
        return r

    # ── 사전 ──
    def taxonomy(self):
        p = self.root / 'taxonomy.yaml'
        return json.loads(p.read_text().split('\n', 1)[1]) if p.exists() else dict(TAXONOMY)

    def save_taxonomy(self, t):
        head = (self.root / 'taxonomy.yaml').read_text().split('\n', 1)[0]
        (self.root / 'taxonomy.yaml').write_text(head + '\n' + json.dumps(t, ensure_ascii=False, indent=2) + '\n')

    def entities(self):
        ents = self.j('entities.json', {})
        for eid, e in ents.items():        # 사용자가 엔티티 페이지 머리말 aliases 를 고쳤으면 합친다
            p = self.root / ENTITY_DIRS[e['type']] / f'{slug(eid, 60)}.md'
            if p.exists():
                head = frontmatter(p.read_text())
                extra = [a for a in head.get('aliases', []) if a not in e['aliases']]
                if extra:
                    e['aliases'] += extra
                wrong = [a for a in head.get('mishear') or [] if a not in e.get('mishear', [])]   # 받아쓰기 오기도 페이지에서 더할 수 있다
                if wrong:
                    e['mishear'] = e.get('mishear', []) + wrong
            if e.get('mishear'):           # 오기로 옮긴 말이 페이지 머리말 별칭에 남아 다시 별칭으로 붙지 않게(정리 지시문에 별칭이면서 오기로 실리던 것)
                mis = {norm(m) for m in e['mishear']}
                e['aliases'] = [a for a in e['aliases'] if norm(a) not in mis]
        return ents

    def resolve(self, mention, etype=None, ents=None):
        ents = ents or self.entities(); n = norm(mention)
        if not n:
            return None
        for eid, e in ents.items():
            if (not etype or e['type'] == etype) and (n == norm(eid) or any(n == norm(a) for a in e['aliases'] + e.get('mishear', []))):
                return eid
        return None

    def add_entity(self, etype, name, aliases=(), area=None, why=''):
        ents = self.j('entities.json', {})
        if self.resolve(name, etype, ents):
            return self.resolve(name, etype, ents)
        al = person_aliases(name) if etype == 'person' else [name]
        ents[name] = {'type': etype, 'name': name, 'aliases': list(dict.fromkeys(al + list(aliases))), 'area': area}
        self.wj('entities.json', ents); self.grow('새 엔티티', type=etype, name=name, why=why)
        return name

    def add_alias(self, eid, alias, why=''):
        ents = self.j('entities.json', {})
        if eid in ents and norm(alias) not in {norm(a) for a in ents[eid]['aliases'] + ents[eid].get('mishear', [])}:
            ents[eid]['aliases'].append(alias); self.wj('entities.json', ents); self.grow('별칭 추가', entity=eid, alias=alias, why=why)
            return True
        return False

    def vocab(self, limit=500, today=None):
        """받아쓰기 힌트(긴 녹음 엔진 context · whisper 프롬프트). 글자 수 제한이 있어 앞에 둔 것이 살아남는다
        (whisper.cpp 는 프롬프트의 끝 224토큰만 쓰므로 core.transcribe 가 낱말 순서를 뒤집어 넘긴다).
        순서: 내 이름 · 직함 → 사용자가 받아쓰기 오기를 바로잡은 것(mishear 가 있음, 종류 무관, 최근에 바로잡은 것부터, 한도의 1/4 까지)
        → 사람 이름(11-06 사람 이름 먼저. 최근 2주 기록에 이어진 수가 많은 것부터) → 사람 별칭 → 조직 → 시스템 → 주제 → 프로젝트, 같으면 최근에 들어온 것부터.
        까닭(작성자 맥 12-07): 사람 이름 64개로 500자가 다 차 바로잡은 5개 중 4개가 빠졌고, 사람도 들어온 순이라 최근 2주 기록 3건 이상에 나온 44명 중 24명이 빠져 있었음.
        오기(mishear)는 힌트에 넣지 않는다(오기를 굳힘). 별칭에 남은 오기는 entities() 가 뺀다."""
        order = ('person', 'org', 'system', 'topic', 'project')
        ents = list(self.entities().items())
        fixed_at = {}                      # 엔티티 → 마지막으로 바로잡은 시각(growth.jsonl). 페이지 머리말로 더한 오기는 시각이 없어 맨 뒤
        try:
            for line in (self.va / 'growth.jsonl').read_text().splitlines():
                g = json.loads(line) if '받아쓰기 오기 바로잡음' in line else {}
                if g.get('what') == '받아쓰기 오기 바로잡음' and g.get('entity'):
                    fixed_at[g['entity']] = max(fixed_at.get(g['entity'], ''), g.get('at', ''))
        except (OSError, ValueError):
            pass
        since = f"{(today or datetime.now()) - timedelta(days=14):%F}"
        emap, recent = dict(ents), {}
        for p in sorted((self.va / 'records').glob('*.json')):
            if p.name[:10] < since:
                continue
            try:
                for eid in linked_entities(json.loads(p.read_text()), self, emap):
                    recent[eid] = recent.get(eid, 0) + 1
            except (OSError, ValueError, KeyError):
                continue

        def words_of(eid, e):          # 별칭과 겹친 오기는 entities() 가 이미 뺌
            if eid == '나':   # 나 · 저 · 제가 는 힌트가 아니다. 이름 · 직함(예: 홍길동, 팀장)만
                w = [a for a in e['aliases'] if a not in ('나', '저', '제가')]
            else:             # '홍길동님' 은 '홍길동' 과 겹쳐 글자만 먹는다
                w = [eid] + [a for a in e['aliases'] if not a.endswith('씨') and a != f'{eid}님']
            return list(dict.fromkeys(w))   # 이름과 별칭이 같은 꼴이면 한 번(1/4 한도 셈이 부풀지 않게)
        top, used = {}, 0
        fixed = [(i, eid, e) for i, (eid, e) in enumerate(ents) if eid != '나' and e.get('mishear')]
        for i, eid, e in sorted(fixed, key=lambda x: (fixed_at.get(x[1], ''), x[0]), reverse=True):
            n = len(', '.join(words_of(eid, e))) + 2
            # 바로잡은 말이 쌓여도 사람 이름 자리를 다 먹지 않게 한도의 1/4(500자면 125자)까지. 넘친 것은 제 종류 자리로.
            # whisper 는 끝 224토큰만 쓰고 한글은 한 글자 1~3토큰이라, 절반(250자)이면 짧은 메모에서 사람 이름이 하나도 안 남을 수 있음
            if used + n <= limit // 4:
                top[eid], used = len(top), used + n
        rank = {eid: (-2, 0, 0) if eid == '나' else (-1, top[eid], 0) if eid in top else
                (order.index(e['type']) if e['type'] in order else len(order), -recent.get(eid, 0) if e['type'] == 'person' else 0, -i)
                for i, (eid, e) in enumerate(ents)}
        head, names, later, rest = [], [], [], []
        for eid, e in sorted(ents, key=lambda x: rank[x[0]]):
            # 소문자 영문 · 숫자 꼴(Orca 프로젝트 이름 등)은 뺀다. 사용자가 바로잡은 말은 그 꼴이어도 넣는다(n8n)
            ws = [w for w in words_of(eid, e) if e.get('mishear') or not re.fullmatch(r'[a-z0-9_\-]+', w)]
            if eid == '나' or eid in top:
                head += ws
            elif e['type'] == 'person':   # 사람은 이름을 다 넣은 뒤에 별칭(자주 나온 사람의 별칭이 다른 사람 이름 자리를 먹지 않게)
                names += ws[:1]; later += ws[1:]
            else:
                rest += ws
        s = ', '.join(dict.fromkeys(head + names + later + rest))
        if len(s) <= limit:
            return s
        cut = s[:limit + 2].rsplit(', ', 1)[0]     # 낱말 중간에서 자르지 않음(전에는 끝에 '사' 같은 조각이 남음)
        return cut if len(cut) <= limit else s[:limit]

    # ── 후보 → 근거가 쌓이면 자동 편입 (7.3 · 7.7) ──
    def add_candidate(self, kind, value, target, record_id, ts, quote, strong=False):
        value = str(value).strip()
        if '(' in value or len(value) > 30 or not value:
            return                                  # 설명·추측이 섞인 값은 후보로 받지 않는다
        if kind == 'alias':
            left, _, right = value.partition('→')
            target = target if target in self.j('entities.json', {}) else self.resolve(right.strip()) or target
            if not target or len(left.split()) > 2 or norm(left) in ('', '저', '나', '제가'):
                return
            value = f'{left.strip()} → {target}'
        cands = self.j('candidates.json', [])
        key = f'{kind}:{norm(value)}'
        c = next((c for c in cands if c['key'] == key), None)
        if not c:
            c = {'key': key, 'kind': kind, 'value': value, 'target': target, 'evidence': [], 'status': '대기'}
            cands.append(c)
        if record_id not in {e['record'] for e in c['evidence']}:
            c['evidence'].append({'record': record_id, 'ts': ts, 'quote': (quote or '')[:120], 'strong': strong})
        self.wj('candidates.json', cands)

    def promote_candidates(self):
        """서로 다른 기록 2건 이상, 또는 확정 근거 1건이면 사전에 넣는다. 넣은 것 목록을 돌려준다."""
        cands = self.j('candidates.json', []); done = []
        for c in cands:
            if c['status'] != '대기':
                continue
            if len({e['record'] for e in c['evidence']}) < 2 and not any(e.get('strong') for e in c['evidence']):
                continue
            why = f"근거 {len(c['evidence'])}건: " + ', '.join(e['record'] for e in c['evidence'][:3])
            ok = False
            if c['kind'] == 'alias':
                left, _, right = c['value'].partition('→')
                alias, tgt = left.strip(), c.get('target') or self.resolve(right.strip())
                if not tgt and right.strip():
                    continue          # 대상이 아직 없음 → 대상이 생길 때까지 기다림
                ok = bool(tgt) and (self.add_alias(tgt, alias, why) or True)
            elif c['kind'] == 'area':
                t = self.taxonomy()
                if c['value'] not in t['areas']:
                    t['areas'].append(c['value']); self.save_taxonomy(t); self.grow('새 업무 영역', name=c['value'], why=why)
                ok = True
            elif c['kind'] in ENTITY_DIRS:
                self.add_entity(c['kind'], c['value'], why=why); ok = True
            if ok:
                c['status'] = '편입'; c['at'] = f'{datetime.now():%F}'; done.append(c)
        self.wj('candidates.json', cands)
        lines = ['# 후보 (근거가 쌓이면 자동으로 사전에 들어감, 승인 필요 없음)', '',
                 '| 종류 | 값 | 근거 수 | 상태 |', '|---|---|---|---|']
        for c in sorted(cands, key=lambda c: (c['status'] != '대기', c['key'])):
            lines.append(f"| {c['kind']} | {c['value']} | {len(c['evidence'])} | {c['status']} {c.get('at', '')} |")
        (self.root / 'candidates.md').write_text('\n'.join(lines) + '\n')
        return done

    # ── 기록 ──
    def rec_path(self, rid):
        return self.root / 'records' / rid[:4] / rid[5:7] / f'{rid}.md'

    def load(self, rid):
        return self.j(f'records/{rid}.json', None)

    def save(self, rec):
        self.wj(f"records/{rec['id']}.json", rec)
        p = self.rec_path(rec['id']); p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text(render_record(rec, self))
        rec_fm = frontmatter(p.read_text()); rec['_rendered_speakers'] = rec_fm.get('speakers')
        self.wj(f"records/{rec['id']}.json", rec)

    def all_records(self):
        d = self.va / 'records'
        return sorted((json.loads(p.read_text()) for p in d.glob('*.json')), key=lambda r: r['date']) if d.exists() else []

    def sync_speaker_edits(self, voices):
        """사용자가 기록 머리말 speakers 의 이름을 고쳤으면 가장 강한 근거로 반영(6.5)."""
        changed, named = [], []
        for rec in self.all_records():
            p = self.rec_path(rec['id'])
            if not p.exists():
                continue
            cur = frontmatter(p.read_text()).get('speakers')
            if not isinstance(cur, dict) or cur == rec.get('_rendered_speakers'):
                continue
            for lab, name in cur.items():
                name = name if isinstance(name, str) else (name or {}).get('name')
                sp = rec['speakers'].get(lab)
                if sp and name and name != sp.get('name'):
                    sp.update(name=name, confidence='확정', basis='사용자 수정')
                    if sp.get('voice'):
                        voices.name_cluster(sp['voice'], name, '확정')
                        named += [c for c in voices.d['clusters'] if c['id'] == sp['voice']]
                    if name != '나' and name != '미상':
                        self.add_entity('person', name, why=f"사용자가 {rec['id']} 화자 이름을 고침")
            self.save(rec); changed.append(rec['id'])
        if named:
            self.retro_names(voices, named)
        return changed

    def retro_names(self, voices, clusters):
        """목소리 묶음의 이름이 확정되면 지난 기록까지 거슬러 고친다(6.3)."""
        fixed = 0
        for c in clusters:
            for rid, lab in c['records']:
                rec = self.load(rid)
                sp = rec and rec['speakers'].get(lab)
                if not sp or sp.get('basis') == '사용자 수정' or (sp.get('confidence') == '확정' and sp.get('name') == c['name']):
                    continue
                if sp.get('confidence') == '확정' and sp.get('name') not in (None, '미상'):
                    continue
                keep = '다시 매김' in (sp.get('basis') or '')   # 기준 아래라 추정으로 내린 화자(main.demote_voice): 묶음 이름은 따르되 확정으로 올리지 않음
                sp.update(name=c['name'], confidence='추정' if keep else (c.get('conf') or '추정'),
                          basis=f"목소리 일치 ({c['id']})" + (', 다시 매김 뒤라 추정' if keep else ''))
                self.save(rec); fixed += 1
        if fixed:
            self.grow('지난 기록 화자 소급', count=fixed, clusters=[c['id'] for c in clusters])
        return fixed

    # ── 모아 보기 · 엔티티 페이지 · 인덱스 ──
    def rebuild(self):
        recs = self.all_records(); ents = self.entities(); frag = self.j('fragments.json', {})
        tl = {eid: [] for eid in ents}
        dec_by, act_by, q_by = {}, {}, {}
        links = {}     # 기록 id → 이어진 엔티티. 엔티티 쪽마다 기록 전부를 다시 찾으면 엔티티 목록 · 쪽 파일을 (엔티티 × 기록)번 다시 읽음(12-07 221 × 152 로 13분)
        for r in recs:
            link = f"[[{self.rec_path(r['id']).relative_to(self.root).with_suffix('').as_posix()}|{r['title']}]]"
            r['_link'] = link
            links[r['id']] = linked_entities(r, self, ents)
            for eid in links[r['id']]:
                n = f"결정 {len(r['decisions'])}, 할 일 {len(r['actions'])}" + (' (민감)' if r.get('sensitive') else '')
                tl.setdefault(eid, []).append(f"- {r['date'][:10]} {link} · {n}")
            if r.get('sensitive'):
                continue
            for d in r['decisions']:
                dec_by.setdefault(d.get('project') or '기타', []).append((r, d))
            for a in r['actions']:
                act_by.setdefault(a.get('owner') or '미정', []).append((r, a))
            for q in r['open_questions']:
                q_by.setdefault(q.get('project') or '기타', []).append((r, q))
        st = self.status
        views = self.root / 'views'; views.mkdir(exist_ok=True)
        lines = ['# 할 일 (모든 사람, 열린 것, 자동 생성)', '']
        for owner, items in sorted(act_by.items()):
            op = [(r, a) for r, a in items if st(a) == '열림']
            if op:
                lines += [f'## {owner}'] + [f"- [ ] {a['text']}" + (f" 📅 {a['due']}" if a.get('due') else '') + f" · {r['_link']} {a.get('ts', '')} <!-- {a['id']} -->" for r, a in op] + ['']
        (views / '할일.md').write_text('\n'.join(lines))
        lines = ['# 결정 (프로젝트별, 대체된 것은 줄 긋기, 자동 생성)', '']
        for pj, items in sorted(dec_by.items()):
            lines.append(f'## {pj}')
            for r, d in reversed(items):
                sup = frag.get(d['id'], {}).get('superseded_by')
                lines.append((f"- ~~{d['text']}~~ (대체됨 → {sup})" if sup else f"- ✅ {d['text']}") + f" · {r['date'][:10]} {r['_link']} {d.get('ts', '')} <!-- {d['id']} -->")
            lines.append('')
        (views / '결정.md').write_text('\n'.join(lines))
        lines = ['# 미결 질문 (자동 생성)', '']
        for pj, items in sorted(q_by.items()):
            op = [(r, q) for r, q in items if st(q) == '열림']
            if op:
                lines += [f'## {pj}'] + [f"- ❓ {q['text']} · {r['_link']} {q.get('ts', '')} <!-- {q['id']} -->" for r, q in op] + ['']
        (views / '미결.md').write_text('\n'.join(lines))
        for eid, e in ents.items():
            self._entity_page(eid, e, tl.get(eid, []), recs, frag, links)
        from . import flow                     # 업무 흐름 페이지(flows/ · views/흐름.md)
        flow.render(self, recs)
        self._index(recs, frag, ents)

    def status(self, f):
        """조각 상태: 내 할 일은 todo 상태가 원본, 나머지는 fragments.json."""
        if f.get('todo_id'):
            if not hasattr(self, '_todo') or self._todo[0] != self._todo_mtime():
                p = self.root / 'todo/.state.json'
                self._todo = (self._todo_mtime(), json.loads(p.read_text())['items'] if p.exists() else {})
            it = self._todo[1].get(f['todo_id'])
            if it:
                return '열림' if it['status'] == '열림' else it['status']
        return self.j('fragments.json', {}).get(f['id'], {}).get('status', '열림')

    def _todo_mtime(self):
        p = self.root / 'todo/.state.json'
        return p.stat().st_mtime if p.exists() else 0

    def _entity_page(self, eid, e, timeline, recs, frag, links):
        if eid == '나' and not timeline:
            return
        mine = [r for r in recs if eid in links[r['id']] and not r.get('sensitive')]
        # 그 기록의 모든 항목이 아니라, 이 대상과 실제로 관계있는 것만 (조직 페이지에 한 회의의 할 일이 통째로 붙던 문제)
        names = [n for n in [eid, *(e.get('aliases') or [])] if n and len(n) >= 2]
        said = lambda t: any(n in (t or '') for n in names)
        def who(r, x):          # 화자 라벨(A·B…)이면 그 기록의 이름으로
            if x and len(x) <= 2 and x.isupper():
                n = ((r.get('speakers') or {}).get(x) or {}).get('name')
                return n if n and n != '미상' else f'화자 {x}'
            return x or '미정'
        def rel(x, owner_keys=()):
            return (x.get('project') == eid or said(x.get('text'))
                    or (e['type'] == 'person' and any(x.get(k) == eid for k in owner_keys)))
        opened = [f"- [ ] {a['text']} · 담당 {who(r, a.get('owner'))}" + (f" 📅 {a['due']}" if a.get('due') else '') + f" {r['_link']}"
                  for r in mine for a in r['actions'] if self.status(a) == '열림' and rel(a, ('owner', 'requested_by'))]
        opened += [f"- ❓ {q['text']} {r['_link']}" for r in mine for q in r['open_questions'] if self.status(q) == '열림' and rel(q)]
        decs = [(f"- ~~{d['text']}~~ (대체됨)" if frag.get(d['id'], {}).get('superseded_by') else f"- ✅ {d['text']}") + f" · {r['date'][:10]} {r['_link']}"
                for r in mine for d in r['decisions'] if rel(d) or (e['type'] == 'person' and who(r, d.get('by')) == eid)]
        body = [fm({'type': e['type'], 'name': eid, 'aliases': e['aliases'], 'area': e.get('area'), **({'mishear': e['mishear']} if e.get('mishear') else {})}),
                f"# {eid} ({TYPE_KO[e['type']]})", '',
                # '현재 상태'(밤마다 Claude 가 쓰던 요약)는 뺐다(11-06). 이 페이지는 Claude 데스크톱 · 물어보기가 찾아보는 색인으로만 남는다
                '## 열린 할 일 · 미결 질문', *(opened or ['- 없음']), '', '## 결정 이력', *(list(reversed(decs)) or ['- 없음']), '',
                '## 타임라인', *(list(reversed(timeline)) or ['- 없음']), '']
        p = self.root / ENTITY_DIRS[e['type']] / f'{slug(eid, 60)}.md'; p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text('\n'.join(body))

    def _index(self, recs, frag, ents):
        p = self.root / '.index/kb.sqlite'; p.parent.mkdir(exist_ok=True)
        tmp = p.with_suffix('.tmp'); tmp.unlink(missing_ok=True)
        db = sqlite3.connect(tmp)
        db.executescript('''create table records(id, date, source, kind, title, path, sensitive);
            create table fragments(id, type, record, ts, text, owner, due, project, status);
            create table mentions(record, entity);
            create table flows(id, name, status, state, updated, desc);
            create table flow_members(flow, fragment);
            create virtual table utt using fts5(record, ts, speaker, text);''')
        from . import flow
        fl, mem = flow.index_rows(self)
        db.executemany('insert into flows values(?,?,?,?,?,?)', fl)
        db.executemany('insert into flow_members values(?,?)', mem)
        for r in recs:
            db.execute('insert into records values(?,?,?,?,?,?,?)', (r['id'], r['date'], r['source'], r['kind'], r['title'],
                       self.rec_path(r['id']).relative_to(self.root).as_posix(), int(bool(r.get('sensitive')))))
            for t, key in [('결정', 'decisions'), ('할 일', 'actions'), ('사실', 'facts'), ('아이디어', 'ideas'), ('미결', 'open_questions')]:
                for f in r.get(key, []):
                    db.execute('insert into fragments values(?,?,?,?,?,?,?,?,?)', (f['id'], t, r['id'], f.get('ts'), f['text'], f.get('owner') or f.get('by'),
                               f.get('due'), f.get('project'), self.status(f)))
            for eid in linked_entities(r, self, ents):
                db.execute('insert into mentions values(?,?)', (r['id'], eid))
            for u in r['utts']:
                sp = r['speakers'].get(u['spk'], {})
                db.execute('insert into utt values(?,?,?,?)', (r['id'], core.fmt_ts(u['s']), sp.get('name') or u['spk'], u['t']))
        db.commit(); db.close(); tmp.replace(p)

    def commit(self, msg):
        if not shutil.which('git') or not (self.root / '.git').exists():
            return False
        g = ['git', '-C', str(self.root)]
        subprocess.run(g + ['add', '-A'], check=True)
        if subprocess.run(g + ['diff', '--cached', '--quiet']).returncode:
            subprocess.run(g + ['-c', 'user.name=voice-archive', '-c', 'user.email=voice-archive@localhost', 'commit', '-q', '-m', msg], check=True)
            return True
        return False


def linked_entities(r, kb, ents=None):
    ents = ents or kb.entities(); out = []
    for m in r.get('entities', []):
        eid = m.get('id') if m.get('id') in ents else kb.resolve(m.get('mention', ''), m.get('type'), ents)
        if eid and eid not in out:
            out.append(eid)
    for pid in r.get('projects', []):
        if pid in ents and pid not in out:
            out.append(pid)
    for sp in r['speakers'].values():
        eid = kb.resolve(sp.get('name') or '', 'person', ents) if sp.get('name') not in (None, '미상') else None
        if eid and eid not in out:
            out.append(eid)
    return out


def render_record(r, kb):
    ents = kb.entities()
    spk = {lab: {'name': s.get('name') or '미상', 'confidence': s.get('confidence', '미상'), 'basis': s.get('basis', '')}
           for lab, s in r['speakers'].items()}
    head = {'id': r['id'], 'date': r['date'], 'source': SOURCE_KO.get(r['source'], r['source']), 'kind': r['kind'],
            'areas': r['areas'], 'projects': r['projects'], 'speakers': {k: v['name'] for k, v in spk.items()},
            'audio': r['audio'], 'duration': core.fmt_ts(r['duration']), 'sensitive': r.get('sensitive', False)}
    name = lambda lab: f"{lab}·{spk.get(lab, {}).get('name', '미상')}"
    ts = lambda f: f" `{f['ts']}`" if f.get('ts') else ''
    out = [fm(head), f"# {r['title']}", '',
           f"{SOURCE_KO.get(r['source'], r['source'])} · {r['date']} · {core.fmt_ts(r['duration'])} · {r['kind']}"
           + (' · **민감**' if r.get('sensitive') else ''), '']
    rel = [f"[[{ENTITY_DIRS[ents[e]['type']]}/{slug(e, 60)}|{e}]]" for e in linked_entities(r, kb, ents) if e != '나']
    if rel:
        out += ['관련: ' + ' · '.join(rel), '']
    out += ['| 화자 | 이름 | 확신 | 근거 |', '|---|---|---|---|'] + \
           [f"| {lab} | {s['name']} | {s['confidence']} | {s['basis']} |" for lab, s in sorted(spk.items())] + ['']
    if r.get('minutes'):
        out += ['## 회의록', '', r['minutes'].strip(), '']
    out += ['## 요약'] + [f'- {x}' for x in r['summary']] + ['']
    sections = [('결정', 'decisions', lambda d: f"{d['text']}" + (f" · {name(d['by'])}" if d.get('by') else '')),
                ('할 일', 'actions', lambda a: f"{a['text']} · 담당 {a.get('owner') or '미정'}" + (f" 📅 {a['due']}" if a.get('due') else '')
                 + (f" (요청: {a['requested_by']})" if a.get('requested_by') else '') + (f" → 내 할 일 {a['todo_id']}" if a.get('todo_id') else '')),
                ('사실·정보', 'facts', lambda f: f['text']), ('아이디어', 'ideas', lambda f: f['text']),
                ('미결 질문', 'open_questions', lambda q: q['text'])]
    for title, key, fmt_ in sections:
        if r.get(key):
            out += [f'## {title}'] + [f"- {fmt_(f)}{ts(f)} <!-- {f['id']} -->" for f in r[key]] + ['']
    out += ['## 전문', '']
    for u in r['utts']:
        out.append(f"- `{core.fmt_ts(u['s'])}` **{name(u['spk'])}**: {u['t']}" + (' ⚠️환각 의심' if u.get('suspect') else ''))
    return '\n'.join(out) + '\n'


# ── 목소리 지문 (voices/ 는 git 밖: 생체정보) ───────────────────
class Voices:
    def __init__(self, kb):
        self.p = kb.root / 'voices/prints.json'
        self.d = json.loads(self.p.read_text()) if self.p.exists() else {'me': None, 'clusters': [], 'call_pairs': []}

    def save(self):
        self.p.parent.mkdir(parents=True, exist_ok=True); self.p.write_text(json.dumps(self.d))

    @staticmethod
    def _mix(old, new, w_old, w_new):
        v = np.array(old) * w_old + np.array(new) * w_new
        return (v / (np.linalg.norm(v) + 1e-9)).tolist()

    def _best(self, e, named_only=False):
        best = (None, -1.0)
        for c in self.d['clusters']:
            if named_only and not c.get('name'):
                continue
            s = float(np.dot(e, c['emb']))
            if s > best[1]:
                best = (c, s)
        return best

    def hints(self, voices, talk, kind, contact, thr):
        """도구가 정하는 화자 이름(확실한 것만)과 Claude 에게 줄 힌트."""
        me = self.d['me']; guess, hint = {}, {}
        for lab, v in voices.items():
            e = np.array(v['emb']); h = []
            if me:
                ms = float(np.dot(e, me['emb'])); h.append(f'내 목소리와 유사도 {ms:.2f}')
                if ms >= thr:
                    guess[lab] = {'name': '나', 'confidence': '확정', 'basis': f'목소리 지문 {ms:.2f}'}
            c, cs = self._best(e)
            if c and cs >= thr and lab not in guess:
                h.append(f"목소리 묶음 {c['id']}({c.get('name') or '이름 모름'}) 유사도 {cs:.2f}")
                if c.get('name'):
                    guess[lab] = {'name': c['name'], 'confidence': '확정' if c.get('conf') == '확정' and cs >= thr + 0.05 else '추정',
                                  'basis': f"목소리 일치 {c['id']} {cs:.2f}"}
            hint[lab] = '; '.join(h) or '처음 듣는 목소리'
        # 회의실·스피커폰 녹음은 내 지문(폰 가까이 말한 메모·통화)과 유사도가 낮게 나온다 → 기준을 못 넘어도
        # 나와 가장 비슷한 화자가 뚜렷하면 '나 (추정)' 으로 Claude 에게 넘긴다(2026-11-05 회의 4건에서 나를 못 찾음)
        if me and voices and not any(g['name'] == '나' for g in guess.values()):
            sims = sorted(((float(np.dot(np.array(v['emb']), me['emb'])), lab) for lab, v in voices.items()), reverse=True)
            best, lab = sims[0]
            gap = best - (sims[1][0] if len(sims) > 1 else 0)
            if best >= max(thr - 0.3, 0.45) and gap >= 0.08 and lab not in guess:
                guess[lab] = {'name': '나', 'confidence': '추정', 'basis': f'내 목소리와 가장 비슷 {best:.2f} (다음 {best - gap:.2f})'}
        total = sum(talk.values()) or 1
        if kind == 'memo' and talk:
            lab = max(talk, key=talk.get)
            if talk[lab] / total >= 0.8 and lab not in guess:
                guess[lab] = {'name': '나', 'confidence': '확정', 'basis': f'혼잣말 메모 (말한 시간 {100 * talk[lab] / total:.0f}%)'}
        if kind == 'call' and contact:
            mine = [l for l, g in guess.items() if g['name'] == '나']
            others = [l for l in voices if l not in mine]
            if mine and len(others) == 1:
                guess[others[0]] = {'name': contact, 'confidence': '확정', 'basis': '통화 연락처'}
        return guess, hint

    def learn(self, rid, voices, speakers, kind, contact, thr):
        """정리된 화자 이름으로 지문을 다듬는다. 이름이 새로 확정된 묶음 목록(소급 대상)을 돌려준다."""
        named = []
        me = self.d['me']
        for lab, v in voices.items():
            sp = speakers.get(lab) or {}
            e = np.array(v['emb']); sec = v.get('sec', 1)
            if sp.get('name') == '나':
                if sp.get('confidence') == '확정':
                    self.d['me'] = me = {'emb': self._mix(me['emb'], e, me['sec'], sec) if me else e.tolist(),
                                         'sec': (me['sec'] if me else 0) + sec}
                continue
            if me and float(np.dot(e, me['emb'])) >= thr:
                continue
            c, cs = self._best(e)
            if not c or cs < thr:
                c = {'id': f"v-{len(self.d['clusters']) + 1:04d}", 'name': None, 'conf': None, 'emb': e.tolist(), 'sec': 0, 'records': [], 'guesses': {}}
                self.d['clusters'].append(c)
            else:
                c['emb'] = self._mix(c['emb'], e, c['sec'], sec)
            c['sec'] += sec
            if [rid, lab] not in c['records']:
                c['records'].append([rid, lab])
            sp['voice'] = c['id']
            name, conf = sp.get('name'), sp.get('confidence')
            if name and name != '미상':
                if conf == '확정' and (c.get('conf') != '확정' or c['name'] != name):
                    c.update(name=name, conf='확정'); named.append(c)
                elif conf == '추정':
                    g = c.setdefault('guesses', {}); g.setdefault(name, [])
                    if rid not in g[name]:
                        g[name].append(rid)
                    if len(g[name]) >= 2 and c.get('conf') != '확정':     # 여러 기록에서 같은 추정 → 확정
                        c.update(name=name, conf='확정'); named.append(c)
                    elif not c.get('name'):
                        c.update(name=name, conf='추정')
        if not self.d['me'] and kind == 'call' and contact and len(voices) == 2:
            self.d['call_pairs'].append({'rid': rid, 'contact': contact, 'v': {l: v['emb'] for l, v in voices.items()}})
            found = self._me_from_calls(thr)
            if found:
                named.append(found)
        self.save()
        return named

    def _me_from_calls(self, thr):
        """내 목소리를 아직 모를 때: 서로 다른 상대와의 통화 두 건에 공통으로 나오는 목소리 = 나."""
        pairs = self.d['call_pairs']; best = None
        for i in range(len(pairs)):
            for j in range(i + 1, len(pairs)):
                if pairs[i]['contact'] == pairs[j]['contact']:
                    continue
                for la, ea in pairs[i]['v'].items():
                    for lb, eb in pairs[j]['v'].items():
                        s = float(np.dot(ea, eb))
                        if best is None or s > best[0]:
                            best = (s, i, la, j, lb)
        if not best or best[0] < thr:
            return None
        s, i, la, j, lb = best
        self.d['me'] = {'emb': self._mix(pairs[i]['v'][la], pairs[j]['v'][lb], 1, 1), 'sec': 60}
        recs = [[pairs[i]['rid'], la], [pairs[j]['rid'], lb]]
        self.d['call_pairs'] = []
        return {'id': 'me', 'name': '나', 'conf': '확정', 'records': recs}

    def name_cluster(self, cid, name, conf):
        for c in self.d['clusters']:
            if c['id'] == cid:
                c.update(name=name, conf=conf)
        self.save()
