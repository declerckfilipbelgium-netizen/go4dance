"""Maakt de .ics-agendabestanden uit het data-blok in index.html.

Gebruik:  python3 -I build_ics.py index.html
Schrijft ics/<groep>.ics en ics/alles.ics, alleen met data vanaf vandaag.
"""
import datetime as dt
import json
import pathlib
import re
import sys

PAGE = pathlib.Path(sys.argv[1] if len(sys.argv) > 1 else "index.html")
OUT = PAGE.parent / "ics"
LOCATIE = "Zaal Plazarama, Overwinningsstraat 133, 2830 Willebroek"
LINK = "https://declerckfilipbelgium-netizen.github.io/go4dance/"
TZ = """BEGIN:VTIMEZONE
TZID:Europe/Brussels
BEGIN:DAYLIGHT
TZOFFSETFROM:+0100
TZOFFSETTO:+0200
TZNAME:CEST
DTSTART:19700329T020000
RRULE:FREQ=YEARLY;BYMONTH=3;BYDAY=-1SU
END:DAYLIGHT
BEGIN:STANDARD
TZOFFSETFROM:+0200
TZOFFSETTO:+0100
TZNAME:CET
DTSTART:19701025T030000
RRULE:FREQ=YEARLY;BYMONTH=10;BYDAY=-1SU
END:STANDARD
END:VTIMEZONE""".split("\n")

html = PAGE.read_text(encoding="utf-8")
m = re.search(r'<script type="application/json" id="data">(.*?)</script>', html, re.S)
data = json.loads(m.group(1))
G, LESSEN, W = data["groepen"], data["lessen"], data["wijzigingen"]
today = dt.date.today().isoformat()
stamp = dt.datetime.now(dt.timezone.utc).strftime("%Y%m%dT%H%M%SZ")


def esc(t):
    return t.replace("\\", "\\\\").replace(";", "\\;").replace(",", "\\,").replace("\n", "\\n")


def fold(line):
    b = line.encode("utf-8")
    out = []
    while len(b) > 75:
        cut = 75 if not out else 74
        while (b[cut] & 0xC0) == 0x80:  # niet midden in een UTF-8-teken knippen
            cut -= 1
        out.append(b[:cut].decode())
        b = b[cut:]
    out.append(b.decode())
    return "\r\n ".join(out)


def stamp_local(d, hhmm):
    h, mi = map(int, hhmm.split(":"))
    day = dt.date.fromisoformat(d)
    if h == 24:
        day, h = day + dt.timedelta(days=1), 0
    return f"{day:%Y%m%d}T{h:02d}{mi:02d}00"


# lessen omzetten naar events
events = []
for r in LESSEN:
    d, g, *rest = r
    les = next((x for x in rest if isinstance(x, int)), None)
    opt = next((x for x in rest if isinstance(x, dict)), {})
    events.append({"d": d, "g": g, "les": les, "van": opt.get("van", G[g].get("van")),
                   "tot": opt.get("tot", G[g].get("tot")), "uid_d": d})
for w in W:
    e = next((e for e in events if e["d"] == w["d"] and e["g"] == w["g"]), None)
    if not e:
        continue
    e["note"] = w.get("note")
    if w["st"] == "afgelast":
        e["afgelast"] = True
    elif w["st"] == "verplaatst":
        e["van_datum"] = e["d"]
        e["d"] = w["naar"]
        if w.get("van"):
            e["van"] = w["van"]
            e["tot"] = w.get("tot", e["tot"])
events = [e for e in events if e["d"] >= today]
events.sort(key=lambda e: (e["d"], list(G).index(e["g"])))


def vevent(e):
    g = G[e["g"]]
    titel = f"GO4DANCE {g['n']}" + (f" – les {e['les']}" if e["les"] else "")
    if e.get("afgelast"):
        titel = "AFGELAST: " + titel
    elif e.get("van_datum"):
        titel += " (verplaatst)"
    info = []
    if e.get("van_datum"):
        info.append(f"Verplaatst van {e['van_datum']}.")
    if e.get("note"):
        info.append(e["note"])
    if not e["van"]:
        info.append("Uur volgt nog.")
    info.append(f"Actuele kalender: {LINK}")
    lines = ["BEGIN:VEVENT", f"UID:{e['uid_d']}-{e['g']}@go4dance-kalender", f"DTSTAMP:{stamp}"]
    if e["van"]:
        lines += [f"DTSTART;TZID=Europe/Brussels:{stamp_local(e['d'], e['van'])}",
                  f"DTEND;TZID=Europe/Brussels:{stamp_local(e['d'], e['tot'])}"]
    else:
        day = dt.date.fromisoformat(e["d"])
        lines += [f"DTSTART;VALUE=DATE:{day:%Y%m%d}",
                  f"DTEND;VALUE=DATE:{day + dt.timedelta(days=1):%Y%m%d}", "TRANSP:TRANSPARENT"]
    lines += [f"SUMMARY:{esc(titel)}", f"LOCATION:{esc(LOCATIE)}",
              f"DESCRIPTION:{esc(' '.join(info))}",
              "STATUS:CANCELLED" if e.get("afgelast") else "STATUS:CONFIRMED", "END:VEVENT"]
    return lines


def write(name, calname, evs):
    lines = ["BEGIN:VCALENDAR", "VERSION:2.0", "PRODID:-//GO4DANCE//Lessenkalender//NL",
             "CALSCALE:GREGORIAN", "METHOD:PUBLISH", f"X-WR-CALNAME:{esc(calname)}",
             "X-WR-TIMEZONE:Europe/Brussels", "REFRESH-INTERVAL;VALUE=DURATION:PT12H",
             "X-PUBLISHED-TTL:PT12H", *TZ]
    for e in evs:
        lines += vevent(e)
    lines.append("END:VCALENDAR")
    (OUT / name).write_text("\r\n".join(fold(l) for l in lines) + "\r\n", encoding="utf-8")
    return len(evs)


OUT.mkdir(exist_ok=True)
iedereen = {k for k, g in G.items() if g.get("iedereen")}
for k, g in G.items():
    if k in iedereen:
        continue
    n = write(f"{k}.ics", f"GO4DANCE {g['s']}", [e for e in events if e["g"] in ({k} | iedereen)])
    print(f"{k}.ics: {n} items")
print(f"alles.ics: {write('alles.ics', 'GO4DANCE alle lessen', events)} items")
