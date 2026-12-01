# General recording, USB and CPU optimizations

Refreshed against upstream main `6b6d6cb` on 2026-11-30, including v0.78 and its earlier idle-work fixes. This source proposal has no Sidecar dependency and makes no
claim of stock latency parity or hardware qualification.

## Remaining changes

- Read SLD, SLEN and REC in one pass over the existing 80 lock records.
  The first matching record wins, including the absent-step sentinel. This
  complements the maintainer's merged one-pass **clear**; it is not that fix.
- Keep PERFORM's active body in a non-inlined helper. Empty unchanged frames
  avoid its register saves. New empty publications still restore old offsets.
- Use one published tuning snapshot for the enabled-mask check and active
  helper. Disabled tracks and GRID/SLICE exclusions retain their behavior.
- Batch repeated recording flag clears at two guarded native callers. Preserve
  new-note initialization and the native fallback for other callers. This is
  the already-reviewed implementation extracted from former bridge PR #5,
  independent of the arrival-position correction below.
- Copy fixed-width native USB audio samples directly, retaining full packet
  format, counters, descriptor handling and all receive lanes. No stereo input
  negotiation, Pi endpoint or Sidecar adapter is required.

Upstream now supplies the inactive-slide mask and sampler/MUTE SRC idle paths.
The refresh retains those implementations, including recorder track LEVEL
refresh. It does not carry a second slide-activity mask or claim those upstream
savings as this PR's contribution. No feature is disabled and no project format,
DSP, sampler transport, UI-queue policy or private plugin code changes. General
recording/copy helpers occupy 512 reserved bytes in the existing page allocation;
the separate Sidecar proposal uses the following region, without depending on
these helpers. The helper implementations and their composer live under runtime/dt2.

## Recording placement

The proposal now also preserves arrival-time positions and held-note clocks
when live-record keys wait in the UI queue. It does not make audible dispatch
simultaneous. See [record-arrival.md](record-arrival.md) for the bounded design,
hardware A/B evidence and limitations. The module occupies a separate declared
RAM chunk; it requires no Sidecar bridge or private benchmark selector.

## Focused validation

```
python -m pytest -q test/test_interrupt_fastpaths.py test/test_tunings.py test/test_recording_transport.py test/test_record_arrival.py
```

Current v0.78 result: **29 passed, no skips, in 29.29 seconds**, including
the arrival cache, hook, packaging and periodic-register checks. The standalone USB
copy differential also passed 20 transmit cases and 245 receive-state cases,
including phase, skip/pad, marker, starvation and error states. No Sidecar
source or Pi device was needed. Generated composition/replay is refreshed
separately; this extraction adds three guarded native hook sites.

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

## Composition with the independent Sidecar proposal

A local v0.78 merge with PR #7 passed 67 focused checks without skips in
20.59 seconds, including arrival-module packaging, all guarded hooks, disjoint
helper regions, native pages, eight return lanes and saved-part recovery. RAM
overlap verification and full mod application also passed. The new combined
image has not been flashed or release-qualified.

Keep the general runtime helper append before the bridge helper append, retain
the separate arrival-module compose call and chunk, and regenerate the shared
JSON. Neither PR depends on the other. No private plugins or test protocol are
needed to build either proposal.
