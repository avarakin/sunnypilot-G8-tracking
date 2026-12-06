#!/usr/bin/env python3
"""Read a car's ECU firmware versions exactly the way card.py does, and diff them
against the fingerprints table this fork actually ships.

Why this exists: openpilot fingerprints by UDS-reading every ECU and requiring the
resulting firmware set to match one car's entry in
opendbc/car/toyota/fingerprints.py. A single unknown part number means the first
drive attempt ends in "car not supported" with no useful detail on screen, so
guessing which number is missing is expensive. This reads the real bytes at the car
(IG-ON is enough - no driving, no engine) and prints the exact line to add.

Read-only: it only ever sends UDS read requests. Safety model 3 (ELM327) on the
panda permits TX only in 0x700-0x7ff, which is the whole UDS range.

Run on the G8 with the sunnypilot stack stopped (the launcher does that):

    sudo -n /data/g8-persistent/g8-fw-probe.sh                 # real probe (car, IG-ON)
    /usr/local/venv/bin/python3 g8-fw-probe.py --check         # imports + table sanity only

Output: human-readable report on stdout, plus JSON next to the script for offline
patching (path printed at the end).
"""

from __future__ import annotations

import argparse
import json
import sys
import time
from pathlib import Path


def log(msg: str = "") -> None:
    print(msg, flush=True)


def probe_only_checks() -> int:
    """Verify the environment without touching the panda (stack can keep running)."""
    # This fork has no aggregate CAR enum: each brand module defines its own, and
    # opendbc.car.values exports BRANDS only. The FW table is aggregated in
    # opendbc.car.fingerprints.FW_VERSIONS from each brand module's FW_VERSIONS -
    # note it is NOT the message-pattern _FINGERPRINTS, which stays private.
    from opendbc.car.toyota.values import CAR
    from opendbc.car.fingerprints import FW_VERSIONS

    car = CAR.TOYOTA_SIENNA_4TH_GEN
    table = FW_VERSIONS[car]
    log(f"opendbc imports OK, table for {car.name} has {len(table)} ECU groups:")
    for (ecu, addr, sub), versions in table.items():
        tag = f"0x{addr:03x}" + (f"/0x{sub:02x}" if sub is not None else "")
        log(f"  {ecu!s:<18} {tag:<10} {len(versions)} known FW")
    return 0


def connect_panda():
    from panda import Panda

    panda = Panda()
    # 3 == ELM327: TX allowed only to 0x700-0x7ff, which is exactly what UDS reads
    # need, and it does not require the car to be in any particular gear/state.
    panda.set_safety_mode(3)
    for name in ("set_can_speed", "set_can_bus_speed"):
        fn = getattr(panda, name, None)
        if callable(fn):
            try:
                fn(500)
                break
            except Exception:
                pass
    for _ in range(5):        # flush anything left over from the previous owner
        if not panda.can_recv():
            break
    return panda


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--check", action="store_true", help="verify imports + table, do not touch the panda")
    ap.add_argument("--json", default=None, help="where to write the machine-readable result")
    args = ap.parse_args()

    if args.check:
        return probe_only_checks()

    from opendbc.car.can_definitions import CanData
    from opendbc.car.toyota.values import CAR
    from opendbc.car.fingerprints import FW_VERSIONS
    from opendbc.car.structs import CarParams
    from opendbc.car.vin import get_vin, VIN_UNKNOWN
    from opendbc.car.fw_versions import get_fw_versions_ordered, get_present_ecus, match_fw_to_car

    panda = connect_panda()
    health = panda.health()
    log(f"panda connected: sn={panda.get_serial()} safety={health.get('safetyModel')} "
        f"faults={health.get('faults')}")

    def can_recv(wait_for_one: bool = False):
        msgs = panda.can_recv()
        # Tuple shape varies across panda builds: (addr, dat, bus) or (addr, dat, bus, ts)
        return [[CanData(m[0], m[1], m[2]) for m in msgs]]

    def can_send(msgs):
        panda.can_send_many([(m.address, m.dat, m.bus) for m in msgs])

    def set_obd_multiplexing(enable: bool):
        panda.set_obd_multiplexing(enable)

    # ---- the production sequence, copied from opendbc.car.car_helpers.fingerprint() ----
    t0 = time.monotonic()
    set_obd_multiplexing(True)
    vin_rx_addr, vin_rx_bus, vin = get_vin(can_recv, can_send, (0, 1))
    log(f"VIN: {vin}  (rx 0x{vin_rx_addr:03x} bus {vin_rx_bus})")

    ecu_addrs = get_present_ecus(can_recv, can_send, set_obd_multiplexing)
    log(f"ECUs answering: {len(ecu_addrs)} -> {sorted((hex(a), b) for a, b in ecu_addrs)}")

    car_fw = get_fw_versions_ordered(can_recv, can_send, set_obd_multiplexing, vin, ecu_addrs)
    log(f"\nfirmware read in {time.monotonic() - t0:.1f}s, {len(car_fw)} ECUs reported versions:")

    live = {}
    for fw in sorted(car_fw, key=lambda f: (f.address, f.subAddress, str(f.fw))):
        if not fw.fw:
            continue
        sub = fw.subAddress if fw.subAddress else None
        printable = bytes(fw.fw).decode("latin1", "replace")
        live[(fw.address, sub)] = bytes(fw.fw)
        log(f"  {fw.ecu!s:<12} 0x{fw.address:03x}"
            f"{('/0x%02x' % fw.subAddress) if fw.subAddress else '        '}  "
            f"bus{fw.bus}  {fw.fw.hex()}  {printable!r}")

    matched, candidates = match_fw_to_car(car_fw, vin)
    log(f"\nmatch_fw_to_car -> matched={matched} candidates={sorted(candidates)}")

    # ---- diff against the one car we expect ----
    car = CAR.TOYOTA_SIENNA_4TH_GEN
    table = FW_VERSIONS[car]
    log(f"\n=== diff vs {car.name} (this fork's FW_VERSIONS table) ===")
    additions: dict[str, list[str]] = {}
    for (ecu, addr, sub), known in table.items():
        tag = f"0x{addr:03x}" + (f"/0x{sub:02x}" if sub is not None else "")
        got = live.get((addr, sub))
        known_hex = {bytes(k) for k in known}
        if got is None:
            log(f"  {str(ecu):<11} {tag:<10} NO ANSWER  (expected one of {len(known)})")
            continue
        if got in known_hex:
            log(f"  {str(ecu):<11} {tag:<10} OK       {got!r}")
            continue
        pretty = got.decode("latin1", "replace").strip("\x00 ")
        log(f"  {str(ecu):<11} {tag:<10} MISMATCH {got!r}  <-- not in this fork's table")
        additions.setdefault(f"{ecu!s} 0x{addr:03x}" + (f" sub 0x{sub:02x}" if sub is not None else ""), []).append(
            f'      b"{got.hex()}"  # {pretty}')

    if additions:
        log("\nPaste these into FINGERPRINTS[CAR.TOYOTA_SIENNA_4TH_GEN] under the matching Ecu group "
            "(fingerprints.py keeps them as raw bytes, so the b\"...\" form below is what the file needs):")
        for group, lines in additions.items():
            log(f"  # {group}")
            for line in lines:
                log(line)
    else:
        log("\nall reported firmware matches the Sienna table - no patch needed")

    out = Path(args.json) if args.json else Path(__file__).resolve().with_name(
        f"fw-probe-{time.strftime('%Y%m%d-%H%M%S')}.json")
    out.write_text(json.dumps({
        "vin": vin,
        "vin_unknown": vin == VIN_UNKNOWN,
        "ecu_addrs": [[a, b] for a, b in sorted(ecu_addrs)],
        "firmware": [{"ecu": f.ecu, "address": f.address, "subAddress": f.subAddress,
                      "bus": f.bus, "fw": bytes(f.fw).hex()} for f in car_fw],
        "match_fw_to_car": {"matched": matched, "candidates": sorted(candidates)},
        "sienna_diff": additions,
        "elapsed_sec": round(time.monotonic() - t0, 1),
    }, indent=2, default=str), encoding="utf-8")
    log(f"\nwrote {out}")

    set_obd_multiplexing(False)
    return 0 if matched else 1


if __name__ == "__main__":
    try:
        sys.exit(main())
    except KeyboardInterrupt:
        log("\ninterrupted")
        sys.exit(130)
