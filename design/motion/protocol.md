# The motion protocol, version 1

This is what Chimp CNC is designed around: how the console, which
plans, talks to the motion side, which moves the machine.

Part 1 is the spirit: what the protocol is for and how to think of it.
Part 2 is the law: what each side must do, to the bit. Where the two
seem to differ, part 2 is what a side is tested against, and part 1 is
what part 2 is mended toward. Part 3 is what was chosen and why, and
what is still open.

Part 2 is written to be built in
[Adit](https://github.com/bdswaney/adit): its numbers are `i64` and
its sums are given as Adit. `check.py` beside this file works the same
formulas in Python's whole numbers, which have no bound, and shows what
part 2 says of them (how to run it is at its top). The motion core is
to be held to what `check.py` gives.

---

# Part 1. The spirit

## What the console talks to

The motion side **samples a function, on a clock it governs**.

- **The function** says where every joint is at each instant of the
  clock. The console defines it a piece at a time, ahead of where the
  clock has reached, and may define the far part of it again.
- **The clock** is the motion side's own. It runs at a rate from
  nothing to full.
- **Bounds** are everything else. Each thing that may slow the machine
  is a bound on the rate, and the rate is the least of them.

It is a railway. The console lays track ahead and posts the speeds. The
train never goes faster than lets it stop on the track there is, and it
obeys every signal.

It is not, at heart, a state machine. What looked like states are only
what the clock is doing: idle is nothing to play, a hold is a bound of
nothing, stopping is the rate on its way down. One thing alone is truly
a state: locked, which only a reset ends.

Why bounds and not states: a state machine must say what every state
does with every event, and each thing added multiplies the cases. A
bound added is one more number to take the least of. And the argument
for safety is one line, for any set of bounds: a bound only slows the
clock, and a clock slowed leaves every joint on its path and within
what was planned for it.

## Three functions

```
real time ──rate──► the clock ──timing──► progress ──shape──► each joint's place
            motion side          console               console
```

- **The shape** is the path: each joint's place for each value of the
  **progress** along a curve. It is a cubic B-spline, every weight 1
  (a NURBS without the R), sent as a stream of control points. Each
  piece of it rests on four control points and no others, so it can be
  played as it arrives and forgotten behind.
- **The timing** is how far along the path at each instant: one
  number's stream, which never runs back. It carries the feed, the
  slowing for a bend, and the coming to rest at a curve's end.
- **The rate** is the motion side's. It carries a hold, a buffer that
  runs short, and coming to rest for a guard.

Because they are apart: the shape never changes with the speed; the
rate only slows; and a feed changed ahead is a change of the timing
alone.

## A driver

Whatever makes a piece of hardware answer as part 2 says is a
**driver**, and the link is its door. The first is a Raspberry Pi
Pico 2's, and it is thin: the messages cross an RS-232 line, and the
Pico works part 2 and makes the steps with its PIO. A Mesa card's
would be a process that does part 2 itself and talks to its card each
tick.

Part 2 is written once, as one **motion core** in Adit, marked `:rt`:
the compiler holds it to allocating nothing, waiting for nothing and
never trapping, so the Pico and a process on the PC both use it as it
stands. There is one implementation, not two compared. Every driver is
that core and a back end of its own that makes the steps. The core
with a back end that only counts is the simulator.

## Hardware below, intelligence above

The motion side knows joints, curves, a clock, guards and outputs. It
does not know a line, an arc, a feed, a unit, an axis, home, a probe,
the ratio or the table. Those are the console's.

- **A joint** is whatever the driver presents as one thing to move. A
  driver may present a complex machine simply (two motors it squares
  by itself, as one joint).
- **Every curve is guarded.** A guard is a condition watched while
  things move, and what to do when it comes true. Limits are guards
  that are always on. A homing curve only brings one more, and the
  console makes home, squaring, probing and a tool's length from
  guards and the places they latch.
- **It tells what it knows.** Every value reported is known or not,
  and says which: a place good or in doubt, a speed measured or not.

## A curve

A curve is motion that flows, from rest to rest. It is not a move: one
curve may be ten thousand lines of a program. It ends only where the
machine is to rest: a corner cut sharp, a turning back, a wait, the
program's end.

## What is exact

A straight line and a pinned point are exact to the rounding (under
1/256 of a step). A single cubic (one `G5`) is exact too. An arc is
near: the console chooses its pieces so that it is out by less than a
set part of a step, and checks that of the points it sends.

The shape is smooth at every join in place, in speed and in bend. So a
join that is less smooth in the program (a line into an arc, one `G5`
into the next, where only the direction carries over) is blended over
a short piece, within the same part of a step. Nothing real is lost: a
bend that changes at once is a push that changes at once, which no
machine follows at speed.

The fitter is any method; what is checked is what is sent.

---

# Part 2. The law

"Must" binds a side that claims this version. "The motion side" is a
driver and what is behind it, as one.

Every number is a whole number, and in Adit an `i64`. In two things
the protocol's arithmetic asks more than Adit gives unasked:

- **"÷" is division rounded toward minus infinity**, `floor-div`
  below. Adit's `/` rounds toward zero, and gives another answer
  whenever the number divided is below 0 and does not divide evenly.
  Every divisor here is above 0.
- **No step of a sum may leave 64 bits signed.** In Adit each such
  step is a check, which the compiler proves or the program tests as
  it runs. The motion core is `:rt` and may not trap, so there every
  one must be proved: a result said to fit 64 bits is reached with
  every step shown to stay inside them.

`>>` is "÷" by a power of two: Adit's `shr`, which keeps the sign.

```lisp
(defn floor-div [(a i64) (b i64)] i64          ; b is above 0
  (let [q (/ a b)]
    (if (and (< a 0) (not= (rem a b) 0)) (- q 1) q)))
```

The sums below are Adit. A name in capitals is a constant there, so
what the text calls P0, A or K is `p0`, `a` or `k` in them. In the
text itself "÷" and "×" stand as they are.

## 1. Numbers

| Name | Value | It is |
|---|---|---|
| FINE | 256 | a place is counted in 1/256 of a step |
| S | 24 | bits of a piece's fraction the shape uses |
| FBITS | 48 | bits of the progress's fraction |
| R | 65536 | the full rate |
| N-MOST | 1024 | most instants in one timing piece |
| D-MOST | 2^26 | two neighbouring control points differ, on any joint, by less than this (in FINE) |
| P-MOST | 2^55 | a control point's size is less than this (in FINE) |
| V-MOST | 2^58 | the progress's speed is less than this |
| A-MOST | 2^56 | the size of its change of speed is less than this |
| J-MOST | 2^44 | the size of a piece's jerk is less than this |

A **tick** is the motion side's own period, which it declares (§12);
the Pico's is 1000 µs.

## 2. A curve's parts

A curve has a number, guards of its own (§8), **points** numbered from
0 and **timing pieces** numbered from 0.

- A point is a place for each joint, in FINE, and a **tag** (a number
  of the console's, the program's line).
- With n points a curve has n − 3 **pieces**, numbered from 0; piece k
  rests on points k to k + 3. n is at least 4.
- A timing piece is a count of instants N (1 to N-MOST) and a jerk J.
- A curve is **ended** when the console has said how many points and
  timing pieces it has (End, §11).

## 3. Shape

The place of one joint in piece k at fraction σ (`sigma`, 0 to 2^S,
both included), its points' places on that joint being P0, P1, P2, P3:

```lisp
(defn place [(p0 i64) (p1 i64) (p2 i64) (p3 i64) (sigma i64)] i64
  (let [d1 (- p1 p0)
        d2 (- p2 p1)
        d3 (- p3 p2)
        c1 (* 3 (+ d1 d2))
        c2 (* 3 (- d2 d1))
        c3 (+ (- d3 (* 2 d2)) d1)
        h  (shr (* c3 sigma) S)
        h  (shr (* (+ h c2) sigma) S)
        h  (shr (* (+ h c1) sigma) S)
        h  (+ h (- d2 d1))]
    (+ p1 (floor-div (+ h 3) 6))))
```

This is the uniform cubic B-spline, (P0 + 4·P1 + P2) ÷ 6 at σ = 0. It
follows (and `check.py` shows) that piece k at σ = 2^S is piece k + 1
at σ = 0 to the bit; that three points alike pin the curve to that
place; that points evenly spaced on a line give the line to within one
FINE; and that the rounding is under one FINE.

A point is refused (§11) if it breaks D-MOST or P-MOST.

## 4. Timing

The timing's state is a progress (a piece's number K and a fraction F,
0 ≤ F < 2^FBITS), a speed V and a change of speed A. At a curve's
start all are 0. One **instant** of a piece whose jerk is J:

```lisp
(+= a j)
(+= v a)
(+= f v)
(+= k (shr f FBITS))
(set! f (bit-and f (- (shl 1 FBITS) 1)))    ; f mod 2^FBITS
```

So the progress's place, speed and change of speed carry from piece to
piece by construction, and a piece says only its jerk.

When it takes a timing piece the motion side must work out the state
at that piece's end, from the end of the piece before (by the
recurrence, or any way that gives the same numbers), and must refuse
the piece if at any instant V < 0, V ≥ V-MOST, |A| ≥ A-MOST, or if the
end it reaches is not the check the piece carries (§11).

A timing piece is **usable** when every piece before it is, and the
points its end needs are held: through point K + 3, K being the piece
number at its end; or every point, if the curve is ended and the
piece's end is the curve's.

A curve's last timing piece must end at K = n − 3, F = 0, V = 0, A = 0:
at the last point's end, at rest. An End that makes this false of what
is held is refused; so is a last piece that makes it false of an End
held.

## 5. The rate

Settings (Configure): RAMP (1 to R) and WINDOW (0 to 6). The state is
LIN (0 to R), and the last 2^WINDOW values of LIN (all 0 at Configure).

```lisp
;; What the clock still spends while LIN falls from x to nothing.
(defn decel [(x i64) (ramp i64)] i64
  (let [k (floor-div x ramp)]
    (- (* k x) (floor-div (* ramp k (+ k 1)) 2))))
```

need(x, w), for a window w, is the sum of w's values and decel(x).

Each tick:

1. TARGET is 0 if any bound of §6 is in force, else R.
2. BUDGET is as §6 says, or none.
3. The candidates are, in this order: LIN + RAMP or TARGET, whichever
   is less, if that is more than LIN; then LIN, if LIN ≤ TARGET.
4. The first candidate c is taken for which there is no BUDGET, or
   need(c, w′) ≤ BUDGET, w′ being the window with its oldest value
   dropped and c added. If none is taken, LIN − RAMP is, or 0 if that
   is less.
5. LIN is what was taken; it is added to the window and the oldest
   dropped. The **rate** r is (the sum of the window) >> WINDOW.

So the rate climbs and falls no faster than RAMP a tick, smoothed over
the window, and (`check.py`) the clock never passes its budget.

## 6. Bounds, and the budget

A bound of nothing is in force while any of these is true:

| Bound | True while |
|---|---|
| idle | no curve is playing |
| hold | the console holds (Hold on) |
| rest | a guard that rests has come true, or Rest was taken, and the rest is not yet done (§9) |
| lock | the motion side is locked (§10) |

The **budget** is the buffer's rule. With L the count of instants held
in usable pieces of the curve playing, after the present instant, and
ACC the clock's fraction (§7):

- If the usable pieces run to the end of an ended curve, there is no
  budget: the timing itself comes to rest there.
- Otherwise BUDGET = L × R − ACC.

So a curve whose timing runs out before its end slows the clock, and
the machine comes to rest on its path at or before the last instant
held. That is **starved**; it is reported (§12) and is not a lock, and
the curve goes on when more comes.

## 7. A tick

Each tick the motion side must do these, in this order, and the same
work whatever the curve:

1. **Read** the inputs, and the link's age.
2. **Guards** (§8): each one armed whose condition is true now comes
   true: it latches each joint's steps as they stand, and acts.
3. **Rate** (§5).
4. **Clock.** ACC = ACC + r. If ACC ≥ R: ACC = ACC − R, and the timing
   moves on one instant (§4): the progress it had is now K0, F0, and
   the V it added is V1. (The budget makes sure there is one.)
5. **Progress.** With L > 0: F = F0 + ((V1 >> 16) × ACC), K = K0 +
   (F >> FBITS), F = F mod 2^FBITS. With L = 0 the progress is the
   present instant's.
6. **Places.** For each joint, the shape (§3) at piece K, σ = F >> 24;
   or, if K is the count of pieces, at piece K − 1, σ = 2^S.
7. **Steps.** For each joint not halted, with Q its place, n its count
   of steps and DEAD the dead band (Configure, 0 to 127):
   if Q ≥ 256·n + 128 + DEAD then n′ = (Q − DEAD + 128) ÷ 256;
   if Q ≤ 256·n − 128 − DEAD then n′ = −((−Q − DEAD + 128) ÷ 256);
   else n′ = n. The joint makes n′ − n steps in this tick, spread as
   evenly as the driver can, and n = n′. If |n′ − n| is more than the
   joint's most steps a tick (Configure), no joint steps this tick and
   the guard **overrun** comes true (§8).
8. **Ends** (§9).

## 8. Guards

A guard is: a number; a condition; the joints it halts (a set, which
may be empty); whether it rests; whether it locks.

Conditions: an input at a level (as the driver's filter gives it);
**silence** (no good packet for the ticks Configure allows); **overrun**
(§7); **fault** (a check of the motion side's own failed while
playing).

- **Standing guards** come with Configure and are armed whenever a
  curve plays. Each says whether a curve may set it aside. Silence,
  overrun and fault are standing, lock, rest, and may not be set
  aside; silence is armed at rest too.
- **A curve's guards** come with it and are armed while it plays. It
  also lists the standing guards it sets aside.

When a guard comes true:

- **It latches**: every joint's count of steps, as it stood at the
  tick's start, with the guard's number.
- **It halts** its joints: each makes no more steps while this curve
  plays, and its count stands. The other joints go on.
- **If it rests**, the bound "rest" is in force.
- **If it locks**, §10.

A guard comes true once in a curve. If every joint of a curve is
halted the curve ends as if it rested.

## 9. Curves, one after another

Curves are numbered upward and played in that order.

- **A curve starts** on the tick after the one before it ended (or on
  the tick after it becomes able, if nothing was playing), when it is
  opened, not locked, and its timing piece 0 is usable. Its start
  place on each joint is the shape at piece 0, σ = 0. If for any joint
  that place is not within 128 + DEAD of 256·n, the curve does not
  start: it ends **not here**. Else the timing's state is set to 0,
  ACC to 0, and no joint is halted.
- **A curve ends at its end** on the tick its progress is the present
  instant's, that instant is its last, and it is ended.
- **A rest is done** on the tick LIN is 0 and the window is all 0
  while the bound "rest" is in force. The curve playing ends **by a
  guard** or **by Rest**.
- When a curve ends in any way but at its end, every curve after it
  that is held is thrown away, and so is any that comes before the
  console's next Curve message with the flag "first" (§11).
- Each ending is reported (Ended, §12) and said again until answered.

## 10. Locked

The motion side is locked from the tick a guard that locks comes true.
While locked: the bound "lock" is in force; when the rate is 0 every
curve is thrown away and each output is put to its safe value
(Configure); Curve, Shape, Timing, End, Cut, Set place and Output are
refused.

Reset unlocks if no guard that locks has its condition true at that
tick, and is refused otherwise. Nothing else unlocks.

## 11. Messages to the motion side

Each message goes in a frame: a length, a kind, a number in sequence,
the payload and a check sum; and is said again until answered. The
frame's bytes are not yet set down (part 3, "Still open"). Every
message below is answered by Taken or by Refused with a reason (§12).
In a payload: `u8`, `u16` and `u32` (low byte first), `uv` (a whole
number of 7 bits a byte, low first, the top bit saying more follows),
`sv` (a signed number, n sent as 2n if n ≥ 0 and −2n − 1 if not, as
`uv`).

| Kind | Message | Payload | Taken when; effect |
|---|---|---|---|
| 1 | Hello | `u16` version (1); `u32` the definitions' number | Always. Refused "version" or "definitions" if either differs; then nothing else is taken. |
| 2 | Configure | `u8` joints; for each: `u16` most steps a tick; then `u16` silence, in ticks; `u16` RAMP − 1; `u8` WINDOW; `u8` DEAD; `u8` count of outputs, each `sv` safe value; `u8` count of standing guards, each a guard (below) and `u8` may-be-set-aside | Not locked, nothing held, at rest. Every count of steps keeps its value; the rate's state is cleared. |
| 3 | Curve | `u16` curve; `u8` flags (bit 0 "first"); `u8` count of guards, each a guard; `u8` count of standing guards set aside, each `u8` | Not locked; the curve's number is one more than the last opened, or the flag "first" is set and nothing is held. Room for it (§12). |
| 4 | Shape | `u16` curve; `uv` first point's number; `u8` count; each: `sv` tag, less the tag before (0 before the first); for each joint `sv` its place, less the point's before (0 before the first) | The curve is opened and not ended; the first number is the next. All or none. |
| 5 | Timing | `u16` curve; `uv` first piece's number; `u8` count; each: `uv` N; `sv` J; `uv` the K at its end, less the K at the end before; `u16` the low 16 bits of the F at its end | As Shape. Each piece is checked as §4 says. All or none. |
| 6 | End | `u16` curve; `uv` count of points; `uv` count of timing pieces | The curve is opened; no point or piece is held beyond those counts; §4's last paragraph. |
| 7 | Cut | `u16` curve; `u8` 0 shape, 1 timing; `uv` the last number kept | Timing: the piece holding the instant after the present one is kept. Shape: point K + 3 is kept, K being the piece number at the end of the last timing piece held. What is after the number is thrown away; an End of the curve is forgotten and must be sent again. |
| 8 | Hold | `u8` 1 on, 0 off | Always, once configured. |
| 9 | Rest | none | Always, once configured. With nothing playing it does nothing. |
| 10 | Reset | none | §10. |
| 11 | Set place | `u8` joint; `sv` steps | Not locked, nothing held, at rest. The joint's count is that, and its place is good. |
| 12 | Output | `u8` output; `sv` value | Not locked. |

A guard in a payload: `u8` its number; `u8` its condition (0 an input
high, 1 an input low, 2 silence, 3 overrun, 4 fault); `u8` the input;
`u8` the joints it halts, a bit each; `u8` flags (bit 0 rests, bit 1
locks).

## 12. Messages from the motion side

| Kind | Message | Payload |
|---|---|---|
| 129 | Hello | `u16` version; `u32` the definitions' number; `u32` its tick, in µs; `u8` joints; `u8` inputs; `u8` outputs; `uv` room for points; `uv` for timing pieces; `u8` for curves; `u8` for guards; `u32` what it has (bit 0 a place measured, bit 1 a spindle's speed measured, bit 2 a clock from the spindle; the rest 0) |
| 130 | Taken | `u16` the message's number in sequence |
| 131 | Refused | `u16` the message's number; `u8` the reason |
| 132 | Ended | `u16` curve; `u8` how (1 at its end, 2 by a guard, 3 by Rest, 4 not here, 5 thrown away, 6 locked); `u8` the guard's number or 0; for each joint: `sv` the steps latched (or as they stand, if no guard), `u8` flags (bit 0 its place is good) |
| 133 | Status | `u8` flags (bit 0 configured, 1 locked, 2 playing, 3 held, 4 resting, 5 starved); `u8` the bound in force (0 none, 1 idle, 2 hold, 3 rest, 4 lock, 5 the buffer); `u16` the rate; `u16` the curve playing; `uv` its piece K; `sv` the tag of point K; for each joint: `sv` steps, `u8` flags (bit 0 good, bit 1 halted, bit 2 a measure follows), and `sv` the place measured if bit 2; `uv` instants held ahead; `uv` room for points; `uv` room for timing pieces; `u8` room for curves; `u32` the inputs, a bit each; for each output `sv`; `u8` the guard that locked, or 0; `u32` its count of ticks |

Status must be sent no less often than every 50 ticks, and is the
heartbeat. Ended is said again until answered.

Reasons to refuse: 1 version; 2 definitions; 3 not configured; 4
locked; 5 not at rest; 6 no room; 7 out of order; 8 no such curve; 9 a
number out of bounds (D-MOST and the rest); 10 the timing runs back;
11 the timing's check; 12 not at rest at the end; 13 too late (Cut);
14 the cause is still there (Reset); 15 no such joint, input or
output.

A driver says a joint's place is good after Set place, and until a
guard halts that joint while it moves, or the lock's guard was
overrun or fault. A driver that measures may say better.

## 13. What every driver must keep

1. It owns its clock, and asks nobody the time.
2. At every tick each joint's count of steps is the one §7 gives.
3. The clock never passes its budget.
4. A guard acts in the tick its condition is first true, without the
   console.
5. It reports what happened and what it knows.
6. Nothing unlocks but Reset.
7. Given the same messages and the same inputs, tick for tick, its
   counts of steps, its endings and its Status are those of the motion
   core with a back end that counts.

One test of these seven is run against every driver. What a driver may
differ in: how it spreads a tick's steps within the tick; its tick; its
rooms; what it measures.

---

# Part 3. Decided, changed, open

## Decided

- The link is the driver; drivers hide hardware and the console keeps
  the intelligence; joints, not axes: a driver presents a simple view
  of a complex machine where it must.
- The driver says whether a place is good, and in general it tells
  what it knows.
- Every move is guarded; home and the like are the console's.
- The console sends a function of time: a spline, its shape and its
  timing apart. Place is a function of distance, and distance is a
  function of time.
- A curve ends only where the machine is to stop.
- Not a state machine at heart; the spec strict, the concepts as the
  spirit to the law.
- A curve's stop is planned by the console's timing with the buffer's
  rule beneath it; arcs are near and not exact; motion tied to the
  spindle is not in this version; a hold stays on the motion side.
- One implementation of the motion side, in Adit: its sums proved to
  stay inside 64 bits, and its tests holding it to `check.py`.

## Chosen, and why

- **The shape's pieces are all one length of progress** (a uniform
  B-spline), since the timing now says how long each takes. It keeps
  the arithmetic to a few multiplications with no division but by 6.
  The cost: a curve from a CAD system whose knots are uneven is fitted
  again (within the tolerance), not sent as it is; and so is any join
  less smooth than the shape ("What is exact"). A line, a single
  cubic, and a curve with even knots and no weights are sent as they
  are. A `G5` is sent as it is only alone, not in a chain of them.
- **The timing is jerk by jerk**: a piece says only how long and what
  jerk, and the motion side adds it up. Smoothness is by construction,
  a start and a stop are seven small pieces, and each piece carries a
  check of where it ends, so that the two sides' sums are compared at
  every piece.
- **The rate's ramp** is straight, smoothed over a window. It is used
  for a hold, a guard and a starved buffer, not for a planned stop.
- **Cut, not Replace**: what is ahead is cut off and new is sent after
  it. If the new is late, the buffer's rule slows the clock; nothing
  needs to be whole-or-not-at-all.
- **A guard may halt some joints while the rest go on**, which is how
  the console squares two motors of one axis.
- **Feed override, jog, a handwheel, stop at a block's end** are the
  console's, made with Cut and new timing.

## Still open

1. **The wire's load is not worked out.** A point of three joints is
   some 8 to 10 bytes and a timing piece some 8 to 12. What a second
   of the worst program (one that is all corners) takes of the
   RS-232 line's 11,520 bytes a second, at 115,200 baud, is to be measured
   against real programs.
2. **RAMP, WINDOW and DEAD** have no values yet; they are the
   machine's, and come from its joints.
3. **The standing guards' list**: which inputs, which lock, which a
   curve may set aside. A limit that locks while the joint stands on
   it could not be reset, so limits most likely rest and do not lock.
4. **How soon a Cut acts** for a jog held and a handwheel, and whether
   that is soon enough in the hand.
5. **Not in this version**: a clock from the spindle (threads, rigid
   tapping); a shape with uneven knots or weights; a loop closed on a
   place measured; more than 8 joints.
6. **`check.py` is not the motion core.** It shows the shape's
   rounding and joins, the timing's sums, and that the clock never
   passes its budget over 3000 runs, with every number inside 64 bits.
   The core is to be written in Adit with these as its first tests,
   and writing it will find what this text leaves unsaid.
7. **The frame's bytes**: the width of the length and of the number in
   sequence, which check sum, and what the definitions' number is
   taken over. They wait on how the two sides are joined.
