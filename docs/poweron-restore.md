# The power-on restore (v0.81)

A report (2026-12-01): at every power-on the active project's machines came back as FM TONE while
its patterns survived; saved projects opened fine. QA's static read (2026-12-02) found no mod code
that can cause it. This note records how stock restores the working state, what the gate now
checks, and what the unit can tell us next time.

## How stock keeps the working project

- Power-on never reads the +Drive project. It restores the **mirror**: a RAM image of the working
  project (`0x405cd96c`, 0xc4b114 bytes with its 0x110-byte header) that the power-fail routine
  `0x400f1850` dumps to one of two eMMC banks (sectors `0x40000` and `0x48000`) when the power goes.
- Boot reads bank A's header (`0x400f2004`; magic `COKi`, a length, a sum over the header itself),
  else bank B's, then restores with `0x400e2a82(project, image, &converted)`: the image's magic,
  trailer and version, then the deserialiser `0x400e1782`. A refused image means a default project
  (`0x405cd858 = 1`).
- A sound comes back as a default FM TONE sound when its stored version is not 3, its kit's
  version is not 4 or the kit's tail magic is missing, or (keeping its values) when its type is
  outside the LOAD bound (`0x400dd287`, 0x16 in the mod: types -1..20 kept).
- A parameter edit is written into the mirror at once (`Sound::updateMirror` with a slot). A
  **machine change is not**: the setter `0x4004cc08` writes the live type, then queues a job whose
  body `0x4004af2c` is the sound's full SAVE into the mirror. The type reaches the image only when
  that job runs.
- The dump writes the image in ascending 32 KiB chunks, header first. The kits are at 88..99 % of
  the image. A dump cut short is not detected: the header's sum covers only itself, and the trailer
  left by an earlier full write still passes. New patterns with old kits fits the report.

Nothing of the mod's is on this path: its sectors start at `0x600000`, it writes no type, and the
kit, project and default-constructor code is stock's byte for byte.

## What the gate checks (`mirror`, `scripts/emu_mirror.py`)

- **roundtrip**: the live project serialised into the mirror, 32 sounds given every type -1..20,
  restored by stock's restore, cleared and serialised again. Every type comes back with version 3,
  the kits keep version 4 and their tail magic, and no default constructor runs. Stock with -1..4
  passes the same; stock's own bound with the mod's types loses 20 (the step sees a loss).
- **type**: MACHINE SEL's own commit puts a stock type and the mod's last type on two tracks; with
  the UI running, the active kit's record in the mirror holds both, and nothing else changes. With
  the mirror's SAVE job stopped, nothing reaches it (the step sees it).

## The power-on record (on the unit)

Hold **PTN**, then **FUNC + NO**: stock's pop-up shows `BOOT B<bank> F<flags> R<failed>
H<rejected> K<kits>`, taken once at the first poll after power-on, read-only:

| field | from | means |
|---|---|---|
| B | `0x40295b0c` | the bank the restore read (0 = A, 1 = B; -1 none) |
| F | `0x40287520` | stock's boot flags (hex) |
| R | `0x405cd858` | 1: the image was refused, a default project was built |
| H | `0x42431d44` | 1: a bank's header was rejected |
| K | the mirror | how many of the 129 kit records hold any machine but FM TONE |

If the machines come back as FM TONE again, a photo of this pop-up straight after power-on says
which way it went: R=1 is a refused image; R=0 with K=0 (or far fewer kits than the project used) and the patterns
there is old or default kits in a bank that passed (a dump cut short, or a machine change whose job had not run).
