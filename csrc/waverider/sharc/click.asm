// click.asm -- stock's metronome click into our buffer, not the main mix (dnfw.sampler.machines.CLICK_BUF, v1.17).
// The call at sw 0x1c3093 (`CJUMP 0x1ca84e (DB)`, its pushes in its delay slots) comes here instead; the player
// returns to stock's caller itself. R4 is the player's buffer (stock: the main mix, 0x268438); pvmix adds ours to the
// mix after the recorder's MAIN tap.

.SECTION/PM seg_pmco;

.GLOBAL wr_click.;
wr_click.:
      R4 = 0x200A9100;
      JUMP 0x1ca84e;
.wr_click..end:
      .type wr_click.,STT_FUNC;
