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
QN = ['img_q','big_img_q','tfm','big_tfm','feat_q','desire_q','desire','traffic_convention']
mk = lambda: {**{k: q[k] for k in QN}, 'frame': frame, 'big_frame': big}

def road():
    img, big_img = warp(**mk())
    return pol(img=img, big_img=big_img, **{k: q[k] for k in QN if k not in ('img_q','big_img_q','tfm','big_tfm')})

out = None
for i in range(5):
    try:
        out = road(); break
    except Exception as ex:
        print(f"attempt {i}: {str(ex)[:120]}")
if out is None:
    # fallback: full-name call
    def road():
        return pol(**mk())
    out = road()
Device[Device.DEFAULT].synchronize()

def bench(fn, n=20):
    ts = []
    for _ in range(n):
        t = time.perf_counter(); fn(); Device[Device.DEFAULT].synchronize()
        ts.append((time.perf_counter()-t)*1e3)
    ts.sort(); return ts[len(ts)//2], ts[0], ts[-1]

m, lo, hi = bench(road)
print("POPv2 road chain median %.1f ms [%.1f-%.1f] budget=50ms ->" % (m, lo, hi), "OK" if m < 50 else "TOO SLOW")
if isinstance(out, (tuple, list)):
    for i, t in enumerate(out):
        try:
            n = t.numpy()
            print(f"out[{i}] shape={n.shape} finite={np.isfinite(n).all()} sample={np.round(n.flatten()[:5],5)}")
        except Exception as ex:
            print(f"out[{i}] {type(t)} {ex}")
