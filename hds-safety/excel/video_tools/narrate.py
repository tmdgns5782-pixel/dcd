"""장면별 해설 녹음(edge-tts) → 장면 길이를 해설에 맞추고 소리를 넣어 영상을 만든다.
사용: python3 narrate.py site|hq <출력.mp4>
"""
import json
import os
import subprocess
import sys
from pathlib import Path

V = Path('/tmp/claude-0/s/903079325239/scratchpad/video')
VOICE = 'ko-KR-SunHiNeural'
LEAD, TAIL, X = 0.35, 0.75, 0.45

NARR = {
    'site': [
        '엑셀 안전 양식, 이렇게 씁니다. 사업장 담당자용 안내입니다.',
        '본사에서 받은 빈 양식은 그대로 두고, 복사해서 씁니다.',
        '파일을 열면 맨 앞에 작성 안내가 있습니다. 한 번 읽고, 다음 탭으로 넘어갑니다.',
        '맨 위에 사업장코드, 사업장명, 날짜, 작성자를 적습니다. 사업장코드는 본사가 정해 준 코드입니다. 예를 들면 에스 공공일입니다.',
        '그러면 저장할 이름이 저절로 만들어집니다. 마지막에 저장할 때 이 이름을 그대로 씁니다.',
        '아래로 내려가며 흰 칸을 채웁니다. 회색 칸은 자동으로 계산되니 비워 둡니다.',
        '판정 칸을 누르면 오른쪽에 작은 화살표 단추가 나옵니다. 양호, 주의, 불량, 해당없음 중에서 고릅니다.',
        '주의나 불량을 고르면 색이 바뀝니다. 비고에는 이유를, 조치 내용에는 한 일을 꼭 적습니다.',
        '다 썼으면 맨 위 상태를 제출로 바꿉니다.',
        '파일 메뉴에서 다른 이름으로 저장을 누르고, 위에 나온 이름 그대로 저장합니다.',
        '저장한 파일을 메일이나 메신저로 본사에 보냅니다. 고쳐서 다시 보낼 때도 같은 이름으로 보내면 됩니다.',
        '일일점검은 한 달에 파일 하나입니다. 날마다 그날 칸을 위에서 아래로 채웁니다.',
        '동그라미는 양호, 세모는 주의, 엑스는 불량, 줄표는 해당없음입니다. 세모나 엑스가 나오면,',
        '이상 조치 기록 시트에 한 줄 적습니다. 기한과 상태는 저절로 계산됩니다. 한 달 치는 다음 달 3일까지 보냅니다.',
        '이것만 지켜 주세요. 시트 이름을 바꾸지 않고, 줄이나 칸을 끼워 넣거나 지우지 않습니다. 맨 뒤 취합 시트는 손대지 않고, 사진은 사진 시트에 붙입니다. 본사가 여러 사업장 파일을 자동으로 모을 때 칸의 위치를 보고 읽기 때문입니다.',
        '궁금한 점은 본사 안전경영지원실로 연락 주세요.',
    ],
    'hq': [
        '받은 파일, 이렇게 모읍니다. 본사 담당자용 안내입니다.',
        '사업장 파일을 폴더 하나에 모으고, 본사 파일에서 새로 고침만 누르면 현황이 채워집니다.',
        '받은 파일은 이름을 바꾸지 말고 폴더 하나에 저장합니다. 같은 이름이면 덮어씁니다. 수정본으로 바뀌는 것입니다.',
        '처음 한 번, 설정 시트에 그 폴더 경로와, 볼 달인 기준 연월을 적습니다.',
        '사업장 시트에 사업장 코드와 이름을 적고, 꼭 내야 하는 양식을 예, 아니오로 고릅니다.',
        '파워 쿼리 연결은 처음 한 번만 합니다. 사용법 시트에 적힌 순서대로 따라 하면 됩니다.',
        '데이터 메뉴의 데이터 가져오기에서 빈 쿼리를 열고, 고급 편집기에 사용법 시트의 코드를 붙여 넣습니다. 이름을 원본으로 바꾸고, 원본 시트에 불러옵니다. 같은 방법으로 조치 쿼리도 만듭니다. 어렵다면 이 단계만 담당자와 함께 하세요. 한 번 해 두면 다시 할 일이 없습니다.',
        '그다음부터는 파일을 폴더에 넣고, 데이터 메뉴의 모두 새로 고침만 누르면 됩니다.',
        '제출현황에서 누가 안 냈는지 봅니다. 빨강은 미제출, 노랑은 작성중, 초록은 제출, 회색은 아직 마감 전입니다.',
        '일일점검은 입력한 날 수가 나오고, 오른쪽 끝에는 사업장별 제출률이 나옵니다.',
        '오른쪽 위 자료 점검 칸은, 못 읽은 파일이나 목록에 없는 사업장 코드를 알려 줍니다.',
        '조치현황에는 모든 사업장의 주의, 불량 항목이 모입니다. 기한을 넘긴 것이 맨 위에 옵니다.',
        '요약에서는 월별, 사업장별 사고, 아차, 교육과 훈련 건수를 봅니다.',
        '매번 할 일은 세 가지입니다. 받은 파일을 폴더에 저장하고, 모두 새로 고침을 누르고, 빨간 칸과 기한경과를 확인합니다. 매주 한 번이면 충분합니다.',
        '처음 설정이 막히면 언제든 연락 주세요.',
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
    for i, t in enumerate(texts):
        mp3 = adir / f'a{i:02d}.mp3'
        if not mp3.exists() or mp3.stat().st_size == 0:
            subprocess.run(['edge-tts', '--proxy', os.environ['HTTPS_PROXY'], '--voice', VOICE, '--text', t, '--write-media', str(mp3)],
                           check=True, env=env, capture_output=True, timeout=120)
        ad = dur(mp3)
        lst[i]['audio'] = str(mp3)
        lst[i]['dur'] = round(max(lst[i]['dur'] * 0.8, ad + LEAD + TAIL), 2)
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
