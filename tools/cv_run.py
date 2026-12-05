"""ClearerVoice MossFormer2 48K on one WAV (the clean-audio skill's "cv" mode).
Usage: <clearvoice python> -I cv_run.py <base dir holding checkpoints/> <in.wav> <out.wav>"""
import os, sys

base, src, dst = os.path.abspath(sys.argv[1]), os.path.abspath(sys.argv[2]), os.path.abspath(sys.argv[3])
os.chdir(base)  # ClearVoice looks for checkpoints/MossFormer2_SE_48K relative to the working dir
from clearvoice import ClearVoice  # noqa: E402

cv = ClearVoice(task="speech_enhancement", model_names=["MossFormer2_SE_48K"])
cv.write(cv(input_path=src, online_write=False), output_path=dst)
