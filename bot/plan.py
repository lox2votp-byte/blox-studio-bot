"""Choose which story beats fit the duration the user asked for."""


def estimate_seconds(beats, wps):
    words = sum(len(b["text"].split()) for b in beats)
    return words / max(0.5, wps)


def select(idea, seconds, wps):
    """Keep every essential beat, drop optional ones from the back until it fits.

    The opening rule and the closing reveal/payoff are essential, so any length
    still tells the whole story; only the middle examples come and go.
    """
    from . import config

    chosen = [dict(b) for b in idea["beats"]]
    if config.TEST_MODE and len(chosen) > config.TEST_BEATS:
        keep = [b for b in chosen if b.get("essential")][:config.TEST_BEATS]
        if len(keep) < config.TEST_BEATS:
            for b in chosen:
                if b not in keep and len(keep) < config.TEST_BEATS:
                    keep.append(b)
        keep.sort(key=lambda b: chosen.index(b))
        chosen = keep
    while len(chosen) > 3 and estimate_seconds(chosen, wps) > seconds * 1.08:
        idx = None
        for j in range(len(chosen) - 3, -1, -1):
            if not chosen[j].get("essential"):
                idx = j
                break
        if idx is None:
            break
        chosen.pop(idx)
    return chosen
