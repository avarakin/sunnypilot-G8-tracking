import pickle, time, numpy as np
from tinygrad.tensor import Tensor
from tinygrad.device import Device
from openpilot.common.file_chunker import read_file_chunked
from openpilot.system.camerad.cameras.nv12_info import get_nv12_info
from openpilot.selfdrive.modeld.compile_modeld import NV12Frame, make_input_queues, WARP_INPUTS
try:
    from openpilot.selfdrive.modeld.compile_modeld import POLICY_INPUTS
except ImportError:
    POLICY_INPUTS = ["feat_q", "desire_q", "desire", "traffic_convention", "action_t"]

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

def road():
    img, big_img = warp(**{k: q[k] for k in WARP_INPUTS}, frame=frame, big_frame=big)
    return pol(**{k: q[k] for k in POLICY_INPUTS}, img=img, big_img=big_img)

for _ in range(3):
    out = road()
Device[Device.DEFAULT].synchronize()

def bench(fn, n=20):
    ts = []
    for _ in range(n):
        t = time.perf_counter(); fn(); Device[Device.DEFAULT].synchronize()
        ts.append((time.perf_counter() - t) * 1e3)
    ts.sort()
    return ts[len(ts)//2], ts[0], ts[-1]

m, lo, hi = bench(road)
print("POPv2 road chain (1928x1208) median %.1f ms [%.1f-%.1f] budget@20Hz=50ms ->" % (m, lo, hi), "OK" if m < 50 else "TOO SLOW")
v, p = out
vn, pn = v.numpy().flatten(), p.numpy()
print("vision_out shape", v.shape, "finite:", np.isfinite(vn).all())
print("policy_out shape", p.shape, "finite:", np.isfinite(pn).all())
print("action sample:", np.round(pn.flatten()[:6], 5))
