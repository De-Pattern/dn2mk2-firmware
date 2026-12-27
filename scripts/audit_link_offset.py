"""Stability audit pass 36 (F85): where does a fast-link packet whose word offset has bit 31 set write?

`dnfw.sampler.program.tdm_rx` writes a packet that checks out (every unit tagged, MAGIC, the 16-bit sum, count <= 124)
when its words lie "in the pool": end <= the command block, or offset >= the command block's end and end <= POOL_WORDS,
or exactly the command block. The compares are signed (COMP, `s32`) and the offset is never compared with 0, so an
offset with bit 31 set passes the first test (its end is negative), and `pool + 4 x offset` wraps: offset 0x9F0B8140
gives 0x84000000 + 0x7C2E0500 = 0x002E0500, ping.asm's code in L1, which every block runs.

The scene (the runner's step `tdm` replaced, the same frames and hooks as `step_tdm`): block 2 carries a packet of 124
words 0xA5A5A5A5 at that offset, block 4 one at an ordinary stretch of the pool. After the run the words at 0x2e0500 are
read back and compared with ping's object as built, and the ordinary stretch with what was sent. `--offset HEX` picks
another offset for block 2. A measurement, not a gate step.

    pypy scripts/audit_link_offset.py --image ../Digitone_II_OS1.11.syx --digikit ../digikit-wt-sharcemu
"""
from __future__ import annotations

import pathlib
import struct
import sys

HERE = pathlib.Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import sharc_waverider_m5 as R                            # noqa: E402
from sharc_waverider_m5 import dsp, m2, SM, SL            # noqa: E402

BAD_OFF = 0x9F0B8140
OUT: dict = {}


def scene(init, sound, machines, blocks) -> dict:
    n = 8
    good_w = (SM.DATA_OFFSET + 0x20000) // 4
    payload = [0xA5A5A5A5] * SM.RX_WORDS
    good = [0x10000 * k + 0x1234 for k in range(SM.RX_WORDS)]
    ONE = SM.TYPE_OF["ONESHOT"]
    st = {"b": 0}

    def at_dispatch(r):
        b = st["b"]
        pg = (m2.word(r.state, SM.TDM_PAGE) or 0) & 1
        rx = SM.TDM_RX + (pg << 11) + 32
        u = None
        if b == 2:
            u = SL.rx_units(BAD_OFF, payload, b)
        elif b == 4:
            u = SL.rx_units(good_w, good, b)
        if u is not None:
            for o, w in SL.rx_page(u, high=True).items():
                m2.poke(r.state, rx + o, w)
        else:
            for o in range(0, 32 * 64, 64):           # stock's zeros in slots 8..15
                for k in range(8):
                    m2.poke(r.state, rx + o + 4 * k, 0)
        st["b"] += 1

    def frames(b):
        return R.base_frame(sound, machines, t0=ONE, trigger=(b == 1), overrides=R.smp_words({SM.SAMP_REC: 1})).to_bytes()
    run = R.run_blocks(init, frames, n, extra_hooks={R.m3.DISPATCH: at_dispatch})
    ok = run["ok"]
    s = run["state"].state if ok else None
    code = dsp.objects()["ping"]
    nw = (len(code) + 3) // 4
    built = list(struct.unpack(f"<{nw}I", code + bytes(4 * nw - len(code))))
    at = (dsp.SMP_POOL_DDR + 4 * BAD_OFF) & 0xFFFFFFFF
    got = [(m2.word(s, dsp.PING_CODE_DM + 4 * i) or 0) & 0xFFFFFFFF for i in range(nw)] if ok else []
    order = [(m2.word(s, dsp.ORD_DM + 4 * i) or 0) & 0xFFFFFFFF for i in range(8)] if ok else []
    pool = [(m2.word(s, dsp.SMP_POOL_DDR + 4 * (good_w + k)) or 0) & 0xFFFFFFFF for k in range(SM.RX_WORDS)] if ok else []
    k = run.get("state")
    good_n = (m2.word(s, SM.LINK_DM + 4 * SM.LINK_WORDS.index("good")) or 0) if ok else None
    OUT.update({"ran": ok, "offset": hex(BAD_OFF), "lands_at": hex(at), "ping_at": hex(dsp.PING_CODE_DM),
                "ping_words": nw, "ping_words_changed": sum(1 for a, b in zip(got, built) if a != b),
                "ping_words_now_payload": sum(1 for a in got if a == 0xA5A5A5A5),
                "voice_order_words_payload": sum(1 for a in order if a == 0xA5A5A5A5),
                "ordinary_packet_written": pool == good, "packets_counted_good": good_n})
    print(f"\n  a packet at word offset {BAD_OFF:#x} lands at {at:#x} (ping.asm: {dsp.PING_CODE_DM:#x}, {nw} words): "
          f"{OUT['ping_words_changed']} of ping's words changed, {OUT['ping_words_now_payload']} hold the packet's data; "
          f"the voice order's first 8 words: {OUT['voice_order_words_payload']} hold it; the ordinary packet written: "
          f"{OUT['ordinary_packet_written']}; packets the DSP counted good: {good_n}", flush=True)
    return {"ok": ok, **OUT}


def main() -> None:
    global BAD_OFF
    argv = sys.argv[1:]
    if "--offset" in argv:
        k = argv.index("--offset")
        BAD_OFF = int(argv[k + 1], 16)
        del argv[k:k + 2]
    R.step_tdm = scene
    R.main(argv + ["--steps", "tdm"])
    print("LINK-OFFSET " + ("WRITES OVER CODE" if OUT.get("ping_words_changed") else "NOTHING OVER CODE") + f" {OUT}")


if __name__ == "__main__":
    main()
