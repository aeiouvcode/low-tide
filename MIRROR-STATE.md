# Mirror state: main is frozen, the live line is rebuild-eba3df3

`main`'s tip is 6619eb27b75a6b2d72ed7e58fbfe7f485f953b20, "low tide v2.4: the lane's working
tree at 59ae241", dated 2026-12-10 19:21. It is the last snapshot of the lane's tree taken
before the 2026-12-11 07:57 workspace reset.

It is not an abandoned push and nothing is missing from it. It is deliberately held.

## Why it was not merged with, and not forced onto, the lane's current line

After the reset the lane rebuilt its line from the public site commit 621a6b1 rather than
continuing from this snapshot. The two lines share one ancestor, 37e4d6c (2026-11-21), and
diverge there.

The lane commits that main's snapshots name - 6439eab and 59ae241 - exist nowhere in the
rebuilt line, so main is the only place those trees survive.

main also holds perf.html, which appears in no commit of the rebuilt line. Forcing the rebuilt
line onto main, or merging it and taking its tree, would drop the only copy of that file. So
main stays where it is.

## The live line

`rebuild-eba3df3` tracks the lane's line: 621a6b1, then eba3df3 (the transcript replay),
e5c1db1, and on to the current tip. Bundle traffic lands there.

Read `rebuild-eba3df3` for the current state of the work. Read `main` for the pre-reset
snapshot.

## If the two are ever reconciled

That is the owner's decision, not a routine push. It needs perf.html carried explicitly, and
the three snapshot commits (e23b895, 7bb5d17, 6619eb2) preserved by name.

---

## Where the tip actually sits

The note commits sit on top of the snapshot. The snapshot is
6619eb27b75a6b2d72ed7e58fbfe7f485f953b20, dated 2026-12-10, and main's tip is a note commit
whose parent chain leads straight back to it - `git log --oneline main` shows where the tip is
today. "Untouched since Dec 10" therefore describes 6619eb2, not the tip.

Every file the snapshot holds is byte-identical to the snapshot; the note commits add and edit
only this file. Naming the tip sha here would go stale on the next note commit, which is why
this paragraph describes the shape instead of quoting a sha.
