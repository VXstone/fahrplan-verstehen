"""Publizierten Fahrplan (grafische Fahrpläne SBB) für die Seite aufbereiten.

  python tools/build_pub.py --zuege grafapla_2026_zuege.json.gz --fahrplan web/data/fahrplan.json.gz \
                            --stations stations.csv --out web/data

Eingaben
  grafapla_<Jahr>_zuege.json.gz  aus VXstone/NGE-fahrplan (Release grafapla-<Jahr>): je Fahrplanfeld und
                                 Kategorie (R Reise, G Güter, L Lok/Leer) die Züge mit VP und Betriebspunkten
  fahrplan.json.gz               Jahresdaten der Seite (für die Stationsliste)
  stations.csv                   Stationen/Betriebspunkte (NGE-fahrplan, Release fahrplandaten) für Punkte,
                                 die in der HRDF fehlen (Abzweigungen, Güterbahnhöfe)

Ausgabe  <out>/publikation.json.gz
  { "meta": {quelle, felder, erzeugt},
    "st_add": [[uic, name, lat, lon, kürzel], …],     // wird an "st" der Jahresdaten angehängt
    "st_ref": [[index, uic, name, lat, lon, kürzel], …], // benutzte Bahnhöfe der Jahresdaten (Zuordnung per UIC)
    "tr": [[zugnr, kat, felder, vp, [station, an, ab, durchfahrt, …]], …] }
  Zeiten in Minuten ab Mitternacht des Referenztags (Folgetag > 1440), auf 0,1 min.
  vp: Verkehrsperiode(n) wie im grafischen Fahrplan (z. B. "15", "+269*", mehrere mit «|»), Auswertung im Browser.
  Eine Nummer kann mehrere Läufe haben, u. a. Varianten mit anderer VP und Lage (Schritt H, z. B. 6147 VP 669/759):
  der Leser (NGE-fahrplan grafapla_parse) liefert sie je Feld getrennt, hier werden sie über die Felder verbunden.
"""
import argparse
import csv
import datetime as dt
import gzip
import json
from collections import defaultdict

ap = argparse.ArgumentParser()
ap.add_argument("--zuege", required=True)
ap.add_argument("--fahrplan", required=True)
ap.add_argument("--stations", required=True)
ap.add_argument("--out", required=True)
ap.add_argument("--jahr", type=int, default=None, help="Fahrplanjahr der grafischen Fahrpläne (für die Anzeige)")
ap.add_argument("--nur-ort", action="store_true", help="Reisezüge nur am Laufweg prüfen, nicht an den Zeiten "
                "(für ein anderes Fahrplanjahr als die HRDF: Zeiten haben sich geändert, die Strecke kaum)")
a = ap.parse_args()

pub = json.load(gzip.open(a.zuege, "rt", encoding="utf-8"))
fp = json.load(gzip.open(a.fahrplan, "rt", encoding="utf-8"))
idx = {}
for i, s in enumerate(fp["st"]):
    if s[4]:
        idx.setdefault(s[4], i)
csvst = {}
for r in csv.DictReader(open(a.stations, encoding="utf-8")):
    if r["abbr"] and r["abbr"] not in csvst:
        try:
            csvst[r["abbr"]] = (int(r["number"]), r["name"], float(r["lat"]), float(r["lon"]))
        except ValueError:
            pass
st_add, fehlend = [], defaultdict(int)


def sidx(abbr):
    if abbr in idx:
        return idx[abbr]
    if abbr not in csvst:
        fehlend[abbr] += 1
        return None
    uic, name, lat, lon = csvst[abbr]
    idx[abbr] = len(fp["st"]) + len(st_add)
    st_add.append([uic, name, lat, lon, abbr])
    return idx[abbr]


# HRDF-Zeiten je Zugnummer (für die Plausibilisierung der Reisezüge)
H = defaultdict(list)
HL = defaultdict(list)
for fnr, adm, cat, line, bf, flat in fp["tr"]:
    n = fnr.split("+")[0].lstrip("0")
    nz = lambda a, b: (a if a is not None else b) % 1440  # noqa: E731
    H[n].append({fp["st"][flat[k]][4]: (nz(flat[k + 1], flat[k + 2]), nz(flat[k + 2], flat[k + 1]))
                 for k in range(0, len(flat), 4) if fp["st"][flat[k]][4] and (flat[k + 1] is not None or flat[k + 2] is not None)})
    HL[n].append((H[n][-1], [(fp["st"][flat[k]][2], fp["st"][flat[k]][3]) for k in range(0, len(flat), 4)
                              if fp["st"][flat[k]][2] is not None]))


HST = {s[4] for s in fp["st"] if s[4]}


def cd(x, y):
    d = abs(x - y) % 1440
    return min(d, 1440 - d)


def basis_vp(pc):
    """VP eines Stücks ohne Folgetag-/Vortag-Zeichen («+15» und «15» sind derselbe Zug über Mitternacht)."""
    return {v.lstrip("+-") for v in pc["vps"] if v}


def unwrap(pts):
    pts = sorted(pts, key=lambda x: x[1])
    gaps = [((pts[(i + 1) % len(pts)][1] - pts[i][1]) % 1440, i) for i in range(len(pts))]
    _, i = max(gaps)
    pts = pts[i + 1:] + pts[:i + 1]
    out, add, last = [], 0, None
    for s, an, ab in pts:
        if last is not None and an + add < last - 1:
            add += 1440
        an2, ab2 = an + add, ab + add
        if ab2 < an2:
            ab2 += 1440
        out.append((s, an2, ab2))
        last = an2
    return out


def ende_kuerzen(h, stat):
    """Halt über 90′ am Anfang oder Ende eines Stücks: der Leser folgt dem senkrechten Strich am Bahnhof und hängt
    dabei oft einen fremden an (61095 Lausanne-Triage F an 10:05 ab 23:04, 42014 Basel RB Gr G an 00:46 ab 04:55).
    Am Stückende zählt nur eine Zeit – die, die zum Nachbarpunkt passt. Danach neu nach der Zeit ordnen.
    Nur Güter- und Lok/Leerzüge: Reisezüge prüft plausibel() gegen die HRDF."""
    if len(h) < 2:
        return h
    h = [list(x) for x in h]
    for i, nb in ((0, 1), (len(h) - 1, len(h) - 2)):
        s, an, ab = h[i]
        if ab - an > 90:
            t = h[nb][1] if nb > i else h[nb][2]
            h[i][1] = h[i][2] = an if cd(an, t) <= cd(ab, t) else ab
            stat["ende_gekuerzt"] += 1
    return [(s, a % 1440, b % 1440) for s, a, b in unwrap([(s, a % 1440, b % 1440) for s, a, b in h])]


# Stücke je Fahrplanfeld sammeln, nur anschliessende Stücke gleicher Nummer verbinden
P = defaultdict(list)
mstat = defaultdict(int)
for f in pub["felder"]:
    for kat, blk in f.get("kat", {}).items():
        for z in blk["zuege"]:
            P[(kat, z["zug"])].append(dict(feld=f["feld"], vps=z.get("vps") or {z["vp"]: 1},
                                           pts=ende_kuerzen(z["halte"], mstat) if kat != "R" else
                                           [(s, an % 1440, ab % 1440) for s, an, ab in z["halte"]]))
# Schritt H: dieselbe Nummer mehrmals im selben Feld mit anderer VP = Varianten (der Leser trennt sie nur bei anderer
# Lage, z. B. 6147 VP 669/759, 5′ versetzt). Mehrfach mit gleicher VP (RhB, Seiten) bleibt wie bisher.
for pieces in P.values():
    for pc in pieces:
        pc["variante"] = any(x is not pc and x["feld"] == pc["feld"] and not basis_vp(x) & basis_vp(pc) for x in pieces)
verworfen = defaultdict(int)


import math

POS = {}
for s_ in fp["st"]:
    if s_[4] and s_[2] is not None:
        POS.setdefault(s_[4], (s_[2], s_[3]))
for k_, v_ in csvst.items():
    POS.setdefault(k_, (v_[2], v_[3]))


def seg_dist(p, a, b):
    """Abstand Punkt–Strecke in km (lokal eben)."""
    kx = 111.3 * math.cos(math.radians(p[0]))
    ax, ay = (a[1] - p[1]) * kx, (a[0] - p[0]) * 111.3
    bx, by = (b[1] - p[1]) * kx, (b[0] - p[0]) * 111.3
    dx, dy = bx - ax, by - ay
    L = dx * dx + dy * dy
    t = 0 if L == 0 else max(0, min(1, -(ax * dx + ay * dy) / L))
    return math.hypot(ax + t * dx, ay + t * dy)


def plausibel(kat, zug, pts):
    """Reisezug-Stück gegen die HRDF derselben Nummer prüfen: die Punkte des Stücks müssen am Laufweg
    einer HRDF-Fahrt dieser Nummer liegen (≤ 1,5 km, 80 %), und gemeinsame Bahnhöfe müssen zeitlich
    stimmen (±3 min, 60 %). Nummern ohne HRDF-Fahrt und Stücke ohne Koordinaten bleiben ungeprüft."""
    if kat != "R":
        return True
    hs = HL.get(zug.lstrip("0"))
    pp = [(s, an, ab) for s, an, ab in pts if s in POS]
    if not hs or not pp:
        return True
    for h, line in hs:
        if len(line) < 2:
            continue
        near = sum(1 for s, _, _ in pp if min(seg_dist(POS[s], line[i], line[i + 1]) for i in range(len(line) - 1)) <= 1.5)
        if near / len(pp) < 0.8:
            continue
        if a.nur_ort:
            return True
        com = [(s, an, ab) for s, an, ab in pts if s in h]
        if not com or sum(1 for s, an, ab in com if min(cd(an, h[s][0]), cd(ab, h[s][1])) <= 3) / len(com) >= 0.6:
            return True
    return False


def cluster(pieces):
    groups = []
    for pc in pieces:
        hit = [g for g in groups if any(a == b and cd(ta, tb) <= 3 for a, ta, _ in pc["pts"] for gp in g for b, tb, _ in gp["pts"])]
        if not hit:
            groups.append([pc])
        else:
            hit[0].append(pc)
            for g in hit[1:]:
                hit[0] += g
                groups.remove(g)
    return groups


def join_clusters(groups, getrennt=False):
    """Teilstücke derselben Nummer verbinden, wenn sie zeitlich aneinander passen (Feldwechsel mit
    anderem Kürzel am Übergang): Lücke ≤ 60 min, keine Station mit widersprüchlicher Zeit. Von allen möglichen
    Verbindungen zuerst die mit gleicher VP, dann die mit der kleinsten Lücke (Schritt H; vorher die erste gefundene,
    was Bruchstücke wie Basel RB Nordkopf–Hagnau oft allein liess)."""
    def span(g):
        ts = unwrap([x for pc in g for x in pc["pts"]])
        return ts[0][1], ts[-1][2], {s: an for s, an, _ in ts}

    def vp(g):
        return set().union(*(basis_vp(pc) for pc in g))
    while len(groups) > 1:
        best = None
        for i in range(len(groups)):
            a0, a1, sa = span(groups[i])
            for j in range(len(groups)):
                if i == j:
                    continue
                b0, b1, sb = span(groups[j])
                gap = (b0 - a1) % 1440
                if getrennt and {pc["feld"] for pc in groups[i]} & {pc["feld"] for pc in groups[j]}:
                    continue    # Varianten: nie zwei Stücke desselben Felds in einem Lauf
                if gap <= 60 and not any(s in sa and cd(sa[s], t) > 3 for s, t in sb.items()):
                    k = (not vp(groups[i]) & vp(groups[j]), gap)
                    if best is None or k < best[0]:
                        best = (k, i, j)
        if best is None:
            break
        _, i, j = best
        groups[i] += groups[j]
        groups.pop(j)
    return groups


def widerspruch(p1, p2, tol=3, rand=10):
    """Zwei Stücke widersprechen sich, wenn sie im gemeinsamen Zeitfenster (± rand) an einem gemeinsamen
    Betriebspunkt mehr als tol Minuten auseinander liegen (Halt als Intervall An–Ab)."""
    T1, T2 = unwrap(p1["pts"]), unwrap(p2["pts"])
    m1 = (T1[0][1] + T1[-1][2]) / 2
    sh = min((-1440, 0, 1440), key=lambda k: abs((T2[0][1] + T2[-1][2]) / 2 + k - m1))
    T2 = [(s, an + sh, ab + sh) for s, an, ab in T2]
    lo = max(T1[0][1], T2[0][1]) - rand
    hi = min(T1[-1][2], T2[-1][2]) + rand
    if hi < lo:
        return False
    for s in {x[0] for x in T1} & {x[0] for x in T2}:
        a = [(an, ab) for s2, an, ab in T1 if s2 == s and lo <= ab and an <= hi]
        b = [(an, ab) for s2, an, ab in T2 if s2 == s and lo <= ab and an <= hi]
        if a and b and min(max(0.0, a1 - b2, a2 - b1) for a1, b1 in a for a2, b2 in b) > tol:
            return True
    return False


def varianten(haupt, var):
    """Schritt H – gleiche Nummer, andere VP und Lage. Varianten-Stücke (aus Feldern, in denen die Nummer mehrmals
    mit anderer VP vorkommt) werden zu Varianten gruppiert: nie zwei Stücke desselben Felds, nie widersprechende,
    bei mehreren Möglichkeiten die zeitlich nächste, dann gleiche VP. Jede Variante übernimmt aus der Hauptgruppe, die
    sie berührt, die Stücke, die ihr nicht widersprechen: Varianten weichen oft nur auf einem Teil ab (40055: VP 25*
    in Feld 521 langsamer als 67*), der gemeinsame Rest ist nur einmal gezeichnet. Eine Hauptgruppe mit Varianten
    erscheint nicht mehr allein, nur ihre Stücke, die keiner Variante passen.
    Ergebnis: [(Stücke, VP oder None)], Hauptgruppen ohne Varianten unverändert."""
    vs = []
    for pc in sorted(var, key=lambda p: -len(p["pts"])):
        hit = [v for v in vs if all(pc["feld"] != x["feld"] and not widerspruch(pc, x) for x in v)
               and any(a == b and cd(ta, tb) <= 3 for a, ta, _ in pc["pts"] for x in v for b, tb, _ in x["pts"])]
        if not hit:
            vs.append([pc])
            continue
        # zuerst nach Lage: die VP-Beschriftung hängt in einzelnen Feldern an der falschen Linie (42671 in 540/541)
        hit.sort(key=lambda v: (round(abweichung(pc, v), 1), not basis_vp(pc) & basis_vp_g(v)))
        hit[0].append(pc)
    vs = join_clusters(vs, getrennt=True)
    out, benutzt = [], defaultdict(set)
    for v in vs:
        vp = basis_vp_g(v)
        fv = {pc["feld"] for pc in v}
        h = [i for i, g in enumerate(haupt) if beruehrt(v, g)]
        dazu = [pc for i in h for pc in haupt[i] if pc["feld"] not in fv and not any(widerspruch(pc, x) for x in v)]
        for i in h:
            benutzt[i] |= {id(pc) for pc in dazu} | {-1}
        out.append((v + dazu, vp))
    for i, g in enumerate(haupt):
        if i not in benutzt:
            out.append((g, None))
            continue
        rest = [pc for pc in g if id(pc) not in benutzt[i]]
        if rest:
            out.append((rest, None))
    return out


def beruehrt(v, g):
    """Variante v und Hauptgruppe g gehören zusammen: gemeinsamer Betriebspunkt ±3′ oder Anschluss ≤ 60′."""
    if any(a == b and cd(ta, tb) <= 3 for x in v for a, ta, _ in x["pts"] for y in g for b, tb, _ in y["pts"]):
        return True
    tv, tg = unwrap([p for x in v for p in x["pts"]]), unwrap([p for y in g for p in y["pts"]])
    return (tg[0][1] - tv[-1][2]) % 1440 <= 60 or (tv[0][1] - tg[-1][2]) % 1440 <= 60


def abweichung(pc, g):
    ds = [cd(ta, tb) for a, ta, _ in pc["pts"] for x in g for b, tb, _ in x["pts"] if a == b and cd(ta, tb) <= 3]
    return sum(ds) / len(ds) if ds else 99


def basis_vp_g(g):
    return set().union(*(basis_vp(pc) for pc in g))


def merge(g, stat):
    """Punkte der Stücke einer Gruppe zu einem Lauf vereinigen. Wo sich Fahrplanfelder überlappen,
    steht derselbe Betriebspunkt in mehreren Stücken (Schritt F):
      gleiche Zeit (±2,5′)          → ein Punkt
      Feldwechsel mit Halt          → Stück A endet mit der Ankunft, Stück B beginnt mit der Abfahrt
                                      (Lücke ≤ 60′) → ein Punkt mit An/Ab
      Widerspruch zwischen Feldern  → Punkt des Felds mit den meisten übereinstimmenden Feldern,
                                      bei Gleichstand des Stücks, das den Überlappungsbereich weiter
                                      innen hat (am Feldrand sind Linien oft abgeschnitten/falsch zugeordnet)
    Doppelte Punkte innerhalb eines Felds (echtes Wiederkehren, gleiche Nummer mit anderer Lage) bleiben."""
    obs = []
    for n, pc in enumerate(g):
        L = len(pc["pts"])
        for i, (s, an, ab) in enumerate(pc["pts"]):
            obs.append(dict(s=s, an=an, ab=ab, fe=pc["feld"], pc=n, rand=min(i, L - 1 - i), L=L,
                            erst=i == 0, letzt=i == L - 1))
    # je Betriebspunkt nach Zeit gruppieren
    halts = defaultdict(list)
    for o in sorted(obs, key=lambda o: o["an"]):
        hl = halts[o["s"]]
        h = next((h for h in hl if any(cd(o["an"], x["an"]) < 2.5 for x in h)), None)
        (h.append(o) if h is not None else hl.append([o]))
    # Feldwechsel mit Halt: Ankunft (Stückende) + Abfahrt (Stückanfang) zusammenlegen
    for s, hl in halts.items():
        changed = True
        while changed and len(hl) > 1:
            changed = False
            for h1 in hl:
                for h2 in hl:
                    if h1 is h2 or {x["pc"] for x in h1} & {x["pc"] for x in h2}:
                        continue
                    gap = (min(x["an"] for x in h2) - max(x["ab"] for x in h1)) % 1440
                    if (any(x["letzt"] for x in h1) and any(x["erst"] for x in h2)
                            and not any(x["erst"] for x in h1) and not any(x["letzt"] for x in h2)
                            and 0 < gap <= 60):
                        for x in h2:
                            x["ist_ab"] = True
                        h1 += h2
                        hl.remove(h2)
                        stat["feldwechsel"] += 1
                        changed = True
                        break
                if changed:
                    break
    # Widersprüche zwischen Feldern
    konf = {s: hl for s, hl in halts.items() if len(hl) > 1}
    tiefe = defaultdict(int)  # je Stück: wie weit innen liegen seine Punkte im Überlappungsbereich
    for hl in halts.values():
        if len({x["fe"] for h in hl for x in h}) > 1:
            for h in hl:
                for x in h:
                    tiefe[x["pc"]] += x["rand"]
    for s, hl in konf.items():
        fs = [{x["fe"] for x in h} for h in hl]
        sc = lambda k: (len(fs[k]), max(tiefe[x["pc"]] for x in hl[k]), max(x["L"] for x in hl[k]))  # noqa: E731
        keep = []
        for i, h in enumerate(hl):
            # nur gegen Gruppen aus anderen Feldern antreten; gleiches Feld → beide behalten
            rivalen = [j for j in range(len(hl)) if j != i and not fs[i] & fs[j]]
            if all(sc(i) > sc(j) or (sc(i) == sc(j) and i < j) for j in rivalen):
                keep.append(h)
            else:
                stat["verworfen_punkte"] += 1
        halts[s] = keep
    pts = []
    for s, hl in halts.items():
        for h in hl:
            # Ankunft nicht von Stückanfängen, Abfahrt nicht von Stückenden (am Feldrand oft abgeschnitten)
            ans = [x for x in h if not x["erst"] and not x.get("ist_ab")] or h
            abs_ = [x for x in h if not x["letzt"]] or h
            pts.append((s, waehle(ans, "an", tiefe, stat), waehle(abs_, "ab", tiefe, stat)))
    return pts


def waehle(xs, k, tiefe, stat):
    """Zeit k aus mehreren Beobachtungen: stimmen sie (±2,5′) überein, die früheste Ankunft bzw. späteste
    Abfahrt; sonst die Zeit, die die meisten Felder zeigen, bei Gleichstand die des Stücks, das weiter innen liegt."""
    ts = [x[k] for x in xs]
    if all(cd(t, ts[0]) <= 2.5 for t in ts):
        return min(ts, key=lambda t: (t - ts[0] + 720) % 1440) if k == "an" else max(ts, key=lambda t: (t - ts[0] + 720) % 1440)
    stat[f"widerspruch_{k}"] += 1
    best = max(xs, key=lambda x: (len({y["fe"] for y in xs if cd(y[k], x[k]) <= 2.5}), tiefe[x["pc"]], x["L"]))
    return best[k]


def km(p, q):
    kx = 111.3 * math.cos(math.radians((p[0] + q[0]) / 2))
    return math.hypot((p[1] - q[1]) * kx, (p[0] - q[0]) * 111.3)


VMAX = {"G": 110, "L": 150}   # Güterzüge fahren höchstens 100–120 km/h, Luftlinie ist kürzer als das Gleis   # km/h Luftlinie zwischen zwei Punkten; darüber ist es kein Zug, sondern zwei


def zeit_ort(pts, kat, stat):
    """Unmögliche Sprünge entfernen: die Verkettung verschränkt manchmal zwei gleichzeitige Linien derselben Nummer
    (50332, 61091: Punkte springen in 0–2′ 30–50 km hin und her). Behalten wird die längste Folge von Punkten, in der
    jeder Schritt mit höchstens VMAX zu schaffen ist; Punkte ohne Koordinaten bleiben. Bliebe weniger als die Hälfte,
    bleibt der Lauf, wie er ist (Vereina: Zeiten im RhB-Blatt zu knapp, Pischahorn–Vereina Süd 4,4 km in 1′)."""
    def dist(i, j):
        si, sj = pts[i][0], pts[j][0]
        return km(POS[si], POS[sj]) if si in POS and sj in POS else 0

    def ok(i, j):
        dt = pts[j][1] - pts[i][2]
        if dt < -2:   # Zeit läuft rückwärts (Abfahrt nach der Ankunft des nächsten): andere Lage
            return False
        d = dist(i, j)
        if d <= 2:
            return True
        return dt > 0 and d / (dt / 60) <= VMAX[kat]
    n = len(pts)
    if all(ok(i, i + 1) for i in range(n - 1)):
        return pts
    # Wert einer Folge = Punkte, je Sprung > 6 km 5 Punkte weniger (ausser Sprüngen, die viele Züge machen: Basistunnel): zweigt der Leser an einem Knoten auf die
    # Linie eines anderen Zugs ab (50581 Othmarsingen → Heitersberg statt Birr), gewinnt der Ast ohne Sprung zum
    # nächsten Stück, auch wenn der falsche mehr Punkte hat
    best, prev = [1] * n, [-1] * n
    for j in range(n):
        for i in range(j):
            w = best[i] + 1 - (5 if dist(i, j) > 6.0 and (pts[i][0], pts[j][0]) not in SPRUNG_OK else 0)
            if w > best[j] and ok(i, j):
                best[j], prev[j] = w, i
    j = max(range(n), key=lambda k: (best[k], k))
    keep = []
    while j >= 0:
        keep.append(j)
        j = prev[j]
    if len(keep) < max(2, n / 2):   # bliebe weniger als die Hälfte: eher falsche Zeiten im Blatt (Vereina) als zwei Züge
        stat["unplausibel_belassen"] += 1
        return pts
    keep.reverse()
    # Der Abzug für Sprünge soll Äste wählen, nicht Laufenden kappen: ein weggefallenes Stück ganz am Anfang oder Ende
    # kommt zurück, wenn es in sich stimmt und zeitlich anschliesst (68331 Stein-Säckingen – Frick vor Brugg AG, der
    # Bözberg ist ohne Nummer gelesen). Mindestens 2 Punkte, ≤ 60′ Lücke, im Schnitt 20 km/h bis VMAX.
    def passt(i, j):
        dt = pts[j][1] - pts[i][2]
        return ok(i, j) and 0 < dt <= 60 and dist(i, j) / (dt / 60) >= 20
    kopf = list(range(keep[0]))
    if len(kopf) >= 2 and all(ok(i, i + 1) for i in kopf[:-1]) and passt(kopf[-1], keep[0]):
        keep = kopf + keep
        stat["enden_behalten"] += 1
    fuss = list(range(keep[-1] + 1, n))
    if len(fuss) >= 2 and all(ok(i, i + 1) for i in fuss[:-1]) and passt(keep[-1], fuss[0]):
        keep += fuss
        stat["enden_behalten"] += 1
    stat["punkte_unplausibel"] += n - len(keep)
    return [pts[k] for k in keep]


# Sprünge > 6 km, die mindestens 3 verschiedene Nummern im Rohstück machen, sind echt (Basistunnel, Neubaustrecke)
_sprung = defaultdict(set)
for (_k, _z), _pcs in P.items():
    for _pc in _pcs:
        for (_a, _, _), (_b, _, _) in zip(_pc["pts"], _pc["pts"][1:]):
            if _a in POS and _b in POS and km(POS[_a], POS[_b]) > 6.0:
                _sprung[(_a, _b)].add(_z)
SPRUNG_OK = {k for k, v in _sprung.items() if len(v) >= 3}
SPRUNG_OK |= {(b, a) for a, b in SPRUNG_OK}


def anschluss(roh, stat):
    """Läufe derselben Nummer verbinden, wenn einer höchstens 3 km und 0–20′ nach dem Ende eines anderen beginnt
    (50581: Stück bis Brugg AG Süd, nächstes ab Brugg AG – verschiedene Punkte, merge() verbindet sie nicht)."""
    weiter = True
    while weiter:
        weiter = False
        for a in roh:
            for b in roh:
                if a is b or a[1] != b[1]:
                    continue
                (sa, _, ea), (sb, ab_, _) = a[2][-1], b[2][0]
                if sa not in POS or sb not in POS or km(POS[sa], POS[sb]) > 3:
                    continue
                dt = (ab_ - ea) % 1440
                if dt > 20:
                    continue
                verschieb = ea + dt - ab_
                a[0] = a[0] + b[0]
                a[2] = a[2] + [(s, an + verschieb, ab + verschieb) for s, an, ab in b[2]]
                roh.remove(b)
                stat["laeufe_verbunden"] += 1
                weiter = True
                break
            if weiter:
                break
    return roh


tr = []
for (kat, zug), pieces in P.items():
    good = [pc for pc in pieces if plausibel(kat, zug, pc["pts"])]
    verworfen[kat] += len(pieces) - len(good)
    haupt = join_clusters(cluster([pc for pc in good if not pc["variante"]]))
    var = [pc for pc in good if pc["variante"]]
    laeufe = varianten(haupt, var) if var else [(g, None) for g in haupt]
    mstat["varianten"] += sum(1 for _, v in laeufe if v)
    roh = []
    for g, nur_vp in laeufe:
        pts = merge(g, mstat)
        if len(pts) >= 2:
            roh.append([g, nur_vp, unwrap(pts)])
    if kat != "R":
        roh = anschluss(roh, mstat)
    for g, nur_vp, pts in roh:
        if kat != "R":
            pts = zeit_ort(pts, kat, mstat)   # Reisezüge: HRDF-Prüfung oben
        if len(pts) < 2:
            continue
        vps = defaultdict(int)
        # RhB-Blätter nennen keine Verkehrstage, nur «*» = eingeschränkt; der Leser setzt dafür 17 bzw. 17*.
        # Kennt ein anderes Feld desselben Laufs die Tage (68331: 135), gelten sie auch auf der RhB.
        genau = [pc for pc in g if not pc["feld"].startswith("RhB")]
        if genau and len(genau) < len(g):
            mstat["rhb_tage_uebernommen"] += 1
        for pc in genau or g:
            for v, n in pc["vps"].items():
                if not nur_vp or v.lstrip("+-") in nur_vp:
                    vps[v] += n
        # Teilstücke können verschiedene VP tragen (z. B. 15* und 57*): alle behalten, im Browser vereinigt
        base = sorted({v for v in vps if v and v[0] not in "+-"})
        vp = "|".join(base) if base else "|".join(sorted({v for v in vps if v}))
        flat = []
        for s, an, ab in pts:
            k = sidx(s)
            if k is None:
                continue
            flat += [k, round(an, 1), round(ab, 1), 1 if (kat != "R" and ab - an < 0.5) else 0]
        if len(flat) >= 8:
            tr.append([zug, kat, sorted({pc["feld"] for pc in g}), vp, flat])

# Lücken füllen: fehlt einem Güterzug in einem Feld die Linie (ohne Nummer gelesen, z. B. am Bözberg), springt er
# vom letzten Punkt davor zum ersten danach (Pratteln → Brugg AG, 38 km Luftlinie). Fahren mehr Güterzüge mit
# Zwischenpunkten von u nach v als ohne, gilt ihr häufigster Weg; die eingefügten Punkte sind Durchfahrten mit
# Merkmal 2 («ergänzt»), Zeiten nach Luftlinie verteilt. Wo alle springen (Basistunnel, Eppenberg), bleibt es.
POSI = [(s[2], s[3]) if s[2] is not None else None for s in fp["st"]] + [(x[2], x[3]) for x in st_add]
LUECKE = 6.0   # km


def kante(u, v):
    return POSI[u] is not None and POSI[v] is not None and km(POSI[u], POSI[v]) > LUECKE


laeufe_g = [[t[4][k] for k in range(0, len(t[4]), 4)] for t in tr if t[1] in "GL"]
bei = defaultdict(list)
for r, st in enumerate(laeufe_g):
    for i, x in enumerate(st):
        bei[x].append((r, i))
weg_cache = {}


def weg(u, v):
    if (u, v) in weg_cache:
        return weg_cache[(u, v)]
    springen, ueber = 0, defaultdict(int)
    for r, i in bei[u]:
        st = laeufe_g[r]
        for j in range(i + 1, min(len(st), i + 80)):
            if kante(st[j - 1], st[j]):
                if j == i + 1 and st[j] == v:
                    springen += 1
                break
            if st[j] == v:
                ueber[tuple(st[i + 1:j])] += 1
                break
    w = None
    if ueber and sum(ueber.values()) >= springen:
        w = max(ueber.items(), key=lambda x: x[1])[0]
    weg_cache[(u, v)] = w
    return w


for t in tr:
    if t[1] not in "GL":
        continue
    f, neu = t[4], []
    for k in range(0, len(f), 4):
        if k and kante(f[k - 4], f[k]):
            w = weg(f[k - 4], f[k])
            if w:
                kette = [f[k - 4], *w, f[k]]
                ds = [km(POSI[a], POSI[b]) if POSI[a] and POSI[b] else 0 for a, b in zip(kette, kette[1:])]
                L, t0, t1 = sum(ds), f[k - 4 + 2], f[k + 1]
                if L and (t1 - t0 <= 0 or L / ((t1 - t0) / 60) <= 120):
                    c = 0
                    for x, d in zip(w, ds):
                        c += d
                        tt = round(t0 + (t1 - t0) * c / L, 1)
                        neu += [x, tt, tt, 2]
                    mstat["luecken_gefuellt"] += 1
                else:
                    mstat["luecken_offen"] += 1
            else:
                mstat["luecken_offen"] += 1
        neu += f[k:k + 4]
    t[4] = neu

meta = dict(quelle=pub.get("quelle", "grafische Fahrpläne SBB"), jahr=a.jahr, pruefung="nur Laufweg" if a.nur_ort else "Laufweg und Zeiten", felder=len(pub["felder"]),
            zuege={k: sum(1 for t in tr if t[1] == k) for k in "RGL"},
            erzeugt=dt.datetime.now(dt.timezone.utc).strftime("%Y-%m-%d %H:%M UTC"),
            verworfen=dict(verworfen), ueberlappung=dict(mstat), fehlende_kuerzel=dict(sorted(fehlend.items(), key=lambda x: -x[1])[:40]))
# Bahnhöfe der Jahresdaten, auf die die Züge zeigen, mit UIC: die Seite ordnet damit die Publikation auch einem
# anderen Fahrplanjahr zu (dessen Bahnhofsliste andere Indizes hat)
nbase = len(fp["st"])
used = sorted({t[4][k] for t in tr for k in range(0, len(t[4]), 4) if t[4][k] < nbase})
st_ref = [[i, *fp["st"][i][:5]] for i in used]
with gzip.open(f"{a.out}/publikation.json.gz", "wt", encoding="utf-8", compresslevel=9) as f:
    json.dump(dict(meta=meta, st_n=nbase, st_add=st_add, st_ref=st_ref, tr=tr), f, ensure_ascii=False, separators=(",", ":"))
print(json.dumps(meta, ensure_ascii=False, indent=1))
