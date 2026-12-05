"""Geometry for the animated price graph. No tkinter: unit-testable and previewable."""
from __future__ import annotations


def smooth_samples(values, n=140):
    """Monotone cubic (Fritsch-Carlson style) resampling to n points - no overshoot."""
    m = len(values)
    if m == 0:
        return []
    if m == 1:
        return [values[0]] * n
    d = [values[i + 1] - values[i] for i in range(m - 1)]
    t = [0.0] * m
    t[0], t[-1] = d[0], d[-1]
    for i in range(1, m - 1):
        t[i] = 0.0 if d[i - 1] * d[i] <= 0 else (d[i - 1] + d[i]) / 2.0
    for i in range(m - 1):                       # limit tangents (monotonicity)
        if d[i] == 0:
            t[i] = t[i + 1] = 0.0
        else:
            a, b = t[i] / d[i], t[i + 1] / d[i]
            s = a * a + b * b
            if s > 9:
                k = 3.0 / (s ** 0.5)
                t[i], t[i + 1] = k * a * d[i], k * b * d[i]
    out = []
    for s in range(n):
        x = s / (n - 1) * (m - 1)
        i = min(int(x), m - 2)
        f = x - i
        f2, f3 = f * f, f * f * f
        h00, h10, h01, h11 = 2 * f3 - 3 * f2 + 1, f3 - 2 * f2 + f, -2 * f3 + 3 * f2, f3 - f2
        out.append(h00 * values[i] + h10 * t[i] + h01 * values[i + 1] + h11 * t[i + 1])
    return out


class GraphModel:
    def __init__(self, values, width, height, pad=(40, 16, 14, 22), n=140):
        self.values = [float(v) for v in values]
        self.w, self.h = width, height
        self.pl, self.pt, self.pr, self.pb = pad
        self.n = n
        self.up = self.values[-1] >= self.values[0]
        first = self.values[0]
        self.pct = ((self.values[-1] / first - 1) * 100) if first else 0.0
        self.samples = smooth_samples(self.values, n)
        lo, hi = min(self.values), max(self.values)
        span = (hi - lo) or max(abs(hi) * 0.1, 1e-6)
        self.vmin, self.vmax = lo - span * 0.12, hi + span * 0.12
        self.x0, self.x1 = self.pl, width - self.pr
        self.y0, self.y1 = self.pt, height - self.pb      # y0 top, y1 bottom (baseline)
        self.points = [(self.x0 + (self.x1 - self.x0) * i / (n - 1), self.ypix(v))
                       for i, v in enumerate(self.samples)]

    def ypix(self, v):
        return self.y1 - (v - self.vmin) / (self.vmax - self.vmin) * (self.y1 - self.y0)

    def upto(self, progress):
        """Points drawn at animation progress 0..1, with an interpolated leading point."""
        p = max(0.0, min(1.0, progress)) * (self.n - 1)
        i = int(p)
        if i >= self.n - 1:
            return list(self.points), self.points[-1]
        f = p - i
        (xa, ya), (xb, yb) = self.points[i], self.points[i + 1]
        tip = (xa + (xb - xa) * f, ya + (yb - ya) * f)
        return self.points[:i + 1] + [tip], tip

    def value_at(self, x):
        """Nearest sample (index, value, point) for hover."""
        if x <= self.x0:
            i = 0
        elif x >= self.x1:
            i = self.n - 1
        else:
            i = round((x - self.x0) / (self.x1 - self.x0) * (self.n - 1))
        return i, self.samples[i], self.points[i]
