"""Compile and execute the optional DN2 stereo IN hooks; no device access.

The actual full mode rejoins stock. Narrow mode runs the linked assembly.
Explicit ideal-host completions are the only USB simulation boundary. Stop
checks execute stock state/queue clearing, not a physical endpoint cancellation.
"""
import argparse
import hashlib
import json
from pathlib import Path
import struct

from dnfw.patch import cbuild
from dnfw.sidecar.usb_stereo import ENTRIES, apply_hooks
from profile_usb_audio_packets import BASE, FLAGS, SPI, SUBMIT, TDM, PacketReplay, run_receive
from profile_usb_stereo_packets import START_IN, startup, steady


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--image', type=Path, required=True)
    parser.add_argument('--output', type=Path, required=True)
    parser.add_argument('--audio-copy', action='store_true', help='Include fixed-stride copies and their comparison selector')
    args = parser.parse_args()
    assert not args.output.exists(), 'Retain earlier evidence'
    sources=[Path('csrc/sidecar/usb_stereo.S')];entries=ENTRIES;defines={}
    if args.audio_copy:
        from dnfw.sidecar.usb_audio_copy import ENTRIES as COPY_ENTRIES, apply_hooks as copy_hooks
        sources.append(Path('csrc/sidecar/usb_audio_copy.S'))
        entries+=COPY_ENTRIES+('sc_usb_copy_fast',)
        defines={'DNFW_SC_AUDIO_COPY_FAST':1,'DNFW_SC_AUDIO_COPY_COMPARE':1}
    linked = cbuild.build(sources, base=0x46AC0000, entries=entries, defines=defines)
    assert linked.bss == 0 and len(linked.image) <= 4096
    raw = args.image.read_bytes()
    candidate = bytearray(raw)

    def edit(at, new, why, old):
        assert candidate[at-BASE:at-BASE+len(old)] == old, why
        candidate[at-BASE:at-BASE+len(new)] = new
    apply_hooks(raw, linked.symbols, edit)
    if args.audio_copy:copy_hooks(raw,linked.symbols,edit)
    candidate = bytes(candidate)

    class Replay(PacketReplay):
        def __init__(self, image, tx_bytes=1012):
            super().__init__(image, tx_bytes)
            self.cpu.mem_map(linked.base, 4096)
            self.cpu.mem_write(linked.base, linked.image)
            self.put(linked['sc_usb_stereo_active'], int(tx_bytes == 88))
            self.put(linked['sc_usb_stereo_requested'], int(tx_bytes == 88))
            self.put(linked['sc_usb_in_alt'], 2 if tx_bytes == 88 else 3)

        def tick(self, cpu, pc, size, data):
            if linked.base <= pc < linked.end:
                self.count['total'] += 1
                self.count['stereo_code'] += 1
                if pc in (linked['sc_usb_stereo_prime_submitted'], linked['sc_usb_stereo_frame_submitted']):
                    assert self.last_descriptor is not None
                    qhead = self.qheads[self.last_descriptor[1]]
                    self.put(qhead+0x30, 0)
                    self.put(qhead+0x34, 0)
                    self.put(0xFC0B01B0, 0)
                    self.last_descriptor = None
            else:
                super().tick(cpu, pc, size, data)

    class StartupReplay(Replay):
        def __init__(self, image, tx_bytes=1012):
            super().__init__(image, tx_bytes)
            # Deliberately wrong initial mode: the hook must read the argument.
            self.put(linked['sc_usb_stereo_active'], int(tx_bytes != 88))

    starts = [startup(candidate, size, alt, StartupReplay)
              for size, alt in ((1012, 1), (88, 2), (1012, 3))]
    rows, parity = [], []
    for size in (1012, 88):
        variants = [dict(flags=flags, phase=phase) for flags in (False, True) for phase in range(7)]
        variants += [dict(flags=True, payload=False), dict(flags=True, skip=47), dict(flags=True, pad=64)]
        for variant in variants:
            row = steady(candidate, size, factory=Replay, **variant)
            rows.append(row)
            if size == 1012:
                reference = steady(raw, size, **variant)
                assert row['hash'] == reference['hash']
                parity.append(dict(case=variant, full_packet_hash=row['hash'],
                                   per_frame_overhead=[a['total']-b['total'] for a,b in zip(row['rows'], reference['rows'])]))

    # Exercise repeated start/stop and alternating formats on one state/ring.
    replay = Replay(candidate)
    lifecycle = []
    for alt in (3, 2, 3, 2, 2, 3):
        replay.invoke(0x4000307C)
        assert replay.get(0x4030529C) == replay.get(0x40305298) == replay.get(0x4030528C) == 0
        before = len(replay.packets)
        replay.call()
        assert len(replay.packets) == before
        replay.tx_bytes = 88 if alt == 2 else 1012
        replay.invoke(START_IN, (alt,))
        assert replay.get(linked['sc_usb_stereo_active']) == int(alt == 2)
        assert len(replay.packets)-before == 11
        for i, packet in enumerate(replay.packets[before:]):
            assert packet[:4] == bytes((7, 0, 0, (i+1)*7))
            assert packet[4:] == bytes(replay.tx_bytes-4)
        lifecycle.append(dict(alt=alt, size=replay.tx_bytes, silent_prime_packets=11))
    # PacketReplay does not map optional code; RX is independently exercised
    # with that code by check_usb_audio_copy. Here retain the original RX oracle
    # for the default stereo-only build.
    receive = [run_receive(raw if args.audio_copy else candidate, True, p) for p in range(7)]
    assert receive == [run_receive(raw, True, p) for p in range(7)]
    class DynamicReplay(Replay):
        def tick(self, cpu, pc, size, data):
            if pc == SUBMIT:
                self.tx_bytes = 88 if self.get(linked['sc_usb_stereo_active']) & 1 else 1012
            super().tick(cpu, pc, size, data)

    transitions = []
    for first_phase in range(7):
        replay = DynamicReplay(candidate)
        replay.put(linked['sc_usb_in_alt'], 3)
        replay.put(0x4030529C, 1)
        replay.put(0x40305298, 1)
        replay.put(0x40305290, 65520)
        expected, mode, changes = [], 0, []
        for block in range(113):
            samples = first_phase if block == 0 and first_phase else 32
            if block == 112:
                samples = (7-replay.get(0x40305024)) % 7
            # New generations have the same mode occasionally: mode alone
            # must not be enough to acknowledge a consumer-readiness request.
            desired = (((block//9)+1) << 1) | ((block//9) % 2)
            replay.put(linked['sc_usb_stereo_requested'], desired)
            residual = replay.get(0x40305024)
            if residual == 0 and mode != desired:
                mode = desired
                changes.append(block)
            tdm = bytes((block*37+i*11+i//64)&255 for i in range(2048))
            spi = bytes((block*17+i*13+i//84)&255 for i in range(2688))
            control = [0x23450000+block*32+i for i in range(32)]
            replay.cpu.mem_write(TDM, tdm)
            replay.cpu.mem_write(SPI, spi)
            replay.cpu.mem_write(FLAGS, struct.pack('>32I', *control))
            for f in range(samples):
                payload = tdm[64*f:64*f+8] if mode & 1 else tdm[64*f:64*f+56]+spi[84*f:84*(f+1)]
                expected.append((mode, payload, control[f]))
            replay.call(samples=samples)
            assert replay.get(linked['sc_usb_stereo_active']) == mode
        assert len(expected) % 7 == 0
        assert len(replay.packets)*7 == len(expected)
        for i, packet in enumerate(replay.packets):
            frames = expected[i*7:(i+1)*7]
            modes = {f[0] for f in frames}
            assert len(modes) == 1, 'Format changed within a packet'
            mode = modes.pop()
            assert len(packet) == (88 if mode & 1 else 1012)
            assert packet[:2] == bytes((7, mode)), 'Stale/missing explicit format tag'
            assert struct.unpack('>H', packet[2:4])[0] == (65520+7*(i+1))&65535
            assert packet[4:32] == struct.pack('>7I', *(f[2] for f in frames))
            assert packet[32:] == b''.join(f[1] for f in frames)
        transitions.append(dict(initial_phase=first_phase, packets=len(replay.packets), switches=changes,
                                packet_sha256=hashlib.sha256(b''.join(replay.packets)).hexdigest()))
    report = dict(scope=__doc__, stock_sha256=hashlib.sha256(raw).hexdigest(),
                  code_sha256=hashlib.sha256(linked.image).hexdigest(), code_bytes=len(linked.image),audio_copy=args.audio_copy,
                  starts=starts, cases=rows, full_parity=parity, lifecycle=lifecycle,
                  unchanged_eight_lane_receive=receive if not args.audio_copy else None,
                  dynamic_transitions=transitions, hardware_validated=False)
    args.output.write_text(json.dumps(report, indent=2)+'\n')
    print(f'{len(rows)} payload cases, {len(parity)} full-mode parity cases, six format restarts: passed.')
    print('Full-mode payload parity verified; RX checked separately.' if args.audio_copy else
          'Full-mode payload parity and unchanged eight-lane receive verified.')
    print('Narrow TX mean:', rows[17]['mean_instructions'], 'instructions/frame; code:', len(linked.image), 'bytes.')
    print('Dynamic switches pass all seven initial phases: no missing/duplicated samples or counter resets.')


if __name__ == '__main__':
    main()
