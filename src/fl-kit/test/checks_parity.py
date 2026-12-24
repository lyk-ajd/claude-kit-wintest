"""검사 꼴을 파이썬(tools/checks.py, 지난 기록에 돌릴 때)과 node(install/checks.mjs, 훅)가 똑같이 읽는지 본다.
  python3 -I test/checks_parity.py <checks.json> <글 jsonl({where,text,path})> [몇 줄]"""
import json
import os
import random
import subprocess
import sys

REPO = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(REPO, 'tools'))
import checks as K  # noqa: E402

specs = json.load(open(sys.argv[1], encoding='utf-8'))
xs = [json.loads(l) for l in open(sys.argv[2], encoding='utf-8')]
n = int(sys.argv[3]) if len(sys.argv) > 3 else 3000
cs = [K.compiled(s) for s in specs]
xs = random.Random(1).sample(xs, min(n, len(xs))) + [x for c in cs for x in [y for y in xs if K.hit(c, y)][:200]]  # 걸리는 것도 꼭 넣음
py = [[s['id'] for s, c in zip(specs, cs) if K.hit(c, x)] for x in xs]
js = '''import { readFileSync } from "node:fs"; import { pathToFileURL } from "node:url"; const m = await import(pathToFileURL(process.argv[2]).href); const specs = m.load(process.argv[3]);
const xs = JSON.parse(readFileSync(0, "utf8")); console.log(JSON.stringify(xs.map((x) => specs.filter((c) => m.hit(c, x)).map((c) => c.id))))'''
r = subprocess.run(['node', '--input-type=module', '-e', js, 'parity', os.path.join(REPO, 'install', 'checks.mjs'), sys.argv[1]], input=json.dumps(xs), capture_output=True, text=True)
nd = json.loads(r.stdout or 'null')
diff = [i for i in range(len(xs)) if nd is None or py[i] != nd[i]]
print(f'글 {len(xs)}개 · 걸린 것 {sum(map(bool, py))} · 다른 것 {len(diff)}' + (f' {r.stderr[:300]}' if nd is None else ''))
sys.exit(1 if diff else 0)
