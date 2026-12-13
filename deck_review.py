"""Local review of every built Household Deck (label_server: /decks and /preview/...).

Pure helpers, no private data at import. The page lists each Deck from data/households.json with
every member's photo count and personal map, and links into a local preview of site_guest/. The
preview strips telemetry from the JSON it serves, so reviewing Decks never writes events.
"""
import json
from html import escape
from pathlib import Path

PREVIEW = "/preview"
PERSONAL = "personal"   # personal_map.ID, repeated so this file needs no pandas


def _members(doc, base):
    out = []
    for m in doc.get("members") or []:
        w = m.get("wrapped") or {}
        g = next((g for g in w.get("groups") or [] if g.get("id") == PERSONAL), None)
        cid = int(m["cid"])
        out.append({
            "cid": cid, "name": w.get("name") or m.get("first") or f"#{cid}",
            "n_photos": int(w.get("n_photos") or 0), "light": bool(m.get("light")),
            "map_people": max(len(g.get("members") or []) - 1, 0) if g else 0,
            "map_photos": len((g.get("map") or {}).get("photos") or []) if g else 0,
            "deck": f"{base}#?sel={cid}",
            "map": f"{base}#/map?g={PERSONAL}&sel={cid}" if g else None,
        })
    return out


def rows(households, site):
    """One row per Household Deck, most-photographed first. A Deck in the list but not on disk
    is kept with built=False so a stale households.json is visible instead of a crash."""
    out = []
    for h in households:
        base = f"{PREVIEW}/h/{h['token']}/"
        fp = Path(site) / "h" / h["token"] / "household.json"
        try: doc = json.loads(fp.read_text())
        except (OSError, ValueError): doc = None
        out.append({"token": h["token"], "title": h.get("title") or (doc or {}).get("title") or h.get("key", ""),
                    "mode": h.get("mode", "full"), "deck": base, "built": doc is not None,
                    "members": _members(doc, base) if doc else []})
    out.sort(key=lambda r: -max((m["n_photos"] for m in r["members"]), default=0))   # stable: ties keep build order
    return out


def strip_telemetry(obj):
    """The same JSON without any "telemetry" key, at any depth."""
    if isinstance(obj, dict): return {k: strip_telemetry(v) for k, v in obj.items() if k != "telemetry"}
    if isinstance(obj, list): return [strip_telemetry(v) for v in obj]
    return obj


def safe_path(site, rel):
    """The file under `site` that `rel` names (a directory means its index.html), or None when it
    is missing or would leave the site."""
    root = Path(site).resolve()
    fp = (root / rel).resolve()
    if fp != root and root not in fp.parents: return None
    if fp.is_dir(): fp = fp / "index.html"
    return fp if fp.is_file() else None


_CSS = """body{font:14px system-ui;margin:20px;background:#f6f4ef;color:#1a1a19}h1{font-size:18px;margin:0 0 4px}
p{color:#6b6963;font-size:13px;margin:4px 0 12px}input{font:inherit;padding:6px 10px;border:1px solid #e4e1d8;border-radius:8px;min-width:240px}
table{border-collapse:collapse;background:#fff;width:100%;margin-top:12px}th,td{padding:7px 10px;border-bottom:1px solid #e4e1d8;text-align:left;vertical-align:top}
th{font-size:12px;color:#6b6963;text-transform:uppercase;letter-spacing:.05em}td.n{font-variant-numeric:tabular-nums;text-align:right}th.n{text-align:right}
a{color:#8a6312}.tag{font-size:11px;padding:1px 7px;border-radius:9px;background:#efece4;color:#55534d;margin-left:6px}
.none{color:#9a978f}tr.hh td{background:#faf8f3;font-weight:600}"""


def page(rws):
    """The /decks page: one block per Deck, one line per member."""
    if not rws:
        return (f"<!doctype html><meta charset=utf-8><title>Deck review</title><style>{_CSS}</style>"
                "<h1>Deck review</h1><p>No Decks are built yet. Run "
                "<code>build_guests.py --check --guests &lt;your csv&gt;</code>, then reload.</p>")
    body = []
    for r in rws:
        tag = "" if r["mode"] == "full" else f'<span class=tag>{escape(r["mode"])}</span>'
        if not r["built"]: tag += "<span class=tag>not in site_guest — rebuild</span>"
        body.append(f'<tr class=hh><td colspan=4>{escape(r["title"])}{tag}</td>'
                    f'<td><a href="{escape(r["deck"])}" target=_blank>whole Deck</a></td></tr>')
        if r["built"] and not r["members"]:
            body.append("<tr><td colspan=5 class=none>No named member: cover and Event highlights only.</td></tr>")
        for m in r["members"]:
            mp = (f'<a href="{escape(m["map"])}" target=_blank>map</a>' if m["map"]
                  else "<span class=none>no map</span>")
            body.append(f'<tr><td>{escape(m["name"])}{"<span class=tag>light</span>" if m["light"] else ""}</td>'
                        f'<td class=n>{m["n_photos"]}</td><td class=n>{m["map_people"] or ""}</td>'
                        f'<td class=n>{m["map_photos"] or ""}</td>'
                        f'<td><a href="{escape(m["deck"])}" target=_blank>photos</a> · {mp}</td></tr>')
    n_people = sum(len(r["members"]) for r in rws); n_maps = sum(1 for r in rws for m in r["members"] if m["map"])
    return f"""<!doctype html><meta charset=utf-8><meta name=viewport content="width=device-width,initial-scale=1"><title>Deck review</title>
<style>{_CSS}</style>
<h1>Deck review — {len(rws)} Decks, {n_people} people, {n_maps} with a map</h1>
<p>Local preview of site_guest/ as guests will see it. Nothing here is deployed, and the preview sends no telemetry.</p>
<input id=q placeholder="filter by name…" oninput="f()">
<table><thead><tr><th>Person</th><th class=n>Photos</th><th class=n>People on map</th><th class=n>Map photos</th><th>Open</th></tr></thead>
<tbody id=tb>{"".join(body)}</tbody></table>
<script>function f(){{const q=document.getElementById('q').value.toLowerCase();let hh=null,any=false;
const done=()=>{{if(hh)hh.style.display=any?'':'none'}};
document.querySelectorAll('#tb tr').forEach(tr=>{{if(tr.classList.contains('hh')){{done();hh=tr;any=!q||tr.textContent.toLowerCase().includes(q);tr.dataset.m=any?1:'';return}}
const show=!q||hh.dataset.m||tr.textContent.toLowerCase().includes(q);tr.style.display=show?'':'none';if(show)any=true}});done()}}</script>"""
