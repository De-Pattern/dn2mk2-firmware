# Shared frame-work reductions

Refreshed against upstream main `6b6d6cb` on 2026-11-30, including its v0.77
idle-work fixes. This source proposal has no Sidecar dependency and makes no
claim of stock latency parity or hardware qualification.

## Remaining changes

- Read SLD, SLEN and REC in one pass over the existing 80 lock records.
  The first matching record wins, including the absent-step sentinel. This
  complements the maintainer's merged one-pass **clear**; it is not that fix.
- Keep PERFORM's active body in a non-inlined helper. Empty unchanged frames
  avoid its register saves. New empty publications still restore old offsets.
- Use one published tuning snapshot for the enabled-mask check and active
  helper. Disabled tracks and GRID/SLICE exclusions retain their behavior.

Upstream now supplies the inactive-slide mask and sampler/MUTE SRC idle paths.
The refresh retains those implementations, including recorder track LEVEL
refresh. It does not carry a second slide-activity mask or claim those upstream
savings as this PR's contribution. No feature is disabled and no project format,
DSP, sampler transport, UI-queue policy or private plugin code changes.

## Focused validation

```
python -m pytest -q test/test_interrupt_fastpaths.py test/test_tunings.py
```

Refreshed result: **14 passed, no skips, in 5.13 seconds**. Generated composition
retains 81 guarded edit sites and 39 guards, and replays byte for byte.

The nine compiled checks execute real ColdFire source with stock calls stubbed
and one synthetic continuous slide slot. They cover 100 deterministic lock
tables, duplicate sentinels, null/invalid inputs, slide completion/cancellation,
reactivation, PERFORM publications and tuning exclusions. The tuning unit tests
cover the existing tables. These are bounded state-transition checks, not a
complete interrupt, hardware timing or boot model. On Windows use
`-p no:faulthandler` for the known Unicorn runtime issue.

The earlier v0.76 comparison found fewer instructions on inactive PERFORM,
inactive tuning and lock lookup; its inactive-slide saving is now upstream.
Those old counts are not measurements of this refreshed main. Active PERFORM
still pays a small helper-dispatch cost. Instructions are not milliseconds.

Generated ColdFire data is refreshed separately with guarded composition and
byte-for-byte replay. The maintainer may regenerate it with the release
toolchain. Full shipping gates, hardware timing and complete audio behavior
remain release qualification work. No additional mandatory release stage is
introduced for ordinary edits.
