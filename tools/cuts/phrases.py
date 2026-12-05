# phrases.py src t0 t1 out.json [thr_db] [min_pause]: split speech at real pauses, transcribe each phrase alone
import subprocess,sys,json,os,tempfile,numpy as np,concurrent.futures as cf
src,t0,t1,out=sys.argv[1],float(sys.argv[2]),float(sys.argv[3]),sys.argv[4]
thr=float(sys.argv[5]) if len(sys.argv)>5 else -45; mp=float(sys.argv[6]) if len(sys.argv)>6 else 0.15
M=os.path.expanduser("~/Library/Application Support/Recordly/whisper/ggml-small.bin")
raw=subprocess.run(['ffmpeg','-v','error','-ss',str(t0),'-t',str(t1-t0),'-i',src,'-vn','-ac','1','-ar','16000','-f','s16le','-'],capture_output=True).stdout
x=np.frombuffer(raw,np.int16).astype(float)/32768
fr=160; n=len(x)//fr  # 10 ms
e=20*np.log10(np.sqrt((x[:n*fr].reshape(n,fr)**2).mean(1))+1e-9)
# smooth 30ms
e=np.convolve(e,np.ones(3)/3,'same')
quiet=e<thr
runs=[];i=0
while i<n:
    if quiet[i]:
        j=i
        while j<n and quiet[j]: j+=1
        if (j-i)*0.01>=mp or i==0 or j==n: runs.append((i,j))
        i=j
    else: i+=1
# speech between runs
segs=[];prev_end=0
bounds=[(0,0)]+runs+[(n,n)]
for (a,b),(c,d) in zip(bounds,bounds[1:]):
    if c-b>=8:  # >=80ms speech
        segs.append((b,c))
res=[]
for k,(b,c) in enumerate(segs):
    s=t0+b*0.01; e_=t0+c*0.01
    res.append({'i':k,'speech':[round(s,2),round(e_,2)]})
# cut points: half the pause, but at most 0.12 s from speech
for k,r in enumerate(res):
    s,e_=r['speech']
    ps=res[k-1]['speech'][1] if k else t0
    ne=res[k+1]['speech'][0] if k+1<len(res) else t1
    r['cut']=[round(max(s-0.12,(ps+s)/2),2),round(min(e_+0.12,(e_+ne)/2),2)]
    r['pause_after']=round(ne-e_,2)
d=tempfile.mkdtemp()
def tr(r):
    a,b=r['cut']; o=f"{d}/p{r['i']}.wav"
    subprocess.run(['ffmpeg','-v','error','-y','-ss',str(a),'-t',str(b-a),'-i',src,'-vn','-ar','16000','-ac','1','-af','apad=pad_dur=0.6',o])
    subprocess.run(['whisper-cli','-m',M,'-l','en','-t','1','-oj','-of',o[:-4],'-f',o],capture_output=True)
    try: r['text']=' '.join(s['text'].strip() for s in json.load(open(o[:-4]+'.json'))['transcription'])
    except Exception: r['text']='?'
    return r
with cf.ThreadPoolExecutor(4) as ex: res=list(ex.map(tr,res))
json.dump(res,open(out,'w'),indent=0)
for r in res: print(f"{r['i']:3d} {r['cut'][0]:7.2f}-{r['cut'][1]:7.2f} (+{r['pause_after']:.2f}) {r['text']}")
