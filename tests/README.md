# How to read the records in this directory

Every number in these files was measured on a live render, and most of them have been revised at least once. Read
the standing rules first, because each one was paid for.

## The eleven rules this lane earned the hard way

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

6. **A NUMBER FROM ONE INSTRUMENT IS NEVER QUOTED BESIDE A NUMBER FROM ANOTHER, AND THE INSTRUMENT IS NAMED
   WITH THE NUMBER.** The same water measured twice on this lane reads 0.0300 and 19.674, because the two passes
   used different scales and different regions; quoted side by side they read as a factor of 650 in the sea's
   motion. Percentages are only ever computed WITHIN one pass. When two passes exist, the pass is named and the
   absolute numbers are not compared. Three lanes hit this in one night - px against px squared, two contrast
   thresholds read as one column, and this one - so it is a rule, not an accident. (`lobe-sweep.txt`)

7. **EVERY CAPTURE ASSERTS ITS FRAMES ARE DISTINCT.** A frozen clock produces perfectly reproducible frames, so a
   run that measured nothing passes determinism, stability and every other check in the harness. On 17 Dec an
   unpatched capture of the shipped build returned four identical frames, because the page ran its own clock under
   `clock=freeze`; the same mechanism, on the same afternoon, moved the ocean lane's foam because advection
   accumulated from the page's real-time clock while the harness fed a frame-indexed one. A control that freezes the
   harness's clock does not freeze the page's. `tests/tcap.py` now runs `assert_distinct` at the end of every
   capture and as `distinct <tag>` on any existing set; it is proved to fire by being run on the degenerate set.
   (`lobe-sweep.txt`)

8. **A CAPTURE MUST PROVE IT IS OF THE NAMED BUILD, NOT MERELY THAT IT MOVED.** Distinctness (rule 7) is a
   property of the capture; provenance is a property of the subject, and they are different. On 17 Dec two arms
   captured sixteen distinct frames of the PREVIOUS arm because the page load never committed - rule 7 passed them
   cleanly, because a stale page still animates. `tests/levers.py` now stamps each page with its own name and content
   hash, reads the marker back from the loaded document before frame one and refuses on a mismatch, and then checks
   across arms that no arm's frame 00 is within 25 of 255 of another's. Proved on the four specular arms, each
   printing "frame 00 differs from every other arm by more than 25 of 255". (`decoupled.txt`)

9. **AN ABSOLUTE THRESHOLD IS APPLIED TO A SINGLE FRAME, NEVER TO A TEMPORAL MEAN.** A mean answers "how
   persistently"; reading a brightness off it answers a question about a picture nobody can see. On 17 Dec this
   produced two wrong claims in one session: a path peak of 0.375 that made our core look 2.5 times dimmer than the
   reference's (single frames read 0.918 median against 0.954), and a near-field count above 0.25 linear of zero
   that made our near water look incapable of a highlight (single frames read a 0.721 median peak, above the
   reference's 0.471, in 9 frames of 16). Ratios and shares are safe on a mean because both sides are averaged;
   absolutes are not. Every absolute column must say which frame it came from. (`decoupled.txt`)

10. **A NULL FROM AN ARM THAT DID NOT APPLY THE TREATMENT IS NOT EVIDENCE AGAINST THE HYPOTHESIS - IT IS
   EVIDENCE THAT THE ARM WAS NOT THE ARM.** The slope-tail arm's first version transformed only the near octave
   and moved the near slope sd by 3 per cent, because the octave is a small addend on top of the .96/.60 slope
   term; it compiled, it rendered, its frames were distinct, its provenance check passed, and it would have
   produced a null that said nothing about the tail. Before a null is reported, prove the treatment reached the
   quantity it claims to change - here by a probe build that reads that quantity back (sd 0.09224 base against
   0.09227 arm), not by the fact that the arm built. The same rule governs every patch: an injection must prove
   it fires, and a lever must prove it moved the thing it names. (`decoupled.txt`, the slope-tail arm)

11. **AN INSTRUMENT THAT SATURATES IN THE REGION THE QUESTION IS ABOUT REPORTS ON ITS OWN LIMIT.** The sd probe
   clamped at +-0.5 and therefore underestimated the slope sd exactly where the tail lives - the part the arm was
   changing. It read 0.09224 on the base against 0.11181 at half gain, and every k solved against it was wrong.
   Check the headroom of a probe against the range the arm can reach, not against the range the baseline occupies,
   and prefer a gain that keeps the whole distribution inside the sensor. (`decoupled.txt`, the slope-tail sweep)

## Before you quote a number




- Check whether it was later withdrawn in the same file or in a later one. Withdrawals are kept in place rather
  than deleted, with the reason, so the refutation stays rebuildable.
- Every temporal number comes from `tests/tcap.py` on a controlled clock: frames at declared animation times,
  determinism and non-degeneracy preconditions, absolute luminance unless a file says otherwise.
- A frame comparison is not a time series. Anything animated is judged on amplitude, period and lag.
