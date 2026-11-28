"""Weg je Zug aus der Publikation (grafische Fahrpläne SBB) als Grundgerüst für vermutete Durchfahrten.

  python tools/pub_wege.py --fahrplan web/data/fahrplan.json.gz --pub web/data/publikation.json.gz

Für jede Lücke u→v einer Fahrt (aufeinanderfolgende Punkte ohne Zwischenpunkt) wird der Zug gleicher Nummer in der
Publikation gesucht. Führt er zwischen u und v Betriebspunkte (Durchfahrten), gelten diese: Sie zeigen den Weg, den
dieser Zug im Jahresfahrplan nimmt (Born oder Aarburg-Oftringen, Oerlikon oder Flughafen). Übernommen werden nur
Punkte, die es in der HRDF gibt; was zwischen ihnen fehlt (Felder ohne Publikation), füllen die Wegtabellen aus dem
Gleisnetz (durchfahrt.py). Zeitanteile nach den publizierten Zeiten.

Mit --netz (schweiz_bahn.json.gz aus VXstone/topo-daten) wird jeder übernommene Punkt gegen das Gleisnetz geprüft:
er muss am Weg zwischen seinen Nachbarn in der Publikation liegen (auch Punkte, die es nur in der Publikation gibt,
z. B. Löchligut). Sonst ist er eine Fehllesung und fällt weg – «Zollikofen» zwischen Löchligut und Aespli bei den
IC über die Neubaustrecke: von Zollikofen gibt es keine Verbindung auf die Neubaustrecke.

Ergebnis in fahrplan.json.gz (an Ort): "dwz": [[zugnr, u, v, [Zwischenpunkte], [Anteile]], …] nur dort, wo der Weg
von dem der Wegtabellen abweicht. Die Seite nimmt «dwz» vor den Wegtabellen. Die Publikation zeigt den Regelweg; an
Tagen mit Umleitung (Bauarbeiten) kann der wirkliche Weg anders sein.
"""
import argparse
import gzip
import json
from collections import defaultdict

from durchfahrt import fernverkehr


def nr(x):
    return str(x).lstrip("0").split("+")[0]


def karte(liste):
    m = {}
    for u, v, inner, ant in liste or []:
        m[(u, v)] = (inner, ant)
        m[(v, u)] = (inner[::-1], [round(1 - a, 3) for a in ant[::-1]])
    return m


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--fahrplan", required=True)
    ap.add_argument("--pub", required=True)
    ap.add_argument("--netz", help="schweiz_bahn.json.gz aus VXstone/topo-daten (Prüfung der Punkte)")
    a = ap.parse_args()
    d = json.load(gzip.open(a.fahrplan, "rt", encoding="utf-8"))
    p = json.load(gzip.open(a.pub, "rt", encoding="utf-8"))
    S = d["st"]
    nS = len(S)
    PS = S + p.get("st_add", [])
    netz = None
    if a.netz:
        import topo_wege
        netz = topo_wege.Netz(topo_wege.lade(a.netz), "N")
    pruef, n_verworfen = {}, [0]

    def passt(pts, k):
        """Punkt pts[k] ist mit seinen Nachbarn in der Publikation (mit Koordinaten) im Gleisnetz verträglich:
        er liegt am Weg zwischen ihnen, und der Weg vom und zum Punkt ist im Gleisnetz nicht viel langsamer
        als in der Publikation (Zollikofen 22:42 → Aespli 22:44 geht nur über die Neubaustrecke, nicht ab Zollikofen)."""
        if netz is None:
            return True
        i0 = next((i for i in range(k - 1, -1, -1) if PS[pts[i][0]][2] is not None), None)
        i1 = next((i for i in range(k + 1, len(pts)) if PS[pts[i][0]][2] is not None), None)
        if i0 is None or i1 is None:
            return True
        g = lambda s: (PS[s][2], PS[s][3])
        key = (pts[i0][0], pts[k][0], pts[i1][0])
        if key not in pruef:
            ok = topo_wege.am_weg(netz, g(key[0]), g(key[2]), g(key[1])) is not False
            pruef[key] = ok
        ok = pruef[key]
        for i, j in ((i0, k), (k, i1)):
            ta, tb = pts[i][1], pts[j][1]
            if not ok or ta is None or tb is None:
                continue
            if tb < ta - 0.05:   # Zeit läuft rückwärts: Fehllesung
                ok = False
                continue
            kz = ("z", pts[i][0], pts[j][0])
            if kz not in pruef:
                pruef[kz] = topo_wege.zeit(netz, g(pts[i][0]), g(pts[j][0]))
            tz = pruef[kz]
            if tz is not None and tz > (tb - ta) * 1.5 + 0.8:
                ok = False
        if not ok:
            n_verworfen[0] += 1
        return ok

    echt = lambda s: s < nS and S[s][2] is not None and str(S[s][0])[:2] == "85"
    DW = {"N": karte(d.get("dw")), "S": karte(d.get("dws")), "X": karte(d.get("dwx")), "F": karte(d.get("dwf"))}
    schmal = set(d.get("schmal", []))

    def tab(i, cat, k):
        if i in schmal:
            return DW["S"].get(k) or DW["F"].get(k)
        if fernverkehr(cat):
            return DW["X"].get(k) or DW["N"].get(k) or DW["F"].get(k)
        return DW["N"].get(k) or DW["F"].get(k)

    # Publikation: je Zugnummer die Reisezug-Läufe als Punktfolge mit Zeit
    pub = defaultdict(list)
    for z in p["tr"]:
        if z[1] != "R":
            continue
        f = z[4]
        pts = []
        for i in range(0, len(f), 4):
            t = f[i + 2] if f[i + 2] is not None else f[i + 1]
            pts.append((f[i], t))
        pub[nr(z[0])].append(pts)

    out, gesehen, n_luecken, n_pub = [], set(), 0, 0
    for i, t in enumerate(d["tr"]):
        zn = nr(t[0])
        laeufe = pub.get(zn)
        if not laeufe:
            continue
        f = t[5]
        for j in range(0, len(f) - 4, 4):
            u, v = f[j], f[j + 4]
            if u == v or (zn, u, v) in gesehen:
                continue
            gesehen.add((zn, u, v))
            n_luecken += 1
            treffer = None
            for pts in laeufe:
                st = [s for s, _ in pts]
                if u in st and v in st:
                    iu, iv = st.index(u), st.index(v)
                    if iu < iv - 1:
                        treffer, k0, lauf = pts[iu:iv + 1], iu, pts
                        break
            if not treffer:
                continue
            tu, tv = treffer[0][1], treffer[-1][1]
            mitte = [(s, tt, passt(lauf, k)) for k, (s, tt) in enumerate(treffer[1:-1], k0 + 1)
                     if echt(s) and s not in (u, v)]
            if not all(ok for _, _, ok in mitte):   # ein Punkt passt nicht zum Gleisnetz: ganze Lücke den Wegtabellen lassen
                continue
            mitte = [(s, tt) for s, tt, _ in mitte]
            if not mitte:
                continue
            # Anteile nach publizierter Zeit (sonst gleichmässig)
            n = len(mitte)
            if tu is not None and tv is not None and tv > tu and all(tt is not None and tu <= tt <= tv for _, tt in mitte):
                kette = [(u, 0.0)] + [(s, (tt - tu) / (tv - tu)) for s, tt in mitte] + [(v, 1.0)]
            else:
                kette = [(u, 0.0)] + [(s, (k + 1) / (n + 1)) for k, (s, _) in enumerate(mitte)] + [(v, 1.0)]
            # Lücken zwischen den publizierten Punkten aus den Wegtabellen füllen
            inner, ant = [], []
            for (x, ax), (y, ay) in zip(kette, kette[1:]):
                w = tab(i, t[2], (x, y))
                if w and w[0] and not (set(w[0]) & {s for s, _ in kette}) and not (set(w[0]) & set(inner)):
                    for s, aa in zip(w[0], w[1]):
                        inner.append(s)
                        ant.append(round(ax + (ay - ax) * aa, 3))
                if y != v:
                    inner.append(y)
                    ant.append(round(ay, 3))
            if len(set(inner)) != len(inner):
                continue
            alt = tab(i, t[2], (u, v))
            if alt and alt[0] == inner:
                continue
            out.append([zn, u, v, inner, ant])
            n_pub += 1
    d["dwz"] = out
    with gzip.open(a.fahrplan, "wt", encoding="utf-8", compresslevel=9) as fh:
        json.dump(d, fh, ensure_ascii=False, separators=(",", ":"))
    print(json.dumps({"luecken_mit_zug_in_publikation": n_luecken, "weg_aus_publikation": n_pub,
                      "punkte_verworfen_gleisnetz": n_verworfen[0]}))


if __name__ == "__main__":
    main()
