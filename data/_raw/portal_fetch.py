#!/usr/bin/env python3
"""열린관광 모두의여행(access.visitkorea.or.kr) 공개 목록/상세 페이지 조회 도우미.

- robots.txt: `User-agent: * / Disallow: /*search*` → /search 경로는 사용하지 않는다.
- 사용 경로: /map/ajax/getLocationBfAreaList.do (지역별 목록, POST), /ms/detail.do?cotId=... (상세)
- 요청 사이 0.4초 대기, 페이지 응답은 _portal_cache/ 에 저장해 재요청을 줄인다.
"""
import json, os, sys, time, urllib.parse, urllib.request

BASE = "https://access.visitkorea.or.kr"
HERE = os.path.dirname(os.path.abspath(__file__))
CACHE = os.path.join(HERE, "_portal_cache")
UA = "Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 Chrome/126 Safari/537.36"


def _cache_path(name):
    os.makedirs(CACHE, exist_ok=True)
    return os.path.join(CACHE, name)


def list_page(area, page, cate="ms"):
    cp = _cache_path(f"area_{area}_{cate}_{page}.json")
    if os.path.exists(cp):
        return json.load(open(cp, encoding="utf-8"))["resultData"]
    data = urllib.parse.urlencode({"area": area, "page": page, "cate": cate,
                                   "centerX": 127.5, "centerY": 37.5}).encode()
    req = urllib.request.Request(BASE + "/map/ajax/getLocationBfAreaList.do", data=data, headers={
        "User-Agent": UA, "X-Requested-With": "XMLHttpRequest",
        "Referer": BASE + "/map/my_location.do",
        "Content-Type": "application/x-www-form-urlencoded; charset=UTF-8"})
    time.sleep(0.4)
    with urllib.request.urlopen(req, timeout=45) as r:
        raw = r.read().decode("utf-8")
    open(cp, "w", encoding="utf-8").write(raw)
    return json.loads(raw)["resultData"]


def _norm(s):
    return " ".join(s.split())


def find_title(area, target, max_pages=None):
    """정렬된(가나다순) 지역 목록에서 target과 제목이 같은 항목을 이분 탐색."""
    first = list_page(area, 1)
    total = first["totalCount"]
    page_size = first["pageSize"]
    last_page = max(1, (total + page_size - 1) // page_size)
    lo, hi = 1, last_page
    while lo <= hi:
        mid = (lo + hi) // 2
        rd = list_page(area, mid)
        titles = [_norm(x["title"]) for x in rd["list"]]
        if not titles:
            hi = mid - 1
            continue
        for x in rd["list"]:
            if _norm(x["title"]) == target:
                return x
        if target < titles[0]:
            hi = mid - 1
        elif target > titles[-1]:
            lo = mid + 1
        else:
            # 페이지 경계에서 페이지 내에 없으면 인접 페이지 확인
            for p in (mid - 1, mid + 1):
                if 1 <= p <= last_page:
                    for x in list_page(area, p)["list"]:
                        if _norm(x["title"]) == target:
                            return x
            return None
    return None


def detail(cot_id):
    cp = _cache_path(f"detail_{cot_id}.html")
    if os.path.exists(cp):
        return open(cp, encoding="utf-8").read()
    url = f"{BASE}/common/goDetail.do?cotId={cot_id}"
    req = urllib.request.Request(url, headers={"User-Agent": UA})
    time.sleep(0.4)
    with urllib.request.urlopen(req, timeout=45) as r:
        html = r.read().decode("utf-8", "replace")
        final_url = r.geturl()
    html = html.replace("<head>", f"<!-- requested_url: {url} | final_url: {final_url} -->\n<head>", 1)
    open(cp, "w", encoding="utf-8").write(html)
    return html


if __name__ == "__main__":
    if sys.argv[1] == "find":
        area, target = sys.argv[2], sys.argv[3]
        x = find_title(area, target)
        print(json.dumps(x, ensure_ascii=False, indent=2))
    elif sys.argv[1] == "detail":
        print(detail(sys.argv[2])[:1000])
