"""장면별 해설 녹음(edge-tts) → 장면 길이를 해설에 맞추고 소리를 넣어 영상을 만든다.
사용: python3 narrate.py site|hq <출력.mp4>
"""
import hashlib
import json
import os
import subprocess
import sys
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

V = Path('/tmp/claude-0/s/903079325239/scratchpad/video2')
VOICE = 'ko-KR-SunHiNeural'
LEAD, TAIL, X = 0.3, 0.55, 0.4

NARR = {
    'site': [
        '안전장부 쓰는 법, 일 분만 보시면 됩니다.',
        '한 달에 이 파일 하나만 쓰고, 이 파일 하나만 보냅니다.',
        '맨 앞 메뉴에 코드와 사업장명, 이번 달, 작성자를 적습니다. 한 번만 적으면 됩니다.',
        '양식 이름을 누르면 그 탭으로 갑니다. 오른쪽에는 이번 달 쓸 차례가 나옵니다.',
        '일일점검은 날마다 그날 칸에 동그라미, 세모, 엑스를 고릅니다.',
        '세모나 엑스가 나오면, 이상 조치 기록 탭에 한 줄 적습니다.',
        '사고나 작업중지가 생기면 그 양식을 쓰고, 그날 바로 보냅니다.',
        '월말에는 월간보고를 씁니다. 노란 칸은 저절로 채워집니다.',
        '다 쓰면 상태를 제출로 바꾸고, 옆에 나온 이름으로 저장합니다.',
        '다음 달 오일까지 본사로 보냅니다. 고치면 같은 이름으로 다시 보내면 됩니다.',
        '흰 칸만 적으면 됩니다. 나머지는 잠겨 있어 망가지지 않습니다.',
    ],
    'hq': [
        '사업장에서 받은 파일, 이렇게 모읍니다.',
        '받은 파일은 이름을 바꾸지 말고, 폴더 하나에 넣습니다.',
        '본사용 파일을 열고, 데이터 메뉴에서 모두 새로 고침을 누릅니다.',
        '설정 탭에는 볼 달을 적습니다.',
        '제출현황에서 빨간 칸이 안 낸 곳입니다. 노란 칸은 아직 작성중입니다.',
        '조치현황에는 주의와 불량이 다 모입니다. 기한이 지난 것이 맨 위에 나옵니다.',
        '요약에는 사고, 아차사고, 교육 건수가 달마다 나옵니다.',
        '맨 처음 한 번은 연결이 필요합니다. 사용법 탭에 적힌 순서대로 하면 십 분쯤 걸립니다.',
        '그다음부터는 폴더에 넣고 새로 고침, 이 두 가지만 하면 됩니다.',
    ],
}


def dur(p):
    r = subprocess.run(['ffprobe', '-v', 'error', '-show_entries', 'format=duration', '-of', 'csv=p=0', str(p)], capture_output=True, text=True, check=True)
    return float(r.stdout.strip())


def main(which, out):
    lst = json.loads((V / 'frames' / which / 'list.json').read_text(encoding='utf-8'))
    texts = NARR[which]
    assert len(texts) == len(lst), (len(texts), len(lst))
    adir = V / 'audio' / which
    adir.mkdir(parents=True, exist_ok=True)
    env = dict(os.environ, SSL_CERT_FILE='/root/.ccr/ca-bundle.crt')
    def say(it):
        i, t = it
        mp3 = adir / f'{hashlib.md5(t.encode()).hexdigest()[:10]}.mp3'
        if not mp3.exists() or mp3.stat().st_size == 0:
            subprocess.run(['edge-tts', '--proxy', os.environ['HTTPS_PROXY'], '--voice', VOICE, '--text', t, '--write-media', str(mp3)],
                           check=True, env=env, capture_output=True, timeout=120)
        return mp3
    with ThreadPoolExecutor(4) as ex:
        files = list(ex.map(say, enumerate(texts)))
    for i, mp3 in enumerate(files):
        ad = dur(mp3)
        lst[i]['audio'] = str(mp3)
        lst[i]['dur'] = round(max(3.0, ad + LEAD + TAIL), 2)
        print(i, round(ad, 1), '→', lst[i]['dur'])
    n = len(lst)
    total = sum(it['dur'] for it in lst) + X
    args = ['ffmpeg', '-y', '-loglevel', 'error']
    for it in lst:
        args += ['-loop', '1', '-framerate', '30', '-t', f"{it['dur'] + X:.2f}", '-i', it['png']]
    for it in lst:
        args += ['-i', it['audio']]
    fl = [f'[{i}:v]format=yuv420p,setsar=1,fps=30[v{i}]' for i in range(n)]
    prev, off = 'v0', 0.0
    for i in range(1, n):
        off += lst[i - 1]['dur']
        fl.append(f'[{prev}][v{i}]xfade=transition=fade:duration={X}:offset={off:.2f}[x{i}]')
        prev = f'x{i}'
    for i in range(n):
        ms = int(LEAD * 1000)
        fl.append(f'[{n + i}:a]aresample=44100,aformat=channel_layouts=stereo,adelay={ms}|{ms},apad,atrim=0:{lst[i]["dur"]:.2f},asetpts=N/SR/TB[a{i}]')
    fl.append(''.join(f'[a{i}]' for i in range(n)) + f'concat=n={n}:v=0:a=1,apad=whole_dur={total:.2f}[aud]')
    args += ['-filter_complex', ';'.join(fl), '-map', f'[{prev}]', '-map', '[aud]',
             '-c:v', 'libx264', '-preset', 'medium', '-crf', '20', '-tune', 'stillimage', '-pix_fmt', 'yuv420p',
             '-c:a', 'aac', '-b:a', '128k', '-t', f'{total:.2f}', '-movflags', '+faststart', out]
    subprocess.run(args, check=True)
    print(out, round(total, 1), 's')


if __name__ == '__main__':
    main(sys.argv[1], sys.argv[2])
