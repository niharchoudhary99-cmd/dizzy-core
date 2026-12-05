import subprocess,sys,numpy as np
src=sys.argv[1];t0=float(sys.argv[2]);t1=float(sys.argv[3])
raw=subprocess.run(['ffmpeg','-v','error','-ss',str(t0),'-t',str(t1-t0),'-i',src,'-vn','-ac','1','-ar','16000','-f','s16le','-'],capture_output=True).stdout
x=np.frombuffer(raw,np.int16).astype(float)/32768
fr=320 # 20ms
n=len(x)//fr; e=20*np.log10(np.sqrt((x[:n*fr].reshape(n,fr)**2).mean(1))+1e-9)
for i in range(0,n,int(sys.argv[4]) if len(sys.argv)>4 else 5):
    print(f"{t0+i*0.02:7.2f} {e[i]:6.1f} "+'#'*int(max(0,e[i]+70)))
