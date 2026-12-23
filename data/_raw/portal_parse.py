#!/usr/bin/env python3
"""열린관광 모두의여행 상세 페이지(무장애 편의정보) 파서."""
import html as htmlmod
import re


def _text(s):
    s = re.sub(r"<br\s*/?>", " ", s, flags=re.I)
    s = re.sub(r"<[^>]+>", " ", s)
    s = htmlmod.unescape(s)
    return " ".join(s.split())


def parse_detail(html):
    out = {}
    m = re.search(r"<h2>\s*(.*?)\s*</h2>", html, re.S)
    out["title"] = _text(m.group(1)) if m else None
    m = re.search(r'<div class="area_adrs">(.*?)</div>', html, re.S)
    if m:
        spans = [_text(x) for x in re.findall(r"<span>(.*?)</span>", m.group(1), re.S)]
        out["region_breadcrumb"] = spans[0] if spans else None
        for s in spans:
            if s.startswith("등록일"):
                out["registered_at"] = s.split(":", 1)[1].strip()
            elif s.startswith("수정일"):
                out["updated_at"] = s.split(":", 1)[1].strip()
    m = re.search(r'<div class="basic_info target".*?<p>(.*?)</p>', html, re.S)
    out["description"] = _text(m.group(1)) if m else None

    m = re.search(r'<div class="basic_info target".*?<ul>(.*?)</ul>', html, re.S)
    basic = {}
    if m:
        for li in re.findall(r"<li>(.*?)</li>", m.group(1), re.S):
            mm = re.search(r"<em>(.*?)</em>(.*)", li, re.S)
            if mm:
                basic[_text(mm.group(1))] = _text(mm.group(2))
    out["basic"] = basic

    m = re.search(r'<meta property="og:url" content="([^"]+)"', html)
    out["source_url"] = m.group(1) if m else None

    panels = []
    for pm in re.finditer(r'<div class="bfi_panel"[^>]*>(.*?)</table>\s*</div>', html, re.S):
        block = pm.group(1)
        hm = re.search(r"<h4>(.*?)</h4>", block)
        cat_label = _text(hm.group(1)) if hm else ""
        cat = re.sub(r"\s*이용 정보$", "", cat_label)
        sm = re.search(r'<span class="sum">(.*?)</span>', block)
        items = []
        for tr in re.findall(r"<tr[^>]*>(.*?)</tr>", block, re.S):
            nm = re.search(r'<span class="name">(.*?)</span>', tr, re.S)
            stm = re.search(r'<span class="st st_(yes|no|nd)">(.*?)</span>', tr, re.S)
            dtl = re.findall(r'<td class="dtl"[^>]*>(.*?)</td>', tr, re.S)
            detail_text = _text(dtl[0]) if dtl else ""
            pairs = []
            if dtl:
                for dl in re.findall(r"<dl[^>]*>(.*?)</dl>", dtl[0], re.S):
                    for dt, dd in re.findall(r"<dt>(.*?)</dt>\s*<dd>(.*?)</dd>", dl, re.S):
                        pairs.append({"label": _text(dt), "value": _text(dd)})
            name = _text(nm.group(1)) if nm else ""
            status = _text(stm.group(2)) if stm else None
            if name.startswith("확인되지 않은 항목"):
                for x in [v.strip() for v in re.split(r"[,·]", detail_text) if v.strip()]:
                    items.append({"name": x, "status": "미조사", "detail": "", "pairs": []})
            elif name:
                items.append({"name": name, "status": status, "detail": detail_text, "pairs": pairs})
        panels.append({"category": cat, "summary": _text(sm.group(1)) if sm else "", "items": items})
    out["barrier_free"] = panels
    return out
