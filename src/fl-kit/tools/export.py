"""규칙과 그 효과를 남에게 줄 수 있는 형식으로. 파일만 만들고 어디로도 보내지 않는다.

  python3 -I tools/export.py [--out <파일>]     기본 reports/export-<날짜>.jsonl(git 밖)

한 줄에 규칙 하나: {"v": 1, "rule": 규칙 글, "stops": 막은 지적의 뜻, "when": 쓰일 상황, "where": 전역|프로젝트, "how": 줄더함|줄고침|훅으로,
  "before": {"msgs","again","used"}, "after": {"msgs","again","used"}, "verdict": 판정 넷}
원문 인용 · 날짜 · 이름 · 프로젝트 이름 · 파일 경로 · 세션 id 는 넣지 않는다. 검사에 걸린 줄은 고치지 않고 통째로 뺀다(수와 까닭만 화면에).
"""
import argparse
import collections
import datetime as dt
import json
import os
import re
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import common as C  # noqa: E402
import ledger as G  # noqa: E402

# 개인정보 · 안에서만 쓰는 값: 하나라도 걸리면 그 규칙은 내보내지 않는다
CHECKS = (('메일', re.compile(r'[\w.+-]+@[\w-]+\.[\w.]+')), ('전화번호', re.compile(r'(?<!\d)0\d{1,2}[- .]?\d{3,4}[- .]?\d{4}(?!\d)')),
          ('긴 번호', re.compile(r'\d{7,}')), ('주소 · 링크', re.compile(r'https?://|\bwww\.|localhost|\b[\w-]+\.(?:com|co\.kr|kr|io|ai|dev|net)\b')),
          ('경로', re.compile(r'(?:~|/Users|/home|[A-Z]:\\)[/\\]|\b[\w-]+/[\w./-]+\.\w+')), ('세션 · 커밋 번호', re.compile(r'\b[0-9a-f]{7,40}\b')),
          ('사람 이름 + 부름말', re.compile(r'[가-힣]{2,4}\s?(?:님|씨|대표|팀장|실장|매니저|책임|선임|부장|과장|대리)(?![가-힣]*(?:들|용|별))')),
          ('비밀값 형식', re.compile(r'(?i)(?:key|token|secret|password)\s*[=:]\s*\S{6,}|\b(?:sk|xox[abp]|ghp)[-_]\w{8,}')))
ROLE_OK = re.compile(r'(?:사용자|담당자|관리자|개발자|운영자|상대|손님|고객|팀원|지휘자|작성자|검토자|결정자)\s?님?')


def clean(text):
    """인용과 날짜 · 줄 표시를 덜어 낸 규칙 글."""
    t = re.sub(r'[「"“][^」"”]{0,200}[」"”]', '「…」', str(text or ''))  # 인용은 자리만 남긴다(통째로 지우면 「줄마다 를 묻고」처럼 뜻이 끊김)
    t = re.sub(r'\([^()]*(?:\d{1,2}-\d{1,2}|사용자|지휘자)[^()]*\)', '', t)
    t = re.sub(r'`([^`]*)`', r'\1', t)
    t = re.sub(r'\s+', ' ', re.sub(r'^[\s\-*>#]+', '', t)).strip()
    return C.strip_dashes(re.sub(r'\s+([.,)])', r'\1', t))


def words():
    """이 PC 에서만 쓰는 이름들: 프로젝트 폴더 이름 · 민감 목록 · 대화에서 모은 사람 이름은 mask_text 가 맡음."""
    names = set()
    for base in ('orca/projects', 'orca/workspaces', 'Agents'):
        d = os.path.join(C.HOME, base)
        if os.path.isdir(d):
            names |= {n for n in os.listdir(d) if len(n) >= 4 and not n.startswith('.')}
    extra = C.conf().get('private_words') or []
    return sorted(names | {str(w) for w in extra}, key=len, reverse=True)


def problems(text, names, sens):
    out = [k for k, rx in CHECKS if rx.search(ROLE_OK.sub('', text) if k.startswith('사람') else text)]
    if any(n.lower() in text.lower() for n in names):
        out.append('안에서 쓰는 이름')
    if C.is_sensitive(text, sens):
        out.append('민감 목록')
    if C.mask_text(text) != text:
        out.append('사람 이름')
    return out


def rows_out(rows, comps=()):
    names, sens = words(), C.sensitive_rules()
    out, cut = [], collections.Counter()
    hide = {x['id'] for x in comps if x.get('sens')}
    for r in rows:
        if hide & set(r.get('ids') or ()) or C.is_sensitive({'text': r['new'], 'proj': r.get('file') or ''}, sens):
            cut.update(['민감 대화에서 나온 규칙', '뺀 규칙'])
            continue
        if r['group'] != 'rule' or not r.get('stat') or r.get('verdict') == G.NOT_FOUND:
            continue
        x = {'v': 1, 'rule': clean(r['new']), 'stops': clean(r['target']), 'when': clean(r['when']),
             'where': '전역' if '/.claude/' in str(r['file']).replace('\\', '/') else '프로젝트', 'how': r['action'],
             'before': {'msgs': r['stat']['n0'], 'again': r['stat']['k0'], 'used': r['stat']['e0']},
             'after': {'msgs': r['stat']['n1'], 'again': r['stat']['k1'], 'used': r['stat']['e1']}, 'verdict': r['verdict']}
        bad = sorted({p for k in ('rule', 'stops', 'when') for p in problems(x[k], names, sens)}) or (['글이 너무 짧음'] if len(x['rule']) < 12 else [])
        if bad:
            cut.update(bad)
            cut['뺀 규칙'] += 1
            continue
        out.append(x)
    return out, cut


def main():
    C.utf8_or_rerun()
    ap = argparse.ArgumentParser(allow_abbrev=False)
    ap.add_argument('--out', default='')
    a = ap.parse_args()
    if not C.sensitive_rules():
        sys.exit('state/sensitive.txt 가 없어 고객 · 회사 이름을 가릴 수 없음. 빼야 할 이름을 한 줄에 하나씩 적은 뒤 다시(없으면 내보내지 않음)')
    comps = C.read_jsonl(G.COMPLAINTS)
    G.mark_sens(comps, {}, C.sensitive_rules())
    rows = G.evaluate(C.read_jsonl(G.LEDGER), comps, C.read_jsonl(G.EXPOSURE))
    out, cut = rows_out(rows, comps)
    path = a.out or os.path.join(C.AGENT_HOME, 'reports', f'export-{dt.datetime.now(C.KST):%Y-%m-%d}.jsonl')
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, 'w', encoding='utf-8') as f:
        for x in out:
            f.write(json.dumps(x, ensure_ascii=False) + '\n')
    n = cut.pop('뺀 규칙', 0)
    print(f'내보낸 규칙 {len(out)}개 · 검사에 걸려 뺀 규칙 {n}개({", ".join(f"{k} {v}" for k, v in cut.most_common()) or "없음"}) → {path}(어디로도 보내지 않음)')


if __name__ == '__main__':
    main()
