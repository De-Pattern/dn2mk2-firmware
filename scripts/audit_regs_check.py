import re, sys, collections
src = open(sys.argv[1]).read().splitlines()
out = open(sys.argv[2]).read().splitlines()
code = lambda s: s.partition("//")[0].strip()
note = lambda s: s.partition("//")[2].strip()
# 1. jump-like forms
forms = collections.Counter()
for s in src:
    c = code(s)
    if re.search(r"\b(JUMP|CALL|RTS|RTI|CJUMP|DO)\b", c):
        f = re.sub(r"0x[0-9a-f]+", "N", c)
        forms[f] += 1
print("jump forms:"); [print("  ", n, f) for f, n in forms.most_common()]
# 2. moved loops: find in output lines 'Rr = Rr - 1;' followed by IF NE JUMP to a label
labels = {}
for k, s in enumerate(src):
    m = re.match(r"^(\S+)\.:$", code(s))
    if m: labels[m[1]] = k
targets = collections.defaultdict(list)
for k, s in enumerate(src):
    c = code(s)
    if re.match(r"^(IF \w+ )?JUMP 0x0;$", c):
        t = note(s).removeprefix("-> ").rstrip(".") if note(s).startswith("-> ") else note(s).split(" ")[0].rstrip(".")
        targets[t].append(k)
# find original loops: R0 = DM(c); R0 = R0 - 1; DM(c) = R0; IF NE JUMP L (backward)
real = [k for k in range(len(src)) if code(src[k]) and not code(src[k]).startswith(".")]
loops = []
for q in range(3, len(real)):
    k = real[q]; c = code(src[k])
    if c != "IF NE JUMP 0x0;": continue
    t = note(src[k]).removeprefix("-> ").rstrip(".")
    if t not in labels or labels[t] >= k: continue
    a, b, cc = real[q-3], real[q-2], real[q-1]
    m = re.match(r"^R0 = DM\((-?0x[0-9a-f]+)\);$", code(src[a]))
    if m and code(src[b]) == "R0 = R0 - 1;" and code(src[cc]) == f"DM({m[1]}) = R0;":
        loops.append((labels[t], k, m[1], t))
print("count loops in source:", len(loops))
# which were moved: check output for the label's loop end having 'Rn = Rn - 1'
outcodes = [code(s) for s in out]
outlabels = {re.match(r"^(\S+)\.:$", c)[1]: k for k, c in enumerate(outcodes) if re.match(r"^(\S+)\.:$", c)}
moved = []
for top, end, w, t in loops:
    # in output, find the IF NE JUMP -> t
    ks = [k for k, s in enumerate(out) if code(s) == "IF NE JUMP 0x0;" and note(s).removeprefix("-> ").rstrip(".") == t]
    prev = [j for j in range(ks[0]-1, 0, -1) if outcodes[j]][0]
    m = re.match(r"^R(\d+) = R\1 - 1;$", outcodes[prev])
    if m and m[1] != "0":
        moved.append((top, end, w, t, int(m[1])))
    elif outcodes[prev] == "R0 = R0 - 1;" and f"DM({w}) = R0;" not in outcodes[prev-3:prev+1] and False:
        pass
print("moved (non-R0 count):", len(moved))
# 3. jumps into a moved loop body from outside it (to any label strictly inside (top, end])
for top, end, w, t, r in moved:
    inside = [n for n, k in labels.items() if top < k <= end]
    for n in inside:
        for j in targets.get(n, []):
            if not top <= j <= end:
                print("ENTRY INTO BODY:", t, "label", n, "from line", j)
    for j in targets.get(t, []):
        if j != end: print("EXTRA JUMP TO TOP:", t, j)
# 4. count word referenced elsewhere (as constant or address)
for top, end, w, t, r in moved:
    v = int(w, 16)
    refs = [k for k, s in enumerate(src) if w in code(s) and not top - 3 <= k <= end]
    consts = [k for k, s in enumerate(src) if re.search(rf"\b{w}\b", code(s)) and not top-3 <= k <= end]
    if refs: print("COUNT WORD", w, "of", t, "referenced outside at", refs[:5])
# 5. PASS inits: flags
for k, c in enumerate(outcodes):
    m = re.match(r"^R(\d+) = PASS R0;$", c)
    if not m: continue
    # scan forward until a flag-setting compute or a flag reader
    for j in range(k+1, min(k+60, len(outcodes))):
        cj = outcodes[j]
        if not cj or cj.startswith(".") or re.match(r"^\S+\.:$", cj): continue
        if cj.startswith("IF "):
            print("FLAG READ after PASS init at", k, "->", j, cj); break
        if re.search(r"= .*(\+|-|\*|AND|OR|XOR|PASS|LSHIFT|ASHIFT|MIN|MAX|FIX|FLOAT|TRUNC|ABS)|COMP\(", cj) and not re.match(r"^[RFI]\d+ = DM", cj) and not re.match(r"^DM\(", cj) and not re.match(r"^I\d+ = ", cj):
            break
print("PASS inits:", sum(1 for c in outcodes if re.match(r"^R\d+ = PASS R0;$", c)) - sum(1 for c in [code(s) for s in src] if re.match(r"^R\d+ = PASS R0;$", c)))
