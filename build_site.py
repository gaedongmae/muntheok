#!/usr/bin/env python3
"""「문턱」 정적 사이트 빌드.

입력
- data/verified_places.json   (한국관광공사 열린관광 모두의 여행에서 확인한 26곳)
- data/verified_stats.json
- data/kto_open_tourism_summary.json
- cache/fixture 또는 cache/live (GenRank API v2 스키마, genrank_client.py 경유)

출력 (web/)
- index.html, about.html
- category/{key}.html ×5, mobility/{mode}.html ×4
- place/{slug}.html  (검증 26곳 + 예시 순위에만 나오는 미확인 장소)
- assets/data.js  (브라우저 앱이 모드·카테고리 전환에 쓰는 데이터)
- robots.txt, sitemap.xml, favicon.svg, og/og-home.html
- assets/style.css, assets/app.js 는 별도 소스 파일을 그대로 둔다.

SSR 호환: 모든 판정·본문이 첫 HTML에 들어 있다(클라이언트 JS 없이도 읽힘).
"""
from __future__ import annotations

import datetime
import html
import json
import os
import re
import shutil
import urllib.parse

import gates
from genrank_client import GenRankClient, week_label, RANKINGS_LIMIT

HERE = os.path.dirname(os.path.abspath(__file__))
WEB = os.path.join(HERE, "web")
DATA = os.path.join(HERE, "data")
SITE_URL = os.environ.get("SITE_URL", "https://muntheok.example").rstrip("/")
TODAY = "2026-12-23"
FETCHED_LABEL = "2026-12-23 밤 조회"

CATEGORY_PAGE = "https://www.genrank.com/ko-kr/c/{key}"
ENTITY_PAGE = "https://www.genrank.com/ko-kr/e/{slug}"
QUESTION_PAGE = "https://www.genrank.com/ko-kr/q/{slug}"
EDITION_PAGE = "https://www.genrank.com/ko-kr/w/{week}/c/{key}"

CATEGORY_META = {
    "places-travel-attractions": {"name_ko": "관광 명소", "blurb": "지역을 대표하는 관광 명소"},
    "places-travel-parks": {"name_ko": "국립공원", "blurb": "국립공원·보호지구"},
    "places-travel-unesco": {"name_ko": "유네스코 유산", "blurb": "유네스코 세계유산으로 꼽히는 곳"},
    "places-travel-mountains": {"name_ko": "산 및 등산로", "blurb": "등산·산행 질문에서 언급된 산"},
    "places-travel-islands": {"name_ko": "섬", "blurb": "배 타고 가는 섬"},
}
MODE_ORDER = [m["key"] for m in gates.MODES]


def quote_slug(slug):
    return urllib.parse.quote(str(slug), safe="")


def place_path(slug):
    return "place/" + quote_slug(slug) + ".html"


def entity_url(genrank_slug):
    return ENTITY_PAGE.format(slug=quote_slug(genrank_slug))


def question_url(genrank_slug):
    return QUESTION_PAGE.format(slug=quote_slug(genrank_slug))


def week_code(wlabel):
    m = re.search(r"(\d{4}-\d{2})주", wlabel or "")
    return m.group(1) if m else None


def name_key(s):
    """장소 이름 대조용 정규화: 괄호 안 설명과 공백을 뺀다.

    예: '설악산 국립공원(외설악)' → '설악산국립공원', '북촌 한옥마을' → '북촌한옥마을'.
    """
    s = re.sub(r"\(.*?\)", "", s or "")
    s = re.sub(r"\s+", "", s)
    return s.strip()



def esc(s):
    return html.escape(str(s if s is not None else ""), quote=True)


def phone_of(contact):
    m = re.search(r"0\d{1,2}-?\d{3,4}-?\d{3,4}", contact or "")
    if not m:
        return None
    return re.sub(r"[^0-9-]", "", m.group(0)).replace("--", "-")


def parse_week_num(week_label_str):
    m = re.search(r"(\d{4})-(\d{2})주", week_label_str or "")
    return int(m.group(2)) if m else None


def load_all():
    places_list = json.load(open(os.path.join(DATA, "verified_places.json"), encoding="utf-8"))
    stats = json.load(open(os.path.join(DATA, "verified_stats.json"), encoding="utf-8"))
    csv_summary = json.load(open(os.path.join(DATA, "kto_open_tourism_summary.json"), encoding="utf-8"))
    places = {p["slug"]: p for p in places_list}
    for p in places.values():
        p.setdefault("ranks", [])
    verified_by_name = {name_key(p["name"]): p["slug"] for p in places_list}
    verified_slugs = {p["slug"] for p in places_list}

    client = GenRankClient()
    state_disk = json.load(open(os.path.join(HERE, "cache", "state.json"), encoding="utf-8"))
    cat_results = {}
    for key in CATEGORY_META:
        # 화면은 상위 10곳만 보여 주지만, 열린관광 26곳과의 교차 매칭을 위해 상위 100곳을 읽는다.
        cat_results[key] = client.rankings(key, limit=RANKINGS_LIMIT)

    # 전체 상태: 하나라도 fixture 면 fixture 로 표시(키 없는 지금이 기본).
    modes = {r["mode"] for r in cat_results.values()}
    if "fixture" in modes:
        site_mode = "fixture"
    elif "error" in modes and "live" not in modes and "stale_cache" not in modes:
        site_mode = "error"
    elif "stale_cache" in modes:
        site_mode = "stale_cache"
    else:
        site_mode = "live"
    fixture = site_mode == "fixture"
    any_res = next(iter(cat_results.values()))
    week_start = any_res.get("week_start") or state_disk.get("week_start")
    wlabel = week_label(week_start) if week_start else state_disk.get("week_label", "")
    wcode = week_code(wlabel)

    # 카테고리 메타(질문 수·브랜드 수)는 live 에서 /categories 응답으로 보강한다.
    cat_stats = {}
    if not fixture:
        cres = client.categories()
        cdata = cres.get("data") or {}
        cmap = {c.get("key"): c for c in cdata.get("categories", [])}
        for key in CATEGORY_META:
            c = cmap.get(key)
            if c:
                parent = cmap.get(c.get("parent_key")) or {}
                cat_stats[key] = {
                    "questions": c.get("questions"), "brands": c.get("brands"),
                    "name_en": c.get("name_en") or "", "name_ja": c.get("name_ja") or "",
                    "level": c.get("level"), "parent_key": c.get("parent_key"),
                    "parent_name": parent.get("name_ko") or "",
                }

    categories = []
    for key, meta in CATEGORY_META.items():
        res = cat_results[key]
        data = res.get("data") or {"rankings": [], "total": 0, "category": {"key": key, "name_ko": meta["name_ko"]}, "week_start": week_start}
        api_cat = data.get("category") or {}
        cat_name = api_cat.get("name_ko") or meta["name_ko"]
        all_rows = data.get("rankings", [])
        gurl = (lambda s: entity_url(s)) if not fixture else (lambda s: "")
        rk = []
        for r in all_rows[:10]:
            gslug = r["slug"]
            matched = verified_by_name.get(name_key(r["name"])) or (gslug if gslug in verified_slugs else None)
            page_slug = matched or gslug
            if page_slug not in places:
                # 상위 10곳에만 나오는 미확인 장소는 GenRank 엔티티 슬러그를 페이지 주소로 쓴다.
                places[page_slug] = {
                    "slug": page_slug, "name": r["name"], "verified": False, "official_title": r["name"],
                    "region": "", "address": "", "contact": "", "phone": None, "homepage": "", "hours": "",
                    "closed": "", "description": "", "source_url": "", "updated_at": "", "cotId": "",
                    "barrier_free": {}, "csv_ref": None, "ranks": [],
                }
            else:
                places[page_slug].setdefault("ranks", [])
            rk.append({
                "id": r["id"], "slug": page_slug, "genrank_slug": gslug, "genrank_url": gurl(gslug),
                "name": r["name"], "rank": r["rank"],
                "score": r["score"], "previous_rank": r.get("previous_rank"),
                "verified": matched is not None,
            })
        # 상위 100곳 전체에서 공식 무장애 정보가 있는 장소(26곳)를 교차 매칭한다.
        for r in all_rows:
            gslug = r["slug"]
            matched = verified_by_name.get(name_key(r["name"])) or (gslug if gslug in verified_slugs else None)
            page_slug = matched or gslug
            if page_slug not in places:
                continue  # 상위 10곳 밖의 미확인 장소는 개별 페이지를 만들지 않는다
            p = places[page_slug]
            p.setdefault("ranks", [])
            p["ranks"].append({
                "key": key, "name": cat_name, "rank": r["rank"], "score": r["score"],
                "total": data.get("total", 0), "genrank_slug": gslug, "genrank_url": gurl(gslug),
                "week_start": week_start,
            })
            if not fixture:
                p["genrank_slug"] = gslug
                p["genrank_id"] = r["id"]
                p["genrank_url"] = gurl(gslug)

        qres = client.questions(key) if not fixture else {"data": None}
        qdata = qres.get("data") or {}
        qlist = [{
            "slug": q["slug"], "text": q.get("text", ""), "status": q.get("status", "active"),
            "weight": (q.get("rank") or {}).get("score"), "url": question_url(q["slug"]),
            "weeks": q.get("weeks_measured"),
        } for q in qdata.get("questions", [])]

        cs = cat_stats.get(key, {})
        categories.append({
            "key": key,
            "name_ko": cat_name,
            "name_en": api_cat.get("name_en") or cs.get("name_en") or "",
            "blurb": meta["blurb"],
            "total": data.get("total", 0),
            "brands": cs.get("brands"),
            "questions_active": cs.get("questions"),
            "parent_name": cs.get("parent_name") or "",
            "source_url": CATEGORY_PAGE.format(key=key),
            "edition_url": EDITION_PAGE.format(week=wcode, key=key) if (wcode and not fixture) else None,
            "questions": qlist,
            "rankings": rk,
            "mode": res.get("mode"),
            "error": res.get("error"),
            "notice": res.get("notice") or "",
            "ok": res.get("ok", True),
        })

    # 판정 계산 (verified=False 인 장소는 gates.judge_place 가 세 관문 모두 미확인으로 돌려준다)
    for slug, p in places.items():
        p["phone"] = phone_of(p.get("contact", ""))
        p["judgments"] = gates.judge_all_modes(p)
        # 같은 장소가 여러 카테고리에 나오면 가장 높은 순위부터 보여 준다.
        p["ranks"] = sorted(p.get("ranks", []), key=lambda x: (x["rank"], x["key"]))
        if p["ranks"]:
            p["genrank_slug"] = p["ranks"][0]["genrank_slug"]
            p["genrank_url"] = p["ranks"][0]["genrank_url"]

    # 발견(discovery) 숫자
    disc = {"per_category": {}, "verified_total": len([p for p in places.values() if p.get("verified", True)])}
    for c in categories:
        per_mode = {}
        for mk in MODE_ORDER:
            cnt = {"통과": 0, "확인 필요": 0, "불통": 0, "미확인": 0}
            for r in c["rankings"]:
                ov = places[r["slug"]]["judgments"][mk]["overall"]
                cnt[ov] = cnt.get(ov, 0) + 1
            per_mode[mk] = cnt
        disc["per_category"][c["key"]] = {
            "verified_in_top10": sum(1 for r in c["rankings"] if r["verified"]),
            "total_in_top10": len(c["rankings"]),
            "verified_names": [r["name"] for r in c["rankings"] if r["verified"]],
            "modes": per_mode,
        }
    # 다섯 카테고리 상위 10곳(칸) 전체와 열린관광 26곳의 교차 매칭 요약
    top10_verified = []
    seen = set()
    for c in categories:
        for r in c["rankings"]:
            if r["verified"] and r["slug"] not in seen:
                seen.add(r["slug"])
                top10_verified.append({"slug": r["slug"], "name": r["name"], "category": c["name_ko"], "rank": r["rank"]})
    matched_any = [p for p in places.values() if p.get("verified", True) and p.get("ranks")]
    disc["top10_slots"] = sum(v["total_in_top10"] for v in disc["per_category"].values())
    disc["verified_top10_slots"] = sum(v["verified_in_top10"] for v in disc["per_category"].values())
    disc["verified_in_top10_unique"] = len(top10_verified)
    disc["verified_in_top10"] = top10_verified
    disc["verified_top10_text"] = ", ".join(f"{x['name']}({x['category']} {x['rank']}위)" for x in top10_verified)
    disc["verified_matched_any"] = len(matched_any)
    disc["verified_matched_any_list"] = [
        {"slug": p["slug"], "name": p["name"], "category": p["ranks"][0]["name"], "rank": p["ranks"][0]["rank"]}
        for p in sorted(matched_any, key=lambda x: (x["ranks"][0]["rank"], x["name"]))
    ]
    disc["ranking_depth"] = max([len((c.get("data") or {}).get("rankings", [])) for c in cat_results.values()] or [0])
    disc["depth_checked"] = RANKINGS_LIMIT

    # manifest of pages
    site = {
        "mode": site_mode,
        "fixture": fixture,
        "notice": "API 키 연결 전 예시" if fixture else "",
        "notice_long": (
            "GENRANK_API_KEY 환경변수가 없어 「API 키 연결 전 예시」로 표시합니다. 순위·점수·이전 순위는 실제 GenRank.com 데이터가 아니며, "
            "GenRank API v2 응답 형식만 맞춘 가상 값입니다. 무장애 시설 정보는 한국관광공사 열린관광 모두의 여행에 등록된 실제 조회값입니다."
            if fixture else ""
        ),
        "week_start": week_start,
        "week_label": wlabel,
        "week_code": wcode,
        "methodology_version": state_disk.get("methodology_version") or "",
        "runs": state_disk.get("runs") or {},
        "updated_at": state_disk.get("updated_at", ""),
        "fetched_label": FETCHED_LABEL,
        "today": TODAY,
        "site_url": SITE_URL,
        "genrank_home": "https://www.genrank.com",
        "ranking_depth": RANKINGS_LIMIT,
        "question_count": sum(len(c["questions"]) for c in categories),
        "question_active_count": sum(1 for c in categories for q in c["questions"] if q["status"] == "active"),
    }
    return {"places": places, "stats": stats, "csv_summary": csv_summary, "categories": categories,
            "site": site, "discovery": disc, "cat_results": cat_results}


# ------------------------------------------------------------------ 공통 조각
def head(title, desc, canonical_path, prefix, og_image="og/og-home.png", json_ld=None):
    url = SITE_URL + "/" + canonical_path.lstrip("/")
    og = SITE_URL + "/" + og_image
    ld = f'\n<script type="application/ld+json">{json.dumps(json_ld, ensure_ascii=False)}</script>' if json_ld else ""
    return f"""<!doctype html>
<html lang="ko">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>{esc(title)}</title>
<meta name="description" content="{esc(desc)}">
<meta name="robots" content="index,follow">
<link rel="canonical" href="{esc(url)}">
<link rel="icon" href="{prefix}favicon.svg" type="image/svg+xml">
<meta property="og:type" content="website">
<meta property="og:site_name" content="문턱 — 3관문 통과표">
<meta property="og:locale" content="ko_KR">
<meta property="og:title" content="{esc(title)}">
<meta property="og:description" content="{esc(desc)}">
<meta property="og:url" content="{esc(url)}">
<meta property="og:image" content="{esc(og)}">
<meta property="og:image:width" content="1200">
<meta property="og:image:height" content="630">
<meta name="twitter:card" content="summary_large_image">
<meta name="twitter:title" content="{esc(title)}">
<meta name="twitter:description" content="{esc(desc)}">
<meta name="twitter:image" content="{esc(og)}">
<link rel="stylesheet" href="{prefix}assets/style.css">
<link rel="stylesheet" href="{prefix}assets/print.css" media="print">
{ld}
</head>"""


def header(prefix, site):
    fixture_tag = '<span class="tag-fixture">API 키 연결 전 예시</span>' if site["fixture"] else ""
    return f"""<a class="skip" href="#main">본문으로 건너뛰기</a>
<header class="site-header">
  <div class="wrap header-row">
    <a class="brand" href="{prefix}index.html" aria-label="문턱 홈">
      <span class="brand-mark" aria-hidden="true">문</span>
      <span class="brand-text"><strong class="brand-name">문턱</strong><span class="brand-sub">3관문 통과표</span></span>
    </a>
    <nav class="site-nav" aria-label="주요 안내">
      <a href="{prefix}index.html#this-week">통과표</a>
      <a href="{prefix}index.html#course">1일 코스</a>
      <a href="{prefix}index.html#meter">경사로 재기</a>
      <a href="{prefix}about.html">판정 규칙</a>
    </nav>
  </div>
  <div class="wrap header-meta">
    <span>측정 주 <b>{esc(site['week_label'])}</b></span>
    <span>출처: GenRank.com · 한국관광공사 열린관광 모두의 여행</span>
    {fixture_tag}
  </div>
</header>"""


def fixture_banner(site):
    if not site["fixture"]:
        return ""
    return f"""<div class="fixture-banner" role="status">
  <div class="wrap"><b class="fixture-tag">API 키 연결 전 예시</b> 지금 보이는 순위·점수는 GenRank API v2 응답 형식의 <b>예시값</b>입니다. 무장애 시설 정보는 한국관광공사 열린관광 모두의 여행에 등록된 <b>실제 조회값</b>입니다.</div>
</div>"""


def footer(prefix, site):
    return f"""<footer class="site-footer">
  <div class="wrap">
    <p class="footer-source">출처: <b>GenRank.com</b> · 한국관광공사 <a href="https://access.visitkorea.or.kr/main/main.do" rel="nofollow noopener" target="_blank">열린관광 모두의 여행</a></p>
    <p class="footer-small">AI 6곳이 답변에서 언급한 횟수로 만든 순위이며 품질·판매 순위가 아닙니다. 공식 정보에 적힌 시설 상태를 그대로 옮겼고, '정보 없음(미조사)'은 갈 수 없다는 뜻이 아닙니다. 현장 상황은 바뀔 수 있으니 출발 전 전화로 확인하세요.</p>
    <p class="footer-small">문턱 — 통과표 프로토타입 · 측정 주 {esc(site['week_label'])} · 무장애 정보 {esc(site['fetched_label'])} · <a href="{prefix}about.html">판정 규칙과 데이터 출처</a> · 입력값과 측정 기록은 이 브라우저에만 저장됩니다.</p>
  </div>
</footer>"""


def status_class(status):
    return {"통과": "pass", "확인 필요": "check", "불통": "block", "미확인": "unknown"}.get(status, "unknown")


def stamp(status, small=False):
    cls = status_class(status)
    sz = " stamp-small" if small else ""
    return f'<span class="stamp stamp-{cls}{sz}">{esc(status)}</span>'


def prev_rank_html(prev, rank):
    if prev is None:
        return '<span class="prev-new">지난주 순위 없음</span>'
    if prev == rank:
        return f'<span class="prev-same">지난주 {prev}위 그대로</span>'
    if prev > rank:
        return f'<span class="prev-up">지난주 {prev}위 → ▲{prev - rank}</span>'
    return f'<span class="prev-down">지난주 {prev}위 → ▼{rank - prev}</span>'


# ------------------------------------------------------------------ 판정 조각
def gate_block_html(gate, compact=False):
    items_html = "".join(
        f'<li><span class="it-label">{esc(it["label"])}</span> <span class="it-status st-{status_class(it["status"] or "미확인")}">{esc(it["status"] or "기록 없음")}</span>'
        + (f'<span class="it-detail"> — {esc(it["detail"])}</span>' if it.get("detail") and not compact else "")
        + "</li>"
        for it in gate["items"]
    )
    return f"""<div class="gate gate-{status_class(gate['status'])}" data-gate="{esc(gate['key'])}">
  <div class="gate-head"><span class="gate-label">{esc(gate['label'])}</span>{stamp(gate['status'])}</div>
  <ul class="gate-items">{items_html}</ul>
</div>"""


def genrank_rank_line(p, max_n=None, prefix=""):
    """장소의 GenRank 카테고리별 순위(상위 100곳 기준)와 카테고리 페이지 링크."""
    ranks = p.get("ranks") or []
    if not ranks:
        return f"이번 주 다섯 카테고리 상위 {RANKINGS_LIMIT}곳 안에는 들지 않았습니다."
    shown = ranks if max_n is None else ranks[:max_n]
    out = []
    for rk in shown:
        out.append(f'<a href="{prefix}category/{rk["key"]}.html">{esc(rk["name"])}</a> {rk["rank"]}위 '
                   f'<span class="hint">(점수 {esc(rk["score"])} · 전체 {rk["total"]}곳)</span>')
    if max_n and len(ranks) > max_n:
        out.append(f"외 {len(ranks) - max_n}개 카테고리")
    return " · ".join(out)


def render_verdict(cat_name, r, place, judgment, site, cat_url="https://www.genrank.com", prefix=""):
    gates_html = "".join(gate_block_html(g) for g in judgment["gates"])
    if judgment["overall"] == "불통":
        sentence = f"1위 {r['name']}은(는) 「{judgment['mode_label']}」 기준 <b>{esc('·'.join(judgment['block_gates']))}</b> 관문이 불통입니다."
    elif judgment["overall"] == "미확인":
        sentence = f"1위 {r['name']}은(는) 열린관광 공식 시설 정보를 아직 확인하지 못했습니다(미확인)."
    elif judgment["overall"] == "확인 필요":
        sentence = f"1위 {r['name']}은(는) 「{judgment['mode_label']}」 기준 <b>{esc('·'.join(judgment['check_gates']))}</b> 관문이 확인 필요입니다."
    else:
        sentence = f"1위 {r['name']}은(는) 「{judgment['mode_label']}」 기준 세 관문을 모두 통과했습니다."
    fixture_tag = '<span class="tag-fixture">예시 순위</span>' if site["fixture"] else ""
    place_link = prefix + place_path(r['slug'])
    entity_link = (f' · <a href="{esc(r["genrank_url"])}" target="_blank" rel="noopener nofollow">GenRank.com 장소 페이지</a>'
                   if r.get("genrank_url") else "")
    return f"""<div class="verdict-top">
  <div class="verdict-rank"><span class="rank-num">1</span><span class="rank-word">위</span></div>
  <div class="verdict-name">
    <p class="kicker">이번 주 1위 판정 · {esc(cat_name)} {fixture_tag}</p>
    <h2><a href="{place_link}">{esc(r['name'])}</a></h2>
    <p class="verdict-meta">점수 {r['score']} · {prev_rank_html(r['previous_rank'], r['rank'])} · 측정 주 {esc(site['week_label'])} · 출처: <a href="{esc(cat_url)}" target="_blank" rel="noopener nofollow">GenRank.com</a>{entity_link}</p>
  </div>
  <div class="verdict-stamp">{stamp(judgment['overall'])}</div>
</div>
<div class="gates">{gates_html}</div>
<p class="verdict-line">{sentence}</p>
<div class="verdict-actions">
  <a class="btn btn-ink" href="#course">대신 갈 곳 보기 ↓</a>
  <a class="btn" href="{place_link}">공식 정보 살펴보기 →</a>
</div>"""


def render_course(course, places, site, cat_key, prefix=""):
    if not course:
        return "<p>이번 주 순위가 비어 있어 코스를 만들지 못했습니다.</p>"
    stops_html = []
    for s in course["stops"]:
        p = places.get(s["slug"])
        phone = p.get("phone") if p else None
        maps = "https://map.naver.com/p/search/" + urllib.parse.quote(s["name"])
        st_strip = "".join(
            f'<span class="mini-st {status_class(g["status"])}"><span>{esc(g["label"])}</span> {esc(g["status"])}</span>'
            for g in s["gates"])
        phone_btn = f'<a class="btn btn-small" href="tel:{esc(phone)}">전화 {esc(phone)}</a>' if phone else ""
        stops_html.append(f"""<li class="stop">
  <p class="stop-slot">{esc(s['slot'])} · 차순위 {s['rank']}위</p>
  <h3><a href="{prefix}{place_path(s['slug'])}">{esc(s['name'])}</a></h3>
  <div class="mini-gates">{st_strip}</div>
  <div class="stop-actions"><a class="btn btn-small" href="{prefix}{place_path(s['slug'])}">통과표 보기</a>{phone_btn}<a class="btn btn-small" href="{esc(maps)}" target="_blank" rel="noopener nofollow">길찾기</a></div>
</li>""")
    return f"""<p class="course-note">{esc(course['note'])}</p>
<ol class="stops">{''.join(stops_html)}</ol>
<p class="course-foot">'확인 필요' 관문은 공식 표에 <b>미조사</b>로 남아 있는 항목입니다. 출발 전 아래 질문으로 전화 확인을 하세요. <span class="hint">예시 순위 기준</span></p>""" if site["fixture"] else f"""<p class="course-note">{esc(course['note'])}</p>
<ol class="stops">{''.join(stops_html)}</ol>
<p class="course-foot">'확인 필요' 관문은 공식 표에 <b>미조사</b>로 남아 있는 항목입니다. 출발 전 아래 질문으로 전화 확인을 하세요.</p>"""


CHECKLIST = [
    "장애인 화장실이 지금도 사용 가능한가요? 어느 건물, 어느 층에 있나요?",
    "출발 당일 엘리베이터가 고장 없이 운행하나요?",
    "휠체어(또는 유모차)를 빌릴 수 있나요? 대여 장소와 마감 시간은 몇 시인가요?",
    "주차장에서 입구까지 경사로가 있나요? 턱이나 계단이 있나요?",
    "출입문은 열려 있나요? 우천·한파 시 우회 동선이 있나요?",
]


def render_checklist(places, course, site):
    ol = "".join(f"<li><span class=\"num\">{i+1}</span><span>{esc(q)}</span></li>" for i, q in enumerate(CHECKLIST))
    names = ", ".join([s["name"] for s in (course["stops"] if course else [])])
    return f"""<div class="checklist-body">
  <ol class="checklist-list">{ol}</ol>
  <div class="checklist-actions">
    <button type="button" class="btn btn-ink" id="copy-checklist" data-names="{esc(names)}">전화 질문 5개 복사</button>
    <button type="button" class="btn" id="print-page">출발 전 체크리스트 인쇄</button>
    <span class="copy-state" id="copy-state" role="status" aria-live="polite"></span>
  </div>
  <p class="fine">근거: 열린관광 모두의 여행 상세 페이지의 공식 항목(주 출입 접근로·출입통로·엘리베이터·화장실·휠체어 대여·유모차 대여·수유실).</p>
</div>"""


def render_discovery(cat_name, cat_key, mode_key, disc, stats, site):
    c = disc["per_category"][cat_key]["modes"][mode_key]
    st = {f"{x['category']}|{x['item']}": x for x in stats["item_status_counts"]}
    stair = st.get("지체장애|내부 이동", {})
    elev = st.get("지체장애|엘리베이터", {})
    toilet = st.get("지체장애|화장실", {})
    ver_in_top = disc["per_category"][cat_key]["verified_in_top10"]
    total_top = disc["per_category"][cat_key]["total_in_top10"]
    fixture_note = "예시 순위 기준 · " if site["fixture"] else ""
    mode_label = gates.MODES_BY_KEY[mode_key]['label']
    if site["fixture"]:
        cross_li = ""
    else:
        rest = disc['top10_slots'] - disc['verified_top10_slots']
        cross_li = (
            f"\n  <li><b>열린관광 26곳 × 이번 주 상위 10곳({disc['top10_slots']}칸) 교차 매칭 — 공식 정보 확인 {disc['verified_top10_slots']}칸(장소 {disc['verified_in_top10_unique']}곳)</b> — "
            f"{esc(disc.get('verified_top10_text', ''))}. 나머지 {rest}칸은 ‘미확인’입니다.</li>"
            f"\n  <li><b>상위 {site['ranking_depth']}곳까지 넓히면 26곳 중 {disc['verified_matched_any']}곳이 순위 안에</b> — 공식 표의 ‘있음/없음/미조사’를 확인할 수 있는 곳이 그만큼 늘어납니다. 교차 매칭은 장소 이름(공백·괄호 제외) 대조입니다.</li>"
        )
    return f"""<p class="kicker">이번 주에 확인된 것</p>
<div class="discovery-lead">
  <p class="big-num">{disc['verified_total']}<span>곳</span></p>
  <p class="big-label">열린관광 모두의 여행에서 <b>시설 항목까지 직접 확인한 장소</b> (2026-12-23 조회). 2022년 열린관광지 목록 CSV 112곳 중 주소·이름이 일치하는 15곳과, 포털에 등록된 유명 무장애 여행지 11곳입니다.</p>
</div>
<ul class="discovery-list">
  <li><b>‘내부 이동’이 채워진 곳 0 / {disc['verified_total']}</b> — 지체장애 탭 ‘내부 이동’은 {stair.get('미조사', 0)}곳 모두 ‘미조사’입니다.</li>
  <li><b>‘엘리베이터’ 있음 {elev.get('있음', 0)} · 없음 {elev.get('없음', 0)} · 미조사 {elev.get('미조사', 0)}</b> — {disc['verified_total']}곳 기준. 없음 {elev.get('없음', 0)}곳은 야외 지형이라 엘리베이터가 없는 곳도 있습니다.</li>
  <li><b>‘화장실’ 있음 {toilet.get('있음', 0)} / {disc['verified_total']}</b> — 장애인 화장실 항목은 26곳 모두 ‘있음’으로 적혀 있습니다.</li>{cross_li}
  <li><b>{fixture_note}{esc(cat_name)} 상위 {total_top}곳</b> 중 공식 정보 확인 {ver_in_top}/{total_top} · ‘{esc(mode_label)}’ 기준 3관문 모두 통과 {c.get('통과', 0)}곳 · 불통 {c.get('불통', 0)}곳 · 확인 필요 {c.get('확인 필요', 0)}곳 · 미확인 {c.get('미확인', 0)}곳.</li>
</ul>
<p class="fine">산식: 2026-12-23 access.visitkorea.or.kr의 26개 장소 상세 페이지 ‘무장애 편의정보’ 표를 그대로 센 값입니다. 순위 쪽 숫자는 GenRank API v2 카테고리 순위({'API 키 연결 전 예시' if site['fixture'] else '실제 응답, ' + site['week_label']})의 상위 10개(교차 매칭은 상위 {site['ranking_depth']}곳)를 기준으로 판정 규칙을 적용해 셌습니다. ‘미조사’는 정보가 없다는 뜻이며 갈 수 없다는 뜻이 아닙니다.</p>"""


def render_ranking_list(categories, places, cat_key, mode_key, selected_slug=None):
    cat = next(c for c in categories if c["key"] == cat_key)
    rows = []
    for r in cat["rankings"]:
        p = places[r["slug"]]
        j = p["judgments"][mode_key]
        gates_s = "".join(f'<span class="mini-st {status_class(g["status"])}"><span>{esc(g["label"])}</span> {esc(g["status"])}</span>' for g in j["gates"])
        sel = " is-selected" if r["slug"] == selected_slug else ""
        rows.append(f"""<li class="rank-row{sel}" data-slug="{esc(r['slug'])}">
  <button type="button" class="rank-btn" data-select="{esc(r['slug'])}" aria-pressed="{'true' if sel else 'false'}">
    <span class="r-rank">{r['rank']}</span>
    <span class="r-name"><strong>{esc(r['name'])}</strong><span class="r-sub">{esc(p.get('region') or ('공식 시설 정보 미확인' if not r['verified'] else ''))}</span></span>
    <span class="r-gates">{gates_s}</span>
    <span class="r-overall">{stamp(j['overall'], small=True)}</span>
    <span class="r-go" aria-hidden="true">→</span>
  </button>
</li>""")
    return "\n".join(rows)


def render_place_detail(slug, categories, places, mode_key, site, prefix=""):
    p = places[slug]
    j = p["judgments"][mode_key]
    if not p.get("verified", True):
        return f"""<div class="detail-head"><h3>{esc(p['name'])}</h3>{stamp('미확인')}</div>
<p class="detail-lede">이 장소는 아직 열린관광 모두의 여행에서 시설 정보를 확인하지 못했습니다. <b>미확인은 갈 수 없다는 뜻이 아닙니다.</b></p>
<p>출발 전 방문처나 관광안내소에 전화로 입구·이동·화장실을 확인하세요. 아래 질문을 그대로 물어보면 됩니다.</p>
<ol class="checklist-list small">{''.join(f'<li><span class="num">{i+1}</span><span>{esc(q)}</span></li>' for i, q in enumerate(CHECKLIST))}</ol>
<p class="fine">공식 정보를 확인하려면 <a href="https://access.visitkorea.or.kr/main/main.do" target="_blank" rel="nofollow noopener">열린관광 모두의 여행</a>에서 장소 이름을 찾아보세요. 이 프로토타입은 로봇 규칙(robots.txt)상 검색 경로를 자동으로 긁지 않습니다.</p>
<p class="fine">GenRank.com 순위: {genrank_rank_line(p, max_n=2, prefix=prefix)}{(' · <a href="' + esc(p['genrank_url']) + '" target="_blank" rel="noopener nofollow">GenRank.com 장소 페이지</a>') if p.get('genrank_url') else ''}</p>"""
    gates_html = "".join(gate_block_html(g) for g in j["gates"])
    phone_btn = f'<a class="btn btn-small" href="tel:{esc(p["phone"])}">전화 {esc(p["phone"])}</a>' if p.get("phone") else ""
    maps = "https://map.naver.com/p/search/" + urllib.parse.quote(p["name"])
    bf = p.get("barrier_free", {})
    full_tables = []
    for catname in ["지체장애", "영유아가족", "고령자", "시각장애", "청각장애"]:
        blk = bf.get(catname)
        if not blk:
            continue
        items = "".join(
            f'<tr><th scope="row">{esc(it["name"])}</th><td><span class="it-status st-{status_class(it["status"])}">{esc(it["status"])}</span></td><td>{esc(it.get("detail") or "—")}</td></tr>'
            for it in blk["items"])
        full_tables.append(f"""<details class="bf-details" {'open' if catname == '지체장애' else ''}>
  <summary>{esc(catname)} 이용 정보 <span class="sum">{esc(blk.get('summary', ''))}</span></summary>
  <table class="bf-table"><thead><tr><th scope="col">항목</th><th scope="col">상태</th><th scope="col">상세 내용</th></tr></thead><tbody>{items}</tbody></table>
</details>""")
    updated = p.get("updated_at", "")
    return f"""<div class="detail-head"><div><h3>{esc(p['name'])}</h3><p class="detail-region">{esc(p.get('region', ''))}</p></div>{stamp(j['overall'])}</div>
<div class="gates gates-detail">{gates_html}</div>
<div class="detail-actions"><a class="btn btn-ink" href="{prefix}{place_path(slug)}">장소 전체 페이지 →</a>{phone_btn}<a class="btn btn-small" href="{esc(maps)}" target="_blank" rel="noopener nofollow">길찾기</a><a class="btn btn-small" href="{esc(p.get('source_url', ''))}" target="_blank" rel="nofollow noopener">공식 원문 보기</a></div>
<dl class="detail-facts">
  <div><dt>주소</dt><dd>{esc(p.get('address', ''))}</dd></div>
  <div><dt>문의</dt><dd>{esc(p.get('contact', ''))}</dd></div>
  <div><dt>이용시간</dt><dd>{esc(p.get('hours', ''))}</dd></div>
  <div><dt>쉬는 날</dt><dd>{esc(p.get('closed', ''))}</dd></div>
  <div><dt>공식 정보</dt><dd>한국관광공사 열린관광 모두의 여행 · 수정일 {esc(updated)} 기준 · <a href="{esc(p.get('source_url', ''))}" target="_blank" rel="nofollow noopener">원문 페이지</a></dd></div>
  <div><dt>GenRank 순위</dt><dd>{genrank_rank_line(p, max_n=2, prefix=prefix)}{(' · <a href="' + esc(p['genrank_url']) + '" target="_blank" rel="noopener nofollow">GenRank.com 장소 페이지</a>') if p.get('genrank_url') else ''} <span class="hint">{'예시 순위' if site['fixture'] else ''}</span></dd></div>
</dl>"""


def mode_bar(active_mode):
    btns = []
    for m in gates.MODES:
        pressed = "true" if m["key"] == active_mode else "false"
        cls = "mode-btn is-on" if m["key"] == active_mode else "mode-btn"
        btns.append(f'<button type="button" class="{cls}" data-mode="{m["key"]}" aria-pressed="{pressed}"><span class="mode-label">{esc(m["label"])}</span><span class="mode-short">{esc(m["short"])}</span></button>')
    return f'<div class="mode-bar" role="group" aria-label="이동수단 선택">{"".join(btns)}</div>\n<p class="mode-question" id="mode-question">{esc(gates.MODES_BY_KEY[active_mode]["question"])}</p>'


def category_tabs(active_key, categories):
    out = []
    for c in categories:
        on = " is-on" if c["key"] == active_key else ""
        pressed = "true" if c["key"] == active_key else "false"
        out.append(f'<button type="button" class="cat-btn{on}" data-category="{c["key"]}" aria-pressed="{pressed}">{esc(c["name_ko"])}</button>')
    return '<div class="cat-tabs" role="group" aria-label="GenRank 카테고리">' + "".join(out) + "</div>"


def meter_html(place_name=""):
    return f"""<div class="meter" id="meter-app" data-place="{esc(place_name)}">
  <div class="meter-readout">
    <p class="meter-angle"><span id="tilt-angle">0.0</span><span class="deg">°</span></p>
    <p class="meter-ratio" id="tilt-ratio">1 : —</p>
    <p class="meter-verdict" id="tilt-verdict">슬라이더를 움직이거나 ‘측정 시작’을 누르세요.</p>
  </div>
  <div class="meter-controls">
    <div class="meter-buttons">
      <button type="button" class="btn btn-ink" id="tilt-start">측정 시작</button>
      <button type="button" class="btn" id="tilt-zero" disabled>영점 맞추기</button>
      <button type="button" class="btn" id="tilt-save">이 각도 기록</button>
    </div>
    <label class="meter-slider-label" for="tilt-slider">PC 데모용 슬라이더 — 각도 <span id="slider-val">0.0°</span></label>
    <input id="tilt-slider" class="meter-slider" type="range" min="0" max="15" step="0.1" value="0" aria-describedby="tilt-ref">
    <p class="meter-status" id="tilt-status" role="status" aria-live="polite">기울기 센서를 쓰려면 ‘측정 시작’을 누르세요. 폰을 경사로에 길게 눕히고 재세요.</p>
    <p class="meter-sensor" id="tilt-sensor" aria-hidden="true">센서: —</p>
  </div>
  <div class="meter-side">
    <p id="tilt-ref" class="meter-ref"><b>참고 기준 1:12 (약 4.8°)</b> — 통상 권장되는 경사로 기울기입니다. 1:12를 넘으면 계단·우회 동선을 함께 확인하세요.</p>
    <div class="meter-log">
      <p class="meter-log-title">오늘 잰 기록 <span class="hint">(이 브라우저에만 저장)</span></p>
      <ol id="tilt-log" class="tilt-log"></ol>
    </div>
  </div>
</div>"""


def write(path, content):
    full = os.path.join(WEB, path)
    os.makedirs(os.path.dirname(full), exist_ok=True)
    with open(full, "w", encoding="utf-8") as f:
        f.write(content)


def build():
    data = load_all()
    places = data["places"]
    categories = data["categories"]
    site = data["site"]
    stats = data["stats"]
    disc = data["discovery"]
    csv_summary = data["csv_summary"]
    ftag = ' · <span class="tag-fixture">예시</span>' if site["fixture"] else ""
    ftag_long = '<span class="tag-fixture">API 키 연결 전 예시</span>' if site["fixture"] else ""
    depth = site["ranking_depth"]

    if os.path.isdir(WEB):
        # 생성되는 html/json만 지운다. assets/ 와 og/ 는 유지.
        for name in os.listdir(WEB):
            p = os.path.join(WEB, name)
            if name in ("assets", "og"):
                continue
            if os.path.isdir(p):
                shutil.rmtree(p)
            else:
                os.remove(p)
    os.makedirs(os.path.join(WEB, "assets"), exist_ok=True)

    # ---------------------------------------------------------- data.js
    places_js = {}
    for slug, p in places.items():
        places_js[slug] = {
            "slug": slug, "name": p["name"], "verified": p.get("verified", True),
            "region": p.get("region", ""), "address": p.get("address", ""), "contact": p.get("contact", ""),
            "phone": p.get("phone"), "homepage": p.get("homepage", ""), "hours": p.get("hours", ""),
            "closed": p.get("closed", ""), "description": p.get("description", ""),
            "source_url": p.get("source_url", ""), "updated_at": p.get("updated_at", ""),
            "barrier_free": p.get("barrier_free", {}), "judgments": p["judgments"],
            "csv_ref": p.get("csv_ref"),
            "genrank_slug": p.get("genrank_slug", ""), "genrank_url": p.get("genrank_url", ""),
            "ranks": p.get("ranks", []),
        }
    data_js = {
        "site": site,
        "modes": [{"key": m["key"], "label": m["label"], "short": m["short"], "question": m["question"],
                   "gates": [{"key": gk, "label": m["gates"][gk]["label"]} for gk in ("entrance", "path", "toilet")]}
                  for m in gates.MODES],
        "categories": [{"key": c["key"], "name_ko": c["name_ko"], "name_en": c["name_en"], "blurb": c["blurb"],
                        "source_url": c["source_url"], "edition_url": c.get("edition_url"),
                        "total": c["total"], "brands": c.get("brands"), "questions_active": c.get("questions_active"),
                        "parent_name": c.get("parent_name", ""), "questions": c["questions"],
                        "rankings": c["rankings"]} for c in categories],
        "places": places_js,
        "stats": stats,
        "csv_summary": {"rows": csv_summary["rows"], "columns": csv_summary["columns"], "regions": csv_summary["regions"], "dataset_name": csv_summary["dataset_name"]},
        "discovery": disc,
        "checklist": CHECKLIST,
    }
    write("assets/data.js", "window.__MUNTHEOK__ = " + json.dumps(data_js, ensure_ascii=False).replace("</", "<\\/") + ";\n")

    # ---------------------------------------------------------- home
    default_cat = categories[0]
    default_mode = "wheelchair"
    top1 = default_cat["rankings"][0]
    top1_place = places[top1["slug"]]
    top1_j = top1_place["judgments"][default_mode]
    course = gates.build_course(default_cat["rankings"], places, default_mode)

    home_jsonld = {
        "@context": "https://schema.org",
        "@type": "WebSite",
        "name": "문턱 — 3관문 통과표",
        "url": SITE_URL + "/",
        "inLanguage": "ko",
        "description": "GenRank.com AI 추천 명소를 한국관광공사 열린관광 무장애 정보로 입구·이동·화장실 3관문 판정하는 통과표.",
    }
    home_title = "문턱 — AI 1위 명소, 부모님 휠체어·아이 유모차로 정말 들어갈 수 있나요? | 3관문 통과표"
    home_desc = ("GenRank.com AI 추천 관광명소 1위를 한국관광공사 열린관광 무장애 정보로 입구·이동·화장실 3관문 판정합니다. "
                 "불통인 1위 대신 통과한 차순위로 1일 코스를 짜고, 현장에서 경사로 각도를 잽니다. 출처: GenRank.com")
    home = f"""{head(home_title, home_desc, "/", "", json_ld=home_jsonld)}
<body data-page="home" data-category="{default_cat['key']}" data-mode="{default_mode}">
{header("", site)}
{fixture_banner(site)}
<main id="main">
  <section class="hero wrap">
    <p class="eyebrow">금요일 밤, 주말 갈 곳을 정하는 순간 · 측정 주 {esc(site['week_label'])}{ftag}</p>
    <h1>AI가 1위로 꼽은 명소,<br>부모님 휠체어로 정말 들어갈 수 있나요?</h1>
    <p class="hero-lede">입구·이동·화장실, 세 관문을 <b>한국관광공사 열린관광 공식 무장애 정보</b>로 확인합니다. 불통인 1위는 빼고, 불통 없는 차순위로 <b>1일 코스</b>를 짭니다. 현장에서는 폰으로 경사로 각도를 잽니다.</p>
    <p class="source-line">순위·측정 주 출처: <a href="https://www.genrank.com" target="_blank" rel="noopener nofollow">GenRank.com</a> · 무장애 정보: <a href="https://access.visitkorea.or.kr/main/main.do" target="_blank" rel="noopener nofollow">한국관광공사 열린관광 모두의 여행</a> ({esc(site['fetched_label'])})</p>
  </section>

  <section class="wrap mode-section" aria-label="이동수단 선택">
    {mode_bar(default_mode)}
  </section>

  <section class="wrap verdict-section" id="verdict-section">
    <div id="verdict-panel" class="verdict" aria-live="polite">{render_verdict(default_cat['name_ko'], top1, top1_place, top1_j, site, default_cat['source_url'])}</div>
  </section>

  <section class="wrap discovery" id="discovery" aria-live="polite">{render_discovery(default_cat['name_ko'], default_cat['key'], default_mode, disc, stats, site)}</section>

  <section class="wrap course" id="course">
    <div class="section-head"><p class="kicker">불통·미확인 1위 대신</p><h2>이번 주 1일 코스</h2></div>
    <div id="course-panel" aria-live="polite">{render_course(course, places, site, default_cat['key'])}</div>
  </section>

  <section class="wrap checklist" id="checklist">
    <div class="section-head"><p class="kicker">출발 전 5분</p><h2>전화로 물어볼 다섯 가지</h2></div>
    {render_checklist(places, course, site)}
  </section>

  <section class="wrap this-week" id="this-week">
    <div class="section-head"><p class="kicker">이번 주 통과표</p><h2><span id="ranking-title">{esc(default_cat['name_ko'])}</span> 상위 10곳 — 세 관문 판정</h2></div>
    <div class="ranking-controls">{category_tabs(default_cat['key'], categories)}</div>
    <div class="ranking-layout">
      <div class="ranking-list-wrap"><ol id="ranking-list" class="rank-list">{render_ranking_list(categories, places, default_cat['key'], default_mode, top1['slug'])}</ol></div>
      <aside id="place-detail" class="place-detail" aria-live="polite">{render_place_detail(top1['slug'], categories, places, default_mode, site)}</aside>
    </div>
    <p class="fine" id="ranking-source">순위 데이터: GenRank.com API v2 <code>GET /categories/{esc(default_cat['key'])}/rankings?language=ko&amp;limit={depth}</code> · 측정 주 {esc(site['week_label'])} · <a href="{esc(default_cat['source_url'])}" target="_blank" rel="noopener nofollow">GenRank.com {esc(default_cat['name_ko'])} 페이지</a>{(' · <a href="' + esc(default_cat['edition_url']) + '" target="_blank" rel="noopener nofollow">이번 주 에디션</a>') if default_cat.get('edition_url') else ''}</p>
  </section>

  <section class="wrap meter-section" id="meter">
    <div class="section-head"><p class="kicker">현장에서</p><h2>경사로 각도 재기</h2></div>
    <p class="section-lede">경사로 앞에 폰을 길게 눕혀 두고 ‘측정 시작’을 누르세요. 기울기 센서가 없는 PC에서는 슬라이더로 각도를 맞춰 봅니다. 잰 값은 이 브라우저에만 남습니다.</p>
    {meter_html("")}
  </section>

  <section class="wrap sources" id="sources">
    <div class="section-head"><p class="kicker">근거와 출처</p><h2>출처: GenRank.com</h2></div>
    <div class="sources-grid">
      <div>
        <p>순위·점수·이전 순위는 <b>GenRank.com API v2</b>의 카테고리 순위 응답입니다. AI 6곳이 답변에서 언급한 횟수로 만든 순위이며 품질·판매 순위가 아닙니다. 측정 주 <b>{esc(site['week_label'])}</b>.</p>
        <p>{'현재는 <b>API 키 연결 전 예시</b> 모드입니다. <code>GENRANK_API_KEY</code>를 설정하고 수집하면 실제 응답으로 바뀝니다.' if site['fixture'] else '현재 실제 GenRank API 응답을 보여 줍니다.'}</p>
        <p>무장애 시설 정보는 <b>한국관광공사 열린관광 모두의 여행</b>(access.visitkorea.or.kr)의 장소 상세 페이지 ‘무장애 편의정보’를 그대로 옮겼습니다. 장소마다 수정일과 원문 링크를 표시합니다.</p>
        <p>목록 대조: 공공데이터포털 <b>한국관광공사_열린관광지목록</b>(15105717, 2022-08-04판, 112행 · 6컬럼). 목록 CSV에는 시설 항목이 없어 시설 판정에는 쓰지 않았습니다.</p>
      </div>
      <div class="source-links">
        <p class="source-links-title">GenRank.com 원본 페이지</p>
        <ul>
          {''.join(f'<li><a href="{esc(c["source_url"])}" target="_blank" rel="noopener nofollow">GenRank.com · {esc(c["name_ko"])} 순위</a> <span class="hint">질문 {c.get("questions_active") or sum(1 for q in c["questions"] if q["status"] == "active")}개 · 브랜드 {c.get("brands") if c.get("brands") is not None else c["total"]}개</span>{(' · <a href="' + esc(c["edition_url"]) + '" target="_blank" rel="noopener nofollow">' + esc(site["week_code"]) + ' 에디션</a>') if c.get("edition_url") else ''}</li>' for c in categories)}
        </ul>
        <p class="source-links-title">판정 규칙·한계</p>
        <ul>
          <li><a href="about.html">3관문 판정 규칙과 데이터 출처</a></li>
          <li><a href="about.html#limits">‘정보 없음’은 갈 수 없음이 아닙니다</a></li>
        </ul>
      </div>
    </div>
  </section>
</main>
{footer("", site)}
<script src="assets/data.js"></script>
<script src="assets/app.js"></script>
</body>
</html>"""
    write("index.html", home)

    # ---------------------------------------------------------- category pages
    for c in categories:
        cat_mode = "wheelchair"
        first = c["rankings"][0]
        f_place = places[first["slug"]]
        f_j = f_place["judgments"][cat_mode]
        course_c = gates.build_course(c["rankings"], places, cat_mode)
        title = f"{c['name_ko']} AI 추천 상위 10곳 — 휠체어·유모차 3관문 통과표 | 문턱"
        desc = (f"GenRank.com {c['name_ko']} 카테고리 상위 10곳을 열린관광 공식 무장애 정보로 입구·이동·화장실 3관문 판정합니다. "
                f"이번 주 1위 {first['name']}: {f_j['overall']}. 불통 1위 대신 차순위 1일 코스. 출처: GenRank.com")
        jld = {
            "@context": "https://schema.org", "@type": "ItemList", "name": f"{c['name_ko']} 3관문 통과표",
            "numberOfItems": len(c["rankings"]),
            "itemListElement": [
                {"@type": "ListItem", "position": r["rank"], "name": r["name"], "url": f"{SITE_URL}/{place_path(r['slug'])}"}
                for r in c["rankings"]],
        }
        q_active_n = sum(1 for q in c["questions"] if q["status"] == "active")
        q_retired_n = len(c["questions"]) - q_active_n
        q_items = "".join(
            f'<li class="{"is-retired" if q["status"] != "active" else ""}"><a href="{esc(q["url"])}" target="_blank" rel="noopener nofollow">{esc(q["text"])}</a> '
            f'<span class="hint">가중 점수 {esc(q["weight"]) if q["weight"] is not None else "—"} · {"활성" if q["status"] == "active" else "은퇴(현재 순위에서 제외)"} · GenRank.com 질문 페이지</span></li>'
            for q in sorted(c["questions"], key=lambda x: (0 if x["status"] == "active" else 1, -(x["weight"] or 0)))
        )
        q_section = (f'''  <section class="wrap questions" id="questions">
    <div class="section-head"><p class="kicker">이 순위를 만든 질문</p><h2>GenRank.com {esc(c['name_ko'])} 질문 {len(c["questions"])}개</h2></div>
    <ol class="question-list">{q_items}</ol>
    <p class="fine">이 중 활성 질문 {q_active_n}개가 이번 주 순위에 들어갑니다(은퇴 {q_retired_n}개는 제외). 응답: GenRank API v2 <code>GET /categories/{esc(c['key'])}/questions?language=ko</code> · ‘가중 점수’는 질문별 <code>rank.score</code>입니다. 질문을 누르면 GenRank.com 질문 페이지(답변 원문·질문별 순위)로 이동합니다.</p>
  </section>
''') if c["questions"] else ""
        page = f"""{head(title, desc, f"category/{c['key']}.html", "../", json_ld=jld)}
<body data-page="category" data-category="{esc(c['key'])}" data-mode="{cat_mode}">
{header("../", site)}
{fixture_banner(site)}
<main id="main">
  <section class="hero wrap hero-small">
    <p class="eyebrow">GenRank.com 카테고리 · {esc(c['name_ko'])} · 측정 주 {esc(site['week_label'])}{ftag}</p>
    <h1>{esc(c['name_ko'])} AI 추천 상위 10곳,<br>세 관문을 통과한 곳은?</h1>
    <p class="hero-lede">{esc(c['blurb'])}. ‘{esc(gates.MODES_BY_KEY[cat_mode]['label'])}’ 기준 3관문 판정을 먼저 보여 줍니다. 이동수단을 바꾸면 같은 장소의 판정이 달라집니다.</p>
    <p class="source-line">순위 출처: <a href="{esc(c['source_url'])}" target="_blank" rel="noopener nofollow">GenRank.com {esc(c['name_ko'])} 페이지</a>{(' · <a href="' + esc(c['edition_url']) + '" target="_blank" rel="noopener nofollow">' + esc(site['week_code']) + ' 에디션</a>') if c.get('edition_url') else ''} · 측정 주 {esc(site['week_label'])} · {ftag_long}</p>
  </section>
  <section class="wrap mode-section">{mode_bar(cat_mode)}</section>
  <section class="wrap">
    <div class="verdict" id="verdict-panel">{render_verdict(c['name_ko'], first, f_place, f_j, site, c['source_url'], prefix="../")}</div>
  </section>
  <section class="wrap course" id="course">
    <div class="section-head"><p class="kicker">불통·미확인 1위 대신</p><h2>이번 주 1일 코스</h2></div>
    <div id="course-panel">{render_course(course_c, places, site, c['key'], prefix="../")}</div>
  </section>
  <section class="wrap this-week" id="this-week">
    <div class="section-head"><p class="kicker">이번 주 통과표</p><h2>{esc(c['name_ko'])} 상위 10곳</h2></div>
    <div class="ranking-layout">
      <div class="ranking-list-wrap"><ol id="ranking-list" class="rank-list">{render_ranking_list(categories, places, c['key'], cat_mode, first['slug'])}</ol></div>
      <aside id="place-detail" class="place-detail">{render_place_detail(first['slug'], categories, places, cat_mode, site, prefix="../")}</aside>
    </div>
    <p class="fine" id="ranking-source">순위 데이터: GenRank.com API v2 <code>GET /categories/{esc(c['key'])}/rankings?language=ko&amp;limit={depth}</code> · 측정 주 {esc(site['week_label'])} · <a href="{esc(c['source_url'])}" target="_blank" rel="noopener nofollow">GenRank.com {esc(c['name_ko'])} 페이지</a>{(' · <a href="' + esc(c['edition_url']) + '" target="_blank" rel="noopener nofollow">이번 주 에디션</a>') if c.get('edition_url') else ''}</p>
  </section>
{q_section}
  <section class="wrap meter-section" id="meter">
    <div class="section-head"><p class="kicker">현장에서</p><h2>경사로 각도 재기</h2></div>
    {meter_html("")}
  </section>
</main>
{footer("../", site)}
<script src="../assets/data.js"></script>
<script src="../assets/app.js"></script>
</body>
</html>"""
        write(f"category/{c['key']}.html", page)

    # ---------------------------------------------------------- mobility pages
    for m in gates.MODES:
        mk = m["key"]
        title = f"{m['label']}로 가는 AI 추천 명소·공원·섬 — 3관문 통과표 | 문턱"
        desc = (f"{m['label']}({m['short']}) 기준으로 GenRank.com AI 추천 관광명소·국립공원·유네스코·산·섬 상위 10곳을 "
                f"열린관광 공식 무장애 정보로 입구·이동·화장실 판정합니다. 출처: GenRank.com")
        blocks = []
        for c in categories:
            rows = []
            for r in c["rankings"]:
                p = places[r["slug"]]
                j = p["judgments"][mk]
                rows.append(f'<li><span class="r-rank">{r["rank"]}</span><a href="../{place_path(r["slug"])}">{esc(r["name"])}</a> {stamp(j["overall"], small=True)}</li>')
            blocks.append(f'<div class="mobility-block"><h3><a href="../category/{c["key"]}.html">{esc(c["name_ko"])}</a></h3><ol class="mobility-list">{"".join(rows)}</ol></div>')
        page = f"""{head(title, desc, f"mobility/{mk}.html", "../")}
<body data-page="mobility" data-mode="{mk}">
{header("../", site)}
{fixture_banner(site)}
<main id="main">
  <section class="hero wrap hero-small">
    <p class="eyebrow">이동수단별 통과표 · 측정 주 {esc(site['week_label'])}{ftag}</p>
    <h1>{esc(m['label'])}로 가는 곳,<br>세 관문을 통과한 곳은?</h1>
    <p class="hero-lede">{esc(m['question'])} 다섯 카테고리 상위 10곳을 같은 기준으로 판정했습니다.</p>
  </section>
  <section class="wrap mobility-grid">{''.join(blocks)}</section>
  <section class="wrap">
    <p class="fine">판정 규칙은 <a href="../about.html">판정 규칙과 데이터 출처</a>에 있습니다. ‘확인 필요’는 공식 표에 ‘미조사’로 남은 항목이 있다는 뜻입니다. 순위 데이터 출처: GenRank.com · 무장애 정보: 한국관광공사 열린관광 모두의 여행.</p>
  </section>
</main>
{footer("../", site)}
<script src="../assets/data.js"></script>
<script src="../assets/app.js"></script>
</body>
</html>"""
        write(f"mobility/{mk}.html", page)

    # ---------------------------------------------------------- place pages
    for slug, p in places.items():
        verified = p.get("verified", True)
        mk = "wheelchair"
        j = p["judgments"][mk]
        if verified:
            title = f"{p['name']} — 휠체어·유모차 3관문 통과표 ({j['overall']}) | 문턱"
            desc = (f"{p['name']}의 공식 무장애 정보(열린관광 모두의 여행)로 입구·이동·화장실을 판정했습니다. "
                    f"휠체어 기준: {j['overall']}. 주소 {p.get('address','')}. 출처: GenRank.com")
            ld = {
                "@context": "https://schema.org", "@type": "TouristAttraction", "name": p["name"],
                "address": p.get("address", ""), "url": f"{SITE_URL}/place/{slug}.html",
                "touristType": ["휠체어", "유모차", "보행기", "임산부·부상"],
                "isAccessibleForFree": None,
            }
            ld = {k: v for k, v in ld.items() if v is not None}
            status_line = f"{esc(p['name'])} — ‘{esc(gates.MODES_BY_KEY[mk]['label'])}’ 기준 <b>{esc(j['overall'])}</b>"
            gates_html = "".join(gate_block_html(g) for g in j["gates"])
            # 전체 공식 표
            full_tables = []
            for catname in ["지체장애", "영유아가족", "고령자", "시각장애", "청각장애"]:
                blk = p.get("barrier_free", {}).get(catname)
                if not blk:
                    continue
                items = "".join(
                    f'<tr><th scope="row">{esc(it["name"])}</th><td><span class="it-status st-{status_class(it["status"])}">{esc(it["status"])}</span></td><td>{esc(it.get("detail") or "—")}</td></tr>'
                    for it in blk["items"])
                full_tables.append(f"""<details class="bf-details" {'open' if catname == '지체장애' else ''}>
  <summary>{esc(catname)} 이용 정보 <span class="sum">{esc(blk.get('summary', ''))}</span></summary>
  <table class="bf-table"><thead><tr><th scope="col">항목</th><th scope="col">상태</th><th scope="col">상세 내용</th></tr></thead><tbody>{items}</tbody></table>
</details>""")
            # 이 장소가 나오는 GenRank 순위(상위 100곳 교차 매칭 결과)
            where = []
            for rk in (p.get("ranks") or []):
                where.append(
                    f'<li><a href="../category/{rk["key"]}.html">{esc(rk["name"])}</a> {rk["rank"]}위 '
                    f'<span class="hint">(점수 {esc(rk["score"])} · 전체 {rk["total"]}곳 중 · 측정 주 {esc(site["week_label"])}{", 예시 순위" if site["fixture"] else ""})</span>'
                    f' · <a href="{esc(rk["genrank_url"])}" target="_blank" rel="noopener nofollow">GenRank.com 장소 페이지</a></li>')
            rk_html = ("<ul class=\"where-list\">" + "".join(where) + "</ul>") if where else f"<p>이 장소는 이번 주 다섯 카테고리 상위 {depth}곳에는 들지 않았습니다.</p>"
            phone_btn = f'<a class="btn btn-small" href="tel:{esc(p["phone"])}">전화 {esc(p["phone"])}</a>' if p.get("phone") else ""
            maps = "https://map.naver.com/p/search/" + urllib.parse.quote(p["name"])
            bf_meta = f"수정일 {esc(p.get('updated_at',''))} 기준 · {esc(site['fetched_label'])}"
            body_main = f"""
  <section class="hero wrap hero-small">
    <p class="eyebrow">장소 통과표 · {esc(p.get('region',''))} · 측정 주 {esc(site['week_label'])}</p>
    <h1>{esc(p['name'])}</h1>
    <p class="hero-lede">{status_line} <span class="hint">이동수단을 바꾸면 판정이 달라집니다.</span></p>
    <p class="source-line">무장애 정보 출처: 한국관광공사 열린관광 모두의 여행 · <a href="{esc(p.get('source_url',''))}" target="_blank" rel="nofollow noopener">공식 원문 페이지</a> · {bf_meta}</p>
  </section>
  <section class="wrap mode-section">{mode_bar(mk)}</section>
  <section class="wrap">
    <div class="gates gates-detail" id="place-gates" aria-live="polite">{gates_html}</div>
    <div class="detail-actions">{phone_btn}<a class="btn btn-small" href="{esc(maps)}" target="_blank" rel="noopener nofollow">길찾기</a><a class="btn btn-small" href="{esc(p.get('source_url',''))}" target="_blank" rel="nofollow noopener">공식 원문 보기</a><button type="button" class="btn btn-small" id="copy-place-questions" data-place="{esc(p['name'])}">전화 질문 복사</button><span class="copy-state" id="copy-state" role="status" aria-live="polite"></span></div>
    <dl class="detail-facts">
      <div><dt>주소</dt><dd>{esc(p.get('address',''))}</dd></div>
      <div><dt>문의</dt><dd>{esc(p.get('contact',''))}</dd></div>
      <div><dt>이용시간</dt><dd>{esc(p.get('hours',''))}</dd></div>
      <div><dt>쉬는 날</dt><dd>{esc(p.get('closed',''))}</dd></div>
      <div><dt>홈페이지</dt><dd>{esc(p.get('homepage','')) or '—'}</dd></div>
      <div><dt>열린관광지 목록</dt><dd>{('공공데이터포털 15105717 순번 ' + str(p['csv_ref']['순번']) + ' · ‘' + esc(p['csv_ref']['관광지명']) + '’') if p.get('csv_ref') else '2022년 열린관광지 목록 CSV에는 없고, 열린관광 모두의 여행 포털 상세에 등록된 장소'}</dd></div>
    </dl>
    <div class="place-rank">
      <h2>GenRank.com 순위</h2>
      {rk_html}
      <p class="fine">{'현재는 API 키 연결 전 예시입니다. 장소별 GenRank.com 페이지 링크는 API 연결 후 실제 슬러그로 연결됩니다.' if site['fixture'] else f'GenRank API v2 카테고리 순위 응답(상위 {depth}곳)에서 이 장소가 나온 카테고리·순위입니다. 장소 페이지 링크는 응답의 엔티티 슬러그로 GenRank.com의 개별 페이지에 바로 연결됩니다.'}</p>
    </div>
  </section>
  <section class="wrap bf-section">
    <div class="section-head"><p class="kicker">공식 기록 그대로</p><h2>무장애 편의정보 전체 표</h2></div>
    <p class="section-lede">열린관광 모두의 여행 장소 상세 페이지의 ‘무장애 편의정보’ 표를 문장 그대로 옮겼습니다. ‘미조사’는 조사되지 않았다는 뜻입니다.</p>
    {''.join(full_tables)}
  </section>
  <section class="wrap">
    <h2>이 장소에 대한 설명</h2>
    <p class="fine">아래 글은 열린관광 모두의 여행 기본정보에 적힌 소개 글 원문입니다. (출처: 한국관광공사 열린관광 모두의 여행)</p>
    <p class="desc">{esc(p.get('description',''))}</p>
  </section>
  <section class="wrap meter-section" id="meter">
    <div class="section-head"><p class="kicker">현장에서</p><h2>이곳 경사로 각도 재기</h2></div>
    {meter_html(p['name'])}
  </section>
  <section class="wrap checklist">
    <div class="section-head"><p class="kicker">출발 전 5분</p><h2>전화로 물어볼 다섯 가지</h2></div>
    {render_checklist(places, None, site)}
  </section>
"""
        else:
            title = f"{p['name']} — AI 추천 명소 | 문턱 3관문 통과표"
            desc = f"{p['name']}은 아직 열린관광 공식 무장애 시설 정보를 확인하지 못했습니다(미확인). 미확인은 갈 수 없다는 뜻이 아닙니다. 출처: GenRank.com"
            ld = {"@context": "https://schema.org", "@type": "Place", "name": p["name"], "url": f"{SITE_URL}/{place_path(slug)}"}
            where = []
            for rk in (p.get("ranks") or []):
                where.append(
                    f'<li><a href="../category/{rk["key"]}.html">{esc(rk["name"])}</a> {rk["rank"]}위 '
                    f'<span class="hint">(점수 {esc(rk["score"])} · 전체 {rk["total"]}곳 중 · 측정 주 {esc(site["week_label"])})</span>'
                    f' · <a href="{esc(rk["genrank_url"])}" target="_blank" rel="noopener nofollow">GenRank.com 장소 페이지</a></li>')
            where_html = ("<ul class=\"where-list\">" + "".join(where) + "</ul>") if where else f"<p>이 장소는 이번 주 다섯 카테고리 상위 {depth}곳에는 들지 않았습니다.</p>"
            body_main = f"""
  <section class="hero wrap hero-small">
    <p class="eyebrow">장소 통과표 · 측정 주 {esc(site['week_label'])}</p>
    <h1>{esc(p['name'])}</h1>
    <p class="hero-lede">이 장소는 아직 <b>열린관광 모두의 여행에서 시설 정보를 확인하지 못했습니다(미확인)</b>. 미확인은 갈 수 없다는 뜻이 아닙니다.</p>
    <p class="source-line">순위 출처: <a href="https://www.genrank.com" target="_blank" rel="noopener nofollow">GenRank.com</a> · 측정 주 {esc(site['week_label'])} · {ftag_long}</p>
  </section>
  <section class="wrap mode-section">{mode_bar(mk)}</section>
  <section class="wrap">
    <div class="gates gates-detail" id="place-gates" aria-live="polite">{''.join(gate_block_html(g) for g in j['gates'])}</div>
    <p class="detail-lede">출발 전 관광안내소나 방문처에 아래 질문으로 입구·이동·화장실을 확인하세요.</p>
    <ol class="checklist-list small">{''.join(f'<li><span class="num">{i+1}</span><span>{esc(q)}</span></li>' for i, q in enumerate(CHECKLIST))}</ol>
    <p class="fine">공식 정보가 있는지는 <a href="https://access.visitkorea.or.kr/main/main.do" target="_blank" rel="nofollow noopener">열린관광 모두의 여행</a>에서 장소 이름으로 확인할 수 있습니다. 이 프로토타입은 robots.txt에서 금지한 검색 경로를 자동으로 긁지 않습니다.</p>
    <div class="place-rank"><h2>GenRank.com 순위</h2>{where_html}{(' <p class="fine"><a href="' + esc(p['genrank_url']) + '" target="_blank" rel="noopener nofollow">GenRank.com 장소 페이지에서 이 장소 보기</a></p>') if p.get('genrank_url') else ''}</div>
  </section>
"""
        page = f"""{head(title, desc, place_path(slug), "../", json_ld=ld)}
<body data-page="place" data-slug="{esc(slug)}" data-mode="{mk}">
{header("../", site)}
{fixture_banner(site)}
<main id="main">
{body_main}
</main>
{footer("../", site)}
<script src="../assets/data.js"></script>
<script src="../assets/app.js"></script>
</body>
</html>"""
        write(f"place/{slug}.html", page)

    # ---------------------------------------------------------- about page
    rules_rows = []
    for m in gates.MODES:
        cells = []
        for gk in ("entrance", "path", "toilet"):
            g = m["gates"][gk]
            names = []
            for it in g["items"]:
                if "any" in it:
                    names.append(it["label"] + " 중 하나")
                else:
                    names.append(f'{it["cat"]} · {it["name"]}')
            cells.append("<br>".join(esc(x) for x in names))
        rules_rows.append(f"<tr><th scope=\"row\">{esc(m['label'])}<span class=\"rule-short\">{esc(m['short'])}</span></th><td>{cells[0]}</td><td>{cells[1]}</td><td>{cells[2]}</td></tr>")
    about = f"""{head("판정 규칙과 데이터 출처 | 문턱 — 3관문 통과표", "문턱의 3관문 판정 규칙, 한국관광공사 열린관광 무장애 정보와 GenRank.com API v2 사용 방법, 한계와 면책을 적습니다.", "about.html", "")}
<body data-page="about">
{header("", site)}
{fixture_banner(site)}
<main id="main">
  <section class="hero wrap hero-small">
    <p class="eyebrow">판정 규칙과 데이터 출처</p>
    <h1>어떻게 통과·불통을 매기나요?</h1>
    <p class="hero-lede">임의로 추정하지 않습니다. 열린관광 모두의 여행 상세 페이지의 ‘무장애 편의정보’ 표에 적힌 <b>있음·없음·미조사</b>만 읽어 세 관문을 판정합니다.</p>
  </section>
  <section class="wrap about">
    <h2>1. 세 관문</h2>
    <ul class="about-list">
      <li><b>입구</b> — 건물·부지 안으로 바퀴·유모차가 들어가는 길 (주 출입 접근로)</li>
      <li><b>이동</b> — 들어간 뒤 층을 옮기거나 주요 동선을 지나는 길 (출입통로·엘리베이터·휠체어/유모차 대여)</li>
      <li><b>화장실</b> — 장애인 화장실, 수유실, 기저귀 교환대</li>
    </ul>
    <h2>2. 이동수단별로 보는 공식 항목</h2>
    <table class="rules-table">
      <thead><tr><th scope="col">이동수단</th><th scope="col">입구</th><th scope="col">이동</th><th scope="col">화장실</th></tr></thead>
      <tbody>{''.join(rules_rows)}</tbody>
    </table>
    <h2>3. 상태 네 가지</h2>
    <ul class="about-list">
      <li>{stamp('통과')} 요구 항목이 모두 ‘있음’</li>
      <li>{stamp('확인 필요')} ‘없음’은 없지만 하나 이상 ‘미조사’ (또는 항목 기록 없음)</li>
      <li>{stamp('불통')} 하나라도 ‘없음’</li>
      <li>{stamp('미확인')} 이 프로토타입이 아직 공식 시설 정보를 확인하지 않은 장소. ‘미확인’은 갈 수 없다는 뜻이 아닙니다.</li>
    </ul>
    <h2>4. 1일 코스는 이렇게 짭니다</h2>
    <p>이번 주 1위가 ‘불통’이거나 ‘미확인’이면 코스에서 뺍니다. 2위부터 10위 중 <b>불통 관문이 없는 곳</b>을 고릅니다. 그중 세 관문 모두 ‘통과’인 곳을 먼저, 그다음 ‘확인 필요’인 곳을 순위 순으로 세 곳까지 골라 오전·점심·오후로 배치합니다. ‘확인 필요’로 들어간 곳은 전화 질문 다섯 개로 확인하도록 안내합니다.</p>
    <h2>5. 데이터 출처와 쓰는 API</h2>
    <ul class="about-list">
      <li><b>GenRank.com API v2</b> (https://www.genrank.com/api/v2, 문서 v2.13.1, language=ko) — 지금 응답은 <b>{esc(site['week_label'])}</b> · 방법론 v{esc(site['methodology_version'])} 기준입니다.
        <ul>
          <li><code>GET /categories/{{key}}/rankings?language=ko&amp;limit={depth}</code> — 카테고리 순위(화면은 상위 10곳, 열린관광 26곳과의 교차 매칭은 상위 {depth}곳). 대상 key: places-travel-attractions · places-travel-parks · places-travel-unesco · places-travel-mountains · places-travel-islands</li>
          <li><code>GET /runs?language=ko&amp;weeks=4&amp;scope=national</code> — 새 주 측정 완료 확인 (최신 완료 주 {esc(site['week_start'])} · 상태 {esc((site.get('runs') or {}).get('status') or '—')} · 질문 {esc((site.get('runs') or {}).get('questions_completed') or '—')}/{esc((site.get('runs') or {}).get('questions_total') or '—')})</li>
          <li><code>GET /categories?language=ko&amp;limit=1000</code> — 다섯 카테고리의 질문 수·브랜드 수·영문 이름</li>
          <li><code>GET /categories/{{key}}/questions?language=ko</code> — 질문 슬러그·문장·가중 점수 ({site['question_count']}개 중 활성 {site['question_active_count']}개) → 카테고리 페이지에서 질문별 GenRank.com 질문 페이지(/ko-kr/q/{{slug}})로 연결</li>
          <li>아직 쓰지 않은 경로: <code>GET /questions/{{slug}}/results</code>(질문 수만큼 쿼터 차감), <code>GET /entities/{{id}}/overview</code> — 다음 단계</li>
        </ul>
        출처 표기: “출처: GenRank.com”. AI 6곳이 답변에서 언급한 횟수로 만든 순위이며 품질·판매 순위가 아닙니다. 장소 이름 옆의 GenRank.com 장소 페이지 링크는 API 응답의 엔티티 슬러그(/ko-kr/e/{{slug}})를 그대로 씁니다.
      </li>
      <li><b>한국관광공사 열린관광 모두의 여행</b> (https://access.visitkorea.or.kr) — 장소 상세 ‘무장애 편의정보’. 26곳을 2026-12-23에 조회했고, 장소마다 원문 URL·수정일을 표시합니다. robots.txt에서 금지한 <code>/search</code> 경로는 호출하지 않았습니다.</li>
      <li><b>한국관광공사_열린관광지목록</b> (공공데이터포털 파일데이터 15105717, 2022-08-04판) — 112행·6컬럼(순번·지역분류·관광지명·설명·주소·연락처). 시설 항목이 없어 목록 대조에만 썼습니다.</li>
    </ul>
    <h2 id="limits">6. 한계와 면책</h2>
    <ul class="about-list">
      <li>‘미조사’는 <b>정보가 없다</b>는 뜻이지 갈 수 없다는 뜻이 아닙니다.</li>
      <li>공식 조사 시점(장소별 수정일) 이후 시설이 바뀌거나 고장 날 수 있습니다. 출발 전 전화 확인이 필요합니다.</li>
      <li>이 프로토타입은 이동수단별로 정해 둔 공식 항목만 봅니다. 경사로 경사도·문 폭 같은 수치는 공식 표에 적힌 경우에만 상세 내용에 표시됩니다.</li>
      <li>{'지금은 <b>API 키 연결 전 예시</b> 모드입니다. GenRank 순위·점수·이전 순위는 예시값이며 실제 GenRank.com 데이터가 아닙니다.' if site['fixture'] else f'지금은 실제 GenRank API v2 응답({esc(site["week_label"])}, 방법론 v{esc(site["methodology_version"])})을 보여 줍니다. 점수는 상한이 없는 가중 합이라 같은 카테고리·같은 주 안에서만 비교할 수 있습니다.'}</li>
      <li>열린관광 26곳과 GenRank 순위의 교차 매칭은 장소 이름(공백·괄호 설명 제외) 대조입니다. 두 출처가 같은 이름을 써도 실제 대상이 다를 수 있고, 상위 10곳 밖의 미확인 장소는 개별 시설 페이지를 판정하지 않습니다(미확인).</li>
      <li>개인정보를 받지 않습니다. 이동수단 선택·경사로 측정 기록은 브라우저 localStorage에만 저장됩니다.</li>
    </ul>
    <h2>7. 주간 갱신과 이어서 할 일</h2>
    <ol class="about-list">
      <li><code>GENRANK_API_KEY</code> 환경변수만으로 <code>python3 genrank_client.py fetch</code> → 다섯 카테고리 순위(상위 {depth}곳)·<code>/runs</code>·<code>/categories</code>·질문 목록을 받아 <code>cache/live/</code>에 저장 → <code>python3 build_site.py</code>로 정적 사이트 재생성.</li>
      <li><code>GET /runs</code>로 새 주가 <code>completed</code>인지 확인해 주 1회 갱신(한국어 지수는 일요일 00:00 KST 시작 주간 에디션).</li>
      <li><code>GET /questions/{{slug}}/results</code> 답변 원문에서 ‘무장애·경사로·휠체어·유모차·수유실’을 말한 답의 수를 세어 발견 카드에 추가. (이 경로는 질문 수만큼 쿼터가 차감되므로 한 번에 몰아 부르지 않습니다.)</li>
      <li><code>GET /entities/{{id}}/overview</code>의 공동언급(co-mention)으로 1일 코스를 보강하고, 한국관광공사 무장애 여행 정보 OpenAPI(15101897) 활용신청이 되면 26곳 → 전국으로 확장.</li>
    </ol>
  </section>
</main>
{footer("", site)}
</body>
</html>"""
    write("about.html", about)

    # ---------------------------------------------------------- robots, sitemap, favicon, og
    urls = ["/", "/about.html"]
    for c in categories:
        urls.append(f"/category/{c['key']}.html")
    for m in gates.MODES:
        urls.append(f"/mobility/{m['key']}.html")
    for slug in sorted(places):
        urls.append(f"/{place_path(slug)}")
    today = TODAY
    sitemap = ['<?xml version="1.0" encoding="UTF-8"?>', '<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">']
    for u in urls:
        sitemap.append(f"<url><loc>{SITE_URL}{u}</loc><lastmod>{today}</lastmod></url>")
    sitemap.append("</urlset>")
    write("sitemap.xml", "\n".join(sitemap))
    write("robots.txt", f"User-agent: *\nAllow: /\n\nSitemap: {SITE_URL}/sitemap.xml\n")
    write("favicon.svg", """<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 64 64"><rect width="64" height="64" fill="#1B1A17"/><rect x="10" y="44" width="44" height="5" fill="#E0A800"/><text x="32" y="40" font-family="Noto Serif CJK KR, serif" font-size="34" font-weight="700" fill="#F4F0E4" text-anchor="middle">문</text></svg>""")
    og_short = {"통과": "통과", "불통": "불통", "확인 필요": "확인필요", "미확인": "미확인"}
    og_stamps = "".join(
        f'<span class="stamp{" pass" if g["status"] == "통과" else ""}">{esc(g["label"])} {esc(og_short.get(g["status"], g["status"]))}</span>'
        for g in top1_j["gates"])
    og_sub = f'1위 {top1["name"]} — {top1_j["overall"]} · 불통·미확인 1위는 빼고 차순위로 1일 코스'
    write("og/og-home.html", f"""<!doctype html><html lang="ko"><head><meta charset="utf-8"><style>
html,body{{margin:0;padding:0;width:1200px;height:630px;background:#F4F0E4;color:#1B1A17;font-family:"Noto Sans CJK KR","Noto Sans KR",sans-serif}}
.card{{width:1200px;height:630px;box-sizing:border-box;padding:52px 64px;display:flex;flex-direction:column;justify-content:space-between;border-top:16px solid #1B1A17;border-bottom:18px solid #E0A800}}
.top{{display:flex;justify-content:space-between;font-size:26px;font-weight:700;letter-spacing:.02em}}
h1{{font-family:"Noto Serif CJK KR",serif;font-size:80px;line-height:1.12;margin:0;letter-spacing:-.03em}}
.mid{{display:flex;flex-direction:column;gap:20px;align-items:flex-start}}
.stamps{{display:flex;gap:24px;align-items:flex-end}}
.stamp{{border:6px double #B53328;color:#B53328;font-size:38px;font-weight:800;padding:6px 24px;transform:rotate(-3deg);display:inline-block}}
.stamp.pass{{border-color:#1B1A17;color:#1B1A17}}
.sub{{font-size:32px;font-weight:600}}
.foot{{font-size:24px;color:#57524A;font-weight:600}}
</style></head><body><div class="card">
<div class="top"><span>문턱 — 3관문 통과표</span><span>측정 주 {esc(site['week_label'])}</span></div>
<h1>AI가 1위로 꼽은 명소,<br>부모님 휠체어로<br>정말 들어갈 수 있나요?</h1>
<div class="mid"><div class="stamps">{og_stamps}</div><span class="sub">{esc(og_sub)}</span></div>
<div class="foot">출처: GenRank.com · 무장애 정보: 한국관광공사 열린관광 모두의 여행</div>
</div></body></html>""")

    print("built", len(urls), "urls; mode:", site["mode"], "; fixture:", site["fixture"], "; week:", site["week_label"])
    return data


if __name__ == "__main__":
    build()
