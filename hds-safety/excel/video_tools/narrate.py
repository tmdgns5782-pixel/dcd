"""장면별 해설 녹음(edge-tts) → 장면 길이를 해설에 맞추고 소리를 넣어 영상을 만든다.
사용: python3 narrate.py site|day|hq <출력.mp4>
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


def dur(p):
    r = subprocess.run(['ffprobe', '-v', 'error', '-show_entries', 'format=duration', '-of', 'csv=p=0', str(p)], capture_output=True, text=True, check=True)
    return float(r.stdout.strip())


def main(which, out):
    lst = json.loads((V / 'frames' / which / 'list.json').read_text(encoding='utf-8'))
    texts = [it['say'] for it in lst]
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
