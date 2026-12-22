"""Proje klasörlerini tarar, çıktı sayılarını ve başlangıçtan bugüne günlük geçmişi hesaplar,
docs/data.json dosyasını yazar.

Yalnızca okuma yapar; kaynak proje klasörlerine yazmaz.
Geçmiş, bugün diskte bulunan çıktıların ilk oluşma tarihlerinden yeniden kurulur
(dosya: oluşturma/değiştirme tarihinin erken olanı; log işi: t_end). Silinmiş dosyalar geçmişte görünmez.
Kullanım: python collect.py
"""
import fnmatch
import glob
import json
import os
import re
import sys
from datetime import date, datetime, timedelta

HERE = os.path.dirname(os.path.abspath(__file__))
CONFIG = os.path.join(HERE, "config.json")
DATA = os.path.join(HERE, "docs", "data.json")
ALWAYS_EXCLUDE = ["OldVersions", ".git", "__pycache__"]


def _match(name, patterns):
    n = name.lower()
    return any(fnmatch.fnmatch(n, p.lower()) for p in patterns)


def file_dates(base, patterns, exclude):
    """Eşleşen her dosya için (ilk oluşma tarihi, son işlenme zamanı, ad) döndürür."""
    if not os.path.isdir(base):
        return None
    skip = ALWAYS_EXCLUDE + list(exclude or [])
    out = []
    for dirpath, dirnames, filenames in os.walk(base):
        dirnames[:] = [d for d in dirnames if not _match(d, skip)]
        for f in filenames:
            if _match(f, patterns) and not _match(f, skip):
                st = os.stat(os.path.join(dirpath, f))
                out.append((date.fromtimestamp(min(st.st_mtime, st.st_ctime)),
                            datetime.fromtimestamp(st.st_mtime), f))
    return out


def job_dates(base, patterns, field, value):
    """Log JSON'larında field == value olan benzersiz işler: (ilk bitiş tarihi, son bitiş zamanı, ad)."""
    if not os.path.isdir(base):
        return None
    first, last = {}, {}
    for f in os.listdir(base):
        if not _match(f, patterns):
            continue
        path = os.path.join(base, f)
        try:
            with open(path, encoding="utf-8") as fh:
                d = json.load(fh)
        except Exception:
            continue
        if not isinstance(d, dict):
            continue
        for k, v in d.items():
            if isinstance(v, dict) and v.get(field) == value:
                key = k.split(":", 1)[-1]
                try:
                    ts = datetime.strptime(v.get("t_end", ""), "%Y-%m-%d %H:%M:%S")
                except ValueError:
                    ts = datetime.fromtimestamp(os.path.getmtime(path))
                if key not in first or ts.date() < first[key]:
                    first[key] = ts.date()
                if key not in last or ts > last[key]:
                    last[key] = ts
    return [(first[k], last[k], k) for k in first]


def list_dates(base, c):
    """Durum dosyasındaki (c["file"]) c["key"] listesinin parçaları: (tarih, zaman, ad).
    Tarih, c["parts"] klasöründeki aynı adlı parçanın son kayıt tarihidir; parça yoksa durum dosyasınınki.
    Dosya bozuksa hata yükselir: eksik sayı yayınlanmaz, sonraki çalıştırma yeniden dener."""
    path = os.path.join(base, c["file"])
    if not os.path.isfile(path):
        return None

    def norm(s):  # dosya adında kullanılamayan karakterler (" / gibi) farklı yazılır
        return re.sub(r"[\W_]+", "", s.lower())

    saved = {}
    for _, ts, f in file_dates(os.path.join(base, c["parts"]), ["*.ipt"], c.get("exclude")) or []:
        k = norm(os.path.splitext(f)[0])
        saved[k] = max(ts, saved.get(k, ts))
    with open(path, encoding="utf-8-sig") as fh:
        names = {i["ad"] for i in json.load(fh)[c["key"]]}
    fallback = datetime.fromtimestamp(os.path.getmtime(path))
    out = []
    for n in names:
        ts = saved.get(norm(n), fallback)
        out.append((ts.date(), ts, n))
    return out


def run_counter(root, sub, c):
    """Sayaç kaynağını okur; "also" altındaki ek kaynakları aynı ada göre tekilleştirip ekler."""
    res = _run_source(root, sub, c)
    for extra in c.get("also", []):
        more = _run_source(root, sub, extra)
        if more is not None:
            have = {n for _, _, n in res or []}
            res = (res or []) + [m for m in more if m[2] not in have]
    return res


def _run_source(root, sub, c):
    rel = c["path"].replace("{sub}", sub or "")
    base = os.path.normpath(os.path.join(root, rel))
    if c["type"] == "json_list":
        return list_dates(base, c)
    if c["type"] == "files":
        return file_dates(base, c["patterns"], c.get("exclude"))
    if c["type"] == "json_jobs":
        return job_dates(base, c["patterns"], c["field"], c["value"])
    raise ValueError("Bilinmeyen sayaç türü: " + c["type"])


def read_status(st):
    """Claude Code sohbet kayıtlarından projenin en güncel durum mesajlarını okur
    (Claude'un min_chars ve üzeri uzunluktaki son metin mesajları; oturum başlığıyla).

    st: {"transcripts": "<~/.claude/projects altındaki klasör>", "include_any": [...],
         "exclude_any": [...], "exclude_sessions_with": [...], "count": 5, "min_chars": 300,
         "exclude_session_titles": ["*dashboard*"], "include_session_titles": [...]}
    Sohbet başlığı kalıpları büyük/küçük harf duyarsızdır.
    """
    if not st:
        return []
    folder = os.path.join(os.path.expanduser("~"), ".claude", "projects", st["transcripts"])
    inc = [s.lower() for s in st.get("include_any", [])]
    exc = [s.lower() for s in st.get("exclude_any", [])]
    skip_sess = st.get("exclude_sessions_with", [])
    min_len = st.get("min_chars", 300)
    found = []
    for f in glob.glob(os.path.join(folder, "*.jsonl")):
        msgs, skip, title = [], False, ""
        try:
            with open(f, encoding="utf-8") as fh:
                for line in fh:
                    if any(s in line for s in skip_sess):
                        skip = True
                        break
                    if '"custom-title"' in line:
                        try:
                            title = json.loads(line).get("customTitle") or title
                        except ValueError:
                            pass
                        continue
                    if '"type":"assistant"' not in line or '"type":"text"' not in line:
                        continue
                    try:
                        o = json.loads(line)
                    except ValueError:
                        continue
                    if o.get("type") != "assistant" or o.get("isSidechain"):
                        continue
                    for c in (o.get("message") or {}).get("content") or []:
                        if isinstance(c, dict) and c.get("type") == "text":
                            r = (c.get("text") or "").strip()
                            low = r.lower()
                            if (len(r) >= min_len and (not inc or any(k in low for k in inc))
                                    and not any(k in low for k in exc)):
                                msgs.append((o.get("timestamp", ""), r))
        except OSError:
            continue
        if title and _match(title, st.get("exclude_session_titles", [])):
            skip = True
        if st.get("include_session_titles") and not _match(title or "", st["include_session_titles"]):
            skip = True
        if not skip:
            found += [(ts, r, title) for ts, r in msgs]
    found.sort(key=lambda x: x[0], reverse=True)
    # Başlığında rapor ifadesi geçen mesajlar varsa yalnızca onlar gösterilir
    pref = [s.lower() for s in st.get("prefer_heading", ["durum raporu"])]
    # prefer_regex: başlığı olmayan rapor biçimleri (ör. "Saat 16:46. ...", "587 parça dönüştürüldü")
    rx = [re.compile(s, re.I) for s in st.get("prefer_regex", [])]
    if pref or rx:
        heads = [m for m in found if any(p in m[1][:120].lower() for p in pref)
                 or any(r.search(m[1]) for r in rx)]
        if heads:
            found = heads
    out = []
    for ts, r, title in found[: st.get("count", 5)]:
        try:
            t = datetime.fromisoformat(ts.replace("Z", "+00:00")).astimezone().strftime("%Y-%m-%d %H:%M")
        except ValueError:
            t = ""
        out.append({"at": t, "session": title, "text": r})
    return out


def main():
    try:
        sys.stdout.reconfigure(encoding="utf-8")
    except Exception:
        pass
    with open(CONFIG, encoding="utf-8-sig") as fh:
        cfg = json.load(fh)

    now = datetime.now()
    today = now.date()
    projects_out = []
    all_dates = {}  # counter id -> list[date]
    for p in cfg["projects"]:
        subs = p.get("subprojects") or [None]
        counters_out = []
        proj_dates = []
        for c in p["counters"]:
            per_sub, items = [], []
            for s in subs:
                its = run_counter(p["root"], s, c)
                if its is None:
                    continue
                items += [(f, l, n, s) for f, l, n in its]
                if s and its:
                    per_sub.append({"name": s, "count": len(its),
                                    "last": max(l for _, l, _ in its).strftime("%Y-%m-%d %H:%M")})
            # Alt projeler: son işlenen çıktının ait olduğu proje en üstte
            per_sub.sort(key=lambda r: r["last"], reverse=True)
            dates = [f for f, _, _, _ in items]
            latest = max(items, key=lambda it: it[1]) if items else None
            cid = p["id"] + "." + c["id"]
            all_dates[cid] = dates
            proj_dates += dates
            counters_out.append({
                "id": cid, "label": c["label"], "total": len(dates), "breakdown": per_sub,
                "first": min(dates).isoformat() if dates else None,
                "last7": sum(1 for d in dates if d > today - timedelta(days=7)),
                "latest": {"name": latest[2], "sub": latest[3] or "",
                           "at": latest[1].strftime("%Y-%m-%d %H:%M")} if latest else None,
            })
        start = p.get("start") or (min(proj_dates).isoformat() if proj_dates else None)
        projects_out.append({"id": p["id"], "name": p["name"], "client": p.get("client", ""),
                             "start": start, "counters": counters_out,
                             "status": read_status(p.get("status"))})

    # Başlangıçtan bugüne günlük kümülatif geçmiş
    every = [d for ds in all_dates.values() for d in ds]
    history = []
    if every:
        d0 = min(every)
        sorted_dates = {k: sorted(v) for k, v in all_dates.items()}
        idx = {k: 0 for k in all_dates}
        day = d0
        while day <= today:
            counts = {}
            for k, ds in sorted_dates.items():
                i = idx[k]
                while i < len(ds) and ds[i] <= day:
                    i += 1
                idx[k] = i
                counts[k] = i
            history.append({"date": day.isoformat(), "counts": counts})
            day += timedelta(days=1)

    out = {"title": cfg.get("title"), "subtitle": cfg.get("subtitle"),
           "updated": now.strftime("%Y-%m-%d %H:%M"),
           "projects": projects_out, "history": history}
    os.makedirs(os.path.dirname(DATA), exist_ok=True)
    with open(DATA, "w", encoding="utf-8") as fh:
        json.dump(out, fh, ensure_ascii=False, separators=(",", ":"))
    for p in projects_out:
        print(f"{p['name']} (başlangıç {p['start']})")
        for c in p["counters"]:
            print(f"  {c['label']}: {c['total']}  (ilk {c['first']}, son 7 gün {c['last7']})")
    return 0


if __name__ == "__main__":
    sys.exit(main())
