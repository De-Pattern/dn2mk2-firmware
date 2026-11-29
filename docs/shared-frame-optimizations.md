# Shared frame-work reductions

Proposal against upstream main at `72a6d84` (v0.76), 2026-11-28. This is a
source review, not a hardware-qualified firmware release or a claim of stock
latency parity. It has no dependency on the Sidecar bridge PR.

## Changes and invariants

- The lock-list builder reads SLD, SLEN and REC in one pass over the existing
  80 records. The first matching record wins, including an absent-step sentinel.
  This complements the maintainer's already-merged one-pass **clear**; it does
  not replace or take credit for that fix. No lock cache or persistence changes.
- A frame-interrupt-owned activity mask skips the slide scan and tempo division
  when no voice is sliding. The stock smoother and frame counter still run.
  Every writer of a slide's slot count updates the mask: new note, lock apply,
  slide start, source change, and completion. The mask adds four bytes of state.
- PERFORM keeps the active body in a non-inlined helper. An empty unchanged frame
  avoids its register saves. A new publication still runs, including empty
  publications that must restore old offsets. Current upstream's fine glide stays.
- Tuning uses the same published snapshot for its mask check and active helper.
  Disabled tracks and the GRID/SLICE exclusions retain their behavior.

No features are disabled. No Sidecar protocol, DSP, project format, profiling,
private plugins, sampler transport, or UI-queue policy changes are included.

## Focused validation

`test/test_interrupt_fastpaths.py` compiles the real three C translation units
with the existing ColdFire V4e flags and instruction check. It requires m68k GCC,
pytest and Unicorn's CFV4E CPU. It needs no stock firmware or boot snapshot.
Stock builder/applier calls are no-op stubs; the stock smoother returns a marker.
The slide table exposes one synthetic continuous slot. Thus this is a check of
our transitions, not an emulation of the entire stock audio path.

```sh
python -m pytest -q test/test_interrupt_fastpaths.py test/test_tunings.py
```

Result: **14 passed in 20.97 seconds** on the local validation run.

On Windows, Unicorn's handled native exceptions can trigger pytest's fatal-error
printer despite successful execution; `-p no:faulthandler` avoids that printer.
Guest execution still has a time/instruction bound and must return normally.

The compiled checks cover 100 deterministic lock tables (including duplicate
sentinels), null/invalid inputs, slide completion and cancellation by three
routes with another voice still active, reactivation, PERFORM mute/unmute,
voice reassignment, empty and double publication, and tuning enable/disable
with sample-machine exclusions. The nine compiled cases passed on both the
unchanged base and this candidate. New tests run in the existing unit suite;
no new release-gate stage is added.

The same isolated fixture, compiler and initial state were used to count
executed instructions on each source version:

| Path | Upstream | Proposed |
|---|---:|---:|
| PERFORM, settled empty publication | 19 | 6 |
| Tuning, disabled | 15 | 10 |
| Slides, inactive (includes stock stub) | 158 | 16 |
| Lock-list build, empty table (includes stock stub) | 1590 | 528 |
| Slides, one active voice | 223 | 234 |
| PERFORM, first active publication | 713 | 717 |
| PERFORM, subsequent active frame | 653 | 659 |
| Tuning, one enabled track | 600 | 526 |

These are instructions, not cycles or milliseconds. Active slides and PERFORM
pay a small extra dispatch/bookkeeping cost. Counts depend on compiler output;
no hardware latency improvement is inferred from them.

## Generated payload and remaining qualification

The generated ColdFire payload is in a separate commit for review/replacement.
Composition/replay passed, with the same 81 stock edit sites and original bytes,
the same 39 guards, and an unchanged machine chunk. The full C payload grows
244 bytes against unchanged upstream rebuilt using the same local GCC 13 toolchain.

Rebuilding unchanged upstream locally also produces a payload 96 bytes larger
than its committed generated payload, with relocated symbols. That pre-existing
rebuild difference is separate from the 244-byte source-change delta; exact
cross-environment binary reproducibility has not been established. The maintainer
may replace the generated-only commit using their normal release toolchain.

The full release gate, hardware timing, complete audio behavior, and a rebased
Sidecar integration build were not run for this source PR. A Sidecar tree should
carry these same common-source changes rather than maintain a second implementation;
its capture call sites and protocol remain separate. Release qualification is
still required before offering a firmware image for flashing.
