<p align="center">
  <img src="logo.png" alt="Chimp CNC" width="600">
</p>

# Chimp CNC

A CNC motion controller built from scratch: written in
[Adit](https://github.com/bdswaney/adit) from top to bottom, on
a small Linux image with the PREEMPT_RT kernel and a Raspberry Pi
Pico 2 that makes the steps, designed around one motion protocol.

## Status

Early. The motion protocol is written, and it is the only thing in
this repository so far. Nothing here moves a machine yet.

## The motion protocol

The controller is two programs, with an RS-232 line and one agreement
between them.

- **The console** runs on the PC, a Tangent Rugged G v2. It reads
  G-code, plans the motion and draws the operator's screen.
- **The motion side** is a Pico 2. It drives the machine, and it is
  the part with deadlines: it works the protocol once a tick,
  allocating nothing, and its PIO makes the step pulses.

The agreement is the motion protocol, and everything else is built
outward from it. It is a railway. The console lays track ahead and
posts the speeds. The train never goes faster than lets it stop on the
track there is, and it obeys every signal.

The console does not send moves. It sends a function of time, in two
parts, and the motion side adds a third:

```
real time ──rate──► the clock ──timing──► progress ──shape──► each joint's place
            motion side          console               console
```

- **The shape** is the path: a cubic B-spline, sent as a stream of
  control points, played as it arrives and forgotten behind.
- **The timing** is how far along the path at each instant. It carries
  the feed, the slowing for a bend and the coming to rest.
- **The rate** is how fast the motion side's own clock runs, from
  nothing to full.

Anything that may slow the machine (a hold, a guard that trips, a
buffer running short) is a **bound** on the rate, and the rate is the
least of them. There is no state machine to get wrong. A bound only
slows the clock, and a clock slowed leaves every joint on its path, so
the machine always comes to rest on the path it was given.

All of the protocol's arithmetic is in whole numbers of 64 bits, so
that two implementations agree to the bit.

The whole of it is in [`design/motion/protocol.md`](design/motion/protocol.md):
the idea in part 1, the law in part 2, and what is still open in
part 3. [`check.py`](design/motion/check.py) beside it works the
formulas and shows what the text claims of them:

```sh
python3 design/motion/check.py
```

## The plan

- **The motion core**: the protocol's arithmetic as an Adit module
  marked `:rt`, which the compiler holds to allocating nothing,
  waiting for nothing and never trapping. The Pico and a simulator on
  the PC both use it as it stands.
- **The motion side**: the core on a Pico 2, with a back end that makes
  the steps in PIO, at the far end of an RS-232 line.
- **The console**: G-code, planning and the operator's screen, in Adit.
- **The image**: what the Tangent Rugged G v2 boots, built with
  Buildroot, with the PREEMPT_RT kernel, the console and very little
  else.
