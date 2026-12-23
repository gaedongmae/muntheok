#!/usr/bin/env python3
"""detail_parsed_raw.json + CSV 를 정규화해 data/verified_places.json, data/kto_open_tourism_summary.json,
data/verified_stats.json 을 만든다."""
import csv, io, json, os, re, collections

HERE = os.path.dirname(os.path.abspath(__file__))
DATA = os.path.abspath(os.path.join(HERE, ".."))
RAW = HERE

SLUGS = {
    "화성행궁": ("hwaseong-haenggung", 10),
    "한국민속촌": ("korean-folk-village", 13),
    "온달관광지": ("ondal-tourist-site", 27),
    "전주 한옥마을": ("jeonju-hanok-village", 39),
    "선운산(전북서해안 국가지질공원)": ("seonunsan-geopark", 52),
    "순천만국가정원": ("suncheonman-national-garden", 65),
    "순천만습지": ("suncheonman-wetland", 66),
    "오동도 등대": ("odongdo-lighthouse", 67),
    "소양강스카이워크": ("soyang-river-skywalk", 93),
    "경포해수욕장": ("gyeongpo-beach", 101),
    "천지연폭포": ("cheonjiyeon-waterfall", 112),
    "행주산성": ("haengjusanseong-fortress", 7),
    "해운대해수욕장": ("haeundae-beach", 76),
    "남이섬": ("nami-island", 95),
    "전주 경기전": ("jeonju-gyeonggijeon", 40),
    "국립중앙박물관": ("national-museum-of-korea", None),
    "서울숲": ("seoul-forest", None),
    "경복궁": ("gyeongbokgung-palace", None),
    "북촌한옥마을": ("bukchon-hanok-village", None),
    "성산일출봉": ("seongsan-ilchulbong", None),
    "한라산": ("hallasan", None),
    "광안리해수욕장": ("gwangalli-beach", None),
    "태종대": ("taejongdae", None),
    "설악산 국립공원(외설악)": ("seoraksan-national-park", None),
    "설악산 케이블카": ("seoraksan-cable-car", None),
    "안목해변": ("anmok-beach", None),
}

raw = json.load(open(os.path.join(RAW, "detail_parsed_raw.json"), encoding="utf-8"))

csv_rows = list(csv.DictReader(io.StringIO(open(os.path.join(RAW, "kto_open_tourism_20220804.csv"), "rb").read().decode("cp949"))))
by_seq = {int(r["순번"]): r for r in csv_rows}

places = []
for name, r in raw.items():
    slug, seq = SLUGS[name]
    cid = r["cotId"]
    html_path = os.path.join(RAW, "_portal_cache", f"detail_{cid}.html")
    lat = lon = None
    if os.path.exists(html_path):
        h = open(html_path, encoding="utf-8").read()
        m = re.search(r"findingAway\('([^']*)',\s*'([0-9.]+)',\s*'([0-9.]+)'\)", h)
        if m:
            lat, lon = float(m.group(2)), float(m.group(3))
    bf = {}
    for p in r["barrier_free"]:
        bf[p["category"]] = {
            "summary": p["summary"],
            "items": [
                {"name": it["name"], "status": it["status"], "detail": it.get("detail", ""), "pairs": it.get("pairs", [])}
                for it in p["items"]
            ],
        }
    basic = r.get("basic", {})
    rec = {
        "slug": slug,
        "name": name if name not in ("화성행궁", "한국민속촌", "온달관광지", "순천만국가정원", "순천만습지", "천지연폭포", "행주산성", "해운대해수욕장", "남이섬", "전주 경기전", "한라산", "태종대", "광안리해수욕장", "서울숲", "경복궁", "성산일출봉", "북촌한옥마을", "국립중앙박물관", "소양강스카이워크", "경포해수욕장", "안목해변") else name,
        "official_title": r.get("title"),
        "cotId": cid,
        "source_url": r.get("source_url") or f"https://access.visitkorea.or.kr/ms/detail.do?cotId={cid}",
        "source_name": "한국관광공사 열린관광 모두의 여행 (access.visitkorea.or.kr)",
        "fetched_at": r.get("fetched_at"),
        "registered_at": r.get("registered_at"),
        "updated_at": r.get("updated_at"),
        "region": r.get("region_breadcrumb"),
        "address": basic.get("주소", ""),
        "contact": basic.get("문의", ""),
        "homepage": basic.get("홈페이지", ""),
        "hours": basic.get("이용시간", ""),
        "closed": basic.get("휴무일", ""),
        "fee": basic.get("이용요금", ""),
        "description": r.get("description", ""),
        "lat": lat,
        "lon": lon,
        "csv_ref": None,
        "barrier_free": bf,
    }
    if seq is not None and seq in by_seq:
        c = by_seq[seq]
        rec["csv_ref"] = {
            "순번": int(c["순번"]),
            "지역분류": c["지역분류"],
            "관광지명": c["관광지명"],
            "주소": c["주소"],
            "연락처": c["연락처"],
        }
    places.append(rec)

places.sort(key=lambda x: x["slug"])
json.dump(places, open(os.path.join(DATA, "verified_places.json"), "w", encoding="utf-8"), ensure_ascii=False, indent=1)

# CSV 요약
regions = collections.Counter(r["지역분류"] for r in csv_rows)
names = [r["관광지명"].strip() for r in csv_rows]
dups = {n: names.count(n) for n in set(names) if names.count(n) > 1}
summary = {
    "source": "한국관광공사_열린관광지목록 (공공데이터포털 파일데이터 15105717)",
    "dataset_name": "한국관광공사_열린관광지목록_20220804",
    "original_filename": "한국관광공사선정_열린관광지내역_20220804.csv",
    "dataset_page": "https://www.data.go.kr/data/15105717/fileData.do",
    "download_endpoint": "https://www.data.go.kr/cmm/cmm/fileDownload.do?atchFileId=FILE_000000002596656&fileDetailSn=1",
    "license": "이용허락범위 제한 없음 (공공데이터포털 표기)",
    "encoding": "CP949 (EUC-KR 계열). UTF-8 변환본을 함께 둠",
    "downloaded_at": "2026-12-23T22:22:10+09:00",
    "rows": len(csv_rows),
    "columns": list(csv_rows[0].keys()),
    "regions": dict(regions),
    "duplicate_names": dups,
    "facility_fields_present": False,
    "facility_fields_note": "CSV에는 순번·지역분류·관광지명·설명·주소·연락처 6개 컬럼만 있다. 입구·경사로·화장실 등 시설 항목은 없다. 시설별 무장애 정보는 열린관광 모두의 여행 상세 페이지(무장애 편의정보)에서 확인했다.",
    "contact_examples": [r["연락처"] for r in csv_rows[:3]],
}
json.dump(summary, open(os.path.join(DATA, "kto_open_tourism_summary.json"), "w", encoding="utf-8"), ensure_ascii=False, indent=2)
# UTF-8 CSV
with open(os.path.join(DATA, "kto_open_tourism_20220804.utf8.csv"), "w", encoding="utf-8-sig", newline="") as f:
    w = csv.DictWriter(f, fieldnames=list(csv_rows[0].keys()))
    w.writeheader(); w.writerows(csv_rows)

# 26곳 항목별 통계
cat_items = collections.defaultdict(collections.Counter)
for p in places:
    for cat, blk in p["barrier_free"].items():
        for it in blk["items"]:
            cat_items[(cat, it["name"])][it["status"]] += 1
stats = {
    "verified_places": len(places),
    "with_csv_ref": sum(1 for p in places if p["csv_ref"]),
    "portal_only": sum(1 for p in places if not p["csv_ref"]),
    "item_status_counts": [
        {"category": k[0], "item": k[1], "있음": v.get("있음", 0), "없음": v.get("없음", 0), "미조사": v.get("미조사", 0)}
        for k, v in sorted(cat_items.items(), key=lambda kv: (kv[0][0], -sum(kv[1].values())))
    ],
    "updated_at_range": [min(p["updated_at"] for p in places), max(p["updated_at"] for p in places)],
}
json.dump(stats, open(os.path.join(DATA, "verified_stats.json"), "w", encoding="utf-8"), ensure_ascii=False, indent=2)
print("places", len(places), "with_csv", stats["with_csv_ref"], "regions", dict(regions), "dups", dups)
print(json.dumps(stats["item_status_counts"], ensure_ascii=False))
