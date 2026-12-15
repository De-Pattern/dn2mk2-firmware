"""A MIDI port for the tools on macOS and Linux (Windows keeps tools/winmidi.py): the same Port interface,
through mido and python-rtmidi (`pip install mido python-rtmidi`).

    port = Port("Digitone II")        # the first input and output whose names contain this text
    port.send(sysex_bytes)            # one SysEx message, F0 ... F7
    msgs = port.receive(1.0, until=f) # SysEx messages (F0 ... F7) received within 1 s, early once f(msgs)
    port.close()
"""
from __future__ import annotations

import time


def _mido():
    try:
        import mido  # noqa: PLC0415
        mido.set_backend("mido.backends.rtmidi")
        return mido
    except ImportError as e:  # pragma: no cover - a user's machine
        raise SystemExit("needs mido and python-rtmidi: pip install mido python-rtmidi") from e


def ports() -> tuple[list[str], list[str]]:
    mido = _mido()
    return mido.get_input_names(), mido.get_output_names()


class Port:
    def __init__(self, name: str = "Digitone II"):
        mido = _mido()
        ins, outs = mido.get_input_names(), mido.get_output_names()
        i = next((n for n in ins if name.lower() in n.lower()), None)
        o = next((n for n in outs if name.lower() in n.lower()), None)
        if i is None or o is None:
            raise SystemExit(f"no MIDI port named like {name!r}: inputs {ins}, outputs {outs}")
        self._mido = mido
        self.i = mido.open_input(i)
        self.o = mido.open_output(o)

    def send(self, data) -> None:
        self.o.send(self._mido.Message.from_bytes(list(bytes(data))))

    def receive(self, seconds: float = 1.0, until=None) -> list[bytes]:
        msgs, end = [], time.time() + seconds
        while time.time() < end:
            got = False
            for m in self.i.iter_pending():
                if m.type == "sysex":
                    msgs.append(bytes(m.bytes()))
                    got = True
            if got and until and until(msgs):
                break
            if not got:
                time.sleep(0.002)
        return msgs

    def close(self) -> None:
        self.i.close()
        self.o.close()
