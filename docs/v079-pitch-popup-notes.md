# v0.79: the FUNC + track-pitch pop-up (notes, 2026-11-30)

Stock shows "KB Octave: %s%d" (0x40215B38) from 0x40058838 via
`popup_show(P, fmt, ...)` = 0x400562E6, with P = controller+152 (a pointer field).
The pop-up object P:
- P+69  byte: blocked (show/clear do nothing while set)
- P+72  std::string: the text
- P+76  int: frames left (set from 0x40056266: 30 or 120, by a setting); 0x40055B7E counts it down
- `popup_visible(P)` = 0x40055BAC: `P+76 > 0`; `popup_clear(P)` = 0x40055B68
- 0x400F6098(P) after each change (redraw request)
The same P is reached as X+140 (0x400f8410) and Y+108 (0x40072e80).
To do: find P at run time (emulator, FUNC + pitch on a sample track), its vtable / parent, and
have smp_question_up() also return true while popup_visible(P); gate step `dialogs` case.
