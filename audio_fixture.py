"""Generate only synthetic QC self-test signals. No physical observations."""
from pathlib import Path
import wave
import numpy as np
from bench import HZ, RATE
from evaluator import filehash,write,read
from physics import response

def synth(path, db, seed, clip=False):
    with wave.open('raw/drive.wav','rb') as f:
        ref=np.frombuffer(f.readframes(RATE),'<i2').astype(float)*.33
    spec=np.fft.rfft(ref)
    spec[HZ] *= 10**(np.asarray(db)/20)
    both=np.stack([ref,np.fft.irfft(spec)],axis=1)
    x=np.tile(both,(6,1))+np.random.default_rng(seed).normal(0,.55,(6*RATE,2))
    if clip:
        x[100,1]=32767
    assert np.max(abs(x))<=32767
    with wave.open(str(path),'wb') as f:
        f.setparams((2,2,RATE,0,'NONE',''))
        f.writeframes(np.round(x).astype('<i2').tobytes())

def example(folder):
    folder=Path(folder)
    folder.mkdir(exist_ok=False,parents=True)
    y=response(HZ,170,8)
    for i,(role,db) in enumerate([('pre',.1),('cell',y+.2),('post',.3)]):
        synth(folder/(role+'.wav'),db,i)
    paths={k:str(folder/(k+'.wav')) for k in ('pre','cell','post')}
    rec=dict(**paths,sha256={k:filehash(p) for k,p in paths.items()},
             operator='fixture',kit='digital',instrument='synthetic',temperature_C=20,
             rh_percent=50,begin='2000-01-01T00:00:00Z',end='2000-01-01T00:01:00Z',synthetic=True)
    write(folder/'record.json',rec)

if __name__=='__main__':
    import sys
    example(sys.argv[1])
