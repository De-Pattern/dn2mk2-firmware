"""Audit pass 46 (F102): copy scripts/emu_waverider_menu.py with a tracer on stock's audio ISR's rte (ISR_RTE) when
AUDIT_RTE=OUT.json is set: the frame it pops (format/SR long, PC long), the blocks run after it until guest_call returns,
the memory written in that window (count, pages, the first few), SR before and after each ISR call (AUDIT_SR=1); and
trial AZ when AUDIT_ISR_FRAME=1: the ISR entered with the exception frame the CPU pushes (as the file's own seq: step).

    python3 scripts/audit_emu_rte.py scripts/emu_waverider_menu.py scripts/audit_emu_rte_run.py

then run audit_emu_rte_run.py exactly as the gate runs emu_waverider_menu.py (its EMU_ENV, --root, --build, --snapshot,
--steps ...). With neither variable set it is the gate's file plus two unused definitions."""
import sys
src, dst = sys.argv[1], sys.argv[2]
t = open(src).read()
anchor = "    guest_call.returned = returned\n"
assert t.count(anchor) == 1
block = r'''
    import os as _aos
    if _aos.environ.get("AUDIT_RTE"):
        import atexit as _aex
        from unicorn import UC_HOOK_BLOCK as _HB, UC_HOOK_MEM_WRITE as _HW, UC_HOOK_CODE as _HC
        _rt = {"rte": 0, "frames": {}, "pcs": {}, "a7_after": {}, "blocks_after": {}, "writes_after": 0, "wpages": {},
               "wfirst": [], "first_blocks": {}, "last_before_sentinel": {}, "unreturned": 0, "sp_at_rte": {}}
        _st = {"on": False, "n": 0, "fb": None, "last": None}

        def _a_rte(uc_, address, size, user):
            sp_ = uc_.reg_read(K.UC_M68K_REG_A7)
            fmt = struct.unpack(">I", bytes(uc_.mem_read(sp_, 4)))[0]
            pc_ = struct.unpack(">I", bytes(uc_.mem_read(sp_ + 4, 4)))[0]
            _rt["rte"] += 1
            _rt["frames"][hex(fmt)] = _rt["frames"].get(hex(fmt), 0) + 1
            _rt["pcs"][hex(pc_)] = _rt["pcs"].get(hex(pc_), 0) + 1
            _rt["sp_at_rte"][hex(sp_)] = _rt["sp_at_rte"].get(hex(sp_), 0) + 1
            if _st["on"]:
                _rt["unreturned"] += 1
            _st.update(on=True, n=0, fb=None, last=None, sp=sp_)
        uc.hook_add(_HC, _a_rte, begin=ISR_RTE, end=ISR_RTE)

        def _a_blk(uc_, address, size, user):
            if not _st["on"]:
                return
            if _st["fb"] is None:
                _st["fb"] = address
                a7 = uc_.reg_read(K.UC_M68K_REG_A7)
                k = "sp+8" if a7 == _st["sp"] + 8 else hex(a7)
                _rt["a7_after"][k] = _rt["a7_after"].get(k, 0) + 1
                _rt["first_blocks"][hex(address)] = _rt["first_blocks"].get(hex(address), 0) + 1
            if address == SENTINEL:
                _st["on"] = False
                n = _st["n"]
                b = "0" if n == 0 else "1" if n == 1 else "2-9" if n < 10 else "10-999" if n < 1000 else "1000+"
                _rt["blocks_after"][b] = _rt["blocks_after"].get(b, 0) + 1
                lk = hex(_st["last"]) if _st["last"] is not None else "none"
                _rt["last_before_sentinel"][lk] = _rt["last_before_sentinel"].get(lk, 0) + 1
                return
            _st["n"] += 1
            _st["last"] = address
            if len(_rt["trail"]) < 4000 and _rt["rte"] <= 2:
                _rt["trail"].append(hex(address))
        uc.hook_add(_HB, _a_blk)

        def _a_w(uc_, access, address, size, value, user):
            if not _st["on"]:
                return
            _rt["writes_after"] += 1
            _st["ew"] = _st.get("ew", 0) + 1
            pg = hex(address & ~0xFFF)
            _st.setdefault("epages", {})[pg] = _st.setdefault("epages", {}).get(pg, 0) + 1
            _rt["wpages"][pg] = _rt["wpages"].get(pg, 0) + 1
            if len(_rt["wfirst"]) < 40:
                _rt["wfirst"].append([hex(uc_.reg_read(K.UC_M68K_REG_PC)), hex(address), size, hex(value & 0xFFFFFFFF)])
        uc.hook_add(_HW, _a_w)

        def _a_dump():
            out_ = _aos.environ["AUDIT_RTE"]
            def top(d, n=25):
                return dict(sorted(d.items(), key=lambda kv: -kv[1])[:n])
            for k in ("frames", "pcs", "a7_after", "first_blocks", "last_before_sentinel", "wpages", "sp_at_rte"):
                _rt[k] = top(_rt[k])
            open(out_, "w").write(json.dumps(_rt, indent=1))
        _aex.register(_a_dump)
        _rt["episodes"] = []
        _rt["trail"] = []
        _orig_gc = guest_call

        _rt["sr"] = {}

        def guest_call(fn, *args, **kw):
            _st["ew"] = 0
            _st["epages"] = {}
            sr0 = uc.reg_read(K.UC_M68K_REG_SR) if fn == ISR and _aos.environ.get("AUDIT_SR") else None
            try:
                return _orig_gc(fn, *args, **kw)
            finally:
                if sr0 is not None:
                    k_ = f"{sr0 & 0xFF00:#06x}->{uc.reg_read(K.UC_M68K_REG_SR) & 0xFF00:#06x}"
                    _rt["sr"][k_] = _rt["sr"].get(k_, 0) + 1
                if _st["on"]:
                    if len(_rt["episodes"]) < 400:
                        _rt["episodes"].append({"fn": hex(fn), "blocks": _st["n"], "writes": _st["ew"], "last": hex(_st["last"] or 0),
                                                "pages": dict(sorted(_st["epages"].items()))})
                    _st["on"] = False
        guest_call.returned = returned
'''
t = t.replace(anchor, anchor + block)
old = '''        machine.write(sp, struct.pack(">I", SENTINEL) + b"".join(struct.pack(">I", x) for x in args))
        machine.write(SENTINEL, bytes.fromhex("4e714e71"))'''
assert t.count(old) == 1
new = '''        if fn == ISR and os.environ.get("AUDIT_ISR_FRAME"):      # audit trial AZ: the frame the CPU pushes (format 4, vector 191)
            machine.write(sp, struct.pack(">HHI", 0x4000 | (191 << 2), 0x2000, SENTINEL))
        else:
            machine.write(sp, struct.pack(">I", SENTINEL) + b"".join(struct.pack(">I", x) for x in args))
        machine.write(SENTINEL, bytes.fromhex("4e714e71"))'''
t = t.replace(old, new)
open(dst, "w").write(t)
