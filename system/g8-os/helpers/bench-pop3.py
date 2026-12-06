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
full = {k: q[k] for k in QN}
full.update(frame=frame, big_frame=big)

print("--- probing warp alone")
w = warp(**full)
print("warp returned:", type(w), w if not hasattr(w,'shape') else w.shape)
print("--- probing policy alone")
p = pol(**full)
print("policy returned:", type(p))
