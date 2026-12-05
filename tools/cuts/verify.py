# verify.py src ranges_json -> whisper of the concatenated cut, per range text
import subprocess,sys,json,tempfile,os
src=sys.argv[1]; R=json.loads(sys.argv[2]); per='-p' in sys.argv
M=os.path.expanduser("~/Library/Application Support/Recordly/whisper/ggml-small.bin")
d=tempfile.mkdtemp()
def wav(rs,out):
    f=''.join(f"[0:a]atrim={a}:{b},asetpts=PTS-STARTPTS[a{i}];" for i,(a,b) in enumerate(rs))+''.join(f"[a{i}]" for i in range(len(rs)))+f"concat=n={len(rs)}:v=0:a=1[o]"
    subprocess.run(['ffmpeg','-v','error','-y','-i',src,'-vn','-filter_complex',f,'-map','[o]','-ar','16000','-ac','1',out],check=True)
def tr(out):
    subprocess.run(['whisper-cli','-m',M,'-l','en','-t','4','-oj','-of',out[:-4],'-f',out],capture_output=True)
    return ' '.join(s['text'].strip() for s in json.load(open(out[:-4]+'.json'))['transcription'])
if per:
    for i,r in enumerate(R):
        o=f"{d}/r{i}.wav"; wav([r],o); print(r, '|', tr(o))
else:
    o=f"{d}/all.wav"; wav(R,o); print(round(sum(b-a for a,b in R),2),'s |',tr(o))
