# Add eight native Sidecar parts with bounded transport and dynamic pages

A DN2 track can select a Pi engine by name, edit up to sixteen controls on its
native SYN pages, sequence parameter locks, and recall the full engine identity.
Eight mono Pi returns enter each assigned native filter/AMP/pan/FX chain.
The eight-part session uses tracks 1–8; other tracks remain available for native
machines. New compatible engines need only a Pi package.

This independent bridge proposal starts from upstream main, including its v0.77
idle/recorder fixes. Native bindings still target Elektron OS 1.11. It adds
bounded identity and metadata caches, 64-entry catalog negotiation with legacy
fallback, five-frame stable-control sampling with immediate note edges, and
optional stereo input. Eight native return lanes remain available in stereo
input mode; separate DN2 input stems do not.

General recording batching, full-mode USB copies and shared CPU optimizations
are in PR #6. Neither PR requires the other. Both generated payloads are built
independently; merging both requires composing their disjoint helper regions
and regenerating the shared payload. This replaces the mixed-scope PR #5.
Standalone validation passed 127 tests; the local combined integration passed
61 focused checks. Both payloads reproduce their composed edits byte for byte.

The DN2 endpoint is proposed for upstream ownership so ordinary DN2MK2 releases
can carry it. The Pi implementation remains a separate companion branch;
upstream Sidecar does not gain DN2 support from this PR. Private DSP, manifests,
samples, device configuration and experiment history are excluded. Public
metadata fixtures exercise the contract without those engines.

See [review and validation](sidecar-review.md) and the machine-readable
[receipt](sidecar-validation.json) for exact scope and limitations. Offline
checks do not establish physical latency parity or qualify this new combination
for flashing. Earlier hardware results are not presented as tests of this merge.

This is AI-assisted work developed primarily for personal use. I am offering
the generic integration for adoption, without a commitment to independently
maintain either fork or provide ongoing public support. Please review the
native bindings, storage contract and return ownership for inclusion in the
normal build. No change to the maintainer's release policy is proposed.
