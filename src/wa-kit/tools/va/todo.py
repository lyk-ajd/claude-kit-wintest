"""내 할 일(7.6): todo/todo.md 는 사람이 보는 원본, todo/.state.json 은 근거·합친 이력.
매 실행: ① 사용자가 고친 것 읽기(항상 우선) ② 새 기록의 할 일 합치기 ③ 자동 완료 ④ 우선순위 ⑤ 다시 쓰기."""
import json, re
from datetime import date, datetime, timedelta
from pathlib import Path

from . import core

LINE = re.compile(r'^- \[( |x|X)\] (.*?)\s*<!-- (t-\d+) -->\s*$')
NEW_LINE = re.compile(r'^- \[ \] (.+)$')
NEW_DONE = re.compile(r'^- \[[xX]\] (.+)$')      # 번호가 붙기 전에 체크한 새 줄
DUE = re.compile(r'📅 (\d{4}-\d\d-\d\d)')


def _core_text(s):
    return re.split(r' (?:📅|⏫|🔽|✅|#|\(요청|\(자동|\[\[)', s, 1)[0].strip()


def _bigrams(s):
    s = re.sub(r'\s', '', s)
    return {s[i:i + 2] for i in range(len(s) - 1)}


def similar(a, b):
    x, y = _bigrams(a), _bigrams(b)
    return len(x & y) / max(len(x | y), 1)


def _same_new(raw, text):
    """새로 적은 줄을 고쳐 쓴 것인가: 같은 글로 시작하거나(마저 쓴 것) 많이 닮았거나."""
    old = _core_text((NEW_LINE.match(raw) or NEW_DONE.match(raw)).group(1))
    return bool(old) and (text.startswith(old) or old.startswith(text) or similar(old, text) >= 0.5)


class Todo:
    def __init__(self, kb):
        self.kb = kb; self.md = kb.root / 'todo/todo.md'; self.sp = kb.root / 'todo/.state.json'
        self.s = json.loads(self.sp.read_text()) if self.sp.exists() else {'next': 1, 'items': {}, 'last_report': None}
        self.resume = bool(self.s.get('pending'))      # 지난 실행이 다시 쓰기 전에 죽었다 → 이번에 이어서 쓴다

    def save(self):
        self.sp.parent.mkdir(parents=True, exist_ok=True)
        self.sp.write_text(json.dumps(self.s, ensure_ascii=False, indent=1) + '\n')

    def checkpoint(self):
        """녹음 하나가 끝날 때마다: 뒤 녹음을 처리하다 PC 가 꺼져도 앞 녹음의 할 일이 남게(끝난 녹음은 다시 처리하지 않는다)."""
        self.s['pending'] = True; self.save()

    def _new(self, **kw):
        tid = f"t-{self.s['next']:04d}"; self.s['next'] += 1
        it = {'status': '열림', 'created': f'{date.today()}', 'evidence': [], 'history': [], 'mentions': 1, 'locked': {}, **kw}
        self.s['items'][tid] = it
        return tid

    def open_items(self):
        return {k: v for k, v in self.s['items'].items() if v['status'] == '열림'}

    # ① 사용자 수정 (항상 우선)
    def sync_user_edits(self):
        """사용자가 바꾼 칸만 반영한다: 지난번에 읽은(없으면 우리가 쓴) 줄과 칸별로 견준다. 한 실행에서 여러 번 불러도 되고,
        다시 쓰기 전에 실행이 죽어도 두 번 반영하지 않게 읽은 줄을 상태에 남긴다(read: 번호 → 줄, adopted: 번호 없던 줄 → 번호, render 가 지움)."""
        if not self.md.exists():
            return []
        read, adopted = self.s.setdefault('read', {}), self.s.setdefault('adopted', {})
        seen, changes, project = set(), [('', '이어서 반영')] if self.resume else [], None
        self.resume = False
        lines = core.read_user_text(self.md, todo=True).splitlines()
        gone = [raw for raw in adopted if raw not in lines]      # 앞에서 새 할 일로 받은 줄인데 지금은 없음: 고쳐 썼을 수 있다
        for line in lines:
            if line.startswith('## '):
                project = line[3:].strip(); project = None if project in ('기타', '최근 끝남') else project
                continue
            m = LINE.match(line)
            if m:
                tid = m.group(3); seen.add(tid)
                it, base = self.s['items'].get(tid), read.get(tid)
                base = base or (it or {}).get('rendered')
                if not it or line == base:
                    continue
                read[tid] = line
                changes += self._user_fields(tid, it, line, base)
            elif (NEW_LINE.match(line) or NEW_DONE.match(line)) and '<!--' not in line:        # 사용자가 직접 적은 새 할 일
                if line in adopted:
                    seen.add(adopted[line]); continue
                done = not NEW_LINE.match(line)
                rest = (NEW_DONE if done else NEW_LINE).match(line).group(1)
                d, text = DUE.search(rest), _core_text(rest)
                d = d.group(1) if d else None
                old = next((raw for raw in gone if _same_new(raw, text)), None)
                if old is not None:       # 처리하는 동안 사용자가 그 줄을 마저 쓰거나 체크했다 → 새로 만들지 않고 그 할 일에서 바뀐 칸만 고친다
                    gone.remove(old); tid = adopted.pop(old); it = self.s['items'][tid]
                    was = (NEW_LINE.match(old) or NEW_DONE.match(old)).group(1); d0 = DUE.search(was)
                    if text and text not in (_core_text(was), it['text']):
                        it['text'] = text; it['locked']['text'] = True; changes.append((tid, '문구'))
                    if d != (d0.group(1) if d0 else None) and d != it.get('due'):
                        it['due'] = d; it['locked']['due'] = True; changes.append((tid, '기한'))
                    if not done and NEW_DONE.match(old) and it['status'] != '열림':
                        it.update(status='열림', auto_done=False); it['locked']['status'] = True; changes.append((tid, '다시 열기'))
                else:
                    tid = self._new(text=text, project=project, due=d, type='개인', requested_by=None, source='사용자')
                    changes.append((tid, '사용자 추가'))
                adopted[line] = tid; seen.add(tid)
                if done and self.s['items'][tid]['status'] == '열림':
                    self.s['items'][tid].update(status='끝남', done_at=f'{date.today()}', auto_done=False); self.s['items'][tid]['locked']['status'] = True
                    changes.append((tid, '체크'))
        for raw in gone:       # 새로 적었다가 처리하는 동안 지운 줄
            tid = adopted.pop(raw); it = self.s['items'].get(tid)
            if it and it['status'] == '열림' and tid not in seen:
                it.update(status='취소', done_at=f'{date.today()}'); it['locked']['status'] = True; changes.append((tid, '사용자 삭제'))
        for tid, it in self.s['items'].items():        # 사용자가 줄을 지운 열린 할 일 → 안 하기로 한 것
            if it['status'] == '열림' and it.get('rendered') and tid not in seen:
                it.update(status='취소', done_at=f'{date.today()}'); it['locked']['status'] = True; changes.append((tid, '사용자 삭제'))
        return changes

    def _user_fields(self, tid, it, line, base):
        """고친 줄에서 앞 줄(base)과 달라진 칸만. 앞 줄을 모르면 할 일의 지금 값과 견준다(처리가 그 사이 바꾼 다른 칸을 되돌리지 않게)."""
        def cells(x):
            box, rest, _ = LINE.match(x).groups(); d = DUE.search(rest)
            return box.lower() == 'x', _core_text(rest), d.group(1) if d else None
        done, text, due = cells(line)
        was = cells(base) if base and LINE.match(base) else (it['status'] != '열림', it['text'], it.get('due'))
        out = []
        if done != was[0]:
            if done and it['status'] == '열림':
                it.update(status='끝남', done_at=f'{date.today()}', auto_done=False); it['locked']['status'] = True; out.append((tid, '체크'))
            elif not done and it['status'] != '열림':
                it.update(status='열림', auto_done=False); it['locked']['status'] = True; out.append((tid, '다시 열기'))
        if text and text != was[1] and text != it['text']:
            it['history'].append({'at': f'{date.today()}', 'what': '사용자 수정', 'before': it['text']})
            it['text'] = text; it['locked']['text'] = True; out.append((tid, '문구'))
        if due != was[2] and due != it.get('due'):
            it['due'] = due; it['locked']['due'] = True; out.append((tid, '기한'))
        return out

    # ② 새 기록의 할 일 합치기 (Claude 판정 + 글자 유사도 안전망)
    def merge(self, rec, rec_path):
        out = []
        ev = lambda a: {'record': rec['id'], 'path': rec_path, 'ts': a.get('ts'), 'date': rec['date'][:10]}
        for a in rec['actions']:
            if not a.get('mine'):
                continue
            m = a.get('match') or {}
            tid = m.get('id') if m.get('id') in self.s['items'] else None
            rel = m.get('relation') or '새 일'
            if not tid:   # Claude 가 새 일이라 해도 같은 프로젝트에 거의 같은 문구가 열려 있으면 합친다
                cand = [(similar(a['text'], it['text']), k) for k, it in self.open_items().items()
                        if not a.get('project') or it.get('project') in (a.get('project'), None)]
                if cand and max(cand)[0] >= 0.55:
                    tid, rel = max(cand)[1], '같은 일'
            if tid and rel in ('같은 일', '바뀐 일'):
                it = self.s['items'][tid]
                newer = any(isinstance(e, dict) and (e.get('record') or '') > rec['id'] for e in it['evidence'])
                it['evidence'].append(ev(a)); it['mentions'] += 1
                if newer:              # 늦게 받은 옛 녹음: 근거만 보태고 나중 기록이 정한 문구 · 기한 · 상태는 그대로 둔다
                    a['todo_id'] = tid; out.append(tid)
                    self.kb.grow('할 일 합침', todo=tid, record=rec['id'], relation=rel + '(옛 녹음, 근거만)')
                    continue
                if rel == '바뀐 일' and not it['locked'].get('text') and a['text'] != it['text']:
                    it['history'].append({'at': rec['date'][:10], 'what': '바뀐 일', 'before': it['text'], 'record': rec['id']})
                    it['text'] = a['text']
                if a.get('due') and a['due'] != it.get('due') and not it['locked'].get('due'):
                    it['history'].append({'at': rec['date'][:10], 'what': '기한 갱신', 'before': it.get('due'), 'record': rec['id']})
                    it['due'] = a['due']
                if it['status'] != '열림' and not it['locked'].get('status') and rel == '바뀐 일':
                    it['status'] = '열림'
                for k in ('project', 'requested_by'):
                    if a.get(k) and not it.get(k):
                        it[k] = a[k]
                self.kb.grow('할 일 합침', todo=tid, record=rec['id'], relation=rel)
            else:
                tid = self._new(text=a['text'], project=a.get('project'), area=(rec['areas'] or [None])[0], type=a.get('type') or '회신·확인',
                                due=a.get('due'), requested_by=a.get('requested_by'), owner_conf=a.get('owner_confidence'),
                                created=rec['date'][:10], source=rec['id'])
                self.s['items'][tid]['evidence'].append(ev(a))
            a['todo_id'] = tid; out.append(tid)
        return out

    # ③ 자동 완료 (나중 기록의 근거)
    def close(self, rec, rec_path, closes):
        done = []
        for c in closes:
            it = self.s['items'].get(c.get('id'))
            if not it or it['status'] != '열림' or it['locked'].get('status'):
                continue
            how = '취소' if c.get('how') == '취소' else '끝남'
            it.update(status=how, done_at=rec['date'][:10], auto_done=True,
                      done_evidence={'record': rec['id'], 'path': rec_path, 'ts': c.get('evidence_ts'), 'quote': c.get('quote')})
            done.append((c['id'], how))
            if how == '취소':       # 7.7 할 일 판단: 할 일이 아니었던 말을 규칙으로 쌓는다
                with open(self.kb.root / 'rules/할일-아님.md', 'a') as f:
                    f.write(f"- \"{it['text']}\" → 취소 ({rec['date'][:10]}, \"{(c.get('quote') or '')[:60]}\")\n")
        return done

    # ④ 우선순위 (기한 · 요청한 사람 · 다시 언급된 횟수)
    @staticmethod
    def priority(it, today):
        due = date.fromisoformat(it['due']) if it.get('due') else None
        if (due and (due - today).days <= 2) or it['mentions'] >= 3 or (it.get('requested_by') and due and (due - today).days <= 7):
            return '높음'
        if not due and it.get('type') == '개인' and it['mentions'] == 1:
            return '낮음'
        return '보통'

    def _line(self, tid, it, today):
        if it['status'] == '열림':
            p = self.priority(it, today)
            ev = it['evidence'][-1] if it['evidence'] else None
            s = f"- [ ] {it['text']}" + (f" 📅 {it['due']}" if it.get('due') else '') + {'높음': ' ⏫', '낮음': ' 🔽'}.get(p, '') \
                + f" #{it.get('type') or '회신·확인'}" + (f" (요청: {it['requested_by']})" if it.get('requested_by') else '') \
                + (f" [[{ev['path']}|근거]] {ev.get('ts') or ''}".rstrip() if ev else '') \
                + (' (담당 추정)' if it.get('owner_conf') == '추정' else '') + (f" (언급 {it['mentions']}번)" if it['mentions'] > 1 else '')
        else:
            de = it.get('done_evidence')
            mark = 'x' if it['status'] == '끝남' else 'x'
            s = f"- [{mark}] {it['text']} ✅ {it.get('done_at')}" + (' (취소)' if it['status'] == '취소' else '') \
                + (f" (자동 완료: [[{de['path']}|근거]] {de.get('ts') or ''})".replace(' )', ')') if it.get('auto_done') and de else '')
        return s + f' <!-- {tid} -->'

    # ⑤ 다시 쓰기
    def render(self, today=None):
        today = today or date.today()
        order = {'높음': 0, '보통': 1, '낮음': 2}
        groups = {}
        for tid, it in self.open_items().items():
            groups.setdefault(it.get('project') or '기타', []).append((tid, it))
        lines = ['# 내 할 일', '', '> 자동으로 쌓인다. 체크(`[x]`)·문구·기한을 고치면 다음 실행이 그대로 따른다(사용자 수정 우선). '
                 '새 줄 `- [ ] 할 일` 을 적어도 된다. 줄 끝 `<!-- t-… -->` 는 지우지 말 것.', '']
        for g in sorted(groups, key=lambda g: (g == '기타', g)):
            items = sorted(groups[g], key=lambda t: (order[self.priority(t[1], today)], t[1].get('due') or '9999'))
            lines.append(f'## {g}')
            for tid, it in items:
                it['rendered'] = self._line(tid, it, today); lines.append(it['rendered'])
            lines.append('')
        recent = [(t, it) for t, it in self.s['items'].items() if it['status'] != '열림' and it.get('done_at')
                  and (today - date.fromisoformat(it['done_at'])).days <= 14]
        if recent:
            lines.append('## 최근 끝남')
            for tid, it in sorted(recent, key=lambda t: t[1]['done_at'], reverse=True):
                it['rendered'] = self._line(tid, it, today); lines.append(it['rendered'])
            lines.append('')
        for tid, it in self.s['items'].items():
            if it['status'] != '열림' and (tid, it) not in recent:
                it['rendered'] = None
        for k in ('read', 'adopted', 'pending'):
            self.s.pop(k, None)      # 다시 썼으니 다음에는 rendered 와 견준다
        self.md.parent.mkdir(parents=True, exist_ok=True); self.md.write_text('\n'.join(lines))
        self.save()

    # 아침 리포트
    def report(self, today=None):
        today = today or date.today()
        since = date.fromisoformat(self.s['last_report']) if self.s.get('last_report') else today - timedelta(days=1)
        week_end = today + timedelta(days=6 - today.weekday())
        rows = {'기한 지남': [], '오늘·이번 주 기한': [], '새로 생김': [], '자동 완료됨': [], '기한 없이 2주 넘은 것': []}
        for tid, it in self.s['items'].items():
            due = date.fromisoformat(it['due']) if it.get('due') else None
            created = date.fromisoformat(it['created'])
            if it['status'] == '열림':
                if due and due < today:
                    rows['기한 지남'].append((tid, it))
                elif due and due <= week_end:
                    rows['오늘·이번 주 기한'].append((tid, it))
                if created >= since:
                    rows['새로 생김'].append((tid, it))
                if not due and (today - created).days > 14:
                    rows['기한 없이 2주 넘은 것'].append((tid, it))
            elif it.get('auto_done') and it.get('done_at') and date.fromisoformat(it['done_at']) >= since:
                rows['자동 완료됨'].append((tid, it))
        lines = [f'# 할 일 리포트 {today} ({"월화수목금토일"[today.weekday()]})', '']
        for title, items in rows.items():
            lines.append(f'## {title} ({len(items)})')
            by = {}
            for tid, it in items:
                by.setdefault(it.get('project') or '기타', []).append(self._line(tid, it, today))
            for pj, ls in sorted(by.items()):
                lines += [f'**{pj}**'] + ls
            lines.append('' if items else '- 없음\n')
        if today.weekday() == 0:
            wk = today - timedelta(days=7)
            made = sum(1 for it in self.s['items'].values() if date.fromisoformat(it['created']) >= wk)
            closed = sum(1 for it in self.s['items'].values() if it.get('done_at') and date.fromisoformat(it['done_at']) >= wk)
            old = sorted(((today - date.fromisoformat(it['created'])).days, it['text']) for it in self.open_items().values())[-5:]
            lines += ['## 지난주', f'- 생김 {made} · 끝남 {closed}', '- 오래 열린 일: ' + ('; '.join(f'{t} ({d}일)' for d, t in reversed(old)) or '없음'), '']
        self.s['last_report'] = f'{today}'; self.save()
        p = self.kb.root / f'todo/리포트/{today}.md'; p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text('\n'.join(lines))
        return p, {k: len(v) for k, v in rows.items()}
