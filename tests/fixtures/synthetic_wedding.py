"""A synthetic wedding for an end-to-end build_guests.py run: made-up names, drawn faces, no real data.

usage: python synthetic_wedding.py <root>   writes <root>/data, <root>/cache and <root>/guests.csv
Who is who (tests/test_build_e2e.py relies on this): 15 and 50 are the couple; Omar (6) is strong only
with the couple; Zed (7) has one tie; Pia (11) grades far below her bar in every photo she shares;
"Uma Unnamed" is on the guest list and in no photo."""
import sys, json, csv
from pathlib import Path
import numpy as np, pandas as pd, cv2
R = Path(sys.argv[1]); D = R / "data"; C = R / "cache"; D.mkdir(parents=True, exist_ok=True)
rng = np.random.default_rng(11)
# cid: (name, party, colour)
P = {15: ("Groom G", "Couple", (40, 40, 160)), 50: ("Bride B", "Couple", (160, 40, 120)),
     1: ("Asha Rao", "Rao", (60, 60, 200)), 2: ("Ravi Rao", "Rao", (60, 160, 60)),
     3: ("Dev Shah", "Shah", (200, 120, 40)), 4: ("Mira Shah", "Shah", (180, 60, 160)),
     5: ("Ivy Iyer", "", (40, 160, 160)), 6: ("Omar Only-Couple", "", (120, 120, 40)),
     7: ("Zed One-Tie", "", (90, 90, 90)), 8: ("Kai Lee", "Lee", (30, 100, 200)),
     9: ("Lia Lee", "Lee", (200, 100, 30)), 10: ("Noor Khan", "", (100, 30, 200)),
     11: ("Pia Low-Score", "", (30, 30, 30))}
EVENTS = [("HALDI", "2026:04:24 10"), ("SANGEET", "2026:04:24 19"), ("WEDDING", "2026:04:25 10"), ("RECEPTION PARTY", "2026:04:25 20")]
faces, pp, photos, feats = [], [], [], []
n = 0
def photo(ev, hour, who):
    global n; n += 1
    pid = f"{ev}/NP-{n:04d}.jpg"
    img = np.full((800, 1200, 3), (230, 222, 210), np.uint8)
    cv2.rectangle(img, (0, 560), (1200, 800), (int(rng.integers(40, 200)), int(rng.integers(40, 200)), int(rng.integers(40, 200))), -1)
    (C / pid).parent.mkdir(parents=True, exist_ok=True)
    t = f"{hour}:{n % 60:02d}:{(n * 7) % 60:02d}"
    w = 1100 // max(len(who), 1)
    for k, cid in enumerate(who):
        col = P[cid][2]
        x1, y1 = 50 + w * k + (w - 150) // 2, 200; x2, y2 = x1 + 150, y1 + 190
        cv2.ellipse(img, ((x1 + x2) // 2, (y1 + y2) // 2), (75, 95), 0, 0, 360, col, -1)
        cv2.putText(img, str(cid), (x1 + 45, y1 + 110), cv2.FONT_HERSHEY_SIMPLEX, 1.2, (255, 255, 255), 3)
        fid = f"{pid}#{k}"; look = float(rng.uniform(.2, .95)); blink = int(rng.random() < .08)
        faces.append(dict(face_id=fid, photo_id=pid, gallery=ev, x1=float(x1), y1=float(y1), x2=float(x2), y2=float(y2),
                          det_score=0.9, size=150.0, emb=rng.normal(0, 1, 4), cluster_id=cid))
        pp.append(dict(face_id=fid, photo_id=pid, cluster_id=cid, gallery=ev, size=150.0, det_score=0.9, prom=1.0 if len(who) < 4 else .6,
                       n_faces=len(who), role="focus" if len(who) <= 2 else "group", edge=0, face_sharp=float(rng.uniform(50, 400)),
                       eye=.3, smile=.5, blink=blink, look=look, look_rank=look, good=int(look > .45 and not blink),
                       t=pd.to_datetime(t, format="%Y:%m:%d %H:%M:%S")))
    cv2.imwrite(str(C / pid), img)
    photos.append(dict(photo_id=pid, gallery=ev, taken_at=t, w=1200, h=800, n_faces=len(who)))
    feats.append(dict(photo_id=pid, phash=f"{n:016x}", sharpness=float(rng.uniform(100, 900))))

def many(who, k):
    for i in range(k):
        ev, hour = EVENTS[(n + i) % 4]; photo(ev, hour, who)
many([15, 50], 14)                          # the couple
for c in (1, 2, 3, 4, 5, 8, 9, 10): many([c], 6); many([c, 15, 50], 3)
many([1, 2], 9); many([1, 2, 3, 4], 5); many([1, 3], 4); many([2, 4], 3); many([3, 4], 8)
many([1, 5], 3); many([5, 3], 2); many([5, 8, 9], 4); many([8, 9], 7); many([8, 10], 3); many([9, 10], 2); many([1, 10], 2)
many([1, 8], 1)                             # one shared photo: not a tie
many([6], 7); many([6, 15, 50], 12); many([6, 15], 5); many([6, 1], 1); many([6, 2], 1)   # Omar: only the couple are strong
many([7], 6); many([7, 5], 4); many([7, 15], 2)                                             # Zed: one tie
many([1, 2, 8, 9, 10, 5], 3)
k0 = len(pp); many([11, 1], 3); many([11, 2], 3)       # Pia: two ties on paper, no shared photo she looks fine in
for r in pp[k0:]:
    if r["cluster_id"] == 11: r["look"] = r["look_rank"] = 0.001; r["good"] = 0
many([11], 6)

f = pd.DataFrame(faces)
f.drop(columns=["cluster_id"]).to_parquet(D / "faces.parquet")
f[["face_id", "cluster_id"]].to_parquet(D / "clusters.parquet")
ppd = pd.DataFrame(pp); ppd["score"] = (100 * ppd.look.rank(pct=True)).round(1); ppd["scene"] = range(len(ppd))
ppd.to_parquet(D / "photo_people.parquet", index=False)
pd.DataFrame(photos).to_parquet(D / "photos.parquet"); pd.DataFrame(feats).to_parquet(D / "photo_features.parquet")
labels, rows = {}, []
for i, (cid, (name, party, _)) in enumerate(P.items()):
    first, last = name.split(" ", 1)
    labels[str(cid)] = dict(status="labeled", name=name, first=first, last=last, email=f"{first.lower()}@example.com", party=party, guest_id=i)
    rows.append({"first name": first, "last name": last, "party": party, "email": f"{first.lower()}@example.com", "phone number": "",
                 "envelope name": f"The {last} Family" if party else "", "wedding": "Attending"})
rows.append({"first name": "Uma", "last name": "Unnamed", "party": "Unnamed", "email": "uma@example.com", "phone number": "", "envelope name": "", "wedding": "Attending"})
rows.append({"first name": "Nik", "last name": "Declined", "party": "", "email": "", "phone number": "", "envelope name": "", "wedding": "Declined"})
(D / "labels.json").write_text(json.dumps(labels, indent=1))
with open(R / "guests.csv", "w", newline="") as fh:
    w = csv.DictWriter(fh, fieldnames=list(rows[0])); w.writeheader(); w.writerows(rows)
(D / "thresholds.json").write_text(json.dumps({str(c): dict(value=40.0, auto=True) for c in P}))
(D / "exclude.json").write_text("[]")
hl = {}
for p in photos:
    if p["n_faces"] >= 4: hl.setdefault(p["gallery"], []).append(p["photo_id"])
(D / "event_highlights.json").write_text(json.dumps(dict(events=[dict(key=k, note="", photos=v[:4]) for k, v in hl.items()])))
(D / "groups.json").write_text(json.dumps(dict(groups=[dict(id="g1", name="College friends", members=[1, 2, 3, 4])])))
print(len(photos), "photos", len(pp), "faces")
