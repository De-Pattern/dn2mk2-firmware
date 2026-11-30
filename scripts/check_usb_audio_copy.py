"""Compare linked fixed-stride copies with native packet/state execution.

No device access. Idealized USB completion, no cycles or contention model.
"""
import argparse
import hashlib
import json
import struct
from pathlib import Path
from dnfw.patch import cbuild
from dnfw.sidecar.usb_audio_copy import ENTRIES,apply_hooks
import profile_usb_audio_packets as packets
from profile_usb_stereo_packets import steady,narrow_packet_image
from dnfw.sidecar.usb_stereo import ENTRIES as STEREO_ENTRIES,apply_hooks as stereo_hooks


def main():
    ap=argparse.ArgumentParser(description=__doc__)
    ap.add_argument('--image',type=Path,required=True)
    ap.add_argument('--output',type=Path,required=True)
    ap.add_argument('--original-copy',action='store_true',help='Exercise the same-image baseline selector')
    args=ap.parse_args();assert not args.output.exists(),'Preserve prior evidence'
    linked=cbuild.build([Path('csrc/sidecar/usb_audio_copy.S'),Path('csrc/sidecar/usb_stereo.S')],
        base=0x46AC0000,entries=ENTRIES+STEREO_ENTRIES+('sc_usb_copy_fast',),
        defines={'DNFW_SC_AUDIO_COPY_FAST':1,'DNFW_SC_AUDIO_COPY_COMPARE':1})
    assert linked.bss==0 and len(linked.image)<4096
    raw=args.image.read_bytes();patched=bytearray(raw)
    def edit(at,new,why,old):
        offset=at-packets.BASE;assert patched[offset:offset+len(old)]==old,why
        patched[offset:offset+len(new)]=new
    apply_hooks(raw,linked.symbols,edit)
    stereo_hooks(raw,linked.symbols,edit)
    patched=bytes(patched)
    Base=packets.PacketReplay
    class Replay(Base):
        def __init__(self,image,tx_bytes=1012):
            super().__init__(image,tx_bytes)
            self.cpu.mem_map(linked.base,4096);self.cpu.mem_write(linked.base,linked.image)
            self.put(linked['sc_usb_copy_fast'],int(not args.original_copy))
            for name in ('sc_usb_stereo_active','sc_usb_stereo_requested'):
                self.put(linked[name],int(tx_bytes==88))
            self.put(linked['sc_usb_in_alt'],2 if tx_bytes==88 else 3)
        def tick(self,cpu,pc,size,data):
            if linked.base<=pc<linked.end:
                self.count['total']+=1;self.count['fixed_copy']+=1
                if pc in (linked['sc_usb_stereo_prime_submitted'],linked['sc_usb_stereo_frame_submitted']):
                    assert self.last_descriptor is not None
                    qhead=self.qheads[self.last_descriptor[1]]
                    self.put(qhead+0x30,0);self.put(qhead+0x34,0);self.put(0xFC0B01B0,0)
                    self.last_descriptor=None
            else:super().tick(cpu,pc,size,data)
    results=[]
    for size,flags in ((s,f) for s in (1012,88) for f in (False,True)):
        variants=[dict(flags=flags,phase=p) for p in range(7)]
        variants += [dict(flags=flags,payload=False),dict(flags=flags,skip=47),dict(flags=flags,pad=64)]
        for v in variants:
            ref=steady(raw if size==1012 else narrow_packet_image(raw),size,**v)
            new=steady(patched,size,factory=Replay,**v)
            assert ref['hash']==new['hash']
            results.append(dict(size=size,case=v,hash=new['hash'],reference_instructions=ref['mean_instructions'],
                                candidate_instructions=new['mean_instructions']))
    receive=[]
    for active,phase in [(False,0)]+[(True,p) for p in range(7)]:
        ref=packets.run_receive(raw,active,phase)
        try:
            packets.PacketReplay=Replay
            new=packets.run_receive(patched,active,phase)
        finally:packets.PacketReplay=Base
        assert {k:v for k,v in ref.items() if k!='instructions'}=={k:v for k,v in new.items() if k!='instructions'}
        receive.append(dict(active=active,phase=phase,stock=ref,candidate=new))
    # Match every observable RX state byte as well as sample buffers. Include
    # marker delivery, startup skip/pad, starvation, errors and short calls.
    def rx_state(image,factory,phase,samples,scenario):
        r=factory(image);r.cpu.mem_write(packets.TDM-16,b'\xA5'*2144)
        r.put(0x40305294,1);r.put(0x40305018,phase)
        r.put(0x40305264,0x46A0A000);r.put(0x40305260,0x46A0D000)
        if scenario=='skip':r.put(0x40305014,11)
        if scenario=='pad':r.put(0x40305274,9)
        if scenario=='startup':r.put(0x4030527c,1);r.put(0x4664af48,3)
        for i in range(6):
            data=bytearray((i*61+j*17)&255 for j in range(256))
            data[:4]=struct.pack('>BBH',7,4 if scenario=='marker' else 255,(65530+i*7)&65535)
            address=0x46A05000+i*256;descriptor=0x46A0A000+i*64
            r.cpu.mem_write(address,bytes(data));r.put(descriptor+48,address)
            r.put(descriptor+52,descriptor+64 if i<5 else 0)
            if i==2 and scenario in ('active','error'):
                r.cpu.mem_write(descriptor+7,bytes([128 if scenario=='active' else 64]))
        r.invoke(packets.RX,(packets.TDM,packets.FLAGS,packets.FLAGS+4,samples))
        regions=[(packets.TDM-16,2144),(packets.FLAGS,8),(0x40305000,0x300),
                 (0x80000000,0x10000),(0x46A05000,6*256),(0x46A0A000,6*64)]
        return [bytes(r.cpu.mem_read(a,n)) for a,n in regions]
    states=[]
    for phase in range(7):
        for samples in (1,7,8,31,32):
            for scenario in ('normal','marker','skip','pad','startup','active','error'):
                assert rx_state(raw,Base,phase,samples,scenario)==rx_state(patched,Replay,phase,samples,scenario),(phase,samples,scenario)
                states.append(dict(phase=phase,samples=samples,scenario=scenario))
    report=dict(scope=__doc__,source_sha256=hashlib.sha256(raw).hexdigest(),
                code_sha256=hashlib.sha256(linked.image).hexdigest(),code_bytes=len(linked.image),
                fast=not args.original_copy,tx=results,rx=receive,rx_state_parity=states,hardware_validated=False)
    args.output.write_text(json.dumps(report,indent=2)+'\n')
    print(json.dumps(dict(code_bytes=len(linked.image),tx=results[0],stereo=results[20],rx=receive[1],rx_state_cases=len(states)),indent=2))


if __name__=='__main__':main()
