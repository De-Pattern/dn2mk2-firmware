# Each machine's cost: the worst block, not the mean (2026-12-11)

From `scripts/audit_cost_blocks.py` on `main` (v0.96's DSP program) in the SHARC runner; raw rows in
`docs/qa/data/cost-blocks-2026-12-11.txt`. One voice, a note at block 1, less a run with nothing sounding.
est = instructions + 0.9 x (4 x L2 + 10 x DDR) accesses of our code, the gate's memory clock.

- **mean** is what `step_cost` / `step_costsweep` report: the sum over 8 blocks divided by 8.
- **worst** is the costliest single block of the run.
- **heaviest** is the worst block at the heaviest setting run: for PERC, the defaults with every track effect
  on; for the Monomachine machines, every knob at its top.
- The first 14 machines measured ran 10 blocks, the other 28 ran 8. A machine whose cost is still rising at
  block 7 (TRX-XT is one) may cost more later; a longer run per machine is still to do.
- Not covered: knobs moving during a note, random settings, a machine change, chords. So this is a floor
  for each machine's worst case, not the worst case.

| machine | mean (defaults) | worst (defaults) | worst / mean | heaviest | % of a frame |
|---|---|---|---|---|---|
| TRX-CY | 23,101 | 33,943 | 1.47 | 39,254 | 5.9 |
| TRX-BD | 1,681 | 2,448 | 1.46 | 7,759 | 1.2 |
| EFM-CY | 21,854 | 30,024 | 1.37 | 35,335 | 5.3 |
| PI-SD | 16,991 | 23,500 | 1.38 | 28,811 | 4.3 |
| PI-HH | 9,432 | 15,916 | 1.69 | 21,227 | 3.2 |
| GND-SN | 1,619 | 2,714 | 1.68 | 8,025 | 1.2 |
| SID 6581 | 8,157 | 11,537 | 1.41 | 12,421 | 1.9 |
| DPRO-WAVE | 13,476 | 18,641 | 1.38 | 18,771 | 2.8 |
| DPRO-DDRW | 14,688 | 20,505 | 1.40 | 20,505 | 3.1 |
| DPRO-DENS | 8,153 | 11,706 | 1.44 | 39,320 | 5.9 |
| VO-6 | 21,286 | 33,907 | 1.59 | 40,902 | 6.1 |
| FM+STAT | 9,031 | 12,794 | 1.42 | 12,798 | 1.9 |
| FM+PAR | 13,456 | 18,744 | 1.39 | 18,748 | 2.8 |
| FM+DYN | 9,106 | 12,949 | 1.42 | 12,957 | 1.9 |
| TRX-B2 | 3,905 | 5,770 | 1.48 | 11,081 | 1.7 |
| TRX-SD | 5,210 | 7,599 | 1.46 | 12,910 | 1.9 |
| TRX-XT | 1,314 | 2,654 | 2.02 | 7,965 | 1.2 |
| TRX-CP | 22,201 | 31,546 | 1.42 | 36,857 | 5.5 |
| TRX-RS | 4,753 | 6,728 | 1.42 | 12,039 | 1.8 |
| TRX-CB | 6,717 | 16,859 | 2.51 | 22,170 | 3.3 |
| TRX-CH | 13,971 | 19,994 | 1.43 | 25,305 | 3.8 |
| TRX-OH | 13,980 | 20,044 | 1.43 | 25,355 | 3.8 |
| TRX-MA | 18,583 | 26,252 | 1.41 | 31,563 | 4.7 |
| TRX-CL | 4,715 | 6,878 | 1.46 | 12,189 | 1.8 |
| TRX-XC | 1,282 | 2,681 | 2.09 | 7,992 | 1.2 |
| TRX-S2 | 15,688 | 24,101 | 1.54 | 29,412 | 4.4 |
| EFM-BD | 11,639 | 16,179 | 1.39 | 21,490 | 3.2 |
| EFM-SD | 13,783 | 19,091 | 1.39 | 24,402 | 3.7 |
| EFM-XT | 13,511 | 18,714 | 1.39 | 24,025 | 3.6 |
| EFM-CP | 14,235 | 19,701 | 1.38 | 25,012 | 3.8 |
| EFM-RS | 16,938 | 23,351 | 1.38 | 28,662 | 4.3 |
| EFM-CB | 17,671 | 24,321 | 1.38 | 29,632 | 4.4 |
| EFM-HH | 12,151 | 16,970 | 1.40 | 22,281 | 3.3 |
| GND-NS | 1,426 | 2,356 | 1.65 | 7,667 | 1.2 |
| GND-IM | 802 | 1,826 | 2.28 | 7,137 | 1.1 |
| PI-BD | 15,099 | 20,904 | 1.38 | 26,215 | 3.9 |
| PI-MT | 17,463 | 24,114 | 1.38 | 29,425 | 4.4 |
| PI-ML | 18,200 | 24,937 | 1.37 | 30,248 | 4.5 |
| PI-MA | 9,154 | 13,077 | 1.43 | 18,388 | 2.8 |
| PI-RS | 16,715 | 23,130 | 1.38 | 28,441 | 4.3 |
| PI-RC | 10,286 | 16,210 | 1.58 | 21,521 | 3.2 |
| PI-CC | 10,599 | 17,561 | 1.66 | 22,872 | 3.4 |

Heaviest five: VO-6 40,902, DPRO-DENS 39,320, TRX-CY 39,254, TRX-CP 36,857, EFM-CY 35,335.
Lightest five: TRX-XC 7,992, TRX-XT 7,965, TRX-BD 7,759, GND-NS 7,667, GND-IM 7,137.
