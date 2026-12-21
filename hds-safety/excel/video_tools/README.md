# 사용법 영상 만드는 도구

`영상/` 폴더의 두 영상(사업장용·본사용)을 만든 스크립트입니다. 작업 폴더 경로가 스크립트 안에 들어 있으니 다시 쓰려면 경로를 고쳐서 씁니다.

1. `make_shots.py` — 양식에 견본 값을 채우고 LibreOffice 로 화면을 뽑는다. 표시할 칸에 임시 색을 칠해 위치를 찾는다(`vkit.py`).
2. `compose.mjs site|hq` — 장면(화면 + 빨간 테두리 + 자막)을 1920×1080 그림으로 만든다. 자막 문구와 장면 순서는 이 파일 안 `SITE`, `HQ`.
3. `build_video.py site|hq <출력.mp4>` — ffmpeg 로 장면을 이어 붙인다(장면 사이 0.45초 겹침, H.264).
4. `narrate.py site|hq <출력.mp4>` — 장면별 해설을 한국어 음성(edge-tts, ko-KR-SunHiNeural)으로 녹음하고, 장면 길이를 해설에 맞춰 소리가 들어간 영상을 만든다. 해설 원고는 이 파일 안 `NARR`. 음성 합성에 speech.platform.bing.com 접속이 필요하다.
