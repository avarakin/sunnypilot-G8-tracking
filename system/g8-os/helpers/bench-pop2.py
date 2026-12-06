import pickle, time, numpy as np
from tinygrad.tensor import Tensor
from tinygrad.device import Device
from openpilot.common.file_chunker import read_file_chunked
from openpilot.system.camerad.cameras.nv12_info import get_nv12_info
from openpilot.selfdrive.modeld.compile_modeld import NV12Frame, make_input_queues

np.random.seed(7)
d = pickle.loads(read_file_chunked("/data/g8-persistent/popv2.pkl"))
meta = d["metadata"]
vi = meta["vision"]["input_shapes"]
pi = meta.get("on_policy", meta.get("policy"))["input_shapes"]
q, npy = make_input_queues(vi, pi, 4, device=Device.DEFAULT)
nv = NV12Frame(1928, 1208, *get_nv12_info(1928, 1208))
frame = Tensor(np.random.randint(0, 256, nv.size, dtype=np.uint8), device="QCOM").realize()
big = Tensor(np.random.randint(0, 256, nv.size, dtype=np.uint8), device="QCOM").realize()
e = d[(1928, 1208)]
warp, pol = e["warp_enqueue"], e["run_policy"]
WN = ['big_frame','big_img_q','big_tfm','desire','desire_q','feat_q','frame','img_q','tfm','traffic_convention']
WN = {'frame': 'frame', 'big_frame': 'big_frame', 'img_q': 'img_q', 'big_img_q': 'big_img_q', 'tfm': 'tfm', 'big_tfm': 'big_tfm', 'feat_q': 'feat_q', 'desire_q': 'desire_q', 'desire': 'desire', 'traffic_convention': 'traffic_convention'}

def road():
    args = {k: q[k] for k in WN if k not in ("frame","big_frame")}
    img, big_img = warp(frame=frame, big_frame=big, **args)
    return pol(img=img, big_img=big_img)

for _ in range(3):
    out = road()
Device[Device.DEFAULT].synchronize()
def bench(fn, n=20):
    ts = []
    for _ in range(n):
        t = time.perf_counter(); fn(); Device[Device.DEFAULT].synchronize()
        ts.append((time.perf_counter() - t) * 1e3)
    ts.sort(); return ts[len(ts)//2], ts[0], ts[-1]
m, lo, hi = bench(road)
print("POPv2 chain median %.1f ms [%.1f-%.1f] budget=50 ->" % (m, lo, hi), "OK" if m < 50 else "TOO SLOW")
v, p = out
print("vision", v.shape, np.isfinite(v.numpy()).all(), "| policy", p.shape, np.isfinite(p.numpy()).all())
print("action sample:", np.round(p.numpy().flatten()[:6], 5))
