"""엔진 일꾼: 엔진 전용 venv 에서 따로 돈다(처리 본체 venv 의 패키지와 섞이지 않게). 판단 없음.
  <엔진 venv>/bin/python -I engine_worker.py <job.json>
job: {engine, model, chunks: [{wav, offset, dur}], context, tok_per_sec, out}
out: {load_sec, chunks: [{segments: [{s, e, spk, t, part}] (녹음 전체 기준 초, part = 그 조각을 몇 번째로 돌린 것인지), loops, gaps: [[시작, 끝]], sec}]}

새 엔진은 ADAPTERS 에 함수 하나: load(모델 폴더) → run(소리 float32 16kHz, context, max_tokens, rp) → (segments, looped).
segments 는 받은 소리 기준 초, spk 는 그 조각 안에서의 화자 번호(말 아닌 표시는 None). looped = 되풀이를 감지해 멈췄는지.
되풀이 · 중간에 멈춤은 여기서 공통으로 처리한다: 멀쩡한 앞부분은 살리고 남은 뒷부분만 다시(반복 억제를 조금 올려서).
"""
import json, re, sys, time, wave

import numpy as np

SR = 16000
LOOP = re.compile(r'(\S.{0,15}?)(?:[\s,.!?]*\1){11,}[\s,.!?]*$', re.S)   # 같은 말 12번 이상 연달아 (예: "그 그 그 …", "네. 네. 네. …")
OBJ = re.compile(r'\{[^{}]*\}')


def read_wav(path):
    with wave.open(str(path)) as w:
        x = np.frombuffer(w.readframes(w.getnframes()), dtype=np.int16).astype(np.float32) / 32768
        return x.reshape(-1, w.getnchannels()).mean(axis=1) if w.getnchannels() > 1 else x


def vibevoice(model):
    from mlx_audio.stt import load
    m = load(model)
    orig = m.stream_generate
    state = {}

    def watched(*a, **k):   # 토큰을 흘려보내며 되풀이를 보면 바로 멈춘다(61분 시험에서 되풀이로 50분을 버림)
        toks = []
        for tok, lp in orig(*a, **k):
            toks.append(int(tok))
            yield tok, lp
            if len(toks) % 32 == 0 and LOOP.search(m.tokenizer.decode(toks[-200:], skip_special_tokens=True)):
                state['looped'] = True
                return
    m.stream_generate = watched

    def run(audio, context, max_tokens, rp):
        state.clear()
        r = m.generate(audio, sampling_rate=SR, context=context or None, max_tokens=max_tokens,
                       repetition_penalty=rp, repetition_context_size=100)
        segs = []
        for o in OBJ.findall(r.text):   # 끝이 잘린 출력에서도 온전한 항목만 건진다
            try:
                g = json.loads(o)
            except ValueError:
                continue
            s, e = g.get('Start', g.get('Start time')), g.get('End', g.get('End time'))
            if s is None or e is None:
                continue
            segs.append({'s': float(s), 'e': float(e), 'spk': g.get('Speaker', g.get('Speaker ID')), 't': str(g.get('Content', ''))})
        looped = bool(state.get('looped'))
        if looped and segs:
            segs.pop()   # 되풀이가 들어간 마지막 항목은 버린다
        return segs, looped
    return run


ADAPTERS = {'vibevoice': vibevoice}


def do_chunk(run, audio, offset, context, tps):
    dur = len(audio) / SR; start = 0.0; out, gaps, loops, tries = [], [], 0, 0
    while dur - start > 20:
        rp = 1.0 if tries == 0 else 1.05
        segs, looped = run(audio[int(start * SR):], context, int((dur - start) * tps) + 512, rp)
        segs = [g for g in segs if g['s'] < dur - start + 5]
        # part: 몇 번째로 돌린 것인지. 다시 돌리면 엔진이 화자 번호를 0부터 새로 붙인다(11-11: 앞 번호와 같은 사람으로 이어 붙여 섞였다)
        out += [dict(g, s=round(g['s'] + start + offset, 2), e=round(min(g['e'] + start, dur) + offset, 2), part=tries) for g in segs]
        last = start + max((g['e'] for g in segs), default=0.0)
        loops += looped; tries += 1
        if not looped and dur - last < 30:
            break                       # 끝까지 다 함
        if last <= start + 5 or tries >= 3:
            gaps.append([round(start + offset, 2), round(dur + offset, 2)])   # 더 나아가지 못함 → 부른 쪽이 whisper 로 메움
            break
        print(f'  {"되풀이" if looped else "중간에 멈춤"} {last + offset:.0f}초 → 뒤 {dur - last:.0f}초 다시', flush=True)
        start = last
    return {'segments': out, 'loops': loops, 'gaps': gaps}


def main():
    job = json.loads(open(sys.argv[1]).read())
    t0 = time.time(); run = ADAPTERS[job['engine']](job['model']); load_sec = round(time.time() - t0, 1)
    print(f"{job['engine']} 불러오기 {load_sec}초, 조각 {len(job['chunks'])}개", flush=True)
    res = []
    for c in job['chunks']:
        t1 = time.time()
        r = do_chunk(run, read_wav(c['wav']), c['offset'], job.get('context'), job['tok_per_sec'])
        r['sec'] = round(time.time() - t1, 1); res.append(r)
        print(f"  조각 {c['offset']:.0f}초~ {c['dur']:.0f}초: 구간 {len(r['segments'])}, 되풀이 {r['loops']}, 못 한 구간 {r['gaps']}, {r['sec']}초", flush=True)
    with open(job['out'], 'w') as f:
        json.dump({'load_sec': load_sec, 'chunks': res}, f, ensure_ascii=False)


if __name__ == '__main__':
    main()
