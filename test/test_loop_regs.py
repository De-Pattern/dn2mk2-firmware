"""dnfw.perc.regs: a loop's count goes to a register only where the whole program leaves one free."""
import re

from dnfw.perc.regs import counts

LOOP = """      R0 = 0x20;
      DM(0x2ddee0) = R0;
.GLOBAL wr_t_loop_1.;
wr_t_loop_1.:
{body}
      R0 = DM(0x2ddee0);
      R0 = R0 - 1;
      DM(0x2ddee0) = R0;
      IF NE JUMP 0x0;                   // -> wr_t_loop_1.
"""


def go(body, after="      JUMP 0x1c9000;\n", before=""):
    stats = {}
    out = counts(before + LOOP.format(body=body) + after, stats)
    return stats["moved"], out


# the program after the loop, reading nothing of ours: every register is written before it is read
CLEAN = "".join(f"      R{r} = 0x1;\n" for r in range(16)) + "      DM(0x2ddee0) = R0;\n      JUMP 0x1c9000;\n"


def test_a_free_register_takes_the_count():
    moved, out = go("      R4 = DM(I5, M6);\n      DM(I4, M6) = R4;", CLEAN)
    assert moved == 1
    head = out.split("wr_t_loop_1.:")[1].split("JUMP")[0]
    assert "0x2ddee0" not in head
    r = re.search(r"R(\d+) = R\1 - 1;", head)[1]
    assert r != "4" and f"R{r} = 0x20;" in out.split("wr_t_loop_1.:")[0]


def test_no_register_is_free_when_the_code_after_reads_them_all():
    assert go("      R4 = DM(I5, M6);\n      DM(I4, M6) = R4;")[0] == 0              # (a jump out of the program reads everything)


def test_only_the_register_nobody_reads_is_taken():
    after = "".join(f"      R{r} = 0x1;\n" for r in (0, 9)) + "      DM(0x2ddee0) = R0;\n      JUMP 0x1c9000;\n"
    moved, out = go("      F4 = F4 * F5;", after)
    assert moved == 1 and "R9 = R9 - 1;" in out


def test_a_body_that_reads_the_count_keeps_it():
    assert go("      R4 = DM(0x2ddee0);\n      DM(I4, M6) = R4;", CLEAN)[0] == 0
    assert go("      DM(I4, M6) = R0;", CLEAN)[0] == 0                                 # (the count, left in R0)


def test_a_word_read_after_the_loop_keeps_it():
    assert go("      F4 = F4 * F5;", "      R4 = DM(0x2ddee0);\n" + CLEAN)[0] == 0


def test_an_unknown_line_in_the_loop_keeps_it():
    assert go("      R4 = BSET R4 BY 3;", CLEAN)[0] == 0


def test_a_way_out_of_the_loop_keeps_it():
    out = "      IF EQ JUMP 0x0;                   // -> wr_t_out_2."
    assert go("      F4 = F4 * F5;\n" + out, ".GLOBAL wr_t_out_2.;\nwr_t_out_2.:\n" + CLEAN)[0] == 0


def test_a_routine_called_in_the_loop_keeps_its_registers():
    call = ("      I12 = 0x0;                    // return address - 1: wr_t_ret_3. - 1\n"
            "      JUMP 0x0;                     // -> wr_t_sub_x.\n.GLOBAL wr_t_ret_3.;\nwr_t_ret_3.:")
    sub = ".GLOBAL wr_t_sub_x.;\nwr_t_sub_x.:\n" + "".join(f"      R{r} = R{r} - 1;\n" for r in range(1, 15)) + "      JUMP (M14, I12);\n"
    moved, out = go(call, CLEAN + sub)
    assert moved == 1 and "R15 = R15 - 1;" in out                                    # (the only one the routine leaves)
    full = sub.replace("      JUMP (M14", "      R15 = R15 - 1;\n      R0 = 0x1;\n      JUMP (M14")
    assert go(call, CLEAN + full)[0] == 0


def test_two_loops_one_in_the_other_take_two_registers():
    inner = ("      R0 = 0x8;\n      DM(0x2ddee4) = R0;\n.GLOBAL wr_t_loop_9.;\nwr_t_loop_9.:\n      F4 = F4 * F5;\n      R0 = DM(0x2ddee4);\n"
             "      R0 = R0 - 1;\n      DM(0x2ddee4) = R0;\n      IF NE JUMP 0x0;                   // -> wr_t_loop_9.")
    moved, out = go(inner, CLEAN.replace("      JUMP 0x1c9000", "      DM(0x2ddee4) = R0;\n      JUMP 0x1c9000"))
    assert moved == 2 and len(set(re.findall(r"(R\d+) = \1 - 1;", out))) == 2


def test_the_real_program_moves_counts_and_keeps_its_stores():
    from dnfw.perc import dsl, live as PL, program as P
    from dnfw.waverider import dsp
    keep, dsl.PAIR = dsl.PAIR, False
    try:
        text = P.program(PL.layout(), dsp.SMP_SW)
    finally:
        dsl.PAIR = keep
    stats = {}
    out = counts(text, stats)
    assert stats["moved"] >= 60
    posts = lambda t: [ln.split("//")[0].strip() for ln in t.splitlines() if "(I" in ln]     # noqa: E731
    assert posts(out) == posts(text)                                                 # every access through a pointer, in order


def test_a_jump_into_the_loop_from_outside_refuses_it():                             # audit F71
    body = "      R4 = DM(I5, M6);\n.GLOBAL wr_t_in.;\nwr_t_in.:\n      DM(I4, M6) = R4;"
    assert go(body, CLEAN)[0] == 1
    assert go(body, CLEAN, "      IF EQ JUMP 0x0;                   // -> wr_t_in.\n")[0] == 0


def test_an_address_an_index_could_take_to_the_count_refuses_it():                   # audit F71
    body = "      R4 = DM(I5, M6);\n      DM(I4, M6) = R4;"
    # the count's word is 0x2ddee0: a loaded address within 32 bytes of it, on either side, refuses the loop (v1.18)
    for at in (0x2ddec0, 0x2dded4, 0x2ddee0, 0x2ddee4, 0x2ddf00):
        assert go(body, CLEAN, f"      I5 = {at:#x};\n")[0] == 0, hex(at)
    for at in (0x2ddebc, 0x2ddf04):                                                      # the first words past it, either side
        assert go(body, CLEAN, f"      I5 = {at:#x};\n")[0] == 1, hex(at)


def test_a_count_that_is_not_a_constant_stays_in_memory():                           # audit F71: PASS would set the flags
    body = "      R4 = DM(I5, M6);\n      DM(I4, M6) = R4;"
    src = LOOP.format(body=body).replace("R0 = 0x20;", "R0 = R4 AND R0;")
    assert counts(src + CLEAN) == src + CLEAN


def test_a_conversion_by_zero_is_a_plain_one_and_its_zero_goes():                     # v1.18
    from dnfw.perc.regs import floats
    st = {}
    out = floats("      R12 = 0x0;\n      F4 = FLOAT R2 BY R12;\n      DM(0x2ddee0) = R4;\n" + CLEAN, st)
    assert "      F4 = FLOAT R2;" in out and "R12 = 0x0;" not in out and st["floats"] == 1


def test_a_zero_read_later_stays_and_an_unknown_scale_stays():                        # v1.18: the controls
    from dnfw.perc.regs import floats
    out = floats("      R12 = 0x0;\n      F4 = FLOAT R2 BY R12;\n      DM(0x2ddee0) = R12;\n      DM(0x2ddee4) = R4;\n" + CLEAN)
    assert "R12 = 0x0;" in out and "F4 = FLOAT R2;" in out
    out = floats("      R12 = 0x0;\n.GLOBAL wr_a.;\nwr_a.:\n      F4 = FLOAT R2 BY R12;\n      DM(0x2ddee0) = R4;\n" + CLEAN)
    assert "BY R12" in out and "R12 = 0x0;" in out              # (something may jump to the label with another R12)
    out = floats("      R12 = 0x0;\n      R12 = R3 AND R5;\n      F4 = FLOAT R2 BY R12;\n      DM(0x2ddee0) = R4;\n" + CLEAN)
    assert "BY R12" in out


def test_a_placeholder_for_stocks_instruction_stays():                                # v1.18
    from dnfw.perc.regs import floats
    src = "      R0 = 0x5a5a0001;                  // placeholder: the stock instruction\n" + CLEAN
    assert "0x5a5a0001" in floats(src)
    assert "0x5a5a0001" not in floats(src.replace("placeholder: the stock instruction", "a constant"))
