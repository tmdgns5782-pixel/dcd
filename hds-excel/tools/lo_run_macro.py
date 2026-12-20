"""본사 파일에 취합 매크로(.bas)를 넣어 LibreOffice(VBA 호환 모드)로 실행하고 결과를 xlsx로 저장한다(시험용).

사용: python3 tools/lo_run_macro.py 본사파일.xlsx dist/본사취합_매크로.bas 결과.xlsx
본사 파일과 같은 폴더의 "사업장 파일" 폴더를 읽는다. 엑셀에서 쓰는 매크로와 같은 코드이고,
메시지 상자만 끈다(화면 없는 실행). 끝나면 "취합 기록" 시트 내용을 출력한다.
"""
import os, sys, time, subprocess, uno, re
from com.sun.star.beans import PropertyValue

hq_path, bas_path, out_path = sys.argv[1:4]
src = open(bas_path, encoding='ascii').read().replace('\r\n', '\n')
src = '\n'.join(l for l in src.split('\n') if not l.startswith('Attribute '))
src = 'Option VBASupport 1\n' + src
# 화면 없이 돌리므로 메시지 상자는 끈다
src = src.replace('    MsgBox msg, style, "HDS"', '    Debug.Print msg')

def P(n, v):
    p = PropertyValue(); p.Name = n; p.Value = v; return p

port = 2099
proc = subprocess.Popen(['soffice', '--headless', '--invisible', '--norestore', '--nologo',
                         f'--accept=socket,host=localhost,port={port};urp;'], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
ctx = uno.getComponentContext()
resolver = ctx.ServiceManager.createInstanceWithContext('com.sun.star.bridge.UnoUrlResolver', ctx)
for _ in range(60):
    try:
        rctx = resolver.resolve(f'uno:socket,host=localhost,port={port};urp;StarOffice.ComponentContext'); break
    except Exception:
        time.sleep(1)
smgr = rctx.ServiceManager
desktop = smgr.createInstanceWithContext('com.sun.star.frame.Desktop', rctx)
url = uno.systemPathToFileUrl(os.path.abspath(hq_path))
doc = desktop.loadComponentFromURL(url, '_blank', 0, (P('Hidden', False), P('MacroExecutionMode', 4)))
libs = doc.BasicLibraries
if not libs.hasByName('Standard'):
    libs.createLibrary('Standard')
lib = libs.getByName('Standard')
if lib.hasByName('HDSCollect'):
    lib.removeByName('HDSCollect')
lib.insertByName('HDSCollect', src)
try:
    doc.BasicLibraries.VBACompatibilityMode = True
except Exception as e:
    print('vba mode:', e)
sp = doc.getScriptProvider()
script = sp.getScript('vnd.sun.star.script:Standard.HDSCollect.CollectSiteFiles?language=Basic&location=document')
t = time.time()
try:
    script.invoke((), (), ())
    print('macro ran in %.1fs' % (time.time() - t))
except Exception as e:
    print('macro error:', e)
log = doc.Sheets.getByName('취합 기록')
for r in range(4, 40):
    row = [log.getCellByPosition(c, r).String for c in range(7)]
    if any(row):
        print(' | '.join(row))
lib.removeByName('HDSCollect')
doc.calculateAll()
doc.storeToURL(uno.systemPathToFileUrl(os.path.abspath(out_path)), (P('FilterName', 'Calc Office Open XML'),))
doc.close(True)
try:
    desktop.terminate()
except Exception:
    pass
proc.wait(timeout=30)
