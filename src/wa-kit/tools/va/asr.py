"""받아쓰기 · 화자 구분 엔진 등록표와 실행 (판단 없음).

흐름: 모든 녹음은 먼저 whisper(받아쓰기) + sherpa(화자 구분)로 빠르게 처리한다(core.analyze).
그다음 회의 · 통화처럼 여러 사람이 말한 긴 녹음이면 settings 의 long_engine 으로 받아쓰기 + 화자 구분을 다시 한다.
long_engine 이 실패하면(설치 안 됨 · 되풀이 · 시간 초과) whisper 결과를 그대로 쓴다.
말소리 없는 긴 구간은 엔진에 넣지 않는다(heard · quiet, 11-13): 줄인 소리로 돌리고 결과 시각을 원래 녹음 기준으로 되돌린다.

엔진 바꾸기 (더 좋은 엔진이 나오면 쉽게 갈아 끼우도록 등록표로 둔다):
  되돌리기      ~/VoiceArchive/settings.json 에 "long_engine": "whisper"
  새 엔진 넣기  ① 아래 ENGINES 에 한 항목(필요하면 ENVS 에 환경 하나)
                ② engine_worker.py 의 ADAPTERS 에 함수 하나(소리 → [{s, e, spk, t}])
                ③ python -m va engine-setup <이름>     (전용 venv · 모델 받기)
                ④ python -m va engine-try <이름> <작업 폴더> [시작초 길이초]   (실제 녹음으로 시험, 결과는 state/bench/)
                   → 지금 엔진 결과와 나란히 놓고 비교(작성자가 쓰던 블라인드 판정 도구는 이 사본에서 뺐다)
                ⑤ settings 의 long_engine 을 새 이름으로
엔진은 각자 전용 venv(VA_HOME/engines/<환경>)에서 따로 돈다. 처리 본체 venv 와 패키지가 섞이지 않고, 끝나면 메모리를 돌려준다.
"""
import json, math, re, subprocess, sys, time
from pathlib import Path

import numpy as np

from . import core

ENVS = {   # 환경 이름 → pip 패키지(버전 고정: 엔진 쪽 내부 API 를 쓰므로 올릴 때는 engine-try 로 다시 확인)
    'mlx-audio': ['mlx-audio==0.6.4'],
}
ENGINES = {
    'whisper': None,   # 예전 방식: whisper 받아쓰기 + sherpa 화자 구분만 (long_engine 을 이것으로 하면 되돌림)
    'vibevoice': {
        'env': 'mlx-audio', 'repo': 'mlx-community/VibeVoice-ASR-8bit', 'revision': '725c72e54d6ef875472c27fbc50fab470a960940', 'dir': 'vibevoice-asr-8bit',
        'os': 'darwin',        # mlx-audio 는 애플 칩 맥에서만 돈다. 다른 OS 에서는 고르지 않고 whisper 결과를 쓴다
        'chunk_sec': 1200,     # 한 번에 넣는 길이. 61분 한 번에는 52분에서 "그 그 그" 되풀이로 깨짐(최대 59분, 34GB, 56분 걸림)
        'tok_per_sec': 12,     # 출력 토큰 상한 = 길이 × 이 값 (20분 정상 출력의 약 1.5배)
        'context': True,       # 업무 용어(kb.vocab)를 힌트로 넣는다
        'note': '2026-11-06 비교 1등: 화자 섞임 면접 0줄(whisper+sherpa 25줄), 긴 녹음 오류 27(whisper 35). 20분 처리 약 7.5분',
    },
}
WORKER = Path(__file__).with_name('engine_worker.py')


def env_python(env):
    return core.venv_python(core.VA_HOME / 'engines' / env)


def model_dir(name):
    return core.MODELS / ENGINES[name]['dir']


def ready(name):
    e = ENGINES.get(name)
    return bool(e) and env_python(e['env']).exists() and (model_dir(name) / 'config.json').exists()


def status():
    rows = []
    for name, e in ENGINES.items():
        if not e:
            rows.append(f'{name:10} 기본(설치 필요 없음)')
            continue
        rows.append(f"{name:10} 환경 {'있음' if env_python(e['env']).exists() else '없음'} · 모델 {'있음' if (model_dir(name) / 'config.json').exists() else '없음'}"
                    f" · {e['repo']} · {e['note']}")
    return '\n'.join(rows)


def setup(name):
    """전용 venv 만들기 · 패키지 설치 · 모델 받기. 여러 번 해도 안전(있는 것은 건너뜀)."""
    e = ENGINES.get(name)
    if not e:
        return f'{name}: 설치할 것 없음'
    py = env_python(e['env'])
    if not py.exists():
        py.parent.parent.parent.mkdir(parents=True, exist_ok=True)
        core.sh([core.base_python(), '-m', 'venv', py.parent.parent])
        core.sh([py, '-m', 'pip', 'install', '-q', *ENVS[e['env']]])
    d = model_dir(name)
    if not (d / 'config.json').exists():
        core.sh([py, '-I', '-c', 'import sys; from huggingface_hub import snapshot_download; snapshot_download(sys.argv[1], revision=sys.argv[3], local_dir=sys.argv[2])',
                 e['repo'], d, e['revision']])   # 커밋(revision)을 고정해 받는다: 주소의 최신 파일이 바뀌어도 그대로 따라 받지 않음
    return f'{name}: 준비됨 ({d})'


def pick(s, kind, dur, utts, how):
    """이 녹음을 long_engine 으로 다시 할지. 짧은 메모(혼자 말함)는 whisper 가 더 정확해서(짧은 조각 오류 13 vs 53) 그대로 둔다."""
    name = s.get('long_engine') or 'whisper'
    if not ENGINES.get(name) or how == 'channel' or dur < s.get('long_min_sec', 60):
        return None
    if ENGINES[name].get('os') and ENGINES[name]['os'] != sys.platform:     # 이 OS 에서 못 도는 엔진(윈도우의 VibeVoice): 기록 없이 whisper 로
        return None
    if kind not in ('call', 'meeting'):
        talk = {}
        for u in utts:
            talk[u['spk']] = talk.get(u['spk'], 0) + u['e'] - u['s']
        total = sum(talk.values()) or 1
        if len(talk) < 2 or sorted(talk.values())[-2] / total < 0.15:
            return None
    if not ready(name):
        core.log(f'long_engine {name} 준비 안 됨 → whisper 결과 사용 (python -m va engine-setup {name})')
        return None
    return name


def plan_chunks(dur, words, chunk_sec):
    """chunk_sec 안팎으로 자른다. 자르는 곳은 목표 지점 ±90초 안에서 말이 가장 길게 끊긴 곳(whisper 단어 시각)."""
    if dur <= chunk_sec * 1.15:
        return [(0.0, dur)]
    n = math.ceil(dur / chunk_sec); step = dur / n
    cuts = []
    for i in range(1, n):
        t = step * i; best = (0.0, t)
        for w0, w1 in zip(words, words[1:]):
            mid = (w0['e'] + w1['s']) / 2
            if abs(mid - t) <= 90 and w1['s'] - w0['e'] > best[0]:
                best = (w1['s'] - w0['e'], mid)
        cuts.append(round(best[1], 2))
    edges = [0.0, *cuts, dur]
    return list(zip(edges, edges[1:]))


TAG = re.compile(r'\[[^\]]{1,40}\]')   # [Silence] · [Noise] · [Unintelligible Speech] 같은 표시


# ── 말소리 없는 긴 구간은 long_engine 에 넣지 않는다 (2026-11-13 지휘자 전달, 사용자 결정) ──
# 11-13 87분 회의: 42~57분이 주변 소리 · 엘리베이터 안내뿐이었는데 엔진이 그 구간을 받아 적느라 시간을 쓰고 되풀이에도 빠졌다.
# 원본 녹음은 그대로 두고, 엔진에 넣는 소리에서만 그 구간을 뺀 뒤 결과 시각을 원래 녹음 기준으로 되돌린다.
# 보수적으로: 세 감지기(whisper 단어 · Silero VAD 낮은 기준 · pyannote 화자 구간) 중 하나라도 말이라고 하면 남긴다.
# 지난 긴 녹음 44건(1477분)으로 잰 것: 61.7분을 빼고, 엔진이 받아 적은 한국어 말 중 빠지는 것은 바닥 소음 크기의 '네.' 한 마디(11-09 13:11).
def heard(wav, segs, s):
    """whisper 단어 말고 나머지 말소리 근거: Silero VAD(long_skip_vad) 구간 + pyannote 화자 구간.
    건너뛰기를 껐거나 VAD 가 실패 · 빈 결과면 None → 아무것도 빼지 않는다."""
    if s.get('long_skip_sec', 60) <= 0:
        return None
    try:
        vad = core.vad_segments(wav, s.get('long_skip_vad', 0.2))
    except Exception as ex:
        core.log(f'말소리 감지(VAD) 실패 → 빼는 구간 없이: {str(ex)[:200]}')
        return None
    return vad + [(a, b) for a, b, *_ in segs] if vad else None


def quiet(dur, words, speech, s):
    """세 감지기 모두 말이 없다고 한 구간 중 long_skip_sec 초 이상(말소리 앞뒤 long_skip_pad 초는 남김) → [(시작, 끝)]."""
    least, pad = s.get('long_skip_sec', 60), s.get('long_skip_pad', 5.0)
    if speech is None or least <= 0:
        return []
    # whisper 단어 끝은 무음을 건너 늘어날 때가 있어(11-13: '예,' 2854~3458초) 시작 + 2초까지만 말로 본다
    ev = sorted([*speech, *((w['s'], min(w['e'], w['s'] + 2)) for w in words)])
    out, prev = [], 0.0
    for a, b in ev:
        if a - pad - prev >= least:
            out.append((round(prev, 2), round(a - pad, 2)))
        prev = max(prev, b + pad)
    if dur - prev >= least:
        out.append((round(prev, 2), round(dur, 2)))
    return out


def keep_spans(n, skip):
    """뺄 구간 → 남길 구간 [(원래 시작, 원래 끝, 줄인 소리에서의 시작)] 초. 표본 단위로 맞춘다."""
    spans, c, prev = [], 0, 0
    for a, b in [*skip, (n / core.SR, n / core.SR)]:
        i, j = int(a * core.SR), int(b * core.SR)
        if i > prev:
            spans.append((prev / core.SR, i / core.SR, c / core.SR)); c += i - prev
        prev = j
    return spans


ISLAND_MIN = 120   # 무음 사이 덩어리가 이보다 짧으면(지나가는 말 · 안내 방송) 다음 덩어리와 한 조각 묶음으로


def islands(spans):
    """엔진 조각을 나눌 묶음 [(줄인 소리 시작, 끝)]. 뺀 무음 구간은 늘 묶음 경계다: 긴 무음 앞뒤는 장소 · 대화가 바뀐 경우가 많은데
    한 조각에 이어 붙이면 엔진이 두 대화의 '상대방'을 같은 화자 번호로 붙였다(11-13 시험: 41분까지 CMO님 회의와 57분부터 다른 대화가
    한 조각에 들어가 미상 화자 231초가 CMO님으로). 조각 사이는 목소리 지문으로만 잇는다(link_speakers)."""
    groups = []
    for o0, o1, c in spans:
        if groups and groups[-1][1] - groups[-1][0] < ISLAND_MIN:
            groups[-1][1] = c + o1 - o0
        else:
            groups.append([c, c + o1 - o0])
    if len(groups) > 1 and groups[-1][1] - groups[-1][0] < ISLAND_MIN:
        last = groups.pop(); groups[-1][1] = last[1]
    return [tuple(g) for g in groups]


def to_comp(spans, t):
    """원래 녹음 시각 → 줄인 소리 시각. 뺀 구간 안이면 그다음 남긴 구간의 시작."""
    for o0, o1, c in spans:
        if t < o1:
            return c + max(0.0, t - o0)
    o0, o1, c = spans[-1]
    return c + o1 - o0


def to_orig(spans, c, end=False):
    """줄인 소리 시각 → 원래 녹음 시각. 이음매에 딱 걸리면 시작은 다음 구간 처음, 끝(end)은 앞 구간 끝으로."""
    for o0, o1, cs in spans:
        if c < cs + o1 - o0 or (end and c <= cs + o1 - o0):
            return round(o0 + max(0.0, c - cs), 2)
    return round(spans[-1][1], 2)


def link_speakers(x, segs, s):
    """조각마다 따로 붙은 화자 번호('조각:번호')를 목소리 지문으로 잇는다.
    다른 조각끼리는 chunk_link 이상이면 같은 사람, 같은 조각 안(엔진이 이미 나눈 것)은 더 엄격한 merge_same_voice 이상일 때만."""
    emb = core.embed_speakers(x, segs, s['emb_model'])
    talk = {}
    for a, b, k in segs:
        talk[k] = talk.get(k, 0) + b - a
    grp = {k: [emb[k][0] * talk[k], talk[k], {k.split(':')[0]}] for k in talk if k in emb}
    alias = {}
    while len(grp) > 1:
        ks = list(grp); best, pair = 0.0, None
        for i in range(len(ks)):
            vi = grp[ks[i]][0] / (np.linalg.norm(grp[ks[i]][0]) + 1e-9)
            for j in range(i + 1, len(ks)):
                vj = grp[ks[j]][0] / (np.linalg.norm(grp[ks[j]][0]) + 1e-9)
                thr = s.get('merge_same_voice', 0.85) if grp[ks[i]][2] & grp[ks[j]][2] else s.get('chunk_link', 0.75)
                margin = float(np.dot(vi, vj)) - thr
                if margin >= 0 and (pair is None or margin > best):
                    best, pair = margin, (ks[i], ks[j])
        if not pair:
            break
        a, b = pair if grp[pair[0]][1] >= grp[pair[1]][1] else pair[::-1]
        grp[a] = [grp[a][0] + grp[b][0], grp[a][1] + grp[b][1], grp[a][2] | grp[b][2]]; del grp[b]
        alias[b] = a

    def root(k):
        while k in alias:
            k = alias[k]
        return k
    return root


def run_long(name, x, words, s, work, prompt=None, chunk_sec=None, speech=None):
    """long_engine 으로 받아쓰기 + 화자 구분. 성공하면 (utts, segs, info), 실패하면 None (부른 쪽이 whisper 결과를 쓴다).
    speech = heard() 의 말소리 근거. 주면 말소리 없는 긴 구간(quiet)을 엔진에 넣지 않는다(None 이면 다 넣음: engine-try 비교용)."""
    e = ENGINES[name]; d = work / f'long-{name}'; d.mkdir(parents=True, exist_ok=True)
    for p in d.glob('c*.wav'):
        p.unlink()
    dur = len(x) / core.SR
    skip = quiet(dur, words, speech, s)
    spans = keep_spans(len(x), skip)
    if skip:
        y = np.concatenate([x[int(round(o0 * core.SR)):int(round(o1 * core.SR))] for o0, o1, _ in spans])
        cw = [dict(w, s=to_comp(spans, w['s']), e=to_comp(spans, w['e'])) for w in words]
        core.log(f"{name}: 말소리 없는 구간 {len(skip)}곳 {sum(b - a for a, b in skip):.0f}초는 넣지 않음 "
                 f"({', '.join(f'{core.fmt_ts(a)}~{core.fmt_ts(b)}' for a, b in skip)})")
    else:
        y, cw = x, words
    chunks = []
    plan = [(g0 + a, g0 + b) for g0, g1 in islands(spans)
            for a, b in plan_chunks(g1 - g0, [dict(w, s=w['s'] - g0, e=w['e'] - g0) for w in cw if g0 <= w['s'] < g1], chunk_sec or e['chunk_sec'])]
    for i, (a, b) in enumerate(plan):
        p = d / f'c{i}.wav'; core.write_wav(p, y[int(a * core.SR):int(b * core.SR)])
        chunks.append({'wav': str(p), 'offset': a, 'dur': round(b - a, 2)})
    job = {'engine': name, 'model': str(model_dir(name)), 'chunks': chunks, 'tok_per_sec': e['tok_per_sec'],
           'context': (prompt or '')[:600] if e.get('context') else '', 'out': str(d / 'out.json')}
    (d / 'job.json').write_text(json.dumps(job, ensure_ascii=False))
    (d / 'out.json').unlink(missing_ok=True)
    t0 = time.time(); limit = dur * 2 + 900
    with open(d / 'worker.log', 'w') as lf:
        p = subprocess.Popen([str(env_python(e['env'])), '-I', str(WORKER), str(d / 'job.json')], stdout=lf, stderr=lf)
        while p.poll() is None:
            if time.time() - t0 > limit:
                p.kill(); core.log(f'{name} 시간 초과({limit:.0f}초) → whisper 결과 사용'); return None
            core.heartbeat()
            time.sleep(5)
    if p.returncode or not (d / 'out.json').exists():
        tail = (d / 'worker.log').read_text(errors='replace')[-300:].replace('\n', ' ')
        core.log(f'{name} 실패(종료 {p.returncode}) → whisper 결과 사용: {tail}')
        return None
    out = json.loads((d / 'out.json').read_text())
    if skip:   # 일꾼 결과(줄인 소리 기준 시각) → 원래 녹음 기준. out.json 도 원래 시각으로 다시 써 둔다(뒤에 녹음과 맞춰 볼 때)
        for c in out['chunks']:
            for g in c['segments']:
                g['s'], g['e'] = to_orig(spans, g['s']), to_orig(spans, g['e'], end=True)
            c['gaps'] = [[to_orig(spans, a), to_orig(spans, b, end=True)] for a, b in c.get('gaps', [])]
        out['skipped'] = skip
        (d / 'out.json').write_text(json.dumps(out, ensure_ascii=False))
    res = assemble(out, x, words, s)
    if not res:
        core.log(f'{name} 결과에 말이 없음 → whisper 결과 사용'); return None
    utts, final, small = res
    info = {'engine': name, 'model': e['repo'], 'chunks': len(chunks), 'loops': sum(c.get('loops', 0) for c in out['chunks']),
            'gaps': [g for c in out['chunks'] for g in c.get('gaps', [])], 'sec': round(time.time() - t0, 1), 'load_sec': out.get('load_sec'),
            **({'small_unknown': small} if small else {}),
            **({'skipped': skip, 'skipped_sec': round(sum(b - a for a, b in skip), 1)} if skip else {})}
    return utts, final, info


def assemble(out, x, words, s):
    """일꾼 결과(out.json) → (utts, 최종 화자 구간, 미상으로 둔 조각 화자 수). 말이 없으면 None.
    화자 key 는 '조각:번호', 조각을 다시 돌린 뒷부분은 '조각.part:번호'(엔진이 번호를 새로 붙이므로 다른 조각처럼 다룬다)."""
    segs, texts = [], []
    for ci, c in enumerate(out['chunks']):
        for g in c['segments']:
            t = ' '.join(TAG.sub(' ', str(g.get('t') or '')).split())
            t = re.sub(r'(?<=[가-힣a-z])([.?!])(?=[가-힣A-Za-z])', r'\1 ', t)   # "제목.그 뉴스" → "제목. 그 뉴스"
            if t and g.get('spk') is not None and g['e'] > g['s']:
                part = g.get('part') or 0
                segs.append((g['s'], g['e'], f"{ci}.{part}:{g['spk']}" if part else f"{ci}:{g['spk']}")); texts.append(t)
    if not segs:
        return None
    root = link_speakers(x, segs, s)
    final_of, small = settle_small(x, segs, root, s)
    utts = [{'s': round(a, 2), 'e': round(b, 2), 'spk': final_of(root(k)), 't': t, 'p': None} for (a, b, k), t in zip(segs, texts)]
    gaps = [g for c in out['chunks'] for g in c.get('gaps', [])]
    for a, b in gaps:   # 엔진이 끝내 못 한 구간은 whisper 단어로 메우고 화자는 '?'
        ws = [dict(w, spk=None) for w in words if a <= w['s'] < b]
        utts += [dict(u, spk=None) for u in core.utterances(ws, s['utt_gap'])]
    utts.sort(key=lambda u: u['s'])
    core.mark_suspect(utts)
    core.relabel(utts, None)
    final = [(u['s'], u['e'], u['spk']) for u in utts if u['spk'] != '?']
    return utts, final, small


def settle_small(x, segs, root, s):
    """조각 사이를 이은 뒤에도 말한 시간이 몇 초뿐인 화자를 정리한다(11-10: 긴 회의에서 몇 초뿐인 조각 화자가 여럿 남았고, 다른 화자와 목소리가 닮지 않아 억지로 붙이면 섞였다).
    목소리가 큰 화자와 chunk_link 이상 같으면 그 화자로 합치고, 아니면 '?'(미상)로 둔다. 억지로 다른 사람 말로 붙이지 않는다.
    기준: 전체 말한 시간의 absorb_frac(최소 absorb_sec 초), 많아도 long_small_sec 초. 짧은 회의일수록 기준이 낮다.
    반환: (묶음 → 최종 묶음 또는 None, 미상으로 둔 화자 수)."""
    talk = {}
    for a, b, k in segs:
        r = root(k); talk[r] = talk.get(r, 0) + b - a
    floor = min(s.get('long_small_sec', 10), max(s.get('absorb_sec', 3.0), s.get('absorb_frac', 0.015) * sum(talk.values())))
    small = {r for r, v in talk.items() if v < floor}
    main = [r for r in talk if r not in small]
    if not small or not main:
        return (lambda r: r), 0
    emb = core.embed_speakers(x, [(a, b, root(k)) for a, b, k in segs], s['emb_model'], min_seg=0.3)
    to = {}
    for r in small:
        sims = [(float(np.dot(emb[r][0], emb[m][0])), m) for m in main if r in emb and m in emb]
        sim, m = max(sims) if sims else (0.0, None)
        to[r] = m if sim >= s.get('chunk_link', 0.75) else None
    return (lambda r: to[r] if r in small else r), sum(1 for v in to.values() if v is None)


def try_engine(name, work, start=0.0, length=None):
    """실제 녹음(작업 폴더의 mono.wav · analysis.json)으로 엔진 시험. 결과는 state/bench/<엔진>-<폴더>-<시작>-<길이>.json
    ({utts}, tools/va/bench 의 diar_judge · long_judge 와 같은 모양)."""
    s = core.settings(); work = Path(work)
    x = core.read_wav(work / 'mono.wav')
    a = json.loads((work / 'analysis.json').read_text())
    end = len(x) / core.SR if length is None else min(len(x) / core.SR, start + length)
    x = x[int(start * core.SR):int(end * core.SR)]
    words = [dict(w, s=w['s'] - start, e=w['e'] - start) for w in a['words'] if start <= w['s'] < end]
    out = core.STATE / 'bench'; tmp = out / f'tmp-{name}'
    res = run_long(name, x, words, s, tmp)
    if not res:
        raise SystemExit(f'{name} 실패 (로그: {tmp}/long-{name}/worker.log)')
    utts, _, info = res
    tag = f"{work.name[:15]}-{int(start)}-{int(end - start)}"
    p = out / f'{name}-{tag}.json'
    p.write_text(json.dumps({'info': info, 'utts': utts}, ensure_ascii=False, indent=1))
    return p, info
