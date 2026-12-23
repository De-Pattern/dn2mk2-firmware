"""Is a parked voice's next note one that stock could have played? Stock alone, the next note at SECOND + k (k = 0..7), against the
parked run at SECOND. Per run: peak and RMS of the note, its block envelope; then the parked run's distance to the nearest stock one."""
import sys,pathlib,tempfile,math,json; sys.path[:0]=['scripts']
import audit_park_trial as T, sharc_waverider_m5 as R
from sharc_waverider_m5 import dsp,fx,m1,m2,m4
class A: off,second,blocks,release,lock_at=5,40,54,2,-1
I=pathlib.Path('../Digitone_II_OS1.11.syx'); dk=m1.Digikit(pathlib.Path('../digikit-wt-sharcemu')); fx.bind(str(dk and pathlib.Path('../digikit-wt-sharcemu/tools'))); m4.IMAGE=I
stock=m1.dn2_section7(I); sound,mach=m4.init_sound(I); img=R.Image(dk,dsp.section7(stock)); R.OUT.mkdir(parents=True,exist_ok=True); counts,_=R._count_memory()
rms=lambda v:math.sqrt(sum(x*x for x in v)/len(v))
def note(rows,at,n=13): return [r['out'] for r in rows[at:at+n]]
with tempfile.TemporaryDirectory(dir=R.OUT) as t:
    snap,mm=R.snapshot_path(dk,stock,pathlib.Path(t)); init=R.init_on(snap,mm,img,warm=True)
    for typ in (0,3,1):
        got={}
        for k in range(0,8):
            a=A(); a.second=40+k; a.blocks=54+k; m4.PARK=False
            got[k]=note(T.run(init,T.frames(sound,mach,a,typ),a.blocks,counts),a.second)
        m4.PARK=True; p=note(T.run(init,T.frames(sound,mach,A(),typ),A.blocks,counts),A.second)
        flat=lambda n:[x for b in n for x in b]
        d=lambda x,y:max(abs(u-v) for u,v in zip(flat(x),flat(y)))
        print(T.NAMES[typ])
        for k,n in got.items(): print(f"  stock, gap +{k}: peak {max(map(abs,flat(n))):.4f} rms {rms(flat(n)):.5f} differs from gap +0 by {d(n,got[0]):.1e}  env "+' '.join(f"{rms(b)*1e3:.1f}" for b in n))
        print(f"  PARKED        : peak {max(map(abs,flat(p))):.4f} rms {rms(flat(p)):.5f} differs from gap +0 by {d(p,got[0]):.1e}  env "+' '.join(f"{rms(b)*1e3:.1f}" for b in p)+f"  nearest stock {min(d(p,n) for n in got.values()):.1e}",flush=True)
