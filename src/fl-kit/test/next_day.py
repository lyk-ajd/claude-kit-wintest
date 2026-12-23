"""가짜 홈의 다음 날 만들기(윈도우 시험용): 앞날 대화 기록을 다른 세션 · 날짜로 베끼고, 답한 시각을 앞날 밤으로 맞춘다.
  python -I test/next_day.py <가짜 홈> <앞날> <다음 날> <설치 폴더>"""
import datetime as dt
import os
import re
import sys

h, day, nxt, ah = sys.argv[1:5]
prev = (dt.date.fromisoformat(day) - dt.timedelta(days=1)).isoformat()
src = [os.path.join(d, f) for d, _, fs in os.walk(os.path.join(h, '.claude', 'projects')) for f in fs if f.endswith('.jsonl') and '0f1e2d3c' in f][0]
with open(src, encoding='utf-8') as f:
    t0 = f.read()
for n in (1, 2):
    t = t0.replace(day, nxt).replace(prev, nxt).replace('0f1e2d3c', f'0f1e2d{n}{n}').replace('표로', f'{n}번 표로')
    with open(src.replace('0f1e2d3c', f'0f1e2d{n}{n}'), 'w', encoding='utf-8', newline='\n') as f:
        f.write(t)
dec = os.path.join(ah, 'state', 'decisions.jsonl')
with open(dec, encoding='utf-8') as f:
    t = re.sub(r'"at": "[^"]+"', f'"at": "{day}T23:30:00+09:00"', f.read())
with open(dec, 'w', encoding='utf-8', newline='\n') as f:
    f.write(t)
print('다음 날 준비')
