"""Bounded native USB payload oracle, independent of external-engine adapters."""
import hashlib, struct
from profile_usb_audio_packets import TDM, SPI, FLAGS, PacketReplay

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

