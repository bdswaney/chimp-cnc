#!/usr/bin/env python3
# A check of the arithmetic in protocol.md, section by section, in whole
# numbers as the spec gives it. Not the simulator: only enough to show
# that the formulas do what the spec says of them and that every number
# stays inside 64 bits. Run: python3 design/motion/check.py
import math
import random

FINE = 8            # a place is in 1/256 of a step
S = 24              # bits of a piece's fraction used by the shape
FBITS = 48          # bits of the progress's fraction
R = 1 << 16         # the full rate
I64 = (1 << 63) - 1
D_MOST = 1 << 26    # most difference of two neighbouring control points

biggest = 0
def fits(x):
    global biggest
    biggest = max(biggest, abs(x))
    assert abs(x) <= I64, "a number left 64 bits"
    return x

# ---- Shape (protocol.md, "Shape") ----
def place(p0, p1, p2, p3, sigma):
    d1, d2, d3 = p1 - p0, p2 - p1, p3 - p2
    assert max(abs(d1), abs(d2), abs(d3)) < D_MOST
    c1, c2, c3 = 3 * (d1 + d2), 3 * (d2 - d1), d3 - 2 * d2 + d1
    h = fits(c3 * sigma) >> S
    h = fits((h + c2) * sigma) >> S
    h = fits((h + c1) * sigma) >> S
    h += d2 - d1
    return p1 + (h + 3) // 6

def check_shape():
    rnd = random.Random(1)
    worst = 0.0
    for _ in range(20000):
        p = [rnd.randrange(-1 << 40, 1 << 40)]
        for _ in range(4):
            p.append(p[-1] + rnd.randrange(-D_MOST + 1, D_MOST))
        # a piece's end is the next piece's start, to the bit
        assert place(p[0], p[1], p[2], p[3], 1 << S) == place(p[1], p[2], p[3], p[4], 0)
        sigma = rnd.randrange(0, (1 << S) + 1)
        s = sigma / (1 << S)
        true = ((1 - s) ** 3 * p[0] + (3 * s**3 - 6 * s**2 + 4) * p[1]
                + (-3 * s**3 + 3 * s**2 + 3 * s + 1) * p[2] + s**3 * p[3]) / 6
        worst = max(worst, abs(place(p[0], p[1], p[2], p[3], sigma) - true))
    # a line: equal differences give the line, to the rounding
    for _ in range(2000):
        a, d = rnd.randrange(-1 << 40, 1 << 40), rnd.randrange(-D_MOST + 1, D_MOST)
        sigma = rnd.randrange(0, (1 << S) + 1)
        got = place(a, a + d, a + 2 * d, a + 3 * d, sigma)
        assert abs(got - (a + d + d * sigma / (1 << S))) <= 1.0
    # pinned: three points alike start and end a curve on that point
    assert place(7, 7, 7, 900, 0) == 7 and place(-900, 7, 7, 7, 1 << S) == 7
    return worst

# ---- Circle (protocol.md, "What is exact") ----
def check_circle(radius_steps, pieces):
    theta = 2 * math.pi / pieces
    rho = 3 * radius_steps / (2 + math.cos(theta))
    pts = [(round(rho * math.cos(i * theta) * 256), round(rho * math.sin(i * theta) * 256))
           for i in range(pieces + 3)]
    worst = 0.0
    for k in range(pieces):
        for sigma in range(0, (1 << S) + 1, 1 << (S - 6)):
            x = place(*[pts[k + i][0] for i in range(4)], sigma)
            y = place(*[pts[k + i][1] for i in range(4)], sigma)
            worst = max(worst, abs(math.hypot(x, y) / 256 - radius_steps))
    return worst

# ---- Timing (protocol.md, "Timing") ----
class Timing:
    def __init__(self):
        self.k, self.f, self.v, self.a = 0, 0, 0, 0
    def tick(self, j):
        self.a = fits(self.a + j)
        self.v = fits(self.v + self.a)
        assert self.v >= 0, "the timing ran back"
        assert self.v < (1 << 58)
        f = self.f + self.v
        self.k += f >> FBITS
        self.f = f & ((1 << FBITS) - 1)

def between(k0, f0, v, acc):
    f = f0 + fits((v >> 16) * acc)
    return k0 + (f >> FBITS), f & ((1 << FBITS) - 1)

# ---- The rate, and the buffer's rule (protocol.md, "The rate") ----
def decel_sum(x, delta):
    k = x // delta
    return k * x - delta * k * (k + 1) // 2

class Rate:
    def __init__(self, delta, m):
        self.delta, self.m = delta, m
        self.lin, self.window = 0, [0] * (1 << m)
    def need(self, lin, window):
        return sum(window) + decel_sum(lin, self.delta)
    def tick(self, target, budget):
        lin = self.lin
        up = min(lin + self.delta, target)
        chosen = None
        for c in ([up] if up > lin else []) + ([lin] if lin <= target else []):
            w = self.window[1:] + [c]
            if budget is None or self.need(c, w) <= budget:
                chosen = c
                break
        if chosen is None:
            chosen = max(lin - self.delta, 0)
        self.lin = chosen
        self.window = self.window[1:] + [chosen]
        return sum(self.window) >> self.m

def check_rate():
    rnd = random.Random(2)
    closest = None
    for trial in range(3000):
        delta = rnd.choice([64, 256, 1024, 4096, 65536])
        m = rnd.choice([0, 2, 4, 6])
        rate = Rate(delta, m)
        budget = rnd.randrange(0, 400) * R + rnd.randrange(0, R)
        spent, ticks, hold = 0, 0, False
        while True:
            if rnd.random() < 0.01:
                hold = not hold
            if rnd.random() < 0.002:
                budget += rnd.randrange(0, 50) * R      # more timing came
            r = rate.tick(0 if hold else R, budget - spent)
            spent += r
            assert spent <= budget, "the clock ran past what was held"
            ticks += 1
            if ticks > 20000:
                break
        left = budget - spent
        closest = left if closest is None else min(closest, left)
    # with no rule of the buffer's (a curve's end is held) the rate is full
    rate = Rate(1024, 4)
    for _ in range(200):
        r = rate.tick(R, None)
    assert r == R
    return closest

def check_timing():
    # a smooth start and stop, jerk by jerk, ends at rest and where it adds to
    t = Timing()
    plan = [(40, 1 << 30), (40, -(1 << 30)), (100, 0), (40, -(1 << 30)), (40, 1 << 30)]
    seen = []
    for n, j in plan:
        for _ in range(n):
            k0, f0 = t.k, t.f
            t.tick(j)
            seen.append((k0, f0, t.v))
    assert t.v == 0 and t.a == 0
    # between two instants the progress never runs back and never passes the next
    for k0, f0, v in seen:
        last = (k0, f0)
        for acc in range(0, R, 4099):
            now = between(k0, f0, v, acc)
            assert now >= last
            last = now
        f = f0 + v
        assert last <= (k0 + (f >> FBITS), f & ((1 << FBITS) - 1))
    return t.k + t.f / (1 << FBITS)

if __name__ == "__main__":
    print("shape: worst rounding, in 1/256 of a step: %.3f" % check_shape())
    for radius_mm, pieces in ((10, 24), (10, 36), (10, 72), (100, 72)):
        print("circle: radius %3d mm at 320 steps/mm, %2d pieces: out by %.4f step"
              % (radius_mm, pieces, check_circle(radius_mm * 320, pieces)))
    print("timing: a start and a stop came to rest at progress %.6f" % check_timing())
    print("rate: 3000 runs never passed what was held; nearest came within %d of %d a tick"
          % (check_rate(), R))
    print("largest number met: 2^%.1f" % math.log2(biggest))
