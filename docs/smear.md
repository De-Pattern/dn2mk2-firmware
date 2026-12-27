# SMEAR (machine type 32)

A looper of clouds: the sample's loop played like tape (PLAY), scattered as grains (up to ten at once), or both. Its engine comes from this
project's sibling firmware; the keyframe time stretch is after heavylight's Capicola. It reads any sample a sample machine can: banks A to D
and the FLEX buffers. A stereo sample plays as the mean of its two sides.

| Page 1 | | Page 2 | |
|---|---|---|---|
| TUNE | pitch, with the note | OVLP | how far the grains overlap |
| SPD | the read speed, -4 to +4; the middle stands still (FRZ) | SPRY | how far they scatter round the read point |
| BLND | tape to grains | PRND | random pitch, a grain at a time |
| SAMP | the sample | WIN | the grain's shape: GAUS, BHAR, EXPO, TRI, RAMP, SINC, RECT |
| STRT, SIZE | the loop | STRT, SIZE, DENS | as on page 1 |
| DENS | how many grains | FRZ | holds the read point |
| LEV | level | | |

A note loops until the next one on its track: one SMEAR voice a track. A track starts on one voice when it becomes SMEAR.

## In the source
- `src/dnfw/smear`: the engine (`live.py` the reference, `program.py` and `stage.py` the DSP code, `glue.py` its reading of the frame, `params.py`
  the numbers the ColdFire shares). `scripts/gen_smear_asm.py` writes `csrc/waverider/sharc/smear.asm`, which runs after `smp.asm` and before the
  shared tail. The FFT vocoder of the original is off (`ddr.VOC_ON`): no code or tables of it ship.
- Type 32: the first number neither firmware had used. 21 to 31 are no machine here, and a stored sound with one loads as FM TONE.
- Pages: `smp_page.c` (`smr_icon`, `smr_cloud`: the cloud answers the knobs and follows the read point, it is not the DSP's own grains), `fmt.c`.
- Guard: its last cost x 1.25, 32,000 cycles at least on a note, held back from PERC's time (`perc.guard.perc_limit`). Runner's figures: 3.6 % of
  a block at its defaults, 9.6 % with DENS and OVLP at 127, where heavy PERC cymbals beside it lose hits.
- Gate: `test_smear*.py`, SHARC part `smear` (bit-exact, and a crowded kit with its control), ColdFire step `smearpage`.
