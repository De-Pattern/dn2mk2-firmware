"""Offline DN2 USB stereo-format feasibility; this does not produce firmware.

Compare real stock startup and packetizer code with a guarded in-place prototype.
Both continue to use the original packet/descriptor rings and eight-lane RX.
Immediate transfer completion models payload correctness, not USB timing.
"""
import argparse
import hashlib
import json
from pathlib import Path
import struct

from profile_usb_audio_packets import BASE, FLAGS, SPI, TDM, PacketReplay, run_receive

START_IN = 0x40003036
PATCHES = (
    # Physical SRAM slot stride stays 1012; only bytes transferred change.
    (0x40002FBA, '487803f4', '48780058', 'prime zero length'),
    (0x40002FBE, '243c03f40080', '243c00580080', 'prime descriptor token'),
    (0x40003006, '203c000003f4', '203c00000058', 'prime descriptor length'),
    (0x4000322A, '2c3c0000008c', '2c3c00000008', 'logical frame stride'),
    (0x40003270, '48780038', '48780008', 'copy main stereo only'),
    (0x40003284, '4e93', '4e71', 'omit packed stem copy'),
    (0x4000328C, '49ec008c', '49ec0008', 'destination frame stride'),
    (0x40003298, '203c0000008c', '203c00000008', 'silence frame stride'),
    (0x4000330A, '2c3c000003f4', '2c3c00000058', 'steady descriptor length'),
    (0x40003328, '223c03f40080', '223c00580080', 'steady descriptor token'),
)


def narrow_packet_image(image):
    output = bytearray(image)
    for address, old, new, reason in PATCHES:
        old, new = bytes.fromhex(old), bytes.fromhex(new)
        offset = address - BASE
        assert image[offset:offset+len(old)] == old, reason
        assert len(old) == len(new)
        output[offset:offset+len(new)] = new
    return bytes(output)


def startup(image, size, alt, factory=PacketReplay):
    replay = factory(image, tx_bytes=size)
    counts = replay.invoke(START_IN, (alt,))
    assert len(replay.packets) == 11
    for index, packet in enumerate(replay.packets):
        expected = bytearray(size)
        struct.pack_into('>BBH', expected, 0, 7, 0, (index+1)*7)
        assert packet == expected, f'Non-silent prime packet {index}'
    return dict(alt=alt, size=size, packets=len(replay.packets), instructions=counts,
                hash=hashlib.sha256(b''.join(replay.packets)).hexdigest())


def steady(image, size, flags, payload=True, phase=0, skip=0, pad=0, factory=PacketReplay):
    replay = factory(image, tx_bytes=size)
    stride = (size-32)//7
    replay.put(0x4030529C, 1)
    replay.put(0x40305298, int(payload))
    replay.put(0x40305290, 65520)
    replay.put(0x40305278, skip)
    # Native startup compensation: d2=max(0,(frames_elapsed-1)*32).
    if pad:
        replay.put(0x4030525C, 1)
        replay.put(0x4664AF48, pad//32+1)
    expected, expected_flags, rows = bytearray(), [], []
    for block in range(29):
        tdm = bytes((block*37+i*11+i//64)&255 for i in range(2048))
        spi = bytes((block*17+i*13+i//84)&255 for i in range(2688))
        control = [0x12340000+block*32+i for i in range(32)]
        replay.cpu.mem_write(TDM, tdm)
        replay.cpu.mem_write(SPI, spi)
        replay.cpu.mem_write(FLAGS, struct.pack('>32I', *control))
        # Variable first call exercises every packet residual phase.
        samples = phase if block == 0 and phase else 32
        dropped = min(skip, samples)
        skip -= dropped
        if block == 0:
            expected.extend(bytes(pad*stride))
            expected_flags.extend([0]*pad)
        for i in range(dropped, samples):
            value = tdm[i*64:i*64+8] if stride == 8 else tdm[i*64:i*64+56]+spi[i*84:(i+1)*84]
            expected.extend(value if payload else bytes(stride))
            expected_flags.append(control[i] if flags and payload else 0)
        rows.append(replay.call(samples=samples, flags=flags))
    packets = len(expected)//(stride*7)
    assert len(replay.packets) == packets
    assert replay.get(0x40305024) == len(expected)//stride % 7
    for i, packet in enumerate(replay.packets):
        assert packet[:2] == b'\x07\x00'
        assert struct.unpack('>H', packet[2:4])[0] == (65520+(i+1)*7)&65535
        assert list(struct.unpack('>7I', packet[4:32])) == expected_flags[i*7:(i+1)*7]
        assert packet[32:] == expected[i*stride*7:(i+1)*stride*7], f'Payload mismatch {i}'
    return dict(size=size, flags=flags, payload=payload, phase=phase,
                packets=packets, mean_instructions=sum(r['total'] for r in rows)/len(rows),
                rows=rows, hash=hashlib.sha256(b''.join(replay.packets)).hexdigest())


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--image', type=Path, required=True)
    parser.add_argument('--output', type=Path, required=True)
    args = parser.parse_args()
    original = args.image.read_bytes()
    narrow = narrow_packet_image(original)
    stock_start = [startup(original, 1012, alt) for alt in (1, 2, 3)]
    assert len({case['hash'] for case in stock_start}) == 1
    narrow_start = startup(narrow, 88, 2)
    cases = []
    for image, size in ((original, 1012), (narrow, 88)):
        for flags in (False, True):
            for phase in range(7):
                cases.append(steady(image, size, flags, phase=phase))
        cases.append(steady(image, size, True, payload=False))
        cases.append(steady(image, size, True, skip=47))
        cases.append(steady(image, size, True, pad=64))
    rx = [run_receive(narrow, True, phase) for phase in range(7)]
    assert rx == [run_receive(original, True, phase) for phase in range(7)]
    report = dict(scope=__doc__, image_sha256=hashlib.sha256(original).hexdigest(),
                  stock_start=stock_start, narrow_start=narrow_start,
                  cases=cases, unchanged_eight_lane_receive=rx,
                  production_ready=False,
                  missing=['conditional mode dispatch', 'capability negotiation',
                           'stream lifecycle switching', 'hardware timing/audio validation'])
    args.output.write_text(json.dumps(report, indent=2)+'\n')
    print('Stock starts alt 1/2/3 with identical 1012-byte packets; prototype starts with 88.')
    for case in cases:
        if case['phase'] == 0:
            print({k:v for k,v in case.items() if k not in ('rows', 'hash')})
    print('Eight return lanes unchanged in all seven receive phases.')


if __name__ == '__main__':
    main()
