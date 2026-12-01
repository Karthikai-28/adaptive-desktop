"""The muscle map: which muscles a session (or a week) worked, for the body drawn on the screen.

Pure Python. After Xbox Fitness's muscle view: each exercise names its muscles (exercises.py,
`muscles`, the first one the main mover), every repetition or held second adds work to them, and
the page lights a front and a back figure by how much each region did. It is a picture of what the
exercises are known to train, scaled by what was counted, not a measurement of muscle activity
(that would need EMG); the page says so.

Regions are the drawable areas of the figure (static/musclemap.js has the same names).
"""

REGIONS = ("shoulders", "chest", "biceps", "triceps", "forearms", "core", "lower back",
           "hip flexors", "glutes", "quads", "hamstrings", "calves")
NAMES = {"shoulders": "Shoulders", "chest": "Chest", "biceps": "Biceps", "triceps": "Triceps",
         "forearms": "Forearms", "core": "Core", "lower back": "Lower back",
         "hip flexors": "Hip flexors", "glutes": "Glutes", "quads": "Thighs (front)",
         "hamstrings": "Thighs (back)", "calves": "Calves"}
# exercise vocabulary -> regions
ALIASES = {"upper chest": ("chest",), "ankles": ("calves",),
           "full body": ("quads", "glutes", "calves", "core", "shoulders")}
MAIN, HELPER, SPREAD = 1.0, 0.55, 0.4
# repetitions (or held seconds / 3) on one region that make it "well worked" in a session
SESSION_FULL = 40.0
WEEK_FULL = 120.0


def weights(muscles):
    """{region: share} for an exercise's muscle list (first = the main mover)."""
    out = {}
    for i, m in enumerate(muscles or ()):
        regions = ALIASES.get(m, (m,))
        w = SPREAD if m == "full body" else (MAIN if i == 0 else HELPER)
        for r in regions:
            if r in REGIONS:
                out[r] = max(out.get(r, 0.0), w)
    return out


def effort(s):
    """How much one set did, in repetition-equivalents: reps, or a hold's seconds / 3."""
    reps = s.get("reps") or 0
    if reps:
        return float(reps)
    held = s.get("held") or s.get("seconds") or 0
    return float(held) / 3.0


def work(sets, catalog):
    """Raw work per region from sets [{"exercise", "reps", "held"|"seconds"}]."""
    out = {r: 0.0 for r in REGIONS}
    for s in sets:
        ex = catalog.get(s.get("exercise"))
        if ex is None:
            continue
        e = effort(s)
        for r, w in weights(ex.muscles).items():
            out[r] += w * e
    return out


def heat(raw, full):
    """0..1 per region: share of `full` work, capped."""
    return {r: round(min(1.0, v / full), 2) for r, v in raw.items()}


def session_map(sets, catalog):
    raw = work(sets, catalog)
    return {"heat": heat(raw, SESSION_FULL), "top": top(raw)}


def top(raw, n=3):
    ranked = sorted(((v, r) for r, v in raw.items() if v > 0), reverse=True)
    return [r for _, r in ranked[:n]]


def week_map(sets, catalog, fits=None):
    """The week: heat per region, the regions not worked at all, and exercises that would train
    them (only ones that fit where the Kinect is, when `fits` is given)."""
    raw = work(sets, catalog)
    rested = [r for r in REGIONS if raw[r] == 0]
    suggest = []
    usable = {k: ex for k, ex in catalog.items() if fits is None or fits.get(k, True)}
    for r in rested:
        # the exercise with this region as its main mover, else any that helps it
        ranked = sorted(((weights(ex.muscles).get(r, 0.0), k) for k, ex in usable.items()), reverse=True)
        for w, key in ranked:
            if w <= 0:
                break
            if key not in suggest:
                suggest.append(key)
                break
    return {"heat": heat(raw, WEEK_FULL), "top": top(raw), "rested": rested, "suggest": suggest}
