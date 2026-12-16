# How to read the records in this directory

Every number in these files was measured on a live render, and most of them have been revised at least once. Read
the standing rules first, because each one was paid for.

## The five rules this lane earned the hard way

1. **A RATIO BETWEEN TWO BANDS CARRIES BOTH BAND EDGES.** A profile that ramps steeply at one end turns a ratio
   into a statement about where the cut was made. The near/far "excess" of 1.97 was the far band averaging in the
   compressed rows just below the horizon; with a ramp-free far band the same build reads 0.84. Prefer a profile
   to a ratio. (`near-field-target.txt`)

2. **A STATISTIC MUST MATCH THE QUESTION, AND SO MUST ITS CURRENCY.** A region average answers a question about
   the region. A percentage of level exaggerates a dark near field: 6.58 relative was 1.97 absolute. State the
   currency beside the number. (`per-pixel-correction.txt`, `water-mask.txt`)

3. **A CONTROL PROVES THE INSTRUMENT IS CONSISTENT, NOT THAT THE RUN MEASURED WHAT IT CLAIMS.** Two sessions at
   the same declared animation time agreeing to 0 of 255 is what makes a run comparable to another run; a control
   inside one run cannot catch a fault shared by every run. (`tclock-window.txt`)

4. **A MASK THAT SELECTS ON THE STATISTIC BEING MEASURED BIASES IT, UNEVENLY.** Classifying water by its own
   temporal sd kept 84 per cent of one surface and 100 per cent of the other. Classify on something independent -
   mean luminance, in this lane. (`water-mask.txt`)

5. **DISTRUST FIRST THE RESULT THAT FLAVOURS YOUR HYPOTHESIS.** Both bad probes here were large in the direction
   the lane already believed: a coverage probe that measured the sun halo, and a high-pass that measured its own
   crop. When a result is bigger than its own mechanism can explain, suspect the probe's subject. (`sky-decision.txt`)

## Before you quote a number

- Check whether it was later withdrawn in the same file or in a later one. Withdrawals are kept in place rather
  than deleted, with the reason, so the refutation stays rebuildable.
- Every temporal number comes from `tests/tcap.py` on a controlled clock: frames at declared animation times,
  determinism and non-degeneracy preconditions, absolute luminance unless a file says otherwise.
- A frame comparison is not a time series. Anything animated is judged on amplitude, period and lag.
