"""받아쓰기 · 화자 구분 속도 재기(이 PC 의 CPU). 본보기 녹음을 이어 붙여 몇 분짜리로 만든다.
  python -X utf8 -I test\\speed.py <작업 폴더> <본보기 m4a> <분> <모델 파일 …>      모델마다 한 줄 JSON, 끝에 화자 구분 한 줄
VA_HOME 이 설치 폴더여야 한다."""
import json, os, re, subprocess, sys, time
from pathlib import Path

sys.path.insert(0, str(Path(os.environ.get('VA_TEST_ROOT') or Path(__file__).resolve().parents[1]) / 'tools'))
import va_win                        # noqa: E402
va_win.setup_env(); va_win.stdio_utf8()
import numpy as np                   # noqa: E402
from va import core                  # noqa: E402

work, sample, minutes = Path(sys.argv[1]), sys.argv[2], float(sys.argv[3])
work.mkdir(parents=True, exist_ok=True)
one = core.read_wav(core.to_wav(sample, work / 'one.wav'))
n = max(1, round(minutes * 60 * core.SR / len(one)))
x = np.tile(one, n); core.write_wav(work / 'long.wav', x)
sec = len(x) / core.SR
s = core.settings()
for m in sys.argv[4:]:
    name, _, th = m.partition('@')       # 모델@스레드
    th = int(th or s['whisper_threads'])
    t = time.time()      # core.transcribe 와 같은 인자에서 -np 만 빼 걸린 시간 줄을 받는다
    r = subprocess.run([core.tool('whisper-cli'), '-m', core.native(core.MODELS / name), '-f', core.native(work / 'long.wav'), '-l', 'ko', '-t', str(th), '-ml', '1', '-sow',
                        '-ojf', '-of', core.native(work / f'stt-{name}-{th}'), '--vad', '-vm', core.native(core.MODELS / 'ggml-silero-v5.1.2.bin'), '-vt', str(s['vad_threshold'])],
                       capture_output=True, text=True, encoding='utf-8', errors='replace', check=True)
    el = time.time() - t
    ms = {k: float(v) for k, v in re.findall(r'(load|encode|total) time =\s*([\d.]+) ms', r.stderr)}
    runs = int((re.search(r'encode time =.*?/\s*(\d+) runs', r.stderr) or [0, 1])[1])
    per = (el * 1000 - ms.get('load', 0)) / runs / 1000        # 30초 묶음 하나에 걸린 시간(불러오기 뺌)
    print(json.dumps({'what': 'stt', 'model': name, 'threads': th, 'audio': round(sec), 'sec': round(el, 1), 'windows': runs, 'per_window': round(per, 1),
                      'hour_min': round(per * 120 / 60, 1), 'words': len(core.parse_whisper(work / f'stt-{name}-{th}.json'))}), flush=True)
t = time.time(); segs = core.diarize(x, s); el = time.time() - t
print(json.dumps({'what': 'diar', 'audio': round(sec), 'sec': round(el, 1), 'hour_min': round(3600 * el / sec / 60, 1), 'segs': len(segs), 'cpu': os.cpu_count()}), flush=True)
