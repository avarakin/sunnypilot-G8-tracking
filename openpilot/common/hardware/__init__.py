import os
from typing import cast

from openpilot.common.hardware.base import HardwareBase
from openpilot.common.hardware.comma.hardware import HardwareComma
from openpilot.common.hardware.g8.hardware import HardwareG8
from openpilot.common.hardware.pc.hardware import HardwarePc


def _is_lg_g8() -> bool:
  # lg_g8_port: LG G8 ThinQ (alphaplus) devicetree model is
  # "LGElectronics,Alpha_lao,..." — a marker file is impossible on UT (ro
  # rootfs), so detect via hardware signature.
  try:
    with open("/sys/firmware/devicetree/base/model") as f:
      return "alpha" in f.read().lower()
  except OSError:
    return False


AGNOS = os.path.isfile('/AGNOS')
G8 = not AGNOS and _is_lg_g8()
COMMA_HARDWARE = AGNOS
# G8 stays PC-class for gating (process_config, UI threads, paths) — only the
# hardware operations are swapped to HardwareG8.
PC = not COMMA_HARDWARE


if COMMA_HARDWARE:
  HARDWARE = cast(HardwareBase, HardwareComma())
elif G8:
  HARDWARE = cast(HardwareBase, HardwareG8())
else:
  HARDWARE = cast(HardwareBase, HardwarePc())
