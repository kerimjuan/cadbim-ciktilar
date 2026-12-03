"""Proje klasörlerini tarar, çıktı sayılarını ve başlangıçtan bugüne günlük geçmişi hesaplar,
docs/data.json dosyasını yazar.

Yalnızca okuma yapar; kaynak proje klasörlerine yazmaz.
Geçmiş, bugün diskte bulunan çıktıların ilk oluşma tarihlerinden yeniden kurulur
(dosya: oluşturma/değiştirme tarihinin erken olanı; log işi: t_end). Silinmiş dosyalar geçmişte görünmez.
Kullanım: python collect.py
"""
import fnmatch
import json
import os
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
    """Eşleşen her dosya için ilk oluşma tarihini döndürür."""
    if not os.path.isdir(base):
        return None
    skip = ALWAYS_EXCLUDE + list(exclude or [])
    out = []
    for dirpath, dirnames, filenames in os.walk(base):
        dirnames[:] = [d for d in dirnames if not _match(d, skip)]
        for f in filenames:
            if _match(f, patterns) and not _match(f, skip):
                st = os.stat(os.path.join(dirpath, f))
                out.append(date.fromtimestamp(min(st.st_mtime, st.st_ctime)))
    return out


def job_dates(base, patterns, field, value):
    """Log JSON'larında field == value olan benzersiz işlerin ilk bitiş tarihleri."""
    if not os.path.isdir(base):
        return None
    first = {}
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
                    t = datetime.strptime(v.get("t_end", ""), "%Y-%m-%d %H:%M:%S").date()
                except ValueError:
                    t = date.fromtimestamp(os.path.getmtime(path))
                if key not in first or t < first[key]:
                    first[key] = t
    return list(first.values())


def run_counter(root, sub, c):
    rel = c["path"].replace("{sub}", sub or "")
    base = os.path.normpath(os.path.join(root, rel))
    if c["type"] == "files":
        return file_dates(base, c["patterns"], c.get("exclude"))
    if c["type"] == "json_jobs":
        return job_dates(base, c["patterns"], c["field"], c["value"])
    raise ValueError("Bilinmeyen sayaç türü: " + c["type"])


def main():
    with open(CONFIG, encoding="utf-8") as fh:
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
            per_sub, dates = {}, []
            for s in subs:
                ds = run_counter(p["root"], s, c)
                if ds is None:
                    continue
                dates += ds
                if s:
                    per_sub[s] = len(ds)
            cid = p["id"] + "." + c["id"]
            all_dates[cid] = dates
            proj_dates += dates
            counters_out.append({
                "id": cid, "label": c["label"], "total": len(dates), "breakdown": per_sub,
                "first": min(dates).isoformat() if dates else None,
                "last7": sum(1 for d in dates if d > today - timedelta(days=7)),
            })
        start = p.get("start") or (min(proj_dates).isoformat() if proj_dates else None)
        projects_out.append({"id": p["id"], "name": p["name"], "client": p.get("client", ""),
                             "start": start, "counters": counters_out})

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
