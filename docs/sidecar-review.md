# Sidecar bridge review candidate

This proposal adds eight Pi-rendered parts to native MACHINE SEL and SYN pages.
Each part returns before its DN2 filter, AMP, pan and FX sends. Engine identity
and up to sixteen fractional controls use the existing sound/project storage.
Compatible new engines are installed on the Pi without per-engine DN2 reflashes.

## Base and ownership

Refreshed on 2026-11-30 against upstream main `6b6d6cb` (including the v0.77
changes and v0.76-t3 announcement). The bridge remains guarded for Elektron
OS **1.11**. An upstream announcement or release number does not port those
bindings to OS 1.12. This is a source review candidate, not a firmware release.

The Pi endpoint remains a separately maintained companion branch. No Sidecar
upstream submission is bundled with this PR. Private engine implementations,
manifests, samples, credentials, device recordings and experiment history are
excluded. The frozen legacy ID and eleven-control mapping are compatibility
records, not a private engine implementation.

## Refresh scope

- Preserve upstream recorder track LEVEL refresh on its MUTE SRC idle path;
  the bridge must still capture frames after that shortcut.
- Cache complete sound identities, with cold CRC validation after changes.
  Capture ownership follows native voice allocation, not voice-number/track-number
  equivalence. UI and interrupt caches remain separate.
- Keep note/release snapshots immediate; sample stable controls every five
  frames (about 3.3 ms). Metadata stays behind note traffic. Eight bounded
  compressed metadata entries avoid rereading names during track switching;
  uncached selection waits 20 ms before starting metadata I/O.
- Negotiate 64 catalog rows, falling back to the legacy 32-row request after
  three unanswered attempts. Saved identities remain full IDs, never row numbers.
- Format USB-MIDI packets before interrupt exclusion. Retain guarded native
  admission, descriptor ownership, bounded retries and DMA lifetime handling.
- Retain fixed-stride USB audio copies and negotiated stereo DN2-to-Pi input.
  Stereo input gives up separate DN2 input stems; all eight Pi-to-DN2 native
  return lanes remain. Unnegotiated full mode retains its payload format.
- Batch repeated recording flag clears at two guarded native callers. Keep
  new-note initialization and the native fallback for every other caller.

Transport and persistent-ID helpers occupy unused space inside the existing
pages reservation. Main renderer/graphics reservations do not grow. Timing
observers, experimental bypass controls and comparison selectors are not in
the production build. Comparison selectors remain compile-time test options.

## Proportionate validation

See [validation receipt](sidecar-validation.json) for this revision's results.
The combined bridge plus shared fast paths passed 150 tests without skips,
including `test/test_interrupt_fastpaths.py` and `test/test_tunings.py`.
The renderer has 308 bytes remaining with this toolchain; helper code stays in
its separate existing reservation. Future growth must respect both bounds.
The focused suite compiles once, then executes actual ColdFire routines under
Unicorn. It uses original metadata fixtures and the separate public companion
server; no private plugin is required. Set `DNFW_STOCK_111` to a local stock
1.11 archive and `SIDECAR_BRIDGE_ROOT` to the public companion checkout.
Upstream's existing MD/MNM resource inputs and ColdFire toolchain are also needed.

```
python -m pytest -q test/test_sidecar_pages.py test/test_sidecar_capture.py test/test_sidecar_usb.py test/test_sidecar_ui.py test/test_sidecar_machlist.py test/test_sidecar_native_return.py test/test_sidecar_recovery.py test/test_sidecar_transport_helpers.py
```

On Windows add `-p no:faulthandler` for the known Unicorn runtime issue.
Optional USB differential checks accept an extracted stock MAIN image:

```
python scripts/check_usb_audio_copy.py --image MAIN.bin --output copy-check.json
python scripts/check_usb_stereo_dispatch.py --image MAIN.bin --output stereo-check.json --audio-copy
```

These check payloads, counters, packet phases, mode transitions and receive
state. MMIO completion is modeled; instruction counts are not milliseconds.
The recording test observes initialization, union masks, length bounds and
fallback calls; it is not a whole-project notification-order equivalence proof.

Earlier private hardware builds informed these changes, but the freshly
upstream-integrated candidate has not been flashed. Stock latency parity,
worst-case playback and full project filesystem save/reopen remain unqualified.
No shipping-gate bypass or new mandatory all-engine rebuild is proposed.

Regenerate ColdFire data with `scripts/gen_waverider_code.py`. Rebuild only the
shared return tail with `scripts/gen_sidecar_tail.py` if that source changes;
retain unrelated upstream DSP objects. No full firmware image is included.
