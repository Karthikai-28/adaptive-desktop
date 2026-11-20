"""Form and points: one repetition's score from what was measured during it, and a set's points.

Pure Python + numpy. A repetition's form is up to five factors, each 0-100, from the samples the
tracker saw between leaving rest and coming back (seen frames only):

    range      how far it went: the peak depth (1.0 = the exercise's full repetition; going a bit
               past it scores full, only just touching it scores 80)
    control    smooth and unhurried: extra reversals of the movement inside one repetition (a
               bounce, a hitch) and, for slow exercises, a whole repetition quicker than it should be
    even       left and right alike (exercises done with both sides at once): the left/right
               difference of the exercise's own signal that persists through the repetition (its
               mean, so sensor noise, which flips sign, cancels), as a share of its range
    steady     the body's centre not wandering sideways over the floor during the repetition
    technique  the exercise's coaching cues: each fault seen on several frames costs 25

The overall score is the weighted mean over the factors that could be measured; one that could
not (a hidden side, too few samples) is left out, never guessed. A coaching fault also caps the
score at its technique figure: a repetition with a fault is never "clean". That is the same shape as
open-source pose trainers (weighted factors renormalised over the ones present, e.g. FormCheck),
re-derived here for this app's signals and its evidence rule; no code was copied.

Points (after Xbox Fitness's points and multiplier): a repetition earns 10 x form / 100, times a
multiplier that grows with clean repetitions in a row (form >= CLEAN) and drops back on a rep that
is not clean. Holds earn per second held, with the same multiplier from how still you are.
"""

import math

WEIGHTS = {"range": 0.25, "control": 0.20, "even": 0.15, "steady": 0.15, "technique": 0.25}
LABELS = {"range": "Range", "control": "Control", "even": "Even", "steady": "Steady",
          "technique": "Technique"}
CLEAN = 80             # a repetition at or above this keeps the combo going
FAULT = 25             # technique points per fault
COMBO_STEPS = (3, 6, 10)   # clean reps in a row for x2, x3, x4
MIN_SAMPLES = 5


def _lin(x, good, bad):
    """100 at `good`, 0 at `bad`, straight line between (either direction), clamped."""
    if x is None:
        return None
    f = (x - bad) / (good - bad)
    return round(100 * max(0.0, min(1.0, f)))


def _smooth(vals, k=3):
    out = []
    for i in range(len(vals)):
        w = vals[max(0, i - k // 2): i + k // 2 + 1]
        out.append(sum(w) / len(w))
    return out


def reversals(depths, eps=0.03):
    """Direction changes of a depth trace, ignoring wiggles smaller than `eps` (in depth units).
    A clean repetition has exactly one (out to work, back to rest)."""
    n, direction, anchor = 0, 0, None
    for d in _smooth(depths):
        if anchor is None:
            anchor = d
            continue
        if direction >= 0 and d < anchor - eps:
            n += direction > 0
            direction, anchor = -1, d
        elif direction <= 0 and d > anchor + eps:
            n += direction < 0
            direction, anchor = 1, d
        elif (direction > 0 and d > anchor) or (direction < 0 and d < anchor):
            anchor = d
    return n


def factors(samples, peak, faults=0, span=None, tempo_min=None, time_s=None):
    """The factors of one repetition.

    samples   [(t, depth, left, right, centre_x)]: left/right are the exercise's signal per side
              (None if not two-sided or not seen), centre_x the body's sideways position in metres
    peak      the furthest depth reached (1.0 = full)
    faults    how many coaching faults showed on this repetition
    span      |work - rest| of the signal, to express left/right differences as a share
    tempo_min the least seconds a controlled repetition takes (None: a fast exercise)
    """
    out = {"range": _lin(min(peak, 1.1), 1.1, 0.6), "technique": max(0, 100 - FAULT * faults)}
    if len(samples) >= MIN_SAMPLES:
        extra = max(0, reversals([s[1] for s in samples]) - 1)
        control = 100 - 30 * extra
        if tempo_min and time_s is not None:
            control = min(control, _lin(time_s, tempo_min, tempo_min * 0.4))
        out["control"] = max(0, control)
        pairs = [(s[2], s[3]) for s in samples if s[2] is not None and s[3] is not None]
        if span and len(pairs) >= MIN_SAMPLES:
            diff = abs(sum(l - r for l, r in pairs)) / len(pairs) / span
            out["even"] = _lin(diff, 0.06, 0.35)
        xs = [s[4] for s in samples if s[4] is not None]
        if len(xs) >= MIN_SAMPLES:
            xs = _smooth(xs, 5)
            out["steady"] = _lin(max(xs) - min(xs), 0.04, 0.16)
    return out


def score(fs):
    """Weighted mean of the measured factors, 0-100."""
    have = {k: v for k, v in fs.items() if v is not None and k in WEIGHTS}
    if not have:
        return None
    total = sum(WEIGHTS[k] for k in have)
    s = int(round(sum(WEIGHTS[k] * v for k, v in have.items()) / total))
    if have.get("technique", 100) < 100:
        s = min(s, have["technique"])
    return s


def weakest(fs):
    """The factor to work on (lowest under 80), or None when everything is good."""
    have = [(v, k) for k, v in fs.items() if v is not None and k in WEIGHTS and v < CLEAN]
    return min(have)[1] if have else None


ADVICE = {"range": "Go through the full range",
          "control": "Slow and smooth: no bouncing",
          "even": "Work both sides evenly",
          "steady": "Keep your body centred",
          "technique": "Mind the coaching cues"}


def average(records):
    """Each factor's mean over a set's repetitions (only where it was measured)."""
    out = {}
    for k in WEIGHTS:
        v = [r["factors"][k] for r in records if r.get("factors") and r["factors"].get(k) is not None]
        if v:
            out[k] = round(sum(v) / len(v))
    return out


class Points:
    """Points and the clean-repetition multiplier for one player's set."""

    def __init__(self):
        self.total, self.combo, self.best_combo = 0, 0, 0

    @property
    def multiplier(self):
        return 1 + sum(self.combo >= n for n in COMBO_STEPS)

    def rep(self, form):
        if form is None:
            return 0
        if form >= CLEAN:
            self.combo += 1
            self.best_combo = max(self.best_combo, self.combo)
        else:
            self.combo = 0
        got = int(round(10 * form / 100 * self.multiplier))
        self.total += got
        return got

    def hold(self, seconds, sway_cm=None):
        """Points for `seconds` more of a hold; still (sway under 2 cm) earns the multiplier."""
        steady = sway_cm is None or sway_cm < 2.0
        self.total += seconds * 2 * (self.multiplier if steady else 1)
        return self.total

    def held_second(self, sway_cm=None):
        """A whole second held: counts towards the combo when still."""
        if sway_cm is None or sway_cm < 2.0:
            self.combo += 1
            self.best_combo = max(self.best_combo, self.combo)
        else:
            self.combo = 0

    def state(self):
        return {"points": int(math.floor(self.total)), "combo": self.combo,
                "multiplier": self.multiplier, "best_combo": self.best_combo}
