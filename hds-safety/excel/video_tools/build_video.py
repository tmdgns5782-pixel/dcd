import json, subprocess, sys
from pathlib import Path
V = Path('/tmp/claude-0/s/903079325239/scratchpad/video')
which, out = sys.argv[1], sys.argv[2]
lst = json.loads((V / 'frames' / which / 'list.json').read_text(encoding='utf-8'))
X = 0.45  # 장면 사이 겹침(초)
args = ['ffmpeg', '-y', '-loglevel', 'error']
for it in lst:
    args += ['-loop', '1', '-framerate', '30', '-t', f"{it['dur'] + X:.2f}", '-i', it['png']]
n = len(lst)
args += ['-f', 'lavfi', '-t', '1', '-i', 'anullsrc=r=44100:cl=stereo']
fl = []
for i in range(n):
    fl.append(f'[{i}:v]format=yuv420p,setsar=1,fps=30[v{i}]')
prev, off = 'v0', 0.0
for i in range(1, n):
    off += lst[i - 1]['dur']
    o = f'x{i}'
    fl.append(f'[{prev}][v{i}]xfade=transition=fade:duration={X}:offset={off - 0:.2f}[{o}]')
    prev = o
total = sum(it['dur'] for it in lst) + X
fl.append(f'[{n}:a]apad=whole_dur={total:.2f}[a]')
args += ['-filter_complex', ';'.join(fl), '-map', f'[{prev}]', '-map', '[a]',
         '-c:v', 'libx264', '-preset', 'medium', '-crf', '20', '-tune', 'stillimage', '-pix_fmt', 'yuv420p',
         '-c:a', 'aac', '-b:a', '64k', '-t', f'{total:.2f}', '-movflags', '+faststart', out]
subprocess.run(args, check=True)
print(out, round(total, 1), 's')
