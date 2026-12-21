"""Audit (pass 23, F59): which stock functions our C calls read %a0/%a1/%d0/%d1 on entry before writing them?

A C call passes everything on the stack. A stock function that returns a struct or a std::string by value takes the
address to write it to in %a0 (GCC's m68k ABI): called through a C function pointer it writes wherever %a0 points.
PERFORM's SETUP did (0x40036a06 wrote over its own first instruction: Q-D-20/21).

    m68k-linux-gnu-objdump -D -b binary -m m68k:isa-c:emac --adjust-vma=0x40000400 section_3_MAIN_OS.bin > main111.dis
    python3 scripts/audit_abi_inputs.py main111.dis $(find csrc -name "*.c")

Prints each such function with the first read. Its own control: 0x40036a06, 0x4003660c and 0x400365c8 (the parameter
sets' name functions) must be reported. Not seen: a call through a vtable or a table (list those by hand:
grep -n "vt\\[\\|(void \\*\\*\\*)" csrc)."""
import collections
import re
import sys

sys.setrecursionlimit(10000)
CONTROLS = (0x40036A06, 0x4003660C, 0x400365C8)
dis, src = sys.argv[1], sys.argv[2:]
L=[];IDX={}
for line in open(dis):
    p=line.rstrip('\n').split('\t')
    if len(p)<3 or not p[0].strip().endswith(':'): continue
    a=int(p[0].strip()[:-1],16); L.append((a,p[2])); IDX[a]=len(L)-1
rg=re.compile(r'%(a[0-7]|d[0-7]|fp|sp)')
def sd(t):
    """(reads, writes) of regs, approximate"""
    m=t.split(None,1); op=m[0]; ar=m[1] if len(m)>1 else ''
    # split args at top-level commas
    args=[];d=0;c=''
    for ch in ar:
        if ch=='(':d+=1
        if ch==')':d-=1
        if ch==',' and d==0: args.append(c);c=''
        else: c+=ch
    if c: args.append(c)
    R=set();W=set()
    def regs(s):
        s2=re.sub(r'%(d[0-7])-%(d[0-7])',lambda k:','.join('%d'+str(i) for i in range(int(k[1][1]),int(k[2][1])+1)),s)
        s2=re.sub(r'%(a[0-5])-%(a[0-5]|fp)',lambda k:','.join('%a'+str(i) for i in range(int(k[1][1]),(6 if k[2]=='fp' else int(k[2][1]))+1)),s2)
        return set(rg.findall(s2))
    if op.startswith('movem'):
        if '@' in args[0]: R|=regs(args[0]); W|=regs(args[1])
        else: R|=regs(args[1]); SAVE=regs(args[0]); 
        return R,W,op,args
    if not args: return R,W,op,args
    if op.startswith(('move','mvz','mvs','mov3','lea')):
        for x in args[:-1]: R|=regs(x)
        x=args[-1]
        if re.fullmatch(r'%\w+',x): W|=regs(x)
        else: R|=regs(x)
        return R,W,op,args
    if op.startswith('clr') or re.match(r's(eq|ne|cs|cc|t|f|gt|ge|lt|le|hi|ls|mi|pl)$',op):
        x=args[0]
        (W if re.fullmatch(r'%\w+',x) else R).update(regs(x)); return R,W,op,args
    if op in('subl','subal','eorl') and len(args)==2 and args[0]==args[1]: return R,regs(args[1]),op,args
    for x in args: R|=regs(x)
    x=args[-1]
    if re.fullmatch(r'%\w+',x) and not op.startswith(('cmp','tst','btst','pea','jsr','jmp')): W|=regs(x)
    return R,W,op,args
def entry(f,maxn=400):
    want={'a0','a1','d0','d1'}
    seen={}; st=[(f,frozenset())]; out={}
    n=0
    while st and n<maxn:
        a,w=st.pop()
        while a in IDX and n<maxn:
            if a in seen and seen[a]<=w: break
            seen[a]=w; n+=1
            i=IDX[a]; t=L[i][1]; nx=L[i+1][0] if i+1<len(L) else None
            R,W,op,args=sd(t)
            for r in (R&want)-w: out.setdefault(r,(a,t))
            w=frozenset(w|(W&want))
            if op in('rts','rte'): break
            tg=re.search(r'0x([0-9a-f]{8})\)?$',t)
            if op.startswith(('jsr','bsr')):
                # a callee: a0.. as inputs of the callee when not yet written
                if tg:
                    e=memo(int(tg[1],16))
                    for r in set(e)-w: out.setdefault(r,(a,t+' -> '+str(e[r])))
                w=frozenset(want)
            elif op.startswith('jmp') or op.startswith('bra'):
                if tg: a=int(tg[1],16); continue
                break
            elif op.startswith('b') and tg and not op.startswith(('bset','bclr','btst','bchg','bitrev','byterev')): st.append((int(tg[1],16),w))
            a=nx
    return out
M={}
def memo(f):
    if f in M: return M[f]
    M[f]={}
    M[f]=entry(f); return M[f]
if __name__=='__main__':
    uses=collections.defaultdict(list)
    for s in src:
        for k,line in enumerate(open(s,errors='replace'),1):
            for m in re.finditer(r'\(\*(?:const )?\)\s*\([^()]*(?:\([^()]*\)[^()]*)*\)\)\s*0x(40[0-9A-Fa-f]{6})u?',line): uses[int(m[1],16)].append((s.split('csrc/')[-1],k,line.strip()[:110]))
    print(len(uses),'stock functions called through casts')
    for f in sorted(uses):
        e=memo(f)
        if e: print(hex(f),{r: (hex(x[0]), x[1]) for r, x in e.items()},uses[f][0][:3],len(uses[f]))
    seen=[f for f in CONTROLS if 'a0' in memo(f)]
    print("control: the parameter sets' name functions", 'all found to take %a0' if len(seen)==len(CONTROLS) else f'MISSED {[hex(f) for f in CONTROLS if f not in seen]}: this check is not working')
    sys.exit(0 if len(seen)==len(CONTROLS) else 2)
