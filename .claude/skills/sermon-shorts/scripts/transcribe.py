#!/usr/bin/env python3
"""설교 전체를 한국어로 받아쓰기 (Whisper medium, CPU)

사용법:
  HF_HUB_DISABLE_XET=1 python3 transcribe.py sermon.mp4 transcript.txt transcript.json

- transcript.txt : [mm:ss.ss-mm:ss.ss] 문장  (구간 고르기용, 진행 중에도 한 줄씩 기록)
- transcript.json: 단어 단위 타임스탬프 (make_short.py --transcript 로 재사용)
- 40분 설교 기준 4코어 CPU에서 대략 30~40분 소요. 백그라운드 실행 권장.
"""
import json, sys
from faster_whisper import WhisperModel

src, txt, js = sys.argv[1:4]
model = WhisperModel("medium", device="cpu", compute_type="int8", cpu_threads=4)
segs, info = model.transcribe(src, language="ko", vad_filter=True, word_timestamps=True)
out = []
with open(txt, "w", encoding="utf-8") as f:
    for s in segs:
        f.write(f"[{int(s.start // 60):02}:{s.start % 60:05.2f}-{int(s.end // 60):02}:{s.end % 60:05.2f}] {s.text.strip()}\n")
        f.flush()
        out.append({"start": s.start, "end": s.end, "text": s.text.strip(),
                    "words": [[w.start, w.end, w.word] for w in (s.words or [])]})
json.dump(out, open(js, "w", encoding="utf-8"), ensure_ascii=False)
print("DONE")
