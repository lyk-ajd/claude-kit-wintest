"""30일 지난 대화 인용 지우기(실행기가 밤마다 끝에 부름, 맥 · 윈도우 공용): python3 -I tools/tidy.py

  - 보고서(reports/*.md): 지운다. 대화의 짧은 인용이 들어 있음
  - 밤 기록(state/nightly/*.json): 지우지 않고 인용 든 칸(res · confirmed · classify 의 안 밖)만 뺀다. 안의 번호 · 열쇠 · 파일 · 줄 · 바꿀 글 · 검사는
    오래된 안에 답하거나 다시 정할 때 decide.py · checks.py · 이미 낸 안 거르기가 읽는다
  - 지적 장부(state/complaints.jsonl): 줄은 남기고 인용(brief)만 비운다. 규칙 효과는 번호와 날짜로 센다
거절 보관 · 답 기록 · 규칙 장부는 그대로 둔다."""
import glob
import json
import os
import sys
import time

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import common as C  # noqa: E402

DAYS = 30
# 안의 why · 쓸모 판정 이유는 모델이 대화를 보고 쓴 글이라 뺀다
KEEP = ('pid', 'key', 'cause', 'action', 'file', 'line', 'old', 'new', 'ids', 'trim', 'guard', 'guard_why', 'held', 'guard_gone', 'full', 'check', 'check_spec', 'check_of', 'parent', 'effect')


def put(path, text):
    tmp = path + '.tmp'
    with open(tmp, 'w', encoding='utf-8', newline='\n') as f:
        f.write(text)
    os.replace(tmp, path)


def main():
    C.utf8_or_rerun()
    cut = time.time() - DAYS * 86400
    n = [0, 0, 0]
    for p in glob.glob(os.path.join(C.AGENT_HOME, 'reports', '**', '*.md'), recursive=True):
        if os.path.isfile(p) and os.path.getmtime(p) < cut:
            os.remove(p)
            n[0] += 1
    for p in sorted(glob.glob(os.path.join(C.STATE, 'nightly', '*.json'))):
        if os.path.getmtime(p) > cut:
            continue
        try:
            with open(p, encoding='utf-8') as f:
                j = json.load(f)
        except (OSError, ValueError):
            continue
        if not isinstance(j, dict) or j.get('slim'):
            continue
        ps = [{k: q[k] for k in KEEP if k in q} for q in (j.get('classify') or {}).get('proposals') or [] if isinstance(q, dict)]
        put(p, json.dumps({'day': j.get('day'), 'dry': j.get('dry'), 'slim': True, 'counts': j.get('counts'), 'classify': {'proposals': ps}}, ensure_ascii=False, indent=1))
        n[1] += 1
    f = os.path.join(C.STATE, 'complaints.jsonl')
    old = time.strftime('%Y-%m-%d', time.localtime(cut))
    rows = C.read_jsonl(f)
    for x in rows:
        if x.get('brief') and str(x.get('day') or '9') < old:
            x['brief'] = ''
            n[2] += 1
    if n[2]:
        put(f, ''.join(json.dumps(x, ensure_ascii=False) + '\n' for x in rows))
    if any(n):
        print(f'{DAYS}일 지난 인용 정리: 보고서 {n[0]}개 지움 · 밤 기록 {n[1]}개 줄임 · 지적 {n[2]}건 인용 비움')


if __name__ == '__main__':
    main()
