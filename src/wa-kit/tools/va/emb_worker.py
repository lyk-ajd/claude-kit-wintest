"""흐름 임베딩 일꾼: 전용 venv(VA_HOME/engines/st)에서 따로 돈다(처리 본체 venv 에 torch 를 넣지 않게). 판단 없음.
  <venv>/bin/python -I emb_worker.py <job.json>
job: {model: 모델 폴더, texts: [문장], out: 결과 .npy}  →  out: 문장마다 단위 벡터(float32)
"""
import json
import sys

import numpy as np
import torch
from sentence_transformers import SentenceTransformer

job = json.loads(open(sys.argv[1], encoding='utf-8').read())
dev = 'mps' if torch.backends.mps.is_available() else 'cpu'
model = SentenceTransformer(job['model'], device=dev)
V = model.encode(job['texts'], normalize_embeddings=True, batch_size=32, show_progress_bar=False)
np.save(job['out'], np.asarray(V, dtype=np.float32))
