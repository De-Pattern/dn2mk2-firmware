"""dev probe (untracked): where one machine's L2 and DDR accesses go, by 256-byte region, ours only"""
import sys, collections, pathlib
sys.path.insert(0, str(pathlib.Path(__file__).parent))
import sharc_memmap as MM
import sharc_waverider_m5 as G
import _acb
cnt = collections.Counter()
orig = MM.note
def note(state, address, width, write):
    a = getattr(address, "value", address)
    if isinstance(a, int) and MM.EXEC[0] is not None:
        b = MM.norm(a)
        if b is not None and MM.owner(MM.EXEC[0]) != "stock" and (MM.L2[0] <= b < MM.L2[1] or MM.DDR[0] <= b < MM.DDR[1]):
            cnt[(b >> 8) << 8] += 1
MM.note = note
MM.OURS[:] = MM.our_objects()
bind = G.fx.bind
def bound(*a, **k):
    r = bind(*a, **k); MM.install(G.fx.sr.Runner); return r
G.fx.bind = bound
sys.argv = [sys.argv[0]] + sys.argv[1:]
_acb.main()
tot = sum(cnt.values())
print("ours L2+DDR accesses", tot)
for k, v in cnt.most_common(30): print(hex(k), v)
