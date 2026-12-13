"""Word timings the kit cuts captions from: web/timing.json {lang, words:[[w,start,end]], dur}."""
import json


def distribute(text, start, end):
    """Spread the words of one line across its measured audio, longer words take longer."""
    words = [w for w in text.split() if w]
    if not words:
        return []
    weights = [len(w) + 1.0 for w in words]
    total = sum(weights)
    t = start
    out = []
    for word, weight in zip(words, weights):
        span = (end - start) * weight / total
        out.append([word, round(t, 3), round(t + span, 3)])
        t += span
    return out


def build(lines, dur, lang="ar"):
    """lines: [{text, start, end}] in speaking order."""
    words = []
    for ln in lines:
        words.extend(distribute(ln["text"], ln["start"], ln["end"]))
    return {"lang": lang, "words": words, "dur": round(dur, 3)}


def write(path, payload):
    path.write_text(json.dumps(payload, ensure_ascii=False), encoding="utf-8")
    return path
