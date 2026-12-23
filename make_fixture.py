#!/usr/bin/env python3
"""GenRank API v2 응답 스키마와 똑같은 fixture 파일을 cache/fixture/ 에 만든다.

여기의 순위·점수·이전 순위는 전부 **API 키 연결 전 예시**다.
- 실제 API 응답에는 없는 필드를 넣지 않는다(스키마 100% 동일).
- fixture 라는 표시는 파일 안이 아니라 cache/state.json 과 클라이언트 계층에서 한다.
"""
import json, os, datetime

HERE = os.path.dirname(os.path.abspath(__file__))
CACHE = os.path.join(HERE, "cache")
FIX = os.path.join(CACHE, "fixture")

WEEK_START = "2026-12-20"
PREV_WEEK = "2026-12-13"
METHOD = "7.2"
GENERATED = "2026-12-23T22:45:00+09:00"

CATEGORIES = [
    {"key": "places-travel-attractions", "name_ko": "관광명소", "name_en": "Travel Attractions", "total_brands": 667,
     "rankings": [
        (1, "bukchon-hanok-village", "북촌한옥마을", 92.4, 2),
        (2, "national-museum-of-korea", "국립중앙박물관", 88.7, 1),
        (3, "gyeongbokgung-palace", "경복궁", 84.1, 3),
        (4, "seoul-forest", "서울숲", 71.6, 5),
        (5, "haeundae-beach", "해운대해수욕장", 68.3, 4),
        (6, "suncheonman-national-garden", "순천만국가정원", 62.9, 7),
        (7, "jeonju-hanok-village", "전주 한옥마을", 58.4, 6),
        (8, "korean-folk-village", "한국민속촌", 51.2, 9),
        (9, "hwaseong-haenggung", "화성행궁", 47.8, 8),
        (10, "cheonjiyeon-waterfall", "천지연폭포", 41.0, None),
     ]},
    {"key": "places-travel-parks", "name_ko": "국립공원", "name_en": "National Parks", "total_brands": 125,
     "rankings": [
        (1, "seoul-forest", "서울숲", 76.2, 1),
        (2, "taejongdae", "태종대", 69.4, 3),
        (3, "seoraksan-national-park", "설악산 국립공원(외설악)", 64.8, 2),
        (4, "suncheonman-national-garden", "순천만국가정원", 59.1, 4),
        (5, "hallasan", "한라산", 55.3, 6),
        (6, "suncheonman-wetland", "순천만습지", 49.7, 5),
        (7, "gyeongpo-beach", "경포해수욕장", 43.2, 8),
        (8, "haeundae-beach", "해운대해수욕장", 39.6, 7),
        (9, "gwangalli-beach", "광안리해수욕장", 33.5, 10),
        (10, "anmok-beach", "안목해변", 29.8, None),
     ]},
    {"key": "places-travel-unesco", "name_ko": "유네스코", "name_en": "UNESCO", "total_brands": 168,
     "rankings": [
        (1, "seongsan-ilchulbong", "성산일출봉", 81.5, 1),
        (2, "hallasan", "한라산", 77.0, 2),
        (3, "gyeongbokgung-palace", "경복궁", 72.3, 4),
        (4, "hwaseong-haenggung", "화성행궁", 66.9, 3),
        (5, "jeonju-gyeonggijeon", "전주 경기전", 58.2, 6),
        (6, "bukchon-hanok-village", "북촌한옥마을", 53.7, 5),
        (7, "jongmyo-shrine", "종묘", 49.0, 8),
        (8, "bulguksa-temple", "불국사", 44.6, 7),
        (9, "seokguram-grotto", "석굴암", 39.8, 9),
        (10, "hahoe-folk-village", "하회마을", 35.1, None),
     ]},
    {"key": "places-travel-mountains", "name_ko": "산", "name_en": "Mountains", "total_brands": 235,
     "rankings": [
        (1, "hallasan", "한라산", 79.8, 1),
        (2, "seoraksan-national-park", "설악산 국립공원(외설악)", 74.2, 2),
        (3, "seoraksan-cable-car", "설악산 케이블카", 61.5, 4),
        (4, "seongsan-ilchulbong", "성산일출봉", 57.3, 3),
        (5, "seonunsan-geopark", "선운산(전북 서해안 국가지질공원)", 51.0, 6),
        (6, "taejongdae", "태종대", 46.4, 5),
        (7, "haengjusanseong-fortress", "행주산성", 41.8, 8),
        (8, "bukhansan-mountain", "북한산", 37.2, 7),
        (9, "jirisan-mountain", "지리산", 33.0, 9),
        (10, "dobongsan-mountain", "도봉산", 29.6, None),
     ]},
    {"key": "places-travel-islands", "name_ko": "섬", "name_en": "Islands", "total_brands": 252,
     "rankings": [
        (1, "nami-island", "남이섬", 83.0, 1),
        (2, "odongdo-lighthouse", "오동도 등대", 68.7, 3),
        (3, "seongsan-ilchulbong", "성산일출봉", 63.4, 2),
        (4, "hallasan", "한라산", 59.2, 4),
        (5, "cheonjiyeon-waterfall", "천지연폭포", 54.6, 6),
        (6, "ulleungdo-island", "울릉도", 48.9, 5),
        (7, "cheongsando-island", "청산도", 42.1, 8),
        (8, "bogildo-island", "보길도", 38.5, 7),
        (9, "ganghwado-island", "강화도", 34.0, 9),
        (10, "dokdo-island", "독도", 30.2, None),
     ]},
]


def _id(key, rank):
    return f"fx-{key.split('-')[-1]}-{rank:02d}"


def build():
    os.makedirs(FIX, exist_ok=True)
    # 스키마를 실제 응답과 똑같이 유지하려고 meta 에는 fixture 표시를 넣지 않는다.
    # fixture 여부는 cache/state.json 과 genrank_client.py 응답 래퍼(mode/notice)에서만 구분한다.
    meta = {
        "generated_at": GENERATED,
        "methodology_version": METHOD,
    }
    for c in CATEGORIES:
        cat_obj = {
            "key": c["key"], "name_ko": c["name_ko"], "name_en": c["name_en"], "name_ja": None,
            "level": 2, "geo_mode": "country",
        }
        rankings = [{
            "id": _id(c["key"], r[0]), "slug": r[1], "name": r[2], "rank": r[0],
            "score": r[3], "previous_rank": r[4],
        } for r in c["rankings"]]
        doc = {
            "meta": meta,
            "category": cat_obj,
            "week_start": WEEK_START,
            "previous_week": PREV_WEEK,
            "methodology_version": METHOD,
            "total": c["total_brands"],
            "offset": 0,
            "rankings": rankings,
        }
        with open(os.path.join(FIX, f"rankings-{c['key']}.json"), "w", encoding="utf-8") as f:
            json.dump(doc, f, ensure_ascii=False, indent=1)

    cats = {
        "meta": meta,
        "total": len(CATEGORIES),
        "categories": [{
            "key": c["key"], "name_ko": c["name_ko"], "name_en": c["name_en"], "name_ja": None,
            "level": 2, "geo_mode": "country", "parent_key": "places-travel",
            "questions": None, "regional_questions": None, "brands": c["total_brands"],
            "leaders": [{"id": _id(c["key"], r[0]), "slug": r[1], "name": r[2], "score": r[3]} for r in c["rankings"][:3]],
        } for c in CATEGORIES],
    }
    with open(os.path.join(FIX, "categories.json"), "w", encoding="utf-8") as f:
        json.dump(cats, f, ensure_ascii=False, indent=1)

    runs = {
        "meta": meta,
        "runs": [{
            "id": "fx-run-2026-12-20-national-ko",
            "week_start": WEEK_START, "scope": "national", "language": "ko",
            "trigger_type": "weekly", "status": "completed",
            "questions_total": 2938, "questions_completed": 2938,
            "started_at": "2026-12-20T00:05:00+09:00", "completed_at": "2026-12-20T04:12:00+09:00",
            "routes": {"batch": 2938, "direct": 0, "openrouter": 0},
        }],
    }
    with open(os.path.join(FIX, "runs.json"), "w", encoding="utf-8") as f:
        json.dump(runs, f, ensure_ascii=False, indent=1)

    state = {
        "mode": "unconnected_fixture",
        "mode_label": "API 키 연결 전 예시",
        "api_key_present": False,
        "week_start": WEEK_START,
        "previous_week": PREV_WEEK,
        "methodology_version": METHOD,
        "week_label": "2026-52주 (2026-12-20 측정)",
        "source": "fixture",
        "updated_at": GENERATED,
        "notice": "GENRANK_API_KEY 환경변수가 없어 fixture 응답을 보여 줍니다. 순위·점수는 실제 GenRank 데이터가 아닙니다.",
    }
    with open(os.path.join(CACHE, "state.json"), "w", encoding="utf-8") as f:
        json.dump(state, f, ensure_ascii=False, indent=2)
    print("fixture written:", len(CATEGORIES), "categories ->", FIX)


if __name__ == "__main__":
    build()
