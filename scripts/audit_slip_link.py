"""Stability audit (docs/qa/STABILITY-AUDIT.md, F28 and F35): what a slipped page does to the sample link.

Our fast link uses the same page word as stock's output, DM(0x268a38): the DSP reads the ColdFire's packet from the
receive page it names (tdm_rx) and writes its own into the transmit page it names (tdm_tx). After a lost block (F28)
that word names the page the DMA is filling or sending at that moment. A packet is one page, 32 rows of 8 units, and
checks out only whole: row 0 has its sequence number, row 31 its sum.

    python scripts/audit_slip_link.py [--words N]

The real tdm_rx, verify_step, recorder and tdm_tx (the host model: one program for the model and the assembled text)
run block by block against a model of the two pages. ROWS is how many of the 32 rows the DMA has passed when our code
reads or writes the page; a unit's value is not known, so it is swept. The loader is link.c's: a chunk's packets,
six periods, VERIFY sent eight times, the two sums compared, seven tries. A model, not a unit.

  idle slots   "zero": stock clears slots 8..15 every period (no audio coming from the computer);
               "stale": it does not (USB audio playing to the unit), so the last two packets are sent again and again
"""
from __future__ import annotations

import argparse
import pathlib
import sys

HERE = pathlib.Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent / "src"))
from dnfw.sampler import live as SL                  # noqa: E402
from dnfw.sampler import machines as SM              # noqa: E402
from dnfw.sampler import program as P                # noqa: E402

TRIES, REPEAT = 7, 8                                 # link.c: l_tries > 6 stops; CMD_REPEAT


class Wire:
    """the two pages each way and the DSP's side of them. SLIPPED: the page word is one behind"""

    def __init__(self, rows: int, slipped: bool, stale: bool):
        self.h = SL.Harness(0)
        self.rows, self.slipped, self.stale = rows, slipped, stale
        self.n = 0                                   # the frame now on the wire
        self.sent = {-2: {}, -1: {}}                 # frame -> the page the ColdFire sent in it
        self.tx_old = [{}, {}]                       # the transmit pages as last written
        self.heard = self.deaf = 0

    def frame(self, units=None):
        """one frame: UNITS the ColdFire's packet on the wire during it; the block that runs during it"""
        h, n = self.h, self.n
        page = SL.rx_page(units) if units else dict(self.sent[n - 2]) if self.stale else {}
        self.sent[n] = page
        fill = n & 1                                 # the page the DMA fills and sends in frame n
        use = fill if self.slipped else fill ^ 1
        h.mem.put(SM.TDM_PAGE, use)
        base = SM.TDM_RX + (use << 11) + 32
        old, new = self.sent[n - 2], self.sent[n]    # what the filling page held, what comes into it
        whole = self.sent[n - 1]
        for r in range(32):
            src = (new if r < self.rows else old) if self.slipped else whole
            for k in range(8):
                o = 64 * r + 4 * k
                h.mem.put(base + o, src.get(o, 0))
        tx = SM.TDM_TX + (use << 11) + 56
        P.run_recorder(h.L, h.mem)
        now = {64 * r + 4 * k: h.mem.get(tx + 64 * r + 4 * k) for r in range(32) for k in range(2)}
        out = {o: (self.tx_old[use].get(o, 0) if self.slipped and o // 64 < self.rows else w) for o, w in now.items()}
        self.tx_old[use] = now
        ok = SL.pos_decode(lambda o: out[o]) is not None or SL.tx_decode(lambda o: out[o]) is not None
        self.heard += ok
        self.deaf += not ok
        self.n += 1
        self.sent.pop(n - 3, None)

    def counts(self):
        g = self.h.mem.get
        return g(P.LK["good"]), g(P.LK["nbad"])


def load(w: Wire, words: int, heal_at: int | None = None):
    """link.c's load of one chunk -> (tries used, loaded?). HEAL_AT: the try before which the page is put right"""
    data = [(k * 2654435761 + 12345) & 0xFFFFFFFF for k in range(words)]
    sa = sb = 0
    for x in data:
        sa = (sa + x) & 0xFFFFFFFF
        sb = (sb + sa) & 0xFFFFFFFF
    base, seq, cmd = SM.DATA_OFFSET // 4, 0, 100
    for k in range(6):                               # the command block as an earlier command left it
        w.h.mem.put(w.h.L.pool + SM.CMD_OFFSET + 4 * k, 0)
    for t in range(1, TRIES + 1):
        if heal_at == t:
            w.slipped = False
        for at in range(0, words, SM.RX_WORDS):
            w.frame(SL.rx_units(base + at, data[at:at + SM.RX_WORDS], seq))
            seq += 1
        for _ in range(6):
            w.frame()
        cmd += 1
        for _ in range(REPEAT):
            w.frame(SL.rx_units(SM.CMD_OFFSET // 4, [cmd, SM.CMD_VERIFY, base, words, 0, 0], seq))
            seq += 1
        for _ in range(words // SM.VERIFY_CHUNK + 8):     # (link.c waits a second; nothing more comes after this)
            w.frame()
            st = w.h.status()
            if st[14] == cmd & 0xFFFF:
                break
        if st[14] == cmd & 0xFFFF and (st[10] | st[11] << 16) == sa and (st[12] | st[13] << 16) == sb:
            return t, True, "answered, right"
        why = "answered, the sums wrong" if st[14] == cmd & 0xFFFF else "VERIFY never arrived"
    return t, False, why


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--words", type=int, default=2480, help="words of the chunk (the real one: 16,384)")
    a = ap.parse_args()
    print(f"one chunk of {a.words} words, {-(-a.words // SM.RX_WORDS)} packets, then VERIFY (tree {HERE.parent.name})")
    print("page     idle slots  rows passed  chunk       tries  packets good / bad  why                         "
          "DSP's packets the ColdFire reads")
    for stale in (False, True):
        for slipped, rows in ((False, 0), *((True, r) for r in (0, 1, 4, 8, 16, 24, 31))):
            w = Wire(rows, slipped, stale)
            tries, ok, why = load(w, a.words)
            good, bad = w.counts()
            print(f"{'SLIPPED' if slipped else 'right':8s} {'stale' if stale else 'zero':10s}  "
                  f"{rows if slipped else '-':>11}  {'loaded' if ok else 'NOT LOADED':10s}  {tries:5d}  {good:7d} / {bad:<8d}  {why:26s}  "
                  f"{w.heard} of {w.heard + w.deaf}")
            sys.stdout.flush()
    w = Wire(12, True, False)
    tries, ok, why = load(w, a.words, heal_at=3)
    print(f"slipped, the page put right before try 3: {'loaded' if ok else 'NOT LOADED'} on try {tries}")


if __name__ == "__main__":
    main()
