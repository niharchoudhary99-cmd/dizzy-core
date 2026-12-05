# mkwords.py src out.json ranges_json : word timings by transcribing each kept range alone (accurate captions)
import subprocess,sys,json,os,tempfile,concurrent.futures as cf
src,out=sys.argv[1],sys.argv[2]; R=json.loads(sys.argv[3])
R=sorted({(a,b) for a,b in R})
M=os.path.expanduser("~/Library/Application Support/Recordly/whisper/ggml-small.bin")
d=tempfile.mkdtemp()
def tr(ab):
    a,b=ab; o=f"{d}/{a:.2f}.wav"
    subprocess.run(['ffmpeg','-v','error','-y','-ss',str(a),'-t',str(b-a),'-i',src,'-vn','-ar','16000','-ac','1','-af','apad=pad_dur=0.5',o])
    subprocess.run(['whisper-cli','-m',M,'-l','en','-t','1','-ml','1','-sow','-oj','-of',o[:-4],'-f',o],capture_output=True)
    ws=[]
    for s in json.load(open(o[:-4]+'.json')).get('transcription',[]):
        t=s['text'].strip()
        if not t or t.startswith('[') or t.startswith('('): continue
        f,e=a+s['offsets']['from']/1000,a+s['offsets']['to']/1000
        f=max(a,min(f,b-0.05)); e=max(f+0.05,min(e,b))
        ws.append({'w':t,'s':round(f,2),'e':round(e,2)})
    return ws
with cf.ThreadPoolExecutor(4) as ex: res=list(ex.map(tr,R))
allw=sorted([w for r in res for w in r],key=lambda w:w['s'])
json.dump(allw,open(out,'w'),indent=0); print(len(allw),'words')
