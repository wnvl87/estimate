---
name: sermon-shorts
description: 명문교회(이대식 담임목사) 설교 영상을 1분 세로 유튜브 쇼츠로 만든다. 구글 드라이브의 설교 mp4를 받아 Whisper로 한국어 자막을 만들고, 쇼츠로 쓸 구간과 제목을 추천한 뒤, 남색 배경·상단 본문 제목·설교자 클로즈업·남색 박스 자막·명문교회 로고 레이아웃으로 렌더링한다. "설교 쇼츠", "쇼츠 만들어줘", "설교 영상 잘라줘", "주일예배 쇼츠" 요청 시 사용.
---

# 설교 쇼츠 (명문교회)

설교 원본 → 1080×1920, 약 60초 쇼츠. 레이아웃은 강남중앙침례교회 쇼츠를 참고했다.

```
┌──────────────────────┐
│  상단: 본문/설교 제목  │  흰색 굵은 2줄 + 그림자 (예: "새 계명" / "요한복음 13:34-35")
├──────────────────────┤
│                      │
│   설교자 클로즈업      │  원본 1.55배 확대 (yoff 0.02)
│                      │
│  [ 남색 박스 자막 ]    │  처음부터 끝까지 계속 나오는 말 자막, 한 줄 최대 11자
├──────────────────────┤
│   명문교회 로고        │  assets/myungmoon-logo.svg (흰색)
└──────────────────────┘
```

## 준비 (세션마다 한 번)

환경 설치 스크립트가 있으면 이미 되어 있다. 없으면:

```bash
apt-get install -y -q fonts-noto-cjk
pip install -q faster-whisper "av==15.1.0" cairosvg
```

- `av`는 15.1.0으로 고정한다. 19.x는 faster-whisper 1.2.1과 맞지 않아 `metadata_errors` 오류가 난다.
- Whisper 모델은 Hugging Face에서 받는다. 허용 호스트는 `huggingface.co`, `us.aws.cdn.hf.co`이고, 실행할 때 `HF_HUB_DISABLE_XET=1`을 붙인다.

## 작업 순서

1. **원본 받기**
   - 사용자가 구글 드라이브에 mp4를 올리면 Google Drive 커넥터 `search_files`(`mimeType contains 'video/'`, 최근순)로 파일 ID를 찾는다.
   - 커넥터 download는 큰 영상을 못 받는다. 사용자에게 파일을 **"링크가 있는 모든 사용자(뷰어)"** 로 잠깐 공유해 달라고 한 뒤 아래 명령으로 받는다.
     ```bash
     curl -sSL -o sermon.mp4 "https://drive.usercontent.google.com/download?id=<ID>&export=download&confirm=t"
     ```
     허용 호스트는 `drive.usercontent.google.com`, `drive.google.com`이다. HTML(Sign-in)이 받아지면 아직 공유가 안 된 것이다.
   - 다 받으면 공유를 다시 "제한됨"으로 돌려도 된다고 알려 준다.
   - 유튜브에서 직접 받는 것은 이 환경에서 막혀 있다 (googlevideo 호스트).

2. **구간 고르기용 빠른 초안** (백그라운드, 컷 먼저 → 자막 나중)
   ```bash
   HF_HUB_DISABLE_XET=1 nohup python3 scripts/transcribe.py sermon.mp4 draft.txt draft.json small > draft.log 2>&1 &
   ```
   - small 모델로 설교 전체를 빠르게 받아쓴다. 내용 파악과 구간 선택용이며, 끝나면 로그에 `DONE`이 찍힌다.
   - 사용자가 구간을 이미 정했으면 이 단계를 건너뛴다.
   - medium으로 설교 전체를 돌리지 않는다 (약 1시간 소요).

3. **구간과 제목 추천**: `draft.txt`를 읽고 55~65초 구간 2~3개를 고른다.
   - 기준: 한 가지 메시지로 완결되는 구간, 첫 3초 안에 질문이나 강한 문장, 예화나 결론부. 인사·광고·기도 부분은 제외한다.
   - 상단 제목: 기본은 **설교(본문) 제목 + 성경 구절**이다. 사용자가 원하면 구간의 결론 한 문장을 단정형 2줄로 쓴다 (예: "기도하는 사람은 / 망하지 않습니다").
   - 유튜브 제목은 `질문/핵심 한 줄 | 명문교회 이대식 목사 설교 #shorts`
   - 해시태그는 `#명문교회 #이대식목사 #설교 #설교쇼츠 #shorts`

4. **렌더링**
   ```bash
   python3 scripts/make_short.py sermon.mp4 --start 25:10 --end 26:08 -o short1.mp4 \
       --title "새 계명|요한복음 13:34-35"
   ```
   - `--transcript` 없이 실행하면 고른 1분 구간만 medium 모델로 정확하게 받아쓴다 (1~2분 소요).
   - 자막 오탈자는 생성된 `short1.srt`를 고친 뒤 `--srt short1.srt`로 다시 렌더링한다.
   - 확인용으로 중간 프레임 하나를 뽑아 직접 본다. 구도가 어긋나면 `--zoom`, `--xoff`, `--yoff`로 맞춘다.
     ```bash
     ffmpeg -ss 20 -i short1.mp4 -frames:v 1 check.png
     ```

5. **전달**: 결과 mp4와 프레임 캡처를 SendUserFile로 보내고, 유튜브 제목, 설명란, 해시태그를 같이 준다.

## 참고
- 명문교회 촬영 구도: 강대상 뒤 설교자가 화면 중앙, 상반신. 녹색 계열 배경에 "일어나라 빛을 발하라" 레터링이 있다.
- 화면 영역(px): 상단 제목 0~500, 영상 500~1680, 하단 로고 1680~1920.

## Claude 사용량 아끼기: GitHub Actions로 실행
무거운 작업(다운로드, 받아쓰기, 렌더링)은 `.github/workflows/sermon-shorts.yml`이 GitHub 서버에서 처리한다. Claude는 구간과 제목 고르기에만 쓴다.

1. GitHub → Actions → **Sermon Shorts (설교 쇼츠)** → Run workflow
   - `mode=draft`, `drive=드라이브 링크` 로 실행한다.
   - 결과 zip의 `draft.txt`를 Claude에 붙여 넣고 "쇼츠 구간 추천해줘"라고 요청한다.
2. 같은 화면에서 `mode=short`, `start`, `end`, `title`을 넣고 실행한다.
   - 결과 zip에 `short.mp4`, `short.srt`, `check.png`가 들어 있다.
- workflow_dispatch 버튼은 이 파일이 **기본 브랜치(main)** 에 있어야 나타난다.
