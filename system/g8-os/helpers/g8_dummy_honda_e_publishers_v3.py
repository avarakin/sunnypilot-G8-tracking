#!/usr/bin/env python3
"""G8 dummy-onroad publisher v3 (rebuilt 2026-12-05): fake pandaStates + minimal
CAN so card gets past recv_one_retry with SKIP_FW_QUERY. Bench/UI only."""
import time
from cereal import messaging, log

def main():
    pm = messaging.PubMaster(['pandaStates', 'can'])
    i = 0
    while True:
        msg = messaging.new_message('pandaStates', size=1, valid=True)
        p = msg.pandaStates[0]
        p.pandaType = log.PandaState.PandaType.blackPanda
        p.ignitionLine = True
        p.harnessStatus = log.PandaState.HarnessStatus.normal
        p.controlsAllowed = False
        pm.send('pandaStates', msg)

        cm = messaging.new_message('can', size=6, valid=True)
        for k in range(6):
            c = cm.can[k]
            c.address = 0x200 + k
            c.src = 0
            c.dat = b'\x00' * 8
        pm.send('can', cm)

        i += 1
        time.sleep(0.05)

if __name__ == '__main__':
    main()
