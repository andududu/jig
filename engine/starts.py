"""Panda tray split. All shifts and sizes are in millimetres."""
from random import Random

# Frozen before fitting. Never use these positions to choose a policy.
FINAL = (
    -99.26, -96.83, -91.40, -90.83, -86.40, -83.48, -81.90, -79.45, -75.39, -73.94,
    -64.56, -58.42, -57.88, -55.87, -53.05, -48.99, -44.51, -41.45, -41.29, -37.70,
    -35.42, -35.31, -30.02, -23.09, -19.50, -17.38, -14.76,   1.69,  10.30,  14.46,
     15.66,  19.50,  22.37,  26.52,  27.34,  30.82,  36.32,  38.47,  43.83,  52.73,
     55.46,  60.02,  62.65,  65.54,  67.01,  75.14,  82.48,  91.74,  92.64,  93.14,
)


def _split():
    # Sample without replacement at 0.01 mm resolution. Work in hundredths
    # here so the exclusion also covers starts exactly 2 mm away.
    excluded = set()
    for shift in FINAL:
        centre = round(shift * 100)
        excluded.update(range(centre - 200, centre + 201))
    pool = [i / 100 for i in range(-10000, 10001) if i % 100 and i not in excluded]
    draws = Random(4971).sample(pool, 420)
    return tuple(draws[:400]), tuple(draws[400:])


TRAIN, TUNE = _split()
assert len(FINAL) == len(set(FINAL)) == 50
assert not set(TRAIN).intersection(TUNE)
assert all(-100 <= x <= 100 and x % 1 for x in TRAIN + TUNE + FINAL)
assert all(abs(x - y) > 2 for x in TRAIN + TUNE for y in FINAL)


def config(brain, shift):
    return dict(body="panda", brain=brain, task="tray", settings=dict(shift=shift))


# A second experiment varies the whole situation. Seed ranges are disjoint,
# and the test positions of BOTH are protected from BOTH training sets.
def situation(seed):
    rng = Random(seed)
    return dict(shift=round(rng.uniform(-100, 100), 2), size=round(rng.uniform(20, 65), 2),
                knock=round(rng.uniform(-60, 60), 2), blur=round(rng.uniform(0, 10), 2),
                shake=round(rng.uniform(0, 3), 2))


def _seeds(first, count, apart, used):
    seeds = []
    for seed in range(first, first + 100000):
        shift = situation(seed)["shift"]
        if shift % 1 and shift not in used and all(abs(shift - s) > 2 for s in apart):
            seeds.append(seed)
            used.add(shift)
            if len(seeds) == count:
                return tuple(seeds)
    raise RuntimeError("Too few separate starting positions")


MIXED_FINAL = (
    100000, 100002, 100005, 100006, 100007, 100011, 100018, 100029, 100032, 100036,
    100041, 100042, 100043, 100045, 100047, 100050, 100051, 100052, 100054, 100057,
    100059, 100063, 100065, 100066, 100067, 100069, 100073, 100076, 100083, 100084,
    100088, 100090, 100092, 100096, 100097, 100105, 100107, 100110, 100111, 100114,
    100115, 100120, 100121, 100123, 100131, 100137, 100142, 100144, 100146, 100148,
)
_tests = FINAL + tuple(situation(seed)["shift"] for seed in MIXED_FINAL)
_used = set(TRAIN + TUNE + _tests)
MIXED_TUNE = _seeds(200000, 20, _tests, _used)
MIXED_TRAIN = _seeds(300000, 600, _tests, _used)
assert len(MIXED_FINAL) == 50
assert len(set(MIXED_FINAL + MIXED_TUNE + MIXED_TRAIN)) == 670
_practice = TRAIN + TUNE + tuple(situation(seed)["shift"] for seed in MIXED_TRAIN + MIXED_TUNE)
assert all(abs(x - y) > 2 for x in _practice for y in _tests)


def mixed_config(brain, seed):
    return dict(body="panda", brain=brain, task="tray", seed=seed, settings=situation(seed))
