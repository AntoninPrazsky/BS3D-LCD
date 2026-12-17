"""The alarm: the whole panel pulses by swinging its drive voltage V0 (#3); and the
signal for a new note, which knocks rather than wails and lightens the panel
rather than darkening it (#8)."""

import math

from ..easing import clamp01, smoothstep

SHAPES = ("siren", "sine")


class Siren:
    """The V0 level while an error stands: it swings between ``low`` and ``high``.

    The ``siren`` shape rises quickly, in ``rise`` of the period, and falls
    slowly in the rest, both eased; ``sine`` is the plain alternative. The
    swing fades in over ``attack`` s when the siren starts and out over
    ``release`` s when it stops, so the level leaves 1.0 and comes back to it
    without a jump. ``level(now)`` is 1.0 while it is silent.
    """

    def __init__(self, low=0.85, high=1.15, period=1.5, shape="siren", rise=0.3,
                 attack=0.3, release=0.6):
        if not low <= 1.0 <= high:
            raise ValueError(f"the siren must swing around 1.0, got {low}-{high}")
        if shape not in SHAPES:
            raise ValueError(f"shape must be one of {SHAPES}, got {shape!r}")
        self.low, self.high, self.period, self.shape, self.rise = low, high, period, shape, rise
        self.attack, self.release = attack, release
        self.on = False
        self._t0 = 0.0              # when the wave started
        self._from, self._at = 0.0, 0.0

    def wave(self, t):
        """The swing ``t`` s after the wave started, from ``low`` at t = 0."""
        p = (t / self.period) % 1.0
        if self.shape == "sine":
            k = (1 - math.cos(2 * math.pi * p)) / 2
        elif p < self.rise:
            k = smoothstep(p / self.rise)
        else:
            k = 1 - smoothstep((p - self.rise) / (1 - self.rise))
        return self.low + (self.high - self.low) * k

    def envelope(self, now):
        """How much of the swing is applied, 0 to 1."""
        if self.on:
            return self._from + (1 - self._from) * smoothstep(clamp01((now - self._at) / self.attack))
        return self._from * (1 - smoothstep(clamp01((now - self._at) / self.release)))

    def start(self, now):
        if self.on:
            return
        envelope = self.envelope(now)
        if envelope == 0:
            self._t0 = now          # a fresh start; otherwise the wave goes on
        self.on, self._from, self._at = True, envelope, now

    def stop(self, now):
        if not self.on:
            return
        self._from, self._at = self.envelope(now), now
        self.on = False

    def level(self, now):
        envelope = self.envelope(now)
        if envelope == 0:
            return 1.0
        return 1.0 + envelope * (self.wave(now - self._t0) - 1.0)


class Knock:
    """The V0 level while a note is unacknowledged (#8): ``dips`` dips down to
    ``low``, then still, every ``period`` s.

    It is the siren's mechanism turned the other way: the siren darkens the whole
    panel, the knock lightens it, so it reaches across the room without passing
    for an error. Each dip takes ``dip`` s: it eases down in the first third,
    holds the bottom through the second and eases back up in the last, so it
    leaves 1.0 and comes back without a jump, and a dip under way when it stops
    is finished. ``level(now)`` is 1.0 while it is silent.

    The first knock was two half sines of 0.25 s down to 0.9: they touched their
    bottom for an instant, 0.9 is only where lit pixels begin to fade
    (``ST7565.set_level``), and on the panel it was a faint double flicker
    (2026-12-17). So a dip is now long and holds its bottom, which gives the slow
    liquid crystal time to follow, and goes down to 0.82, near where the lit
    pixels are gone (the simulation's ``screenshots.at_level`` puts that at
    0.8): the picture fades almost to the bare panel and comes back.
    """

    def __init__(self, low=0.82, dip=0.8, gap=0.3, dips=2, period=4.0):
        if not 0 < low <= 1.0:
            raise ValueError(f"a knock dips below 1.0, got {low}")
        if dips * (dip + gap) > period:
            raise ValueError("the dips do not fit in the period")
        self.low, self.dip, self.gap, self.dips, self.period = low, dip, gap, dips, period
        self.on = False
        self._t0 = 0.0
        self._until = None          # a dip under way when it stopped ends then

    def depth(self, t):
        """How far down, 0 to 1, ``t`` s after it started."""
        p = t % self.period
        for k in range(self.dips):
            start = k * (self.dip + self.gap)
            if start <= p < start + self.dip:
                u = (p - start) / self.dip
                return smoothstep(clamp01(3 * min(u, 1 - u)))
        return 0.0

    def _dip_end(self, now):
        p = (now - self._t0) % self.period
        for k in range(self.dips):
            start = k * (self.dip + self.gap)
            if start <= p < start + self.dip:
                return now + (start + self.dip - p)
        return now

    def start(self, now):
        if self.on:
            return
        if self._until is None or now >= self._until:
            self._t0 = now          # a fresh start; otherwise the knock goes on
        self.on, self._until = True, None

    def stop(self, now):
        if not self.on:
            return
        self.on, self._until = False, self._dip_end(now)

    def level(self, now):
        if not self.on and (self._until is None or now >= self._until):
            return 1.0
        return 1.0 - (1.0 - self.low) * self.depth(now - self._t0)
