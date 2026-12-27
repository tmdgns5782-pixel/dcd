# 사용법 영상 만드는 도구

`배포/` 폴더의 영상 세 개를 만든 스크립트입니다. 작업 폴더 경로가 스크립트 안에 들어 있으니 다시 쓰려면 경로를 고쳐서 씁니다.

0. `scenes.json` — 장면 순서, 자막(`cap`), 해설(`say`). 문구를 바꿀 때는 이 파일만 고칩니다. `site` 사업장용, `day` 매일 한 장, `hq` 본사용.
1. `make_shots.py` — 양식에 견본 값을 채우고 LibreOffice 로 화면을 뽑는다. 표시할 칸에 임시 색을 칠해 위치를 찾는다(`vkit.py`).
2. `viewer_shots.mjs` — 대시보드 화면을 견본 자료로 띄워 그림을 뽑는다.
3. `compose.mjs site|day|hq` — 장면(화면 + 빨간 테두리 + 자막)을 1920×1080 그림으로 만든다.
4. `narrate.py site|day|hq <출력.mp4>` — 해설을 한국어 음성(edge-tts, ko-KR-SunHiNeural)으로 녹음하고 장면 길이를 맞춰 영상을 만든다. speech.platform.bing.com 접속이 필요하다.
