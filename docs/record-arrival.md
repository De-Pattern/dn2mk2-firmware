# Keep live-record positions at panel arrival

When several keys arrive together, the native UI queue handles them one at a
time. Computing each saved position at handling time can put later keys on a
different sequencer step. This change preserves the native position and musical
clock captured when each changed panel message arrives. It does **not** change
when the native sound engine handles the notes, merge separate messages into an
invented chord window, or change quantization, project format or voice allocation.

## Implementation and boundaries

`csrc/runtime/record_arrival.c` is a bounded timing handoff with 128 records and
a 250 ms maximum age. The native adapter captures all sixteen track positions,
then associates each decoded edge by its key, flags, panel timestamp and scene
epoch. Only the matching native UI dispatch may use the snapshot. Both position
writers and both held-note clock reads use the same arrival domain. A press
without a valid snapshot keeps the release in the native processing-time domain.

Project operations, kit/pattern/transport/record changes, scale and swing changes,
and native position publication invalidate or reject stale/incoherent snapshots.
Other tasks, interrupt contexts, ambiguous duplicates, unsupported edges and
missing/expired entries fall back to native behavior. Writer hooks preserve the
native instructions and condition codes. This does not disable any feature.

One record is expired per existing control frame, even without UI traffic. There
is no new interrupt, allocation, retry loop or unbounded history. Short interrupt
masks protect publication and retirement; position computation stays outside
them. The module uses a separately declared CODE chunk, leaving the near-full
main renderer allocation unchanged. Its load address and native instruction
guards are in `src/dnfw/dt2/record_arrival.py`. Packaging declares its RAM extent.
No Sidecar symbols, runtime bypass selector or hardware-test protocol are needed.

## Hardware evidence and limits

2026-11-30: same-image OFF / ON / ON / OFF comparison on the working private
DN2MK2 0.76-t3 + Sidecar integration, with eight Pi parts assigned and seven
triggered. Each run injected four seven-key bursts through the shared panel
capture/handoff path, 200 ms apart with 30 ms holds. Native pattern readback,
rather than listening impressions, was the placement oracle.

| Result | OFF (two runs) | ON (two runs) |
| --- | --- | --- |
| Seven-key groups split across saved steps | 2 of 8 | 0 of 8 |
| Largest within-group saved spread | One step | Zero |
| Completed note-ons / note-offs | 56 / 56 | 56 / 56 |
| Pi audio underruns | 0 | 0 |

All 112 expected ON edge handoffs matched their captured clock/position. Only
the disposable test pattern changed in project readback. A final ON check with
the normal Pi runtime also completed all 28 attacks/releases without underruns.
The owner subsequently reported the working instrument was good.

**This is a saved-placement correction, not a complete latency fix.** Native
note-dispatch spread remained roughly 49–59 ms in these seven-key stress bursts.
Headphone onset and physical switch-scan cadence were not measured. Queue waits
and recording-handler time were broadly unchanged. Capture added about 0.50 ms
of total producer work across the four-burst run; this is not a physical scanning
overhead measurement. Two runs per mode are a small sample, not a latency SLA.

The refreshed public v0.78 composition has not been flashed or hardware-qualified.
Its production periodic hook directly replays the stock frame increment instead
of chaining through the private diagnostic wrapper; its private bypass selector
and emulator-only pointer allowance are removed. Focused compiled tests check
this extraction. Earlier offline native replay also exercised staggered keys,
duration fallback, writer boundaries, lifecycle invalidation and track scales;
the private imported emulator, project dumps and instrumentation are not included
in this proposal. Full project I/O and mixed physical/MIDI sustain behavior still
need maintainer release acceptance.

## Reproduce the public checks

```
python -m pytest -q test/test_record_arrival.py
```

A host C compiler runs the cache tests; the ColdFire toolchain and stock 1.11
(`DNFW_STOCK_111`) check compiled hooks and packaged bytes. Unicorn checks the
periodic hook against the displaced native instruction, including registers,
stack and condition codes. Missing prerequisites are reported as skips. On
Windows use `-p no:faulthandler` for the existing Unicorn runtime limitation.
The regular ColdFire generator includes this module and verifies edit replay;
no new mandatory all-engine build stage is added.
