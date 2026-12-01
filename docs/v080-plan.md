# v0.80 plan (2026-12-01)

## 1. Stock's title-bar pop-up over our pages (the KB Octave bug, v0.79's known issue)
Stock's parameter pages show a pop-up in the title bar through `popup_show(P, fmt, ...)`
(`0x400562E6`; P = the global holder `*(u32 *)0x446478c8`, vtable `0x401decc4`; visible while
`P+76 > 0`, `0x40055BAC`). Our pages are drawn after stock's, so the pop-up is hidden under them.
Fix: after `wr_screen` draws our page, draw the pop-up view again over it (its draw slot from the
vtable). Gate: `dialogs` gains a case: KEYBOARD (and UP in KEYBOARD mode) on a mod page shows the
pop-up's pixels exactly as on a stock page.

## 2. SLCE / LEN read-outs on the SLICE page, as the Digitakt II does (owner, 2026-12-01)
The DT2 OS (1.16/1.17 MAIN OS) names these parameters "Slice Select" and "Slice Length" in its
parameter-name table (with "Slice Grid") and, turning a knob on a parameter page, shows
"%s=%s" in the title-bar pop-up. The DN2's stock ParameterPageView does the same, through the same
call (`0x40067820`: `popup_show(*(a2 + 108), "%s=%s", name, value)`). So the read-out is stock's
own pop-up, called by our SLCE / LEN knob handler with "Slice Select" / "Slice Length" and the
value as the DT2 formats it (1-based slice number; LEN in slices). It looks and times exactly like
every stock read-out, and depends on item 1 to be seen over our page.
Gate: turning SLCE and LEN shows "Slice Select=N" / "Slice Length=N" (pixels against a stock
page's pop-up of the same text), and it ends on stock's countdown.

## 3. AUTO-PREVIEW in the +DRIVE browser (owner, 2026-12-01)
DT2 SamplePicker strings: "ASSIGN SAMPLE \x9b %c%03d", "ASSIGN TO %c%03d", "AUTO-PREVIEW \x16"
(on) / "AUTO-PREVIEW \x15" (off). The DN2's font has the same check-box glyphs (stock's "SHOW ALL
SLOTS \x16/\x15"). Ours: an AUTO-PREVIEW row in the browser's action menu with the stock glyph;
YES toggles it; kept with the mod's settings. With it on, a move onto a sample row previews it
(the existing preview path, fb_pv), a new move stops the last one; folders and the top level
preview nothing. To match the DT2's feel: the preview starts on the move, not after a delay;
holding an arrow (the repeat) previews only where it stops (no burst of starts).
Gate: the browser step gains AUTO-PREVIEW on/off: on, DOWN onto a sample starts its preview (the
DSP command sent once), the next DOWN stops it and starts the next; off, nothing previews; a held
DOWN starts one preview, where it stops.
