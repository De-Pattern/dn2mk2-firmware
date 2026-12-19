#ifndef SMP_SLICE_SELECT_H
#define SMP_SLICE_SELECT_H

/* v1.14 (from kittito's 0.648, with his agreement to share): SLCE's raw coarse value 0..127 as a slice.
 * 0 and 1 are NOTE, even detents 2..126 slices 1..63, and the endpoint 127 slice 64 (before, 64 was never
 * reachable: GRID's 64th cell, SLICE's 64th slice). The DSP decodes it the same way
 * (dnfw.sampler.program.slice_selection). */
static inline int smp_slice_number(int raw)
{
    return raw >= 127 ? 64 : raw >> 1;
}

static inline int smp_slice_raw(int slice)
{
    return slice >= 64 ? 127 : slice * 2;
}

#endif
