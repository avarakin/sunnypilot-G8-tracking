# G8_BATTERY_WIDGET — top-right battery pill for the onroad HUD, top-center
# on the idle home (see g8_ui_hook.py overlay for how this loads).
# Adapted for the G8/Ubuntu Touch port from the AGNOS fork's final version
# (commits db0c6cb1b, 6381eae8d, b19d3527c, a9a1b9d41); the only functional
# change is the raylib binding: this tree's UI uses raylib_nb, not pyray.
#
# Shows phone pack voltage + percentage + charge state from sysfs, CPU/GPU
# temps from thermal zones when present, and the car battery voltage from
# pandaStates when a plausible reading is present (the G8 panda battery
# sense currently reads 0, so it is usually hidden).
# 2026-12-16: scaled 2x on user request — every size doubled (text, pill,
# glyph, borders); placement offsets unchanged. See COMMA_PORT.md §23.
import os
import time

import raylib_nb as rl

from openpilot.selfdrive.ui.ui_state import ui_state
from openpilot.system.ui.lib.application import gui_app, FontWeight
from openpilot.system.ui.lib.text_measure import measure_text_cached
from openpilot.system.ui.widgets import Widget

PS = "/sys/class/power_supply"
TH = "/sys/class/thermal"
BATTERY = PS + "/battery"
PLUG_DIRS = ("usb", "pc_port", "dc")

BG = rl.Color(0, 0, 0, 153)
BORDER = rl.Color(255, 255, 255, 75)
WHITE = rl.WHITE
DIM = rl.Color(200, 200, 200, 220)
GREEN = rl.Color(128, 216, 166, 255)
RED = rl.Color(224, 108, 117, 255)

TEXT_SIZE = 60
PILL_H = 120
PAD_X = 44
GLYPH_W = 100
GLYPH_GAP = 28
# top-right cluster: right edge of the EXP button (border 30 + button 192) minus a gap
RIGHT_OFFSET = 30 + 192 + 16
TOP_OFFSET = 30 + (192 - PILL_H) // 2


def _read(path: str) -> str:
  try:
    with open(path) as f:
      return f.read().strip()
  except OSError:
    return ""


class BatteryWidget(Widget):
  def __init__(self, right_offset: int | None = None, top_offset: int | None = None, align: str = "right"):
    super().__init__()
    self._right_offset = RIGHT_OFFSET if right_offset is None else right_offset
    self._top_offset = TOP_OFFSET if top_offset is None else top_offset
    self._align = align
    self._font = gui_app.font(FontWeight.SEMI_BOLD)
    self._last_read = 0.0
    self._valid = False
    self._percent = 0
    self._volts = 0.0
    self._charging = False
    self._car_volts = None
    self._cpu_c = None
    self._gpu_c = None
    self._zones = self._find_zones()

  @staticmethod
  def _find_zones() -> tuple[list[str], list[str]]:
    cpu, gpu = [], []
    try:
      for d in os.listdir(TH):
        try:
          with open(os.path.join(TH, d, "type")) as f:
            t = f.read().strip()
        except OSError:
          continue
        if t.startswith("cpu-") and t.endswith("-usr"):
          cpu.append(os.path.join(TH, d, "temp"))
        elif t.startswith("gpuss-") and t.endswith("usr"):
          gpu.append(os.path.join(TH, d, "temp"))
    except OSError:
      pass
    return cpu, gpu

  def _read_temps(self) -> None:
    for kind, paths in (("cpu", self._zones[0]), ("gpu", self._zones[1])):
      vals = []
      for p in paths:
        try:
          with open(p) as f:
            vals.append(int(f.read().strip()) // 1000)
        except (OSError, ValueError):
          pass
      if kind == "cpu":
        self._cpu_c = max(vals) if vals else None
      else:
        self._gpu_c = max(vals) if vals else None

  def _update_state(self) -> None:
    now = time.monotonic()
    if now - self._last_read < 1.0:
      return
    self._last_read = now

    self._read_temps()

    try:
      self._percent = int(_read(BATTERY + "/capacity"))
      self._volts = int(_read(BATTERY + "/voltage_now")) / 1e6
      self._valid = True
    except ValueError:
      self._valid = False
      return

    status = _read(BATTERY + "/status")
    plugged = any(_read(PS + "/" + d + "/online") == "1" for d in PLUG_DIRS)
    self._charging = status == "Charging" or (plugged and status == "Full")

    car_volts = None
    try:
      sm = ui_state.sm
      if sm.recv_frame["pandaStates"] > 0 and len(sm["pandaStates"]) > 0:
        mv = max(p.voltage for p in sm["pandaStates"])
        if 6000 < mv < 32000:  # ignore the known broken 0.00 reading
          car_volts = mv / 1000.0
    except Exception:
      car_volts = None
    self._car_volts = car_volts

  def _render(self, rect: rl.Rectangle) -> None:
    if not self._valid or self._volts <= 0:
      return

    parts = [f"{self._volts:.2f} V", f"{self._percent}%"]
    if self._car_volts is not None:
      parts.append(f"car {self._car_volts:.1f} V")
    if self._charging:
      parts.append("+")
    if self._cpu_c is not None and self._gpu_c is not None:
      parts.append(f"cpu {self._cpu_c} gpu {self._gpu_c}")
    text = "  |  ".join(parts)

    text_size = measure_text_cached(self._font, text, TEXT_SIZE)
    pill_w = int(PAD_X + GLYPH_W + GLYPH_GAP + text_size.x + PAD_X)
    if self._align == "center":
      x = rect.x + (rect.width - pill_w) / 2
    else:
      x = rect.x + rect.width - self._right_offset - pill_w
    y = rect.y + self._top_offset

    rl.draw_rectangle_rounded(rl.Rectangle(x, y, pill_w, PILL_H), 0.45, 24, BG)
    rl.draw_rectangle_rounded_lines_ex(rl.Rectangle(x, y, pill_w, PILL_H), 0.45, 24, 6, BORDER)

    if self._charging:
      fill_color = GREEN
    elif self._percent <= 15:
      fill_color = RED
    else:
      fill_color = WHITE

    # battery glyph: outline + nub + proportional fill (2x geometry)
    gx = x + PAD_X
    gy = y + (PILL_H - 48) / 2
    rl.draw_rectangle_rounded_lines_ex(rl.Rectangle(gx, gy, 84, 48), 0.25, 12, 6, DIM)
    rl.draw_rectangle_rounded(rl.Rectangle(gx + 86, gy + 14, 8, 20), 0.5, 8, DIM)
    fill_w = max(0.0, (84 - 16) * min(100, max(0, self._percent)) / 100.0)
    if fill_w > 0:
      rl.draw_rectangle_rounded(rl.Rectangle(gx + 8, gy + 8, fill_w, 32), 0.25, 8, fill_color)

    rl.draw_text_ex(self._font, text, rl.Vector2(gx + GLYPH_W + GLYPH_GAP,
                                                 y + (PILL_H - text_size.y) / 2),
                    TEXT_SIZE, 0, WHITE)