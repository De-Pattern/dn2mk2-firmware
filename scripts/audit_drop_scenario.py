#!/usr/bin/env python3
"""Audit pass 45 (F101): a failed save's slot is left out of the +Drive's directory page only until the next take is saved,
and the drop names a slot by the failed take's place alone, so another take in that slot at that place (another project's,
after a switch, also one that cut a save) is left out of the page and of the project's list.

Two parts, run from a firmware worktree (ROOT) whose build is BUILD.syx:

    python3 scripts/audit_drop_scenario.py make scripts/emu_waverider_menu.py scripts/audit_emu_drop.py
    PYTHONPATH=src:scripts DN2_OS=1.11 ../digikit/.venv/bin/python scripts/audit_drop_scenario.py syms LAYOUT.json

`make` copies the menu script with the scenarios auditdrop and auditdrop0 (the control: smp_unsaved_out 0, v1.22's
writes) beside losttake; `syms` adds to the gate's link16 layout (W.SPEC["layout"], written as ship_gate writes
link16_syms.json) the three C names the scenario calls and the layout does not export (smp_pl_drop_unsaved,
smp_pl_dir_commit, s_unsaved), from a compile of this tree's C, refused unless its C chunk is the committed one. Then,
with the gate's EMU_ENV (DT2_SECTIONS, DT2_MAIN_IMG, DNFW_EMU_FLAGS, DNFW_LOWTRAP, DNFW_HEAPTRAP):

    ../digikit/.venv/bin/python -u scripts/audit_emu_drop.py --root ROOT --build WORK/build \
        --snapshot ../digikit/out/snapshots/dn2-1.11/ui800M-v014.snap \
        --steps link16:LAYOUT.json:auditdrop,link16:LAYOUT.json:auditdrop0 --png-dir WORK/png

(WORK/build holds the build's section_3_MAIN_OS.bin.) About five minutes a scenario. The "faults" are the finding:
true on rel/v123 b496bff1; the control shows what v1.22's writes do.
"""
import json
import sys


def make(src, dst):
    t = open(src).read()
    t = _apply(t)
    open(dst, "w").write(t)


def _apply(t):
    exec(_RECIPE, {"t": t, "out": _OUT})
    return _OUT[0]


_OUT = [None]
_RECIPE = 'old = \'elif scenario in ("losttake", "losttake0"):\'\nassert t.count(old) == 1\nt = t.replace(old, \'elif scenario in ("losttake", "losttake0", "auditdrop", "auditdrop0"):\')\nanchor = \'        if scenario == "losttake":\\n            # B. item 6\'\nassert t.count(anchor) == 1\nblock = r\'\'\'        if scenario in ("auditdrop", "auditdrop0"):\n            # audit pass 45 (F101). auditdrop0: smp_unsaved_out 0 (v1.22\'s writes), the control\n            if scenario == "auditdrop0":\n                machine.write(syms["smp_unsaved_out"], struct.pack(">I", 0))\n\n            def drive_dir():\n                return b"".join(disk.get(STORE_SECTOR + 1 + k, bytes(512)) for k in range(SM.DATA_OFFSET // 512))\n\n            def drive_entry(pg_, s_):\n                return struct.unpack_from("<IIII", pg_, 8 + 16 * s_)\n\n            def hx(e_):\n                return [hex(x) for x in e_]\n            # 1. a save that fails (the DSP answers no SEND): its slot\'s entry stays in RAM, the page written without it\n            dsp["nosend"] = True\n            sF = rec_slot()\n            okF, addrF = save_take(sF, 2 << 20, 20000, 16000)\n            savedF = sval(long("smp_saved"))\n            dsp["nosend"] = False\n            run_until(lambda: False, 3000)\n            machine.write(SENTINEL + 0x3500, b"RENAMED\\0")    # any write of the page: another slot\'s name\n            n0w = io["writes"]\n            call("smp_name_set", sA, SENTINEL + 0x3500)\n            run_until(lambda: False, 300)\n            facts["1: a rename of another slot wrote the page"] = io["writes"] > n0w\n            pg1 = drive_dir()\n            facts["1: the save failed (-1), the take in RAM"] = savedF == -1 and entry_of(sF)[0] == addrF\n            facts["1: the +Drive\'s page does not name it (v1.23\'s fix)"] = drive_entry(pg1, sF)[:2] == (0, 0)\n            # 2. the next take, into the next empty slot, saved whole\n            sX = rec_slot()\n            okX, addrX = save_take(sX, 6 << 20, 20000)\n            savedX = sval(long("smp_saved"))\n            run_until(lambda: False, 3000)\n            pg2 = drive_dir()\n            facts["2: the next take saved (1), its own slot named"] = savedX == 1 and sX != sF and drive_entry(pg2, sX)[0] == addrX\n            faults["2: after it, the page names the failed take\'s frames again (never written)"] = drive_entry(pg2, sF)[0] == addrF\n            diag["X1"] = {"sF": sF, "sX": sX, "addrF": hex(addrF), "ram_F": hx(entry_of(sF)), "page1_F": hx(drive_entry(pg1, sF)),\n                          "page2_F": hx(drive_entry(pg2, sF)), "page2_X": hx(drive_entry(pg2, sX))}\n            # 3. another failed save (slot sY), then the pool as a project switch leaves it (pools.c apply(): the project\'s\n            #    directory copied into DIR, then smp_pl_dir_commit): that project\'s own take, saved, in slot sY at the\n            #    same place (each project\'s first take goes to the area\'s largest free stretch), 12,000 frames\n            dsp["nosend"] = True\n            sY = rec_slot()\n            okY, addrY = save_take(sY, 10 << 20, 20000, 16000)\n            savedY = sval(long("smp_saved"))\n            dsp["nosend"] = False\n            run_until(lambda: False, 3000)\n            other = (addrY, 12000, 0x3F800000, 1)\n            machine.write(SM.MIRROR + 8 + 16 * sY, struct.pack("<IIII", *other))\n            rc = fn("smp_pl_dir_commit", long("smp_hi"))\n            pg3 = drive_dir()\n            facts["3: the second failed save (-1); the commit answers 0"] = savedY == -1 and rc == 0\n            faults["3: the other project\'s saved take in that slot is left out of the +Drive\'s page"] = drive_entry(pg3, sY)[:2] == (0, 0)\n            # and the project\'s list: pools.c snapshot() drops it from its copy the same way (smp_pl_drop_unsaved on W_DIR)\n            scr = SENTINEL + 0x6000\n            machine.write(scr, bytes(machine.read(SM.MIRROR, SM.DATA_OFFSET)))\n            call("smp_pl_drop_unsaved", scr)\n            lst = struct.unpack_from("<IIII", machine.read(scr, SM.DATA_OFFSET), 8 + 16 * sY)\n            faults["3: and out of the project\'s list (snapshot\'s copy)"] = lst[:2] == (0, 0)\n            call("smp_pl_read_image")\n            facts["3: the image reads back (header and page agree)"] = long("smp_dir_ok") == 1\n            faults["3: after a power-on read the slot is empty"] = entry_of(sY)[:2] == (0, 0)\n            diag["X2"] = {"sY": sY, "addrY": hex(addrY), "page3_Y": hx(drive_entry(pg3, sY)), "list_Y": hx(lst),\n                          "ram_after_read": hx(entry_of(sY))}\n            # 4. a save cut by a project switch (pools.c waits six seconds, then smp_pl_idle(1) ends a save that still runs,\n            #    smp_saved -1): then, as apply() does, the next project\'s directory in DIR and smp_pl_dir_commit; that project\'s\n            #    own take in the cut take\'s slot, at its place (9,000 frames)\n            machine.write(syms["smp_saved"], bytes(4))\n            sZ = rec_slot()\n            placeZ = 14 << 20\n            rec_offZ = SM.REC_OFFSET + placeZ\n            for k in range(20000 // 2):\n                pool[rec_offZ // 4 + k] = rng.randrange(1 << 32)\n            call("smp_count_cover", sZ)\n            call("smp_save_recording", sZ, placeZ, 20000, 1)\n            run_until(lambda: False, 20)\n            midZ = sval(long("smp_saved")) == 0\n            fn("smp_pl_idle", 1)\n            savedZ = sval(long("smp_saved"))\n            addrZ = base + rec_offZ\n            machine.write(SM.MIRROR + 8 + 16 * sZ, struct.pack("<IIII", addrZ, 9000, 0x3F800000, 1))\n            rc4 = fn("smp_pl_dir_commit", long("smp_hi"))\n            pg4 = drive_dir()\n            facts["4: a save under way, ended by the switch\'s force (-1); the commit answers 0"] = midZ and savedZ == -1 and rc4 == 0\n            faults["4: the next project\'s take in that slot at that place is left out of the page"] = drive_entry(pg4, sZ)[:2] == (0, 0)\n            diag["X3"] = {"sZ": sZ, "addrZ": hex(addrZ), "mid": midZ, "saved": savedZ, "page4_Z": hx(drive_entry(pg4, sZ))}\n\'\'\'\nt = t.replace(anchor, block + anchor)\nout[0] = t\n'


def syms(out):
    sys.path.insert(0, "scripts")
    import gen_waverider_code as G
    from dnfw.cli.files import read_image
    from dnfw.waverider import coldfire as CF
    cap = []

    def cp(*a, **k):
        r = G.cpage.compile_page(*a, **k)
        cap.append(r)
        return r
    stock = G.load(read_image(G.STOCK)).container.find(3).unpack()
    built = CF.compose(stock, G.assemble, cp)
    js = json.load(open("src/dnfw/mods/waverider_code.json"))
    if built["c_chunk"]["code"].hex() != js["c_chunk"]["code"]:
        raise SystemExit("this compile's C chunk is not the committed one: its addresses would be wrong")
    lay = json.load(open(out))
    for n in ("smp_pl_drop_unsaved", "smp_pl_dir_commit", "s_unsaved"):
        lay[n] = cap[0][1][n]
    json.dump(lay, open(out, "w"))


if __name__ == "__main__":
    if sys.argv[1] == "make":
        make(sys.argv[2], sys.argv[3])
    elif sys.argv[1] == "syms":
        syms(sys.argv[2])
