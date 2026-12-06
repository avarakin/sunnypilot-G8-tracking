import pickle, time, numpy as np
from tinygrad.tensor import Tensor
from tinygrad.device import Device
from openpilot.common.file_chunker import read_file_chunked
from openpilot.selfdrive.modeld.helpers import modeld_pkl_path
from openpilot.system.camerad.cameras.nv12_info import get_nv12_info
from openpilot.selfdrive.modeld.compile_modeld import NV12Frame, make_input_queues, WARP_INPUTS
MD = "/data/openpilot/selfdrive/modeld/models/"; np.random.seed(7)
md = pickle.load(open(MD + "dmonitoring_model_metadata.pkl", "rb")); ish = md["input_shapes"]
warp = pickle.load(open(MD + "dm_warp_1640x924_tinygrad.pkl", "rb"))
model_run = pickle.loads(read_file_chunked(MD + "dmonitoring_model_tinygrad.pkl"))
nv = NV12Frame(1640, 924, *get_nv12_info(1640, 924))
blob = Tensor(np.random.randint(0, 256, nv.size, dtype=np.uint8), device="QCOM").realize()
tfm = Tensor(np.eye(3, dtype=np.float32), device="NPY")
calib = Tensor(np.zeros(ish["calib"], dtype=np.float32), device="NPY").realize()
for _ in range(3): model_run(input_img=warp(blob, tfm), calib=calib).realize()
d = pickle.loads(read_file_chunked(str(modeld_pkl_path(False))))
vi, pi = d["metadata"]["vision"]["input_shapes"], d["metadata"]["on_policy"]["input_shapes"]
q, _ = make_input_queues(vi, pi, 4, device=Device.DEFAULT)
nv2 = NV12Frame(2016, 1136, *get_nv12_info(2016, 1136))
frame = Tensor(np.random.randint(0, 256, nv2.size, dtype=np.uint8), device="QCOM").realize()
big = Tensor(np.random.randint(0, 256, nv2.size, dtype=np.uint8), device="QCOM").realize()
def road():
    ri, bi = d[(2016, 1136)](**{k: q[k] for k in WARP_INPUTS}, frame=frame, big_frame=big)
    return d["run_policy"](img=ri, big_img=bi, feat_q=q["feat_q"], desire_q=q["desire_q"], desire=q["desire"],
                           traffic_convention=q["traffic_convention"], action_t=q["action_t"])
for _ in range(3): road()
Device.default.synchronize()
def bench(fn, n=10):
    ts = []
    for _ in range(n):
        t = time.perf_counter(); fn(); Device.default.synchronize(); ts.append((time.perf_counter() - t) * 1e3)
    ts.sort(); return ts[len(ts)//2], ts[0], ts[-1]
for name, fn in (("road modeld (warp+run_policy)", road),
                 ("dmonitoringmodeld (warp+model)", lambda: model_run(input_img=warp(blob, tfm), calib=calib))):
    m, lo, hi = bench(fn)
    verdict = "OK" if m < 50 else "TOO SLOW"
    print(name, "median %.1f ms [%0.1f-%0.1f] budget@20Hz=50ms ->" % (m, lo, hi), verdict)
