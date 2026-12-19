import subprocess
from pathlib import Path

from openpilot.cereal import log
from openpilot.common.hardware.base import HardwareBase

NetworkType = log.DeviceState.NetworkType


class HardwareG8(HardwareBase):
  """LG G8 ThinQ (LM-G820*, codename alphaplus) on Ubuntu Touch.

  lg_g8_port flavor: ported from jfrank's AGNOS G8 class (system/hardware/g8/
  hardware.py, sunnypilot-G8 staging-tici), adapted to the 2026.003 base.
  Device type stays "pc" so every downstream consumer keeps today's behavior
  (UI size via BIG_UI, camera config via the ("pc", "unknown") DEVICE_CAMERAS
  key, process gating via PC=True); the G8 identity lives in these real-
  hardware implementations. Marker-file detection is impossible on UT (ro
  rootfs), so common/hardware/__init__.py detects the G8 via devicetree.
  """

  def get_device_type(self) -> str:
    # "pc" preserves current behavior everywhere; jfrank's AGNOS class returns
    # "tici" because that UI/build assumes the comma device family.
    return "pc"

  def reboot(self, reason=None):
    # The manager never clears Do* params; clear them first so a hung or failed
    # reboot cannot make the next stack start kill itself again.
    # Lazy import: params -> swaglog -> hardware.hw -> this package's PC would
    # be circular at module-load time (HardwareComma does the same).
    from openpilot.common.params import Params
    params = Params()
    for key in ("DoReboot", "DoShutdown", "DoUninstall"):
      params.remove(key)
    subprocess.call(["sudo", "reboot"])

  def shutdown(self):
    from openpilot.common.params import Params  # lazy: see reboot()
    params = Params()
    for key in ("DoReboot", "DoShutdown", "DoUninstall"):
      params.remove(key)
    # Return to the DM boot menu instead of powering off (user decision
    # 2026-12-19, COMMA_PORT.md §57): the UI's Power Off button lands back on
    # the g8-chooser menu (Ubuntu Touch / sunnypilot / Shutdown / Reboot);
    # real power-off is one tap away there. Auto-shutdown paths stay gated
    # off by DisablePowerDown=1, so in practice only this button reaches here.
    # Detached via systemd-run (own transient unit) so the helper survives
    # this unit's cgroup teardown; it waits for g8-sunny to stop, then
    # starts g8-chooser.
    subprocess.Popen(
        ["systemd-run", "--unit=g8-return-to-dm.service", "--collect", "--quiet",
         "/userdata/g8-work/runtime/g8-return-to-dm.sh"],
        start_new_session=True)

  def get_serial(self) -> str:
    return self.get_cmdline().get("androidboot.serialno", "LGG8")

  def get_network_type(self) -> NetworkType:
    try:
      with open("/proc/net/route") as f:
        for line in f.readlines()[1:]:
          p = line.split()
          if len(p) > 3 and p[1] == "00000000" and (int(p[3], 16) & 1):
            if p[0].startswith("wlan"):
              return NetworkType.wifi
            if p[0].startswith(("eth", "usb")):
              return NetworkType.ethernet
    except Exception:
      pass
    return NetworkType.none

  @staticmethod
  def _backlight():
    root = Path("/sys/class/backlight")
    primary = root / "panel0-backlight"
    if primary.exists():
      return primary
    try:
      return next(iter(sorted(root.iterdir())))
    except Exception:
      return None

  def set_display_power(self, on: bool):
    b = self._backlight()
    if b is None:
      return
    p = b / "bl_power"
    if p.exists():
      try:
        p.write_text("0\n" if on else "4\n")
      except Exception:
        pass

  def set_screen_brightness(self, percentage):
    b = self._backlight()
    if b is None:
      return
    try:
      mx = int((b / "max_brightness").read_text())
      val = max(0, min(mx, int(mx * float(percentage) / 100.0)))
      (b / "brightness").write_text(f"{val}\n")
    except Exception:
      pass

  def get_screen_brightness(self):
    b = self._backlight()
    if b is None:
      return 0
    try:
      cur = int((b / "brightness").read_text())
      mx = int((b / "max_brightness").read_text())
      return int(cur * 100 / mx) if mx > 0 else 0
    except Exception:
      return 0

  def get_voltage(self):
    for p in ("/sys/class/power_supply/battery/voltage_now",
              "/sys/class/power_supply/bms/voltage_now"):
      try:
        return int(Path(p).read_text())
      except Exception:
        pass
    return 0

  def get_current(self):
    for p in ("/sys/class/power_supply/battery/current_now",
              "/sys/class/power_supply/bms/current_now"):
      try:
        return int(Path(p).read_text())
      except Exception:
        pass
    return 0
