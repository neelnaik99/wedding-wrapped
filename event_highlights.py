"""Event highlights: photos the couple hand-picks per event, shown on every Deck.

data/event_highlights.json (git-tracked, photo ids only):
  {"events": [{"key": "SANGEET", "note": "optional caption", "photos": ["SANGEET/NP-730.jpg"]}]}

The hand-pick is the review gate (docs/adr/0003-event-highlights-exception.md): a photo in this
file may be shown to every Household. Nothing here selects photos automatically.
"""
import json
from pathlib import Path

PATH = Path(__file__).parent / "data" / "event_highlights.json"
MAX_PER_EVENT = 20


def _events():
    import build_wrapped   # lazy: this module must import without the parquet files
    return build_wrapped.EVENT_ORDER, build_wrapped.EVENT_NICE


def load(path=PATH):
    """The picks file as written. Missing file → no Event highlights. A file that exists but is
    not the documented shape raises ValueError: silence would publish Decks with the section gone."""
    path = Path(path)
    if not path.exists():
        return {"events": []}
    try:
        doc = json.loads(path.read_text())
    except ValueError as e:
        raise ValueError(f"{path.name} is not valid JSON ({e})") from None
    ok = (isinstance(doc, dict) and isinstance(doc.get("events"), list) and all(
        isinstance(e, dict) and isinstance(e.get("key"), str) and isinstance(e.get("photos"), list)
        and all(isinstance(p, str) for p in e["photos"]) and isinstance(e.get("note", ""), str)
        for e in doc["events"]))
    if not ok:
        raise ValueError(f'{path.name} must be {{"events": [{{"key", "photos": [ids], "note"?}}]}}')
    return doc


def photo_ids(doc):
    return {p for e in doc.get("events") or [] for p in e.get("photos") or []}


def normalise(doc, gallery_of):
    """The file as it should be stored: events in wedding order, each photo once (first wins),
    notes trimmed, at most MAX_PER_EVENT photos, empty events dropped.

    gallery_of: photo_id -> the event (gallery) it was taken at. Raises ValueError naming the
    photo for an id that is not in the library or sits under the wrong event."""
    order, _ = _events()
    by_key, seen = {}, set()
    for e in doc.get("events") or []:
        key = e["key"]
        if key not in order:
            raise ValueError(f"unknown event {key}")
        slot = by_key.setdefault(key, {"photos": [], "note": ""})
        slot["note"] = slot["note"] or (e.get("note") or "").strip()
        for pid in e.get("photos") or []:
            if pid not in gallery_of:
                raise ValueError(f"{pid} is not in the photo library (event {key})")
            if gallery_of[pid] != key:
                raise ValueError(f"{pid} was taken at {gallery_of[pid]}, not {key}")
            if pid not in seen:
                seen.add(pid)
                slot["photos"].append(pid)
    out = []
    for key in order:
        slot = by_key.get(key)
        if not slot or not slot["photos"]:
            continue
        ev = {"key": key}
        if slot["note"]:
            ev["note"] = slot["note"]
        ev["photos"] = slot["photos"][:MAX_PER_EVENT]
        out.append(ev)
    return {"events": out}


def save(doc, gallery_of, path=PATH):
    """normalise(), then an atomic write. Returns what was written; a bad doc writes nothing."""
    out = normalise(doc, gallery_of)
    path = Path(path)
    tmp = path.with_suffix(".tmp")
    tmp.write_text(json.dumps(out, indent=1, ensure_ascii=False) + "\n")
    tmp.replace(path)
    return out


def site_payload(doc, emit):
    """What every household.json carries: [{key, title, note, photos: [{s, l}]}].
    emit(photo_id, side, subdir) writes one image size and returns its url."""
    _, nice = _events()
    return [dict(key=e["key"], title=nice.get(e["key"], e["key"].title()), note=e.get("note", ""),
                 photos=[dict(s=emit(p, 500, "s"), l=emit(p, 1400, "l")) for p in e["photos"]])
            for e in doc.get("events") or [] if e.get("photos")]
