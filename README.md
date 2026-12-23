# fahrplan-verstehen

**Eine Bahnstrecke schnell verstehen:** zwei Bahnhöfe (optional «über») und ein Datum wählen,
dann zeigt die Seite für diesen Tag:

- **Bildfahrplan** (Weg-Zeit-Diagramm): Strecke waagrecht nach km, Zeit nach unten, jeder Zug eine Linie.
  Weiterfahrt auf anderen Strecken kurz verlängert und punktiert, vermutete Wenden mit ↺,
  Züge, die die Strecke nur in einem Bahnhof berühren, als Stummel.
- **Knotenlupe**: einen Halt antippen → alle Züge am Bahnhof ±40 min mit Aufenthalt und Anschlüssen.
- **Kursbuch** beider Richtungen (an/ab, „|“ Durchfahrt, Striche für Beginn/Ende, ↑/↓ andere Strecke).
- **Kreuzungen** auf eingleisigen Abschnitten mit Puffer je Richtung.
- **Anschlüsse** an einem wählbaren Bahnhof.
- **Publikation / Vergleich**: Umschalter neben dem Datum. «Publikation» zeigt den publizierten Fahrplan aus den
  grafischen Fahrplänen der SBB (mit **Güterzügen** und Lok-/Leerfahrten) für einen Wochentag: «wie Datum»
  (Feiertag = So), Mo … So oder «Werktag typisch» (Züge, die Di, Mi und Do verkehren). Züge mit Verkehrsperiode «*»
  (nur zeitweise) lassen sich normal, abgesetzt (blass, im Kursbuch mit *) oder gar nicht zeigen.
  URL: `wtag=1…7|wt`, `zw=normal|aus` (Standard abgesetzt); gilt auch für den Zuglauf `?zug=<nr>&wtag=…`,
  mit dem die Güterzug-Tabelle verlinkt (erster Verkehrstag des Zugs). «Vergleich» legt den Tagesfahrplan (HRDF) über die Publikation: wie publiziert, abweichend (> 3′),
  publiziert aber heute nicht, heute zusätzlich – mit Liste.

- **Güterverkehr-Netz** (Knopf neben «Zuglauf zeigen»): alle Güterzüge der Publikation auf der Karte. Linienbreite =
  Güterzüge (Zugnummern) an dem bei «Publikation für» gewählten Tag oder Ø Mo–So, Farbe = häufigste Achse (Gotthard,
  Lötschberg, Simplon, Luino/Chiasso, ohne Alpenachse, RhB, MGB, Autoverlad Vereina – ein-/ausblendbar), zeitweise (*)
  blass oder ausgeblendet wie oben. Abschnitt antippen → Liste der Züge (Zuglauf) und **Bildfahrplan um den Abschnitt**:
  die Strecke wird nach beiden Seiten auf dem Laufweg der Güterzüge verlängert (solange ≥ die Hälfte gleich weiterfährt,
  bis ~30 km je Seite) und als feste Strecke gezeigt, auch über reine Güterstrecken ohne Reisezüge.
  URL: `gv=1`, `gvab=<uicA>-<uicB>`, `gvachse=…` (nur wenn nicht Standard), `gvw=1` (Ø Woche); feste Strecke `pfad=<uic>,<uic>,…`.
  Abschnitte wie `gueterabschnitte.csv` (Gegenprobe: alle Verkehrsperioden zusammen ergeben genau die Zahlen der CSV);
  die CSV hat keinen Wochentag, deshalb rechnet die Seite aus `publikation.json.gz` und nimmt die Achse aus `gueterzuege.json`.

- **Bahnhof eingeben:** Name, Kürzel (BN, STS) oder UIC; Punkte, Bindestriche, Akzente und Gross/klein zählen nicht
  («St Gallen Haggen», «Zuerich HB»). Das Dropdown zeigt dazu die Schreibweise ohne Punkte/Akzente.
- **Strecke ohne durchgehenden Reisezug** (z. B. Stein-Säckingen – Koblenz – Eglisau, Laufenburg–Koblenz nur Güterverkehr):
  Die Seite nimmt den kürzesten Weg im Netz aus Fahrplan und Publikation (alle Abschnitte, auf denen ein Zug fährt,
  kurze Abschnitte bevorzugt) als feste Strecke und zeigt die Publikation mit den Güterzügen. URL: `pfad=…&netz=1`.

Seite: GitHub Pages dieses Repos. Alles läuft im Browser, ohne Server.

Übergabe für die Weiterarbeit (Arbeitsweise, Datenkette, Fallstricke, offene Schritte):
[UEBERGABE.md in VXstone/NGE-fahrplan](https://github.com/VXstone/NGE-fahrplan/blob/main/UEBERGABE.md).

## Daten

Der Workflow `Daten und Seite` (mittwochs und samstags, auf Knopfdruck und bei jedem Push auf `main`)

1. holt mit [VXstone/NGE-fahrplan](https://github.com/VXstone/NGE-fahrplan) die HRDF von
   [opentransportdata.swiss](https://opentransportdata.swiss) und schneidet alle Bahnfahrten des Fahrplanjahres heraus,
2. baut mit `tools/build_data.py` die kompakte Jahresdatei `web/data/fahrplan.json.gz` (mit Verkehrstagen),
3. legt sie zusätzlich ins Release `daten` und veröffentlicht `web/` auf GitHub Pages.

### Publikation `publikation.json.gz`

`tools/build_pub.py` nimmt die aus den grafischen Fahrplänen ausgelesenen Züge
(Release `grafapla-<Jahr>` von VXstone/NGE-fahrplan, Datei `grafapla_<Jahr>_zuege.json.gz`),
verbindet die Stücke je Zugnummer über die Fahrplanfelder und verwirft Reisezug-Stücke, deren Nummer
laut HRDF anderswo fährt (Fehllesungen). Wo sich Felder überlappen, wird jeder Betriebspunkt nur einmal
übernommen: gleiche Zeiten zusammengelegt, Ankunft (Stückende) + Abfahrt (Stückanfang) zu einem Halt,
bei Widerspruch gilt die Zeit, die die meisten Felder zeigen, sonst die des Stücks, das weiter innen liegt
(`meta.ueberlappung` zählt das). Güter- und Lok/Leerzüge werden zusätzlich plausibilisiert: ein Halt über 90′ am
Ende eines Stücks wird auf die Zeit gekürzt, die zum Nachbarpunkt passt (der Leser hängt dort oft einen fremden
senkrechten Strich an); Stücke derselben Nummer, die ≤ 3 km und ≤ 20′ auseinander enden und beginnen, werden verbunden; unmögliche Sprünge
(Güterzüge > 110 km/h Luftlinie, Zeit rückwärts) fallen weg, solange mindestens die Hälfte des Laufs bleibt – zwischen
zwei Ästen gewinnt der ohne Sprung > 6 km, ausser die Sprünge machen viele Züge (Basistunnel);
ein so weggefallenes Stück am Anfang oder Ende des Laufs kommt zurück, wenn es zeitlich anschliesst (≤ 60′, ≥ 20 km/h);
fehlt einem Zug in einem Feld die Linie, wird die Lücke mit dem häufigsten Weg der anderen Güterzüge gefüllt
(Durchfahrt mit Merkmal 2 = «ergänzt»), wo nicht alle springen (Basistunnel bleiben). Reisezüge bleiben unverändert. Format: `{meta, st_add, tr: [[zugnr, kat R|G|L, felder, vp, [station, an, ab, durchfahrt, …]]]}`;
`st_add` wird an `st` angehängt. Verkehrsperioden nach der Zeichenerklärung der SBB (`15` = Mo–Fr, `269` = Werktage Di–Sa,
`+` = Folgetag, `*` = zeitweise); eidg. Feiertage zählen als Sonntag. Die RhB-Blätter nennen keine Tage (nur «*»): deren `17`/`17*`
zählt nicht, wenn ein anderes Feld desselben Laufs die Tage kennt (68331: Mo, Mi, Fr).

### Güterzug-Liste `gueterzuege.json` / `.csv` / `.xlsx`

`tools/gz_list.py` macht aus der Publikation eine Liste aller Güterzüge (G 4xxxx–6xxxx, RhB G) mit
Verkehrstagen Mo–So, Musterklasse (täglich, werktags, Wochenende, teilweise, einzelne Tage), Alpenachse,
Von/Ab/Nach/An, Hauptknoten und Fahrplanfeldern: Teilstücke einer Nummer verkettet, Varianten ±10′ zusammengefasst.
Die Spalten entsprechen dem Blatt «Güterzüge» der Güterzug-Tabelle; die Regeln stehen im Kopf des Skripts.
Der Workflow legt die drei Dateien ins Release `daten`. Lokal:
`python tools/gz_list.py --pub web/data/publikation.json.gz --fahrplan web/data/fahrplan.json.gz --nge ../NGE-fahrplan --out web/data`

### Güterzüge als Netzgrafik `gueter_nge.zip`

Der Workflow ruft `python -m nge_fahrplan gueter` aus [VXstone/NGE-fahrplan](https://github.com/VXstone/NGE-fahrplan)
auf (Regeln dort im README, Abschnitt «Güterzüge als Netzgrafik»): je **Mo, Di–Fr, Sa, So** eine Datei für den
Netzgrafik-Editor mit den Systemtrassen der Güterzüge (Farbe = Achse, zeitweise (*) getrennt), dazu `…_alle.json`
mit allen Lagen, `…_linien.json` (Zugnummern je Trasse).
Im Release `daten`: `gueter_nge.zip` mit allem und die vier Tagesdateien.
In NGE: Datei über «Netzgrafik importieren» laden.

### Gleiszahlen `gleise.json`, Prüfliste `gueterabschnitte.csv`

`tools/build_gleise.py` übernimmt die Gleiszahl je Abschnitt aus [VXstone/topo-daten](https://github.com/VXstone/topo-daten)
(nur lesen; Regionstopologien `<region>_region_topologie.json` aus `spurplan/werkstatt/` und dem Ast `ergebnisse`).
Betriebspunkte der Topologie werden über den Namen, sonst über die Lage (≤ 300 m nach Einpassung) den Stationen
zugeordnet; je Stationspaar `ab["uicA-uicB"] = [min, max, Länge m, Region]`. Die Seite nimmt diese Zahl vor der
Schätzung (teilweise eingleisig ⇒ eingleisig). Abschnitte ausserhalb der Regionen bleiben geschätzt.
`gueterabschnitte.csv`: alle von Güterzügen befahrenen Abschnitte der Publikation mit Fahrten und ob topo-daten sie
kennt – Prüfliste für topo-daten (fehlende Verbindungen, reine Güterabschnitte), hier keine Eingabe. Lokal:
`python tools/build_gleise.py --topo <ordner> --fahrplan web/data/fahrplan.json.gz --pub web/data/publikation.json.gz --out web/data`

### Datenformat `fahrplan.json.gz`

```
{ "meta": {start, end, offset, hrdf, erzeugt, lauf},
  "st": [[uic, name, lat, lon, kürzel], …],
  "bf": {bitfeldnummer: hex, …},                 // Verkehrstage; Bit i = Tag (i - offset) ab start
  "tr": [[fnr, verwaltung, gattung, linie, bitfeld, [station, an, ab, durchfahrt, …]], …],
  "dwz": [[zugnr, u, v, [zwischenpunkte], [zeitanteile]], …],   // Weg aus der Publikation (tools/pub_wege.py)
  "dw"/"dws"/"dwx"/"dwf": [[u, v, [zwischenpunkte], [zeitanteile 0..1]], …],   // vermutete Durchfahrten (tools/durchfahrt.py)
  "schmal": [fahrtindex, …], "nur_schmal"/"nur_normal": [station, …] }
```

Zeiten in Minuten ab Mitternacht (Folgetag > 1440), Station als Index in `st`.

## Was geschätzt ist

- **Kilometer**: Luftlinie zwischen aufeinanderfolgenden Halte- und Durchfahrtspunkten (geplant: Gleisgeometrie aus VXstone/topo-daten).
- **Ein-/Zweigleisigkeit**: aus topo-daten, wo eine Regionstopologie besteht (Band dunkel); sonst aus dem Fahrplan geschätzt (Begegnung auf der Strecke ⇒ zweigleisig, nur Kreuzungen in Bahnhöfen ⇒ vermutlich eingleisig; Band grau); im Band über dem Diagramm von Hand änderbar.
- **Durchfahrtszeiten** ohne Angabe linear nach km.
- **Weg von Zügen ohne Zwischenpunkte**: Die HRDF führt viele Schnellzüge nur mit ihren Halten (IC Bern–Thun ohne Münsingen).
  `tools/durchfahrt.py` sucht für jedes Punktpaar den schnellsten Weg im Gleisnetz von [VXstone/topo-daten](https://github.com/VXstone/topo-daten)
  (OSM-Extrakt `schweiz_bahn.json.gz`, Gewicht Länge/maxspeed, Normal- und Schmalspur getrennt, `tools/topo_wege.py`) und nimmt die
  Betriebspunkte am Weg als Durchfahrt: sicher bis 35 m vom Weg, bis 120 m nur mit Fahrplanverbindung zum Nachbarpunkt
  (Frutigen am Basistunnel ja, Roggwil-Wynau neben der Neubaustrecke nein); virtuelle Punkte (Bahn-2000-Strecke, Basistunnel) nicht.
  Paare ausserhalb des Netzes (Ausland) über den Fahrplangraph (schnellster Weg über Abschnitte mit Zwischenpunkten).
  Die Tabellen `dw` (Normalspur), `dws` (Schmalspur), `dwf` (Fahrplangraph) liegen in `fahrplan.json.gz`, dazu `schmal` (Fahrten)
  und `nur_schmal`/`nur_normal` (Betriebspunkte); die Seite fügt die Punkte beim Laden ein (im Zugfeld mit ~).
  Ein im Netz geprüfter Abschnitt ohne Zwischenpunkt heisst: der Zug fährt an keinem anderen Bahnhof vorbei – er wird nicht auf eine
  Strecke gelegt, die dazwischen Bahnhöfe desselben Netzes hat (Rothrist–Olten durch den Born, nicht über Aarburg-Oftringen).
  Spurweite je Fahrt nach den Abschnitten, die nur in einem Netz liegen (AsM Langenthal–St. Urban neben der Neubaustrecke),
  Betriebspunkte gehören zu den Netzen der Fahrten, die sie führen.
  Fernverkehr (IC, IR, EC, ICE …, Tabelle `dwx`): Bahnhöfe, die keine 10 Fernverkehrsfahrten führen, kosten 4 Minuten Zuschlag –
  ein IC ohne Halt Zürich HB–Winterthur fährt über Oerlikon–Wallisellen, nicht über Stadelhofen–Stettbach.
  Vorrang hat der Weg des Zuges gleicher Nummer in der Publikation (`tools/pub_wege.py`, Tabelle `dwz`): die publizierten
  Durchfahrten, soweit es die Punkte in der HRDF gibt, Lücken dazwischen aus dem Gleisnetz. Das ist der Regelweg; an Tagen
  mit Umleitung (Bauarbeiten) kann der Zug anders fahren.
  Grenzen: wo zwei Wege ähnlich schnell sind und der Zug nicht in der Publikation steht, entscheidet maxspeed aus OSM; Betriebspunkte, an denen ein
  parallel geführtes Gleis eines anderen Netzes vorbeiführt, können fälschlich als Durchfahrt erscheinen.
- **Strecke**: Folgen mit Zickzack (S1 früh Bern–Wankdorf–Zollikofen–Ostermundigen) werden nicht zur Basis der Strecke, sondern als «über …» angeboten.
- **Durchbindungen** nach gleicher Zugnummer; **Wenden** (↺) sind Vermutungen (gleiche Linie, 3–45′).

## Lokal ausprobieren

```
curl -L -o web/data/fahrplan.json.gz https://github.com/VXstone/fahrplan-verstehen/releases/download/daten/fahrplan.json.gz
cd web && python3 -m http.server
```

## Lizenzen

Code: MIT. Fahrplandaten: opentransportdata.swiss (Nutzungsbedingungen der Plattform).
Publikation/Güterzüge: aus den grafischen Fahrplänen, veröffentlicht von der Systemaufgabe Kundeninformation (SKI)
auf [oev-info.ch](https://www.oev-info.ch/de/fahrplan-aktuell/grafische-fahrplaene), erstellt von SBB Infrastruktur
(Fahrplan & Netzdesign) bzw. den jeweiligen Bahnen. **Die Lizenz bzw. die Nutzungsbedingungen für die Weiterverwendung sind
ungeklärt**; die Daten sind automatisch ausgelesen und ohne Gewähr.
Gleiszahlen: VXstone/topo-daten, Daten © OpenStreetMap-Mitwirkende, ODbL.
