#!/usr/bin/env bash
# Audit pass 47: the break cases through the gate's own harness (emu_waverider_menu.py, `call:` and `poke:` steps), with the
# gate's EMU_ENV, on a tree (ROOT) and v1.24's MAIN OS (BDIR). One process a case, as the gate runs a step.
#   bash audit_exctrap_harness.sh ROOT BDIR OUTDIR
set -u
ROOT=$1; BDIR=$2; OUT=$3; mkdir -p "$OUT"
cd "$ROOT"
export DT2_SECTIONS=$(realpath ../sec111) DT2_MAIN_IMG=$(realpath ../sec111)/section_3_MAIN_OS.bin
export DNFW_EMU_FLAGS='{"weakptr": false}' DNFW_LOWTRAP=1 DNFW_HEAPTRAP=1 DNFW_EXCTRAP=1
SNAP=$(realpath ../digikit/out/snapshots/dn2-1.11/ui800M-v014.snap)
declare -A C=(
 [hang]="call:0x40001be0"
 [stop]="call:0x40074c30"
 [halt]="call:0x4000056e"
 [own_illegal]="poke:0x46A30000:4afc4e75,call:0x46A30000"
 [own_low_write]="poke:0x46A30000:23c0000001004e75,call:0x46A30000"
 [own_low_read]="poke:0x46A30000:2039000001004e75,call:0x46A30000"
 [stock_memcpy_low_write]="call:0x40134490:0x100:0x46A30000:16"
 [stock_memcpy_low_read]="call:0x40134490:0x46A30100:0x100:16"
)
for k in hang stop halt own_illegal own_low_write own_low_read stock_memcpy_low_write stock_memcpy_low_read; do
  ../digikit/.venv/bin/python -u scripts/emu_waverider_menu.py --root . --build "$BDIR" --snapshot "$SNAP" \
     --steps "${C[$k]}" --png-dir "$OUT/$k" --json "$OUT/$k.json" > "$OUT/$k.log" 2>&1
  rc=$?
  line=$(grep -m1 -E "^  call 0x|RuntimeError|Runaway|EXCTRAP FAIL|LOWTRAP FAIL" "$OUT/$k.log" | cut -c1-200)
  trap=$(grep -m1 -oE "^(EXCTRAP|LOWTRAP|HEAPTRAP) FAIL" "$OUT/$k.log")
  err=$(grep -m1 -oE "RuntimeError: guest call .{0,120}" "$OUT/$k.log")
  printf '%-24s rc %-3s trap %-14s %s | %s\n' "$k" "$rc" "${trap:--}" "$(grep -m1 -E '^  call 0x' "$OUT/$k.log" | cut -c1-90)" "${err:-}"
done
