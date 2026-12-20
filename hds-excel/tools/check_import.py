"""취합 결과 검사: 사업장 파일의 기록이 본사 파일에 칸마다 똑같이 들어왔는지 본다.

사용: python3 tools/check_import.py 본사결과.xlsx 사업장파일폴더
(사업장 파일은 계산값이 저장돼 있어야 한다: 엑셀이나 LibreOffice로 한 번 저장한 파일)
"""
import os
import json, sys, glob, datetime, openpyxl, collections
L=json.load(open(os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), 'dist', 'layout.json'), encoding='utf-8'))
hq=openpyxl.load_workbook(sys.argv[1],data_only=True)
sites=sorted(glob.glob(sys.argv[2]+'/*.xlsx'))
def site_recs(wb,name):
    s=L[name]; ws=wb[name]; pos={f['key']:f['pos'] for f in s['fields']}
    out=[]
    for i in range(s['cap']):
        get=(lambda k:ws.cell(row=pos[k],column=4+i).value) if s['layout']=='col' else (lambda k:ws.cell(row=7+i,column=pos[k]).value)
        if get('_site') not in (None,''):
            out.append({k:get(k) for k in pos})
    return out
def norm(v):
    if v=='' : return None
    if isinstance(v,datetime.datetime) and v.hour==v.minute==v.second==0: return v
    if isinstance(v,float) and v.is_integer(): return int(v)
    return v
mism=collections.Counter(); ex={}; checked=0
for fn in sites:
    wb=openpyxl.load_workbook(fn,data_only=True)
    code=wb['시작']['C5'].value
    for name,s in L.items():
        recs=site_recs(wb,name)
        ws=hq[name]; hp=s['hq_pos']
        hrows=[r for r in range(7,ws.max_row+1) if ws.cell(row=r,column=1).value==code]
        assert len(hrows)==len(recs),(name,code,len(hrows),len(recs))
        for rec,r in zip(recs,hrows):
            for k,v in rec.items():
                if k not in hp: continue
                h=ws.cell(row=r,column=hp[k]).value
                checked+=1
                a,b=norm(v),norm(h)
                if a!=b and not (isinstance(a,(int,float)) and isinstance(b,(int,float)) and abs(a-b)<1e-9):
                    if isinstance(a,datetime.time) and isinstance(b,datetime.datetime) : continue
                    mism[(name,k,type(a).__name__,type(b).__name__)]+=1
                    ex.setdefault((name,k,type(a).__name__,type(b).__name__),(code,a,b))
print('cells checked',checked,'mismatch kinds',len(mism))
for k,n in list(mism.items())[:30]: print(k,n,ex[k])
# 날짜처럼 보이는 글자(예: 2026년 11월)가 날짜로 바뀌지 않고 글자로 남았는지
for name in ('F09 월간보고', 'N4 분기점검', 'N1 안전교육'):
    p = L[name]['hq_pos'].get('_period')
    vals = [hq[name].cell(row=r, column=p).value for r in range(7, 10)] if p else []
    vals = [v for v in vals if v is not None]
    assert all(isinstance(v, str) for v in vals), (name, vals)
    print(name, '기간:', vals)
if mism:
    sys.exit(1)
print('OK')
