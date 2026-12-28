import urllib.request, urllib.parse, zipfile, io, json, re, datetime as dt, concurrent.futures as cf

BASE = "http://data.gdeltproject.org/gdeltv2/"
KIND = {"18": "اعتداء أو هجوم", "19": "اشتباك مسلّح", "20": "عنف جماعي"}

WAR = re.compile(r"(?<![a-z])(air ?strikes?|air ?raids?|military strikes?|precision strikes?|strikes? (on|against)|(russian|israeli|us) strikes?|"
                 r"missiles?|rockets?|drones?|uav|shelling|shelled|artillery|bombards?|bombing|bombs|war|warplanes?|fighter jets?|warships?|navy|naval|"
                 r"troops?|army|military|militants?|rebels?|insurgents?|jihadists?|militia|gunmen|offensive|front ?line|incursion|invasion|"
                 r"ceasefire|hezbollah|hamas|houthis?|rsf|isis|al shabaab|boko haram)(?![a-z])")
ARMED = {"MIL", "REB", "INS", "SEP", "UAF"}

def relevant(c):
    slug = urllib.parse.unquote(urllib.parse.urlparse(c[60]).path).lower()
    slug = re.sub(r"[-_/+.]+", " ", slug)
    if WAR.search(slug):
        return True
    types = {c[12], c[13], c[22], c[23]}
    if types & (ARMED - {"MIL"}):
        return True
    return "MIL" in types and c[7] and c[17] and c[7] != c[17]

def get(url):
    return urllib.request.urlopen(url, timeout=40).read()

def rows(url):
    try:
        z = zipfile.ZipFile(io.BytesIO(get(url)))
        return z.read(z.namelist()[0]).decode("utf-8", "replace").splitlines()
    except Exception as e:
        print("skip", url, e)
        return []

def parse(lines, seen, hours=None, end=None):
    for line in lines:
        c = line.split("\t")
        if len(c) < 61 or c[25] != "1" or c[28] not in KIND:
            continue
        if c[51] in ("", "0", "1") or not c[56] or not c[57] or not c[60].startswith("http"):
            continue
        if int(c[31] or 0) < 3 or not relevant(c):
            continue
        try:
            lat, lon = round(float(c[56]), 2), round(float(c[57]), 2)
        except ValueError:
            continue
        if hours is not None:
            age = int((end - dt.datetime.strptime(c[59], "%Y%m%d%H%M%S")).total_seconds() // 3600)
            if 0 <= age < 24:
                hours.setdefault(c[53], [0] * 24)[23 - age] += 1
        key = (lat, lon, c[28])
        e = seen.setdefault(key, {"lat": lat, "lon": lon, "k": c[28], "kind": KIND[c[28]],
                                  "place": c[52], "cc": c[53], "n": 0, "m": 0, "t": "", "url": ""})
        e["n"] += 1
        e["m"] += int(c[31])
        if c[59] >= e["t"]:
            e["t"], e["url"] = c[59], c[60]

def app_version():
    try:
        t = open("index.html", encoding="utf-8").read()
        return {"ver": re.search(r'const VER="(\d+)"', t).group(1), "note": re.search(r'const NOTE="([^"]*)"', t).group(1)}
    except (OSError, AttributeError):
        return {}

def main():
    last = get(BASE + "lastupdate.txt").decode().split()[2]
    end = dt.datetime.strptime(last.rsplit("/", 1)[1][:14], "%Y%m%d%H%M%S")
    urls = [BASE + (end - dt.timedelta(minutes=15 * i)).strftime("%Y%m%d%H%M%S") + ".export.CSV.zip" for i in range(96)]
    seen = {}
    with cf.ThreadPoolExecutor(8) as ex:
        results = list(ex.map(rows, urls))
    if sum(1 for r in results if r) < 48:
        raise SystemExit("too many missing files")
    hours = {}
    for r in results:
        parse(r, seen, hours, end)
    events = sorted(seen.values(), key=lambda e: e["t"], reverse=True)
    json.dump({"updated": end.strftime("%Y%m%d%H%M%S"), "events": events, "hours": hours, **app_version()},
              open("data.json", "w", encoding="utf-8"), ensure_ascii=False, separators=(",", ":"))
    print(len(events), "places")

if __name__ == "__main__":
    main()
