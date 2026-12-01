"""Your program: four weeks of workouts made for one person from a goal and their fitness check.

Pure Python. After Nike+ Kinect Training's idea (choose a goal, take an assessment, get a
four-week plan, take the assessment again at the end and compare), built from this app's own
parts: the fitness check (training.ASSESSMENT), the exercises that fit where the Kinect is
(calibration.py), and the history (store.py).

Targets are scaled from what *you* did in your last check, never from population norms (the check
claims none): someone who managed 16 sit-to-stands in 30 seconds starts squats at 13; without a
check the standard starting targets are used and the page says so. Weeks 1-3 build (x1.0, x1.1,
x1.2), week 4 holds the top targets for two sessions and ends with the fitness check again, so the
program ends with a comparison against its own start. An exercise that does not fit where the
Kinect is now is swapped for one that works the same area, or left out.
"""

WEEKS, PER_WEEK = 4, 3
SCALE = {1: 1.0, 2: 1.1, 3: 1.2, 4: 1.25}

GOALS = {
    "strength": {"name": "Get stronger", "rest": 40,
                 "about": "Legs, shoulders and arms, more repetitions each week.",
                 "sessions": [["squat", "press", "lunge", "curl", "plank"],
                              ["chair", "raise", "squat", "curl", "wallsit"],
                              ["lunge", "press", "jump", "raise", "plank"]]},
    "lean": {"name": "Burn and get lean", "rest": 20,
             "about": "Short cardio circuits with little rest: more work in the same time.",
             "sessions": [["jack", "squat", "knees", "punch", "jump", "jack"],
                          ["knees", "lunge", "punch", "jack", "plank"],
                          ["jump", "jack", "squat", "knees", "punch", "wallsit"]]},
    "move": {"name": "Move better", "rest": 20,
             "about": "Balance, reach and getting up and down: steadier every week.",
             "sessions": [["balance", "reach", "chair", "raise", "balance"],
                          ["chair", "balance", "squat", "reach", "wallsit"],
                          ["balance", "lunge", "reach", "raise", "chair"]]},
}
# an exercise that does not fit -> one that trains the same area
SWAPS = {"jack": ("knees", "punch"), "press": ("raise", "curl"), "jump": ("squat", "chair"),
         "plank": ("wallsit", "chair"), "lunge": ("squat", "chair"), "reach": ("balance",),
         "raise": ("curl", "punch"), "knees": ("punch", "jack"), "punch": ("knees", "jack"),
         "wallsit": ("chair", "squat"), "balance": ("chair",), "squat": ("chair", "wallsit"),
         "chair": ("squat", "wallsit"), "curl": ("raise", "punch")}
DEFAULT = {"chair": 12, "jack": 24, "balance": 15.0, "jump": 22.0}
HOLDS = ("plank", "wallsit", "balance", "reach")


def _clamp(v, lo, hi):
    return int(round(max(lo, min(hi, v))))


def capacity(check=None):
    """What the targets are scaled from: your last check's numbers, or the standard ones."""
    c = dict(DEFAULT)
    measured = False
    for key, field in (("chair", "reps"), ("jack", "reps"), ("balance", "held_s"), ("jump", "jump_cm")):
        v = ((check or {}).get(key) or {}).get(field)
        if v:
            c[key] = float(v)
            measured = True
    c["measured"] = measured
    return c


def base_target(ex, cap):
    """Week-one target for an exercise (reps, or seconds for a hold)."""
    legs, cardio, steady = cap["chair"], cap["jack"], cap["balance"]
    return {"squat": _clamp(0.8 * legs, 6, 20), "lunge": _clamp(0.7 * legs, 6, 16),
            "chair": _clamp(0.6 * legs, 5, 15), "jump": _clamp(cardio / 3, 5, 15),
            "wallsit": _clamp(1.8 * legs, 15, 60), "jack": _clamp(cardio, 15, 50),
            "knees": _clamp(1.3 * cardio, 20, 60), "punch": _clamp(1.3 * cardio, 20, 60),
            "balance": _clamp(0.8 * steady + 5, 10, 45), "plank": _clamp(steady + 5, 15, 60),
            "reach": 15, "curl": 10, "raise": 10, "press": 8}.get(ex, 10)


def _fit(ex, fits, taken=()):
    """The exercise to use for `ex` here: itself, a swap not already in the session, or None."""
    if fits is None or fits.get(ex, True):
        return ex
    for alt in SWAPS.get(ex, ()):
        if fits.get(alt, True) and alt not in taken:
            return alt
    return None


def minutes(plan):
    secs = 0.0
    for s in plan["steps"]:
        secs += s["seconds"] if s.get("seconds") else (s["target"] or 10) * 2.6
    secs += plan["rest"] * max(0, len(plan["steps"]) - 1) + 3 * len(plan["steps"])
    return max(1, round(secs / 60))


def build(goal, check=None, fits=None, check_plan=None, names=None):
    """The whole program: WEEKS x PER_WEEK sessions, the last being the fitness check again.

    check       your last fitness check's results ({exercise: scores}), or None
    fits        {exercise: fits here?} from calibration, or None (everything fits)
    check_plan  training.plan("check"), for the final session
    names       {exercise: display name}
    """
    if goal not in GOALS:
        raise ValueError(f"goal: one of {', '.join(GOALS)}")
    g, cap = GOALS[goal], capacity(check)
    names = names or {}
    sessions, swapped, dropped = [], {}, set()
    for week in range(1, WEEKS + 1):
        for k in range(PER_WEEK):
            n = (week - 1) * PER_WEEK + k
            label = f"Week {week} · Session {k + 1}"
            if week == WEEKS and k == PER_WEEK - 1 and check_plan:
                sessions.append({"n": n, "week": week, "label": label, "kind": "check",
                                 "plan": check_plan, "minutes": minutes(check_plan)})
                continue
            steps = []
            for ex in g["sessions"][k % len(g["sessions"])]:
                use = _fit(ex, fits, {s["exercise"] for s in steps})
                if use is None:
                    dropped.add(ex)
                    continue
                if use != ex:
                    swapped[ex] = use
                t = base_target(use, cap) * SCALE[week]
                hold = use in HOLDS
                steps.append({"exercise": use, "target": None if hold else int(round(t)),
                              "seconds": int(round(t)) if hold else None, "label": None})
            plan = {"name": f"{g['name']} · {label}", "rest": g["rest"], "steps": steps}
            sessions.append({"n": n, "week": week, "label": label, "kind": "workout", "plan": plan,
                             "minutes": minutes(plan),
                             "summary": " · ".join(f"{names.get(s['exercise'], s['exercise'])} "
                                                   f"{s['seconds']} s" if s["seconds"] else
                                                   f"{names.get(s['exercise'], s['exercise'])} {s['target']}"
                                                   for s in steps)})
    basis = ("Scaled from your last fitness check." if cap["measured"] else
             "Standard starting targets: take the fitness check first and they will fit you.")
    return {"goal": goal, "name": g["name"], "about": g["about"], "weeks": WEEKS, "per_week": PER_WEEK,
            "basis": basis, "measured": cap["measured"], "sessions": sessions,
            "swapped": swapped, "dropped": sorted(dropped)}


def progress(program, done):
    """Where you are: `done` is the set of session numbers finished."""
    total = len(program["sessions"])
    finished = sorted(n for n in done if 0 <= n < total)
    nxt = next((s["n"] for s in program["sessions"] if s["n"] not in done), None)
    week = program["sessions"][nxt]["week"] if nxt is not None else program["weeks"]
    return {"done": len(finished), "total": total, "next": nxt, "week": week,
            "complete": nxt is None, "share": round(len(finished) / total, 2) if total else 0.0}


def tag(pid, n):
    """How a program session is written in the history (sessions.plan)."""
    return f"program:{pid}:{n}"


def parse_tag(text):
    parts = str(text or "").split(":")
    if len(parts) == 3 and parts[0] == "program" and parts[1].isdigit() and parts[2].isdigit():
        return int(parts[1]), int(parts[2])
    return None
