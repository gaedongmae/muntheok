#!/usr/bin/env python3
"""「문턱」 프로토타입 브라우저 검증 + 스크린샷 (실제 GenRank API v2 연동 · live 모드).

- 로컬 정적 서버(웹 루트)를 띄우고 Playwright(Chromium)로 연다.
- JS 문법: 브라우저 엔진(V8)에서 new Function(src) 파싱으로 확인.
- live 모드: fixture 배너 없음, 실제 측정 주(2026-52주 · 2026-12-20 측정), 실제 1위(N서울타워) SSR.
- GenRank.com 개별 링크: 카테고리(/ko-kr/c/{key}) · 장소(/ko-kr/e/{slug}) · 질문(/ko-kr/q/{slug}) · 에디션(/ko-kr/w/2026-52/c/{key}).
- 페이지 오류/콘솔 오류 0건, 상호작용(이동수단·카테고리·장소 선택·슬라이더) 확인.
- 스크린샷: downloads/muntheok_mvp_mobile.png, muntheok_mvp_desktop.png, muntheok_mvp_place_mobile.png
- OG 이미지: web/og/og-home.html → web/og/og-home.png (1200×630)
- 정적 점검: 프로젝트 안에 키 접두사 문자열 0건, live HTML에 'API 키 연결 전 예시' 0건.
"""
import functools
import glob
import http.server
import json
import os
import re
import socketserver
import threading
import urllib.parse

from playwright.sync_api import sync_playwright

HERE = os.path.dirname(os.path.abspath(__file__))
WEB = os.path.join(HERE, "web")
ROOT = os.path.abspath(os.path.join(HERE, "..", "..", ".."))
DOWNLOADS = os.path.join(ROOT, "downloads")
PORT = 0

SITE_URL = os.environ.get("SITE_URL", "https://muntheok.example").rstrip("/")
WEEK_LABEL = "2026-52주 (2026-12-20 측정)"
WEEK_CODE = "2026-52"
TOP1 = "N서울타워"
TOP1_PLACE = urllib.parse.quote("n서울타워") + ".html"


class Quiet(http.server.SimpleHTTPRequestHandler):
    def log_message(self, fmt, *args):
        pass


def serve():
    handler = functools.partial(Quiet, directory=WEB)
    socketserver.TCPServer.allow_reuse_address = True
    httpd = socketserver.TCPServer(("127.0.0.1", PORT), handler)
    t = threading.Thread(target=httpd.serve_forever, daemon=True)
    t.start()
    return httpd


def main():
    os.makedirs(DOWNLOADS, exist_ok=True)
    httpd = serve()
    global PORT
    PORT = httpd.server_address[1]
    out = {"checks": [], "errors": []}

    def check(name, cond, detail=""):
        out["checks"].append({"name": name, "ok": bool(cond), "detail": str(detail)})
        if not cond:
            out["errors"].append(f"{name}: {detail}")

    # ---------- 정적 점검 (서버 없이)
    key_hits = []
    for dirpath, _, files in os.walk(HERE):
        if "__pycache__" in dirpath:
            continue
        for fn in files:
            fp = os.path.join(dirpath, fn)
            try:
                with open(fp, "rb") as f:
                    data = f.read()
                if b"grk" + b"_" in data:
                    key_hits.append(os.path.relpath(fp, HERE))
            except Exception:
                pass
    check("키 접두사 문자열 프로젝트 내 0건", len(key_hits) == 0, key_hits[:5])

    html_pages = [p for p in glob.glob(os.path.join(WEB, "**", "*.html"), recursive=True)
                  if os.path.join(WEB, "og") not in p]
    fixture_hits = []
    for fp in html_pages:
        txt = open(fp, encoding="utf-8").read()
        if "API 키 연결 전 예시" in txt or '<span class="tag-fixture">' in txt:
            fixture_hits.append(os.path.relpath(fp, WEB))
    check("live HTML에 fixture 표시 0건", len(fixture_hits) == 0, fixture_hits[:5])
    check("live HTML에 '출처: GenRank.com' 표시", all("출처: GenRank.com" in open(fp, encoding="utf-8").read() for fp in html_pages),
          "some page missing")
    check("모든 HTML에 측정 주 표시", all(WEEK_LABEL in open(fp, encoding="utf-8").read() for fp in html_pages), "some page missing")

    with sync_playwright() as p:
        b = p.chromium.launch(args=["--no-sandbox"])
        # ---------- OG 이미지
        ctx_og = b.new_context(viewport={"width": 1200, "height": 630}, device_scale_factor=1)
        pg_og = ctx_og.new_page()
        pg_og.goto(f"http://127.0.0.1:{PORT}/og/og-home.html")
        pg_og.wait_for_timeout(300)
        pg_og.screenshot(path=os.path.join(WEB, "og", "og-home.png"))
        ctx_og.close()

        # ---------- JS 문법 체크 (V8 new Function)
        ctx = b.new_context(viewport={"width": 1440, "height": 900})
        pg = ctx.new_page()
        msgs = []
        pg.on("console", lambda m: msgs.append((m.type, m.text)))
        pg.on("pageerror", lambda e: msgs.append(("pageerror", str(e))))
        pg.goto(f"http://127.0.0.1:{PORT}/index.html")
        pg.wait_for_timeout(500)

        js = open(os.path.join(WEB, "assets", "app.js"), encoding="utf-8").read()
        res = pg.evaluate("""(src) => { try { new Function(src); return 'ok'; } catch (e) { return 'SyntaxError: ' + e.message; } }""", js)
        check("JS 문법 파싱 (app.js, V8 new Function)", res == "ok", res)
        datajs = open(os.path.join(WEB, "assets", "data.js"), encoding="utf-8").read()
        res2 = pg.evaluate("""(src) => { try { new Function(src); return 'ok'; } catch (e) { return 'SyntaxError: ' + e.message; } }""", datajs)
        check("JS 문법 파싱 (data.js, V8 new Function)", res2 == "ok", res2)

        title = pg.title()
        check("타이틀에 핵심 문장", "문턱" in title and "들어갈 수 있나요" in title, title)
        check("출처: GenRank.com 표시", pg.locator(".site-footer").inner_text().find("출처: GenRank.com") >= 0)
        check("live 모드: fixture 배너 없음", pg.locator(".fixture-banner").count() == 0)
        check("live 모드 안내 문구", "현재 실제 GenRank API 응답을 보여 줍니다" in pg.content())
        check("측정 주 표시", WEEK_LABEL in pg.locator(".header-meta").inner_text())
        check("첫 HTML에 판정 본문 존재(SSR)", TOP1 in pg.content() and "미확인" in pg.content())
        meta_desc = pg.locator('meta[name="description"]').get_attribute("content")
        og_img = pg.locator('meta[property="og:image"]').get_attribute("content")
        check("meta description", bool(meta_desc) and len(meta_desc) > 40, meta_desc)
        check("og:image", bool(og_img) and og_img.endswith("og/og-home.png"), og_img)

        # ---------- 데스크톱 스크린샷 (홈 상단)
        pg.screenshot(path=os.path.join(DOWNLOADS, "muntheok_mvp_desktop.png"), full_page=False)

        # ---------- 상호작용: 이동수단 전환
        pg.click('.mode-btn[data-mode="stroller"]')
        pg.wait_for_timeout(200)
        v_stroller = pg.locator("#verdict-panel").inner_text()
        check("이동수단 전환 시 판정 변화 (유모차)", "유모차" in v_stroller, v_stroller[:120])
        stroller_pressed = pg.locator('.mode-btn[data-mode="stroller"]').get_attribute("aria-pressed")
        check("aria-pressed 갱신", stroller_pressed == "true", stroller_pressed)
        pg.click('.mode-btn[data-mode="wheelchair"]')
        pg.wait_for_timeout(150)

        # ---------- 카테고리 전환 (유네스코)
        pg.click('.cat-btn[data-category="places-travel-unesco"]')
        pg.wait_for_timeout(200)
        list_text = pg.locator("#ranking-list").inner_text()
        check("카테고리 전환 (유네스코 유산)", "제주 화산섬과 용암동굴" in list_text and TOP1 not in list_text.split("\n")[2:4],
              list_text[:120])
        pg.click('.cat-btn[data-category="places-travel-attractions"]')
        pg.wait_for_timeout(200)

        # ---------- 장소 선택
        pg.click('#ranking-list [data-select="national-museum-of-korea"]')
        pg.wait_for_timeout(200)
        detail_text = pg.locator("#place-detail").inner_text()
        check("장소 선택 시 상세 갱신", "국립중앙박물관" in detail_text and "통과" in detail_text, detail_text[:120])
        check("선택 표시", pg.locator('#ranking-list [data-select="national-museum-of-korea"]').get_attribute("aria-pressed") == "true")
        ent_href = pg.locator('#place-detail a[href*="genrank.com/ko-kr/e/"]').first.get_attribute("href") if pg.locator('#place-detail a[href*="genrank.com/ko-kr/e/"]').count() else ""
        check("장소 상세에 GenRank.com 개별 장소 링크", ent_href.startswith("https://www.genrank.com/ko-kr/e/"), ent_href)
        pg.click('#ranking-list [data-select="n서울타워"]')
        pg.wait_for_timeout(150)

        # ---------- 경사로 슬라이더
        pg.evaluate("""() => { const s = document.getElementById('tilt-slider'); s.value = '6.5'; s.dispatchEvent(new Event('input', {bubbles:true})); }""")
        pg.wait_for_timeout(150)
        ang = pg.locator("#tilt-angle").inner_text()
        ratio = pg.locator("#tilt-ratio").inner_text()
        verdict = pg.locator("#tilt-verdict").inner_text()
        check("경사로 슬라이더 6.5° 반영", ang == "6.5" and ratio.startswith("1 :") and "주의" in verdict, f"{ang} / {ratio} / {verdict}")
        pg.click("#tilt-save")
        pg.wait_for_timeout(150)
        log_text = pg.locator("#tilt-log").inner_text()
        check("측정 기록 localStorage 저장", "6.5" in log_text, log_text[:120])

        console_errors = [m for m in msgs if m[0] in ("error", "pageerror")]
        check("콘솔/페이지 오류 0건 (데스크톱)", len(console_errors) == 0, console_errors[:5])
        ctx.close()

        # ---------- 모바일 390×844
        ctx_m = b.new_context(viewport={"width": 390, "height": 844}, device_scale_factor=2, is_mobile=True, has_touch=True)
        mm = []
        pm = ctx_m.new_page()
        pm.on("console", lambda m: mm.append((m.type, m.text)))
        pm.on("pageerror", lambda e: mm.append(("pageerror", str(e))))
        pm.goto(f"http://127.0.0.1:{PORT}/index.html")
        pm.wait_for_timeout(500)
        pm.screenshot(path=os.path.join(DOWNLOADS, "muntheok_mvp_mobile.png"), full_page=False)
        # 가로 넘침 확인
        overflow = pm.evaluate("""() => { const w = document.documentElement.clientWidth; const bad = []; document.querySelectorAll('body *').forEach(el => { const r = el.getBoundingClientRect(); if (r.width > 0 && (r.right > w + 1 || r.left < -1)) { const s = getComputedStyle(el); if (!el.classList.contains('skip') && s.position !== 'fixed' && s.overflow !== 'hidden') bad.push(el.tagName + '.' + (el.className||'').toString().slice(0,30) + ' ' + Math.round(r.left) + '..' + Math.round(r.right)); } }); return {w, bad: bad.slice(0,10)}; }""")
        check("390px 가로 넘침 없음", len(overflow["bad"]) == 0, json.dumps(overflow, ensure_ascii=False))
        # 모바일 상호작용 한 번
        pm.click('.mode-btn[data-mode="stroller"]')
        pm.wait_for_timeout(200)
        check("모바일 이동수단 전환", "유모차" in pm.locator("#verdict-panel").inner_text())
        m_errors = [m for m in mm if m[0] in ("error", "pageerror")]
        check("콘솔/페이지 오류 0건 (모바일)", len(m_errors) == 0, m_errors[:5])
        ctx_m.close()

        # ---------- 장소 페이지 모바일 (검증 26곳 중 북촌한옥마을 — live: 관광 명소 21위)
        ctx_p = b.new_context(viewport={"width": 390, "height": 844}, device_scale_factor=2, is_mobile=True, has_touch=True)
        pp = ctx_p.new_page()
        pmsgs = []
        pp.on("console", lambda m: pmsgs.append((m.type, m.text)))
        pp.on("pageerror", lambda e: pmsgs.append(("pageerror", str(e))))
        pp.goto(f"http://127.0.0.1:{PORT}/place/bukchon-hanok-village.html")
        pp.wait_for_timeout(400)
        pp.screenshot(path=os.path.join(DOWNLOADS, "muntheok_mvp_place_mobile.png"), full_page=False)
        check("장소 페이지 SSR 본문", "북촌한옥마을" in pp.content() and "무장애 편의정보" in pp.content())
        check("장소 페이지 출처 링크(원문)", "access.visitkorea.or.kr" in pp.content())
        check("장소 페이지 GenRank 순위·개별 링크", "관광 명소</a> 21위" in pp.content() and "genrank.com/ko-kr/e/" in pp.content())
        pp.click('.mode-btn[data-mode="stroller"]')
        pp.wait_for_timeout(200)
        gates_txt = pp.locator("#place-gates").inner_text()
        check("장소 페이지 이동수단 전환", "수유실" in gates_txt and "유모차" in gates_txt, gates_txt[:150])
        p_errors = [m for m in pmsgs if m[0] in ("error", "pageerror")]
        check("콘솔/페이지 오류 0건 (장소 페이지)", len(p_errors) == 0, p_errors[:5])
        ctx_p.close()

        # ---------- 전체 페이지 크롤: HTTP 200 + title/description/canonical/og:image + JS 오류 없음
        sm = open(os.path.join(WEB, "sitemap.xml"), encoding="utf-8").read()
        urls = re.findall(r"<loc>(.*?)</loc>", sm)
        ctx_c = b.new_context(viewport={"width": 1280, "height": 800})
        pc = ctx_c.new_page()
        crawl_msgs = []
        pc.on("console", lambda m: crawl_msgs.append((m.type, m.text)))
        pc.on("pageerror", lambda e: crawl_msgs.append(("pageerror", str(e))))
        bad = []
        for u in urls:
            path = u.replace(SITE_URL, "")
            resp = pc.goto(f"http://127.0.0.1:{PORT}{path}")
            pc.wait_for_timeout(60)
            ok = (resp is not None and resp.status == 200)
            t = pc.title()
            md = pc.locator('meta[name="description"]').get_attribute("content") or ""
            can = pc.locator('link[rel="canonical"]').get_attribute("href") or ""
            ogi = pc.locator('meta[property="og:image"]').get_attribute("content") or ""
            if not (ok and t and len(md) > 20 and can.startswith(SITE_URL + "/") and ogi.endswith(".png")):
                bad.append({"url": urllib.parse.unquote(path), "status": resp.status if resp else None, "title": t[:40], "desc": len(md)})
        check("sitemap 모든 URL 200·title·description·canonical·og:image", len(urls) == len(html_pages) and len(bad) == 0,
              json.dumps({"n": len(urls), "html": len(html_pages), "bad": bad[:5]}, ensure_ascii=False))
        crawl_errors = [m for m in crawl_msgs if m[0] in ("error", "pageerror")]
        check("전체 페이지 콘솔/페이지 오류 0건", len(crawl_errors) == 0, crawl_errors[:5])

        # 대표 페이지별 핵심 문구 확인
        pc.goto(f"http://127.0.0.1:{PORT}/category/places-travel-unesco.html"); pc.wait_for_timeout(100)
        c_unesco = pc.content()
        check("카테고리 페이지 SSR", "제주 화산섬과 용암동굴" in c_unesco and "유네스코 유산" in pc.title())
        check("카테고리 페이지 질문 링크(5개)", len(pc.locator('a[href*="genrank.com/ko-kr/q/"]').all()) == 5,
              len(pc.locator('a[href*="genrank.com/ko-kr/q/"]').all()))
        check("카테고리 페이지 GenRank 카테고리·에디션 링크",
              "genrank.com/ko-kr/c/places-travel-unesco" in c_unesco and f"genrank.com/ko-kr/w/{WEEK_CODE}/c/places-travel-unesco" in c_unesco)
        check("카테고리 페이지 장소 링크(GenRank 개별)",
              "genrank.com/ko-kr/e/" in c_unesco)
        pc.goto(f"http://127.0.0.1:{PORT}/mobility/wheelchair.html"); pc.wait_for_timeout(100)
        check("이동수단 페이지 SSR", "휠체어로 가는 곳" in pc.content() and TOP1 in pc.content())
        pc.goto(f"http://127.0.0.1:{PORT}/place/" + urllib.parse.quote("타지마할") + ".html"); pc.wait_for_timeout(150)
        c_unv = pc.content()
        check("미확인 장소 페이지(정직한 미확인 표기)", "미확인" in c_unv and "갈 수 없다는 뜻이 아닙니다" in c_unv and "타지마할" in c_unv)
        check("미확인 장소 페이지 GenRank 순위·링크", "관광 명소</a> 10위" in c_unv and "genrank.com/ko-kr/e/" in c_unv)
        pc.goto(f"http://127.0.0.1:{PORT}/place/" + TOP1_PLACE); pc.wait_for_timeout(150)
        check("1위 미확인 장소 페이지", TOP1 in pc.content() and "미확인" in pc.content())
        pc.goto(f"http://127.0.0.1:{PORT}/about.html"); pc.wait_for_timeout(100)
        check("판정 규칙 페이지", "판정 규칙" in pc.title() and "주 출입 접근로" in pc.content())
        check("판정 규칙 페이지에 live API 경로·방법론", "limit=100" in pc.content() and "v7.2" in pc.content())
        ctx_c.close()

        b.close()
    httpd.shutdown()

    out["ok"] = all(c["ok"] for c in out["checks"])
    with open(os.path.join(HERE, "verify_result.json"), "w", encoding="utf-8") as f:
        json.dump(out, f, ensure_ascii=False, indent=2)
    for c in out["checks"]:
        print(("PASS " if c["ok"] else "FAIL ") + c["name"] + ("" if c["ok"] else " -> " + c["detail"][:300]))
    print("ALL OK" if out["ok"] else "FAILURES: %d" % len(out["errors"]))
    return 0 if out["ok"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
