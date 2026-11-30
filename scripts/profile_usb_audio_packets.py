"""Execute DN2 1.11 USB packetization with real payloads, without a device.

Runs stock packetizer, eight-lane receive, memcpy, descriptor allocation and
endpoint submission. TX transfers complete immediately; RX starts with six
completed packets. Rearm submission executes but subsequent host arrivals are
not modeled. MMIO is memory: counts exclude real contention, IRQs and cycles.
No firmware patch, quickboot, build, MIDI or device access is performed.
"""
from collections import Counter
import argparse
import hashlib
import json
from pathlib import Path
import struct

import unicorn as U
from unicorn import m68k_const as R

BASE = 0x40000400
TX = 0x40003118
RX = 0x40003376
SUBMIT = 0x40005A86
AFTER_SUBMIT = 0x4000335A
COPY = 0x40134490
ZERO = 0x40133EBC
STACK, STOP = 0x46A04000, 0x46A08000
TDM, SPI, FLAGS = 0x46A01000, 0x46A02000, 0x46A03000


class PacketReplay:
    def __init__(self, image, tx_bytes=1012):
        self.tx_bytes = tx_bytes
        self.cpu = U.Uc(U.UC_ARCH_M68K, U.UC_MODE_BIG_ENDIAN)
        self.cpu.ctl_set_cpu_model(R.UC_CPU_M68K_CFV4E)
        for address, size in ((0x40000000, 0x400000), (0x4664A000, 0x2000),
                              (0x46A00000, 0x10000), (0x80000000, 0x10000),
                              (0xFC0B0000, 0x1000)):
            self.cpu.mem_map(address, size)
        self.cpu.mem_write(BASE, image)
        self.qheads = {ep: 0x80000000 + self.get(0x401D063C + ep * 4) for ep in (3, 7)}
        self.count = Counter()
        self.packets = []
        self.rearmed = 0
        self.last_descriptor = None
        self.cpu.hook_add(U.UC_HOOK_CODE, self.tick)

    def get(self, address):
        return struct.unpack('>I', self.cpu.mem_read(address, 4))[0]

    def put(self, address, value):
        self.cpu.mem_write(address, struct.pack('>I', value & 0xFFFFFFFF))

    def tick(self, cpu, pc, size, data):
        self.count['total'] += 1
        if TX <= pc < 0x40003376:
            self.count['packetizer'] += 1
        elif RX <= pc <= 0x400035EC:
            self.count['receive'] += 1
        elif 0x40002EAC <= pc <= 0x40002F82:
            self.count['rearm'] += 1
        elif 0x40002F84 <= pc < 0x4000307C:
            self.count['prime'] += 1
        elif 0x4000307C <= pc < TX:
            self.count['stream_control'] += 1
        elif COPY <= pc <= 0x401344D4:
            self.count['copy'] += 1
        elif ZERO <= pc <= 0x40133EEA:
            self.count['zero'] += 1
        elif 0x40002C7C <= pc <= 0x40002CB6:
            self.count['descriptor'] += 1
        elif 0x40005A56 <= pc <= 0x40005BE0:
            self.count['submit'] += 1
        else:
            raise AssertionError(f'Unexpected executed code: {pc:x}')
        if pc == SUBMIT:
            sp = cpu.reg_read(R.UC_M68K_REG_A7)
            endpoint = self.get(sp + 4)
            assert endpoint in (3, 7)
            descriptor = self.get(sp + 8)
            expected_bytes = self.tx_bytes if endpoint == 7 else 256
            assert self.get(descriptor + 0x20) == expected_bytes
            assert self.get(descriptor + 4) >> 16 == expected_bytes
            assert self.get(descriptor + 4) & 0x80, 'Submitted USB descriptor is not hardware-active'
            if endpoint == 7:
                self.packets.append(bytes(cpu.mem_read(self.get(descriptor + 8), self.tx_bytes)))
            else:
                self.rearmed += 1
            self.last_descriptor = (descriptor, endpoint)
        if pc in (AFTER_SUBMIT, 0x40002F7E, 0x4000302A):
            # Explicit ideal-host boundary. No stock subroutine is replaced;
            # this does not model asynchronous completion or stalled endpoints.
            assert self.last_descriptor is not None
            qhead = self.qheads[self.last_descriptor[1]]
            self.put(qhead + 0x30, 0)
            self.put(qhead + 0x34, 0)
            self.put(0xFC0B01B0, 0)
            self.last_descriptor = None

    def call(self, samples=32, flags=True, receive=False):
        args = (TDM, 0, 0, samples) if receive else (TDM, SPI, FLAGS if flags else 0, samples)
        return self.invoke(RX if receive else TX, args)

    def invoke(self, address, args=()):
        self.count.clear()
        self.cpu.mem_write(STACK, struct.pack(f'>{1+len(args)}I', STOP, *args))
        self.cpu.reg_write(R.UC_M68K_REG_SR, 0x2000)
        self.cpu.reg_write(R.UC_M68K_REG_A7, STACK)
        self.cpu.emu_start(address, STOP, count=100000)
        assert self.cpu.reg_read(R.UC_M68K_REG_PC) == STOP, 'Packetizer exceeded instruction bound'
        assert self.cpu.reg_read(R.UC_M68K_REG_A7) == STACK + 4
        assert self.cpu.reg_read(R.UC_M68K_REG_SR) & 0x2700 == 0x2000
        assert sum(v for k, v in self.count.items() if k != 'total') == self.count['total']
        return dict(self.count)


def run(image, active, flags):
    replay = PacketReplay(image)
    replay.put(0x4030529C, int(active))
    replay.put(0x40305298, int(active))
    replay.put(0x40305290, 65520)  # counter wrap is checked, not merely exercised
    expected = bytearray()
    expected_flags = []
    rows = []
    # 7 frames covers every residual packet phase. 28 also wraps both native
    # packet and descriptor rings several times, with non-repeating input data.
    for block in range(28):
        tdm = bytes((block * 37 + i * 11 + i // 64) & 255 for i in range(2048))
        spi = bytes((block * 17 + i * 13 + i // 84) & 255 for i in range(2688))
        control = [0x12340000 + block * 32 + i for i in range(32)]
        replay.cpu.mem_write(TDM, tdm)
        replay.cpu.mem_write(SPI, spi)
        replay.cpu.mem_write(FLAGS, struct.pack('>32I', *control))
        if active:
            for i in range(32):
                expected.extend(tdm[i*64:i*64+56])
                expected.extend(spi[i*84:(i+1)*84])
            expected_flags.extend(control if flags else [0] * 32)
        before = len(replay.packets)
        counts = replay.call(flags=flags)
        rows.append(dict(block=block, submitted=len(replay.packets)-before,
                         remainder=replay.get(0x40305024), instructions=counts))
    assert replay.get(0x40305024) == 0
    assert len(replay.packets) == (128 if active else 0)
    for i, packet in enumerate(replay.packets):
        assert packet[:2] == b'\x07\x00'
        assert struct.unpack('>H', packet[2:4])[0] == (65520 + (i+1)*7) & 65535
        assert list(struct.unpack('>7I', packet[4:32])) == expected_flags[i*7:(i+1)*7]
        assert packet[32:] == expected[i*980:(i+1)*980], f'Payload mismatch in packet {i}'
    return dict(active=active, flags=flags, packets=len(replay.packets),
                payload_sha256=hashlib.sha256(expected).hexdigest(), rows=rows)


def run_receive(image, active, phase=0):
    replay = PacketReplay(image)
    replay.cpu.mem_write(TDM, b'\xA5' * 2112)
    replay.put(0x40305294, int(active))
    payload = bytearray()
    if active:
        # Six completed input packets, with a separate unused tail for native
        # rearming. The call consumes at most five, never reaches the sentinel.
        for packet_index in range(6):
            packet = bytearray(256)
            packet[:4] = struct.pack('>BBH', 7, 255, (65530 + packet_index*7) & 65535)
            for frame in range(7):
                for lane in range(8):
                    value = (packet_index*7+frame)*100 + lane - 2000
                    struct.pack_into('>i', packet, 32+frame*32+lane*4, value)
            payload.extend(packet[32:])
            address = 0x46A05000 + packet_index * 256
            descriptor = 0x46A0A000 + packet_index * 64
            replay.cpu.mem_write(address, bytes(packet))
            replay.put(descriptor + 0x30, address)
            replay.put(descriptor + 0x34, descriptor + 64)
        replay.put(0x40305264, 0x46A0A000)
        replay.put(0x40305260, 0x46A0D000)
        replay.put(0x40305018, phase)
    counts = replay.call(receive=True)
    actual = bytes(replay.cpu.mem_read(TDM, 2112))
    if active:
        expected = b''.join(payload[(phase+i)*32:(phase+i+1)*32]+b'\xA5'*32 for i in range(32))
        assert replay.get(0x40305018) == (32+phase) % 7
        assert replay.rearmed == (32+phase) // 7
    else:
        expected = bytes(2048)
        assert replay.rearmed == 0
    assert actual == expected + b'\xA5'*64, 'Eight-lane receive, preserved upper lanes or bounds differ'
    return dict(active=active, phase=phase, rearmed=replay.rearmed,
                payload_sha256=hashlib.sha256(expected).hexdigest(), instructions=counts)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--image', type=Path, required=True)
    parser.add_argument('--output', type=Path, required=True)
    parser.add_argument('--check-negative-controls', action='store_true')
    args = parser.parse_args()
    image = args.image.read_bytes()
    cases = [run(image, False, False), run(image, True, False), run(image, True, True)]
    receive = [run_receive(image, False)] + [run_receive(image, True, phase) for phase in range(7)]
    report = dict(scope=__doc__, image_sha256=hashlib.sha256(image).hexdigest(), cases=cases, receive=receive)
    if args.check_negative_controls:
        rejected = []
        for name, site, original, truncated, exercise in (
            ('TX loses last TDM word', 0x40003270, b'\x48\x78\x00\x38', b'\x48\x78\x00\x34',
             lambda mutated: run(mutated, True, True)),
            ('RX loses eighth return lane', 0x40003492, b'\x48\x78\x00\x20', b'\x48\x78\x00\x1c',
             lambda mutated: run_receive(mutated, True)),
        ):
            at = site - BASE
            assert image[at:at+4] == original, 'Negative-control source does not match'
            mutated = image[:at]+truncated+image[at+4:]
            try:
                exercise(mutated)
            except AssertionError as error:
                message = str(error)
                assert 'Payload mismatch' in message or 'Eight-lane receive' in message, message
                rejected.append(dict(name=name, rejected_by=message))
            else:
                raise AssertionError(f'Payload validator missed negative control: {name}')
        report['negative_controls'] = rejected
    args.output.write_text(json.dumps(report, indent=2)+'\n')
    for case in cases:
        totals = [row['instructions']['total'] for row in case['rows']]
        print(dict(active=case['active'], flags=case['flags'], packets=case['packets'],
                   mean_instructions=sum(totals)/len(totals), maximum=max(totals)))
    for case in receive:
        print(dict(receive_active=case['active'], phase=case['phase'], rearmed=case['rearmed'],
                   instructions=case['instructions']))


if __name__ == '__main__':
    main()
