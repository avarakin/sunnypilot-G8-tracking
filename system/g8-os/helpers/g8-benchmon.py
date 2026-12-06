#!/usr/bin/env python3
import os, time, statistics as st
from cereal import messaging

DUR = 240
def pids(name_pat):
    out=[]
    for p in os.listdir('/proc'):
        if not p.isdigit(): continue
        try:
            cmd=open(f'/proc/{p}/cmdline','rb').read().replace(b'\0',b' ').decode(errors='ignore')
            com=open(f'/proc/{p}/comm').read().strip()
            if name_pat in cmd or name_pat in com: out.append(int(p))
        except Exception: pass
    return out
def cpu_ticks(pids_):
    t=0
    for p in pids_:
        try:
            f=open(f'/proc/{p}/stat').read().split()
            t+=int(f[13])+int(f[14])
        except Exception: pass
    return t
def gpu():
    try:
        s=open('/sys/class/kgsl/kgsl-3d0/gpu_busy_percentage').read()
        return int(s.split()[0].rstrip('%'))
    except Exception: return -1
def temp():
    try:
        for z in ('soc/skin','cpu-0-0-ustat','cpu-0-0'):
            p=f'/sys/class/thermal/thermal_zone'
        import glob
        for zp in glob.glob('/sys/class/thermal/thermal_zone*/temp'):
            ty=open(zp.replace('temp','type')).read().strip()
            if 'skin' in ty: return round(int(open(zp).read())/1000,1)
    except Exception: pass
    return -1

sm = messaging.SubMaster(['modelV2','roadCameraState'])
procs = {'modeld': pids('modeld.modeld') or pids('selfdrive.modeld.modeld'),
         'camerad': pids('camerad'),
         'dmon': pids('dmonitoring')}
print("pids:", procs, flush=True)
hz = os.sysconf('SC_CLK_TCK')
prev_ticks = {k: cpu_ticks(v) for k,v in procs.items()}
prev_t = time.monotonic()
exec_t, drop, m_frames, r_frames = [], [], 0, 0
t0=time.monotonic()
last_report=t0
interval_m=0; interval_r=0
print("t(model_hz model_ms drop% cam_hz modeld_cpu% camerad_cpu% gpu% skinC)", flush=True)
while time.monotonic()-t0 < DUR:
    sm.update(300)
    if sm.updated['modelV2']:
        m=sm['modelV2']; m_frames+=1; interval_m+=1
        try:
            exec_t.append(m.modelExecutionTime*1000)
            drop.append(m.frameDropPercents)
        except Exception: pass
    if sm.updated['roadCameraState']: r_frames+=1; interval_r+=1
    now=time.monotonic()
    if now-last_report>=10:
        dt=now-last_report
        row=[]
        for k in ('modeld','camerad'):
            t=cpu_ticks(procs[k]); row.append(100*(t-prev_ticks[k])/(dt*hz)); prev_ticks[k]=t
            prev_ticks[k]=t
        g=gpu(); tc=temp()
        print(f"{int(now-t0):3d} {interval_m/dt:5.1f} {st.median(exec_t) if exec_t else 0:6.1f} {max(drop) if drop else 0:5.1f} {interval_r/dt:5.1f} {row[0]:5.1f} {row[1]:5.1f} {g:3d} {tc:5.1f}", flush=True)
        interval_m=0; interval_r=0; last_report=now
print(f"TOTAL modelV2={m_frames} road={r_frames} over {DUR}s -> model fps~{m_frames/DUR:.2f} cam fps~{r_frames/DUR:.2f}")
if exec_t: print(f"exec ms: med {st.median(exec_t):.1f} p95 {sorted(exec_t)[int(.95*len(exec_t))]:.1f} max {max(exec_t):.1f}")
if drop: print(f"frameDropPercents: med {st.median(drop):.2f} max {max(drop):.1f}")
