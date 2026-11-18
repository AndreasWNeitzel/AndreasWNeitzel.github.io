#!/bin/bash
# the full render, one segment per stop and the travel after it; resumable, and any segment can be replaced alone
# usage: full.sh [names ...], default every segment with the Kepler and TESS stop last
R=/home/aneitzel/projects/AndreasWNeitzel.github.io; D=$R/_local/renders/research; O=$D/full; SAMPLES=${SAMPLES:-48}
SEGS=${*:-star lc psd gaia xp janus fold mw sats}
mkdir -p $O
python3 - <<'P' > $O/segments.txt
import subprocess
o=subprocess.run(['python3','/home/aneitzel/projects/AndreasWNeitzel.github.io/figures/heroes/blender_research.py','plan'],capture_output=True,text=True).stdout.splitlines()
T=[(l.split()[1],float(l.split()[3])) for l in o if l[:1].isdigit()]; L=float(o[-1].split()[1]); N=round(L*30)
for k,(n,t) in enumerate(T):
    a=round(t*30); b=(round(T[k+1][1]*30)-1) if k+1<len(T) else N
    print(n,a,b)
P
for s in $SEGS; do read n a b < <(grep "^$s " $O/segments.txt); mkdir -p $O/$n
  for x in $(seq $a 30 $b); do y=$((x+29)); [ $y -gt $b ] && y=$b
    m=0; for i in $(seq $x $y); do [ -s $O/$n/f_$(printf %05d $i).png ] || m=1; done; [ $m = 0 ] && continue   # about 3 minutes under the lock at most
    $D/bl.sh frames $O/$n --fps 30 --from $x --to $y --w 1920 --h 1080 --samples $SAMPLES --blur 0.5 --denoise 2 2>&1 | grep -E "Traceback|Error" ; done
  echo "segment $n: $(ls $O/$n/f_*.png | wc -l) of $((b-a+1))"; done
echo FULL DONE $SEGS
