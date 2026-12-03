#!/usr/bin/env python3
"""설교 영상 -> 1분 세로 쇼츠 (강남중앙침례교회 쇼츠 레이아웃 참고)

레이아웃 (1080x1920)
  - 배경: 짙은 남색 + 푸른 빛줄기 그래픽
  - 상단: 흰색 굵은 2줄 제목 (그림자)
  - 중앙: 설교자 클로즈업 (원본을 확대·크롭)
  - 자막: 남색 박스 위 흰색 굵은 글씨, 영상 하단부
  - 하단: 교회 로고 + 교회 이름

사용법:
  python3 make_short.py 원본.mp4 --start 12:30 --end 13:30 -o short.mp4 \
      --title "새 계명|요한복음 13:34-35" \
      [--transcript transcript.json] [--srt 수정자막.srt]
      [--logo 로고.svg|png] [--zoom 1.35] [--xoff 0] [--yoff -0.12]
  제목 줄바꿈은 | 로 구분.
"""
import argparse, math, os, random, re, subprocess, tempfile
from PIL import Image, ImageDraw, ImageFilter, ImageFont

W, H = 1080, 1920
VID_Y, VID_H = 500, 1180          # 중앙 영상 영역
BOLD = "/usr/share/fonts/opentype/noto/NotoSansCJK-Bold.ttc"
KR = 1                            # ttc 안의 한국어(KR) 인덱스
NAVY = (14, 30, 84)


def font(size):
    return ImageFont.truetype(BOLD, size, index=KR)


def ts(s):
    sec = 0.0
    for p in s.split(":"):
        sec = sec * 60 + float(p)
    return sec


def srt_time(t):
    ms = int(round(t * 1000)); h, ms = divmod(ms, 3600000); m, ms = divmod(ms, 60000); s, ms = divmod(ms, 1000)
    return f"{h:02}:{m:02}:{s:02},{ms:03}"


# ---------- 배경/제목/로고 레이어 ----------
def make_background(path, seed=7):
    random.seed(seed)
    img = Image.new("RGB", (W, H))
    d = ImageDraw.Draw(img)
    for y in range(H):  # 위아래로 짙어지는 남색 그라데이션
        k = abs(y - H / 2) / (H / 2)
        c = tuple(int(a * (1 - 0.45 * k)) for a in (22, 44, 120))
        d.line([(0, y), (W, y)], fill=c)
    glow = Image.new("RGB", (W, H))
    g = ImageDraw.Draw(glow)
    for band_y in (250, 1790):     # 상·하단 밴드에 빛줄기 곡선
        for i in range(6):
            amp, ph, off = random.uniform(40, 140), random.uniform(0, 6.28), random.uniform(-120, 120)
            pts = [(x, band_y + off + amp * math.sin(x / random.uniform(180, 320) + ph)) for x in range(-20, W + 20, 8)]
            g.line(pts, fill=(70, 130, 255), width=random.choice([2, 3, 4]))
    glow = glow.filter(ImageFilter.GaussianBlur(3))
    img = Image.blend(img, Image.composite(glow, img, glow.convert("L")), 0.8)
    img.save(path)


def make_overlay(path, title_lines, church, logo):
    ov = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    d = ImageDraw.Draw(ov)
    size = 118 if max(len(l) for l in title_lines) <= 8 else 100
    f = font(size)
    line_h = int(size * 1.28)
    y0 = (VID_Y - line_h * len(title_lines)) // 2 + 10
    shadow = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    sd = ImageDraw.Draw(shadow)
    for i, line in enumerate(title_lines):
        tw = d.textlength(line, font=f)
        x, y = (W - tw) / 2, y0 + i * line_h
        sd.text((x + 6, y + 8), line, font=f, fill=(0, 0, 0, 200))
        d.text((x, y), line, font=f, fill="white")
    ov = Image.alpha_composite(shadow.filter(ImageFilter.GaussianBlur(6)), ov)
    d = ImageDraw.Draw(ov)
    # 하단 교회 로고 + 이름
    fy = VID_Y + VID_H + (H - VID_Y - VID_H) // 2
    cf = font(52)
    tw = d.textlength(church, font=cf) if church else 0
    lw = 0
    if logo:
        if logo.lower().endswith(".svg"):
            import cairosvg, io
            logo = io.BytesIO(cairosvg.svg2png(url=logo, output_height=600))
        lg = Image.open(logo).convert("RGBA")
        lg = lg.crop(lg.getbbox())
        lg.thumbnail((400, 150 if not church else 110))
        lw = lg.width + (24 if church else 0)
    x = (W - tw - lw) / 2
    if logo:
        ov.alpha_composite(lg, (int(x), int(fy - lg.height / 2)))
    if church:
        d.text((x + lw, fy), church, font=cf, fill="white", anchor="lm")
    ov.save(path)


# ---------- 자막 ----------
def write_srt(words, srt, max_chars=11):
    """words: [(start, end, word)] -> 쇼츠용 짧은 자막 줄로 묶어 SRT 저장"""
    lines, cur, start, end = [], "", None, 0.0
    for ws, we, word in words:
        word = word.strip()
        if not word:
            continue
        if start is None:
            start = ws
        if cur and len(cur) + len(word) + 1 > max_chars:
            lines.append((start, end, cur)); cur, start = word, ws
        else:
            cur = (cur + " " + word).strip()
        end = we
    if cur:
        lines.append((start, end, cur))
    with open(srt, "w", encoding="utf-8") as fp:
        for i, (a, b, t) in enumerate(lines, 1):
            fp.write(f"{i}\n{srt_time(a)} --> {srt_time(b)}\n{t}\n\n")
    return len(lines)


def words_from_whisper(audio, model_size):
    from faster_whisper import WhisperModel
    model = WhisperModel(model_size, device="cpu", compute_type="int8")
    segs, _ = model.transcribe(audio, language="ko", word_timestamps=True, vad_filter=True)
    return [(w.start, w.end, w.word) for seg in segs for w in (seg.words or [])]


def words_from_transcript(path, st, en):
    """transcribe.py 가 만든 설교 전체 transcript.json 에서 구간만 잘라 0초 기준으로 맞춤"""
    import json
    out = []
    for seg in json.load(open(path, encoding="utf-8")):
        for ws, we, word in seg.get("words", []):
            if ws >= st and we <= en:
                out.append((ws - st, we - st, word))
    return out


def srt_to_ass(srt, ass):
    def at(t):  # 00:00:01,500 -> 0:00:01.50
        h, m, rest = t.split(":"); s, ms = rest.split(",")
        return f"{int(h)}:{m}:{s}.{ms[:2]}"
    blocks = re.split(r"\n\s*\n", open(srt, encoding="utf-8").read().strip())
    navy = "&H10{:02X}{:02X}{:02X}".format(NAVY[2] + 30, NAVY[1] + 10, NAVY[0] + 10)  # AABBGGRR
    hdr = f"""[Script Info]
ScriptType: v4.00+
PlayResX: {W}
PlayResY: {H}

[V4+ Styles]
Format: Name, Fontname, Fontsize, PrimaryColour, SecondaryColour, OutlineColour, BackColour, Bold, Italic, Underline, StrikeOut, ScaleX, ScaleY, Spacing, Angle, BorderStyle, Outline, Shadow, Alignment, MarginL, MarginR, MarginV, Encoding
Style: Sub,Noto Sans CJK KR,104,&H00FFFFFF,&H00FFFFFF,{navy},{navy},-1,0,0,0,100,100,0,0,3,26,0,2,60,60,{H - (VID_Y + VID_H) + 150},1

[Events]
Format: Layer, Start, End, Style, Name, MarginL, MarginR, MarginV, Effect, Text
"""
    with open(ass, "w", encoding="utf-8") as fp:
        fp.write(hdr)
        for b in blocks:
            ls = b.strip().splitlines()
            if len(ls) < 3:
                continue
            a, z = [x.strip() for x in ls[1].split("-->")]
            fp.write(f"Dialogue: 0,{at(a)},{at(z)},Sub,,0,0,0,,{' '.join(ls[2:])}\n")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("src")
    ap.add_argument("--start", required=True); ap.add_argument("--end", required=True)
    ap.add_argument("-o", "--out", default="short.mp4")
    ap.add_argument("--title", default="", help="줄바꿈은 |")
    ap.add_argument("--church", default="", help="로고 옆에 글자도 넣을 때")
    ap.add_argument("--logo", default=os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "assets", "myungmoon-logo.svg"))
    ap.add_argument("--zoom", type=float, default=1.35, help="설교자 확대 배율")
    ap.add_argument("--xoff", type=float, default=0.0, help="좌우 위치 보정(-0.5~0.5)")
    ap.add_argument("--yoff", type=float, default=-0.12, help="상하 위치 보정")
    ap.add_argument("--model", default="medium")
    ap.add_argument("--srt", help="수정한 자막 파일로 다시 렌더")
    ap.add_argument("--transcript", help="transcribe.py 결과 json (있으면 Whisper 재실행 생략)")
    a = ap.parse_args()

    tmp = tempfile.mkdtemp()
    clip = os.path.join(tmp, "clip.mp4")
    subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-ss", str(ts(a.start)), "-to", str(ts(a.end)),
                    "-i", a.src, "-c:v", "libx264", "-c:a", "aac", clip], check=True)

    srt = a.srt or os.path.splitext(a.out)[0] + ".srt"
    if not a.srt:
        words = (words_from_transcript(a.transcript, ts(a.start), ts(a.end)) if a.transcript
                 else words_from_whisper(clip, a.model))
        print(f"자막 {write_srt(words, srt)}줄 생성: {srt}  (수정 후 --srt 로 재렌더)")
    ass = os.path.join(tmp, "sub.ass"); srt_to_ass(srt, ass)
    bg = os.path.join(tmp, "bg.png"); make_background(bg)
    ov = os.path.join(tmp, "ov.png")
    make_overlay(ov, [l for l in a.title.split("|") if l] or [" "], a.church, a.logo)

    ar = W / VID_H
    crop = (f"crop=w='min(iw,ih/{a.zoom}*{ar})':h='ih/{a.zoom}':"
            f"x='max(0,min(iw-ow,(iw-ow)/2+{a.xoff}*iw))':y='max(0,min(ih-oh,(ih-oh)/2+{a.yoff}*ih))'")
    fc = (f"[1:v]{crop},scale={W}:{VID_H}[v];"
          f"[0:v][v]overlay=0:{VID_Y}[b];[b][2:v]overlay=0:0,ass='{ass}'[out]")
    subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-loop", "1", "-i", bg, "-i", clip, "-i", ov,
                    "-filter_complex", fc, "-map", "[out]", "-map", "1:a?", "-shortest",
                    "-c:v", "libx264", "-preset", "medium", "-crf", "20", "-r", "30", "-pix_fmt", "yuv420p",
                    "-c:a", "aac", "-b:a", "160k", "-movflags", "+faststart", a.out], check=True)
    print("완료:", a.out)


if __name__ == "__main__":
    main()
