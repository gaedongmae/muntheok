#!/usr/bin/env python3
"""GenRank.com API v2 어댑터 — 「문턱」.

- 문서: https://www.genrank.com/api/v2/docs.md (v2.13.1)
- Base URL: https://www.genrank.com/api/v2, 모든 라우트 GET
- 인증: Authorization: Bearer $GENRANK_API_KEY (환경변수만 읽는다. 키는 출력·파일·코드에 남기지 않는다)
- language=ko 필수, 주(week)는 일요일 00:00 KST 시작

모드 구분
- mode="live"        : GENRANK_API_KEY 가 있고 실제 API/실제 API 캐시를 읽음
- mode="fixture"     : 키가 없어 cache/fixture/ 의 "API 키 연결 전 예시"를 읽음 (notice 에 표시)
- mode="stale_cache" : 키는 있으나 API 오류라 이전에 저장한 실제 응답을 보여 줌
- mode="error"       : 키는 있으나 API 오류 + 저장한 실제 응답도 없음

CLI
  python3 genrank_client.py status
  python3 genrank_client.py fetch [category_key ...]   # 순위 5개(상위 100곳) + /runs + /categories + 질문 5개
  python3 genrank_client.py questions [category_key ...] [--refresh]
  python3 genrank_client.py rankings <category_key> [--limit 10] [--refresh]
"""
from __future__ import annotations

import datetime
import json
import os
import sys
import time
import urllib.error
import urllib.parse
import urllib.request

HERE = os.path.dirname(os.path.abspath(__file__))
BASE_URL = "https://www.genrank.com/api/v2"
LANGUAGE = "ko"
CACHE_DIR = os.path.join(HERE, "cache")
FIXTURE_DIR = os.path.join(CACHE_DIR, "fixture")
LIVE_DIR = os.path.join(CACHE_DIR, "live")
STATE_PATH = os.path.join(CACHE_DIR, "state.json")
ETAG_PATH = os.path.join(CACHE_DIR, "live", "_etags.json")
USER_AGENT = "muntheok-prototype/0.1 (data spike; contact: local)"

FIXTURE_NOTICE = "API 키 연결 전 예시"
FIXTURE_LONG_NOTICE = (
    "GENRANK_API_KEY 환경변수가 없어 「API 키 연결 전 예시」로 표시합니다. "
    "순위·점수·이전 순위는 실제 GenRank.com 데이터가 아니며, GenRank API v2 응답 형식만 맞춘 가상 값입니다."
)

CATEGORY_KEYS = [
    "places-travel-attractions",
    "places-travel-parks",
    "places-travel-unesco",
    "places-travel-mountains",
    "places-travel-islands",
]

# 화면의 순위표는 상위 10곳만 보여 주지만, 열린관광 26곳과의 교차 매칭과
# 장소별 실제 순위를 위해 API 에서는 상위 100곳을 받아둔다.
RANKINGS_LIMIT = 100

CATEGORY_PAGE = "https://www.genrank.com/ko-kr/c/{key}"
ENTITY_PAGE = "https://www.genrank.com/ko-kr/e/{slug}"
QUESTION_PAGE = "https://www.genrank.com/ko-kr/q/{slug}"


class GenRankError(RuntimeError):
    def __init__(self, message, status=None, code=None, retry_after=None):
        super().__init__(message)
        self.status = status
        self.code = code
        self.retry_after = retry_after


def _now_iso():
    return datetime.datetime.now(datetime.timezone(datetime.timedelta(hours=9))).isoformat(timespec="seconds")


def week_label(week_start):
    """2026-12-20 → '2026-52주 (2026-12-20 측정)'."""
    if not week_start:
        return ""
    try:
        # GenRank 의 주 라벨은 일요일 시작 주를 그 주의 월요일 기준 ISO 주번호로 부른다.
        # 예: 2026-12-20(일) → 월요일 2026-12-21 → 2026-52주 (전략 문서의 표기와 일치).
        d = datetime.date.fromisoformat(week_start) + datetime.timedelta(days=1)
        iso = d.isocalendar()
        return f"{iso.year}-{iso.week:02d}주 ({week_start} 측정)"
    except Exception:
        return f"{week_start} 측정"


def _read_json(path):
    try:
        with open(path, encoding="utf-8") as f:
            return json.load(f)
    except Exception:
        return None


def _write_json(path, obj):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    tmp = path + ".tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(obj, f, ensure_ascii=False, indent=1)
    os.replace(tmp, path)


def _load_etags():
    return _read_json(ETAG_PATH) or {}


def _save_etag(url, etag):
    tags = _load_etags()
    tags[url] = {"etag": etag, "saved_at": _now_iso()}
    _write_json(ETAG_PATH, tags)


class GenRankClient:
    def __init__(self, api_key=None, language=LANGUAGE, cache_dir=CACHE_DIR, sleep=time.sleep):
        self.api_key = (api_key if api_key is not None else os.environ.get("GENRANK_API_KEY", "")).strip()
        self.language = language
        self.cache_dir = cache_dir
        self.fixture_dir = os.path.join(cache_dir, "fixture")
        self.live_dir = os.path.join(cache_dir, "live")
        self.state_path = os.path.join(cache_dir, "state.json")
        self.sleep = sleep

    # ------------------------------------------------------------------ 상태
    @property
    def key_present(self):
        return bool(self.api_key)

    @property
    def mode(self):
        return "live" if self.key_present else "fixture"

    def describe(self):
        st = _read_json(self.state_path) or {}
        return {
            "mode": self.mode,
            "mode_label": "실제 GenRank API" if self.key_present else FIXTURE_NOTICE,
            "api_key_present": self.key_present,
            "notice": "" if self.key_present else FIXTURE_LONG_NOTICE,
            "state": st,
            "base_url": BASE_URL,
            "language": self.language,
            "category_keys": CATEGORY_KEYS,
        }

    # --------------------------------------------------------------- HTTP 호출
    def _url(self, path, params=None):
        q = {"language": self.language}
        if params:
            q.update({k: v for k, v in params.items() if v is not None})
        qs = urllib.parse.urlencode(q)
        return f"{BASE_URL}{path}?{qs}"

    def _request(self, path, params=None, max_retries=2, max_wait=20.0, use_etag=True):
        """GET 한 번. (data, info) 반환. 304면 data=None, info['not_modified']=True.

        use_etag=False 면 If-None-Match 를 보내지 않는다(304 뒤 로컬 캐시도 없을 때 재요청용).
        """
        if not self.key_present:
            raise GenRankError("GENRANK_API_KEY 가 없습니다.", code="NO_KEY")
        url = self._url(path, params)
        etags = _load_etags()
        cached = etags.get(url)
        headers = {
            "Authorization": f"Bearer {self.api_key}",
            "Accept": "application/json",
            "User-Agent": USER_AGENT,
        }
        if use_etag and cached and cached.get("etag"):
            headers["If-None-Match"] = cached["etag"]

        last_err = None
        for attempt in range(max_retries + 1):
            req = urllib.request.Request(url, headers=headers, method="GET")
            try:
                with urllib.request.urlopen(req, timeout=25) as r:
                    raw = r.read().decode("utf-8", "replace")
                    data = json.loads(raw)
                    etag = r.headers.get("ETag")
                    if etag:
                        _save_etag(url, etag)
                    return data, {
                        "status": r.status,
                        "url": url,
                        "not_modified": False,
                        "stale": bool(r.headers.get("X-GenRank-Stale")),
                        "stale_at": r.headers.get("X-GenRank-Stale"),
                        "fetched_at": _now_iso(),
                        "rate_limit": r.headers.get("X-RateLimit-Remaining"),
                        "quota_day": r.headers.get("X-Quota-Remaining"),
                        "quota_month": r.headers.get("X-Quota-Month-Remaining"),
                    }
            except urllib.error.HTTPError as e:
                body_text = ""
                try:
                    body_text = e.read().decode("utf-8", "replace")
                except Exception:
                    pass
                body = {}
                try:
                    body = json.loads(body_text)
                except Exception:
                    pass
                code = body.get("code") or f"HTTP_{e.code}"
                if e.code == 304:
                    return None, {"status": 304, "url": url, "not_modified": True, "fetched_at": _now_iso()}
                if e.code == 429:
                    ra = body.get("retry_after_seconds")
                    if ra is None:
                        try:
                            ra = int(e.headers.get("Retry-After", "1"))
                        except Exception:
                            ra = 1
                    last_err = GenRankError(
                        f"429 {code}: {body.get('error', '요청 한도 초과')}", status=429, code=code, retry_after=ra)
                    if attempt < max_retries and ra <= max_wait:
                        self.sleep(min(ra, max_wait))
                        continue
                    raise last_err
                if e.code in (500, 502, 503, 504):
                    try:
                        ra = int(e.headers.get("Retry-After", "2"))
                    except Exception:
                        ra = 2
                    last_err = GenRankError(
                        f"{e.code} {code}: {body.get('error', '서버 응답 없음')}", status=e.code, code=code, retry_after=ra)
                    if attempt < max_retries:
                        self.sleep(min(ra, max_wait))
                        continue
                    raise last_err
                raise GenRankError(
                    f"{e.code} {code}: {body.get('error', body_text[:200])}", status=e.code, code=code)
            except urllib.error.URLError as e:
                last_err = GenRankError(f"네트워크 오류: {e.reason}", code="NETWORK")
                if attempt < max_retries:
                    self.sleep(min(2 * (attempt + 1), max_wait))
                    continue
                raise last_err
        raise last_err or GenRankError("알 수 없는 오류")

    # ------------------------------------------------------------- 라이브 API
    def api_rankings(self, category_key, limit=50, offset=0, week=None, use_etag=True):
        path = f"/categories/{urllib.parse.quote(category_key)}/rankings"
        params = {"limit": limit, "offset": offset}
        if week:
            params["week"] = week
        return self._request(path, params, use_etag=use_etag)

    def api_runs(self, weeks=4, scope="national", use_etag=True):
        return self._request("/runs", {"weeks": weeks, "scope": scope}, use_etag=use_etag)

    def api_categories(self, q=None, limit=1000, use_etag=True):
        return self._request("/categories", {"q": q, "limit": limit}, use_etag=use_etag)

    def api_questions(self, category_key, limit=200, offset=0, use_etag=True):
        return self._request(
            f"/categories/{urllib.parse.quote(category_key)}/questions",
            {"limit": limit, "offset": offset}, use_etag=use_etag)

    def api_question_results(self, slug, week=None, use_etag=True):
        # 주의: 이 라우트는 질문 수만큼 하루·월 쿼터가 차감된다.
        return self._request(f"/questions/{urllib.parse.quote(slug)}/results", {"week": week}, use_etag=use_etag)

    def api_entity_overview(self, entity_id, use_etag=True):
        return self._request(f"/entities/{urllib.parse.quote(entity_id)}/overview", use_etag=use_etag)

    # -------------------------------------------------------------- fixture
    def _fixture_result(self, name, extra=None):
        doc = _read_json(os.path.join(self.fixture_dir, name))
        if doc is None:
            return {
                "ok": False, "mode": "error", "fixture": True, "notice": "fixture 파일이 없습니다.",
                "error": f"cache/fixture/{name} 없음", "data": None,
            }
        week_start = doc.get("week_start") or (doc.get("runs", [{}])[0].get("week_start") if doc.get("runs") else None)
        res = {
            "ok": True,
            "mode": "fixture",
            "fixture": True,
            "notice": FIXTURE_NOTICE,
            "notice_long": FIXTURE_LONG_NOTICE,
            "week_start": week_start,
            "week_label": week_label(week_start),
            "fetched_at": _now_iso(),
            "stale": False,
            "source_url": None,
            "error": None,
            "data": doc,
        }
        if extra:
            res.update(extra)
        return res

    # -------------------------------------------------------------- 공개 메서드
    def rankings(self, category_key, limit=10, refresh=False):
        """카테고리 순위. 키 없으면 fixture, 키 있으면 cache/live 우선 → 없거나 refresh 면 API."""
        source_url = CATEGORY_PAGE.format(key=category_key)
        if not self.key_present:
            res = self._fixture_result(f"rankings-{category_key}.json")
            res["source_url"] = source_url
            if res.get("data"):
                d = res["data"]
                d = dict(d)
                d["rankings"] = d.get("rankings", [])[:limit]
                res["data"] = d
            return res

        live_path = os.path.join(self.live_dir, f"rankings-{category_key}.json")
        cached = None if refresh else _read_json(live_path)
        if cached:
            ws = cached.get("week_start")
            return {
                "ok": True, "mode": "live", "fixture": False, "notice": "", "week_start": ws,
                "week_label": week_label(ws), "fetched_at": cached.get("_fetched_at") or "",
                "stale": False, "source_url": source_url, "error": None, "data": cached,
            }
        try:
            data, info = self.api_rankings(category_key, limit=max(limit, 10))
            if info.get("not_modified") or data is None:
                # 304: 저장해 둔 실제 응답이 있으면 그대로 쓰고, 없거나 요청한 limit 보다
                # 적은 행만 저장돼 있으면 ETag 없이 다시 받는다.
                old = _read_json(live_path)
                old_n = len(old.get("rankings", [])) if old else -1
                if old is not None and old_n >= min(limit, old.get("total", 0)):
                    data, info = old, {"fetched_at": old.get("_fetched_at") or _now_iso(), "stale": False}
                else:
                    data, info = self.api_rankings(category_key, limit=max(limit, 10), use_etag=False)
            data = dict(data)
            data["rankings"] = data.get("rankings", [])[:limit]
            data["_fetched_at"] = info["fetched_at"]
            data["_stale_header"] = info.get("stale_at")
            _write_json(live_path, data)
            ws = data.get("week_start")
            return {
                "ok": True, "mode": "live", "fixture": False, "notice": "", "week_start": ws,
                "week_label": week_label(ws), "fetched_at": info["fetched_at"],
                "stale": bool(info.get("stale")), "source_url": source_url, "error": None, "data": data,
            }
        except GenRankError as e:
            # 이전 실제 캐시가 있으면 그것을, 없으면 오류를 돌려준다 (fixture 로 슬쩍 대체하지 않는다).
            old = _read_json(live_path)
            if old:
                ws = old.get("week_start")
                return {
                    "ok": True, "mode": "stale_cache", "fixture": False,
                    "notice": f"API 오류({e.code}) — 이전에 저장한 실제 응답을 보여 줍니다.",
                    "week_start": ws, "week_label": week_label(ws),
                    "fetched_at": old.get("_fetched_at") or "", "stale": True,
                    "source_url": source_url, "error": str(e), "retry_after": e.retry_after, "data": old,
                }
            return {
                "ok": False, "mode": "error", "fixture": False,
                "notice": f"GenRank API 에 연결하지 못했습니다: {e}",
                "week_start": None, "week_label": "", "fetched_at": _now_iso(), "stale": False,
                "source_url": source_url, "error": str(e), "retry_after": e.retry_after, "data": None,
            }

    def runs(self, weeks=4, refresh=False):
        if not self.key_present:
            return self._fixture_result("runs.json")
        live_path = os.path.join(self.live_dir, "runs.json")
        cached = None if refresh else _read_json(live_path)
        if cached:
            return {"ok": True, "mode": "live", "fixture": False, "notice": "", "data": cached,
                    "fetched_at": cached.get("_fetched_at") or "", "error": None}
        try:
            data, info = self.api_runs(weeks=weeks)
            if info.get("not_modified") or data is None:
                old = _read_json(live_path)
                if old is not None:
                    data, info = old, {"fetched_at": old.get("_fetched_at") or _now_iso()}
                else:
                    data, info = self.api_runs(weeks=weeks, use_etag=False)
            data["_fetched_at"] = info["fetched_at"]
            _write_json(live_path, data)
            return {"ok": True, "mode": "live", "fixture": False, "notice": "", "data": data,
                    "fetched_at": info["fetched_at"], "error": None}
        except GenRankError as e:
            old = _read_json(live_path)
            if old:
                return {"ok": True, "mode": "stale_cache", "fixture": False,
                        "notice": f"API 오류({e.code}) — 저장해 둔 /runs 를 보여 줍니다.",
                        "data": old, "fetched_at": old.get("_fetched_at", ""), "error": str(e)}
            return {"ok": False, "mode": "error", "fixture": False,
                    "notice": f"/runs 호출 실패: {e}", "data": None, "error": str(e)}

    def categories(self, refresh=False):
        if not self.key_present:
            return self._fixture_result("categories.json")
        live_path = os.path.join(self.live_dir, "categories.json")
        cached = None if refresh else _read_json(live_path)
        if cached:
            return {"ok": True, "mode": "live", "fixture": False, "notice": "", "data": cached,
                    "fetched_at": cached.get("_fetched_at") or "", "error": None}
        try:
            data, info = self.api_categories()
            if info.get("not_modified") or data is None:
                old = _read_json(live_path)
                if old is not None:
                    data, info = old, {"fetched_at": old.get("_fetched_at") or _now_iso()}
                else:
                    data, info = self.api_categories(use_etag=False)
            data["_fetched_at"] = info["fetched_at"]
            _write_json(live_path, data)
            return {"ok": True, "mode": "live", "fixture": False, "notice": "", "data": data,
                    "fetched_at": info["fetched_at"], "error": None}
        except GenRankError as e:
            old = _read_json(live_path)
            if old:
                return {"ok": True, "mode": "stale_cache", "fixture": False,
                        "notice": f"API 오류({e.code}) — 저장해 둔 /categories 를 보여 줍니다.",
                        "data": old, "fetched_at": old.get("_fetched_at", ""), "error": str(e)}
            return {"ok": False, "mode": "error", "fixture": False, "notice": f"/categories 호출 실패: {e}",
                    "data": None, "error": str(e)}

    # ------------------------------------------------------------- 질문 목록
    def questions(self, category_key, limit=200, refresh=False):
        """카테고리 질문 슬러그·문장 목록. live 모드에선 cache/live/questions-{key}.json 에 저장."""
        if not self.key_present:
            return {"ok": False, "mode": "fixture", "fixture": True, "notice": FIXTURE_NOTICE,
                    "data": None, "error": "GENRANK_API_KEY 없음 — 질문 목록은 live 모드에서만 받습니다."}
        live_path = os.path.join(self.live_dir, f"questions-{category_key}.json")
        cached = None if refresh else _read_json(live_path)
        if cached:
            return {"ok": True, "mode": "live", "fixture": False, "notice": "", "data": cached,
                    "fetched_at": cached.get("_fetched_at") or "", "error": None}
        try:
            data, info = self.api_questions(category_key, limit=limit)
            if info.get("not_modified") or data is None:
                old = _read_json(live_path)
                if old is not None:
                    data, info = old, {"fetched_at": old.get("_fetched_at") or _now_iso()}
                else:
                    data, info = self.api_questions(category_key, limit=limit, use_etag=False)
            data = dict(data)
            data["_fetched_at"] = info["fetched_at"]
            _write_json(live_path, data)
            return {"ok": True, "mode": "live", "fixture": False, "notice": "", "data": data,
                    "fetched_at": info["fetched_at"], "error": None}
        except GenRankError as e:
            old = _read_json(live_path)
            if old:
                return {"ok": True, "mode": "stale_cache", "fixture": False,
                        "notice": f"API 오류({e.code}) — 저장해 둔 질문 목록을 보여 줍니다.",
                        "data": old, "fetched_at": old.get("_fetched_at", ""), "error": str(e)}
            return {"ok": False, "mode": "error", "fixture": False, "notice": f"/questions 호출 실패: {e}",
                    "data": None, "error": str(e)}

    # ------------------------------------------------------------- 일괄 수집
    def fetch_all(self, category_keys=None, with_questions=True):
        """키가 있을 때만. 대상 카테고리 순위 5개 + /runs + /categories (+ 질문 목록 5개)를 받아 cache/live 에 저장."""
        if not self.key_present:
            print("[fixture] GENRANK_API_KEY 가 없어 수집하지 않습니다. 현재는 API 키 연결 전 예시로 동작합니다.")
            return {"mode": "fixture", "fetched": []}
        keys = category_keys or CATEGORY_KEYS
        fetched = []
        errors = []
        runs_res = self.runs()
        for k in keys:
            res = self.rankings(k, limit=RANKINGS_LIMIT, refresh=True)
            if res["ok"]:
                fetched.append({"key": k, "week_start": res["week_start"], "mode": res["mode"], "fetched_at": res["fetched_at"]})
            else:
                errors.append({"key": k, "error": res["error"]})
            self.sleep(0.35)
        cats_res = self.categories(refresh=True)
        q_counts = {}
        q_errors = []
        if with_questions:
            for k in keys:
                qres = self.questions(k, limit=200, refresh=True)
                if qres["ok"] and qres.get("data") is not None:
                    q_counts[k] = len(qres["data"].get("questions", []))
                else:
                    q_errors.append({"key": k, "error": qres.get("error")})
                self.sleep(0.35)
        week = fetched[0]["week_start"] if fetched else None
        runs_summary = None
        if runs_res.get("ok") and runs_res.get("data"):
            rr = runs_res["data"].get("runs", [])
            latest = sorted(rr, key=lambda x: x.get("week_start", ""), reverse=True)[:1]
            if latest:
                r0 = latest[0]
                runs_summary = {"week_start": r0.get("week_start"), "status": r0.get("status"),
                                "questions_total": r0.get("questions_total"), "questions_completed": r0.get("questions_completed"),
                                "completed_at": r0.get("completed_at"), "runs_returned": len(rr)}
        state = {
            "mode": "live" if fetched else "error",
            "mode_label": "실제 GenRank API" if fetched else "API 오류",
            "api_key_present": True,
            "week_start": week,
            "previous_week": None,
            "methodology_version": None,
            "week_label": week_label(week) if week else "",
            "source": "live",
            "updated_at": _now_iso(),
            "notice": "" if not errors and not q_errors else f"{len(errors)}개 순위 / {len(q_errors)}개 질문 수집 실패",
            "runs": runs_summary,
            "questions": q_counts,
        }
        if fetched:
            first = _read_json(os.path.join(self.live_dir, f"rankings-{keys[0]}.json")) or {}
            state["previous_week"] = first.get("previous_week")
            state["methodology_version"] = first.get("methodology_version")
        _write_json(self.state_path, state)
        print(json.dumps({"fetched": fetched, "errors": errors, "categories_ok": cats_res["ok"],
                          "questions": q_counts, "question_errors": q_errors}, ensure_ascii=False, indent=1))
        return {"mode": "live", "fetched": fetched, "errors": errors}

    def check_for_new_week(self):
        """ /runs 를 읽어 완료된 최신 주가 현재 캐시 주와 다르면 True."""
        st = _read_json(self.state_path) or {}
        res = self.runs()
        if not res["ok"] or not res["data"]:
            return {"new_week": False, "error": res.get("error") or res.get("notice")}
        runs = res["data"].get("runs", [])
        completed = sorted([r["week_start"] for r in runs if r.get("status") == "completed"], reverse=True)
        newest = completed[0] if completed else None
        return {"new_week": bool(newest and newest != st.get("week_start")), "newest_completed": newest,
                "cached_week": st.get("week_start")}


def _print(obj):
    print(json.dumps(obj, ensure_ascii=False, indent=1))


def main(argv):
    cli = GenRankClient()
    if len(argv) < 2 or argv[1] in ("-h", "--help"):
        print(__doc__)
        return 0
    cmd = argv[1]
    if cmd == "status":
        _print(cli.describe())
        return 0
    if cmd == "fetch":
        keys = argv[2:] or None
        if "--no-questions" in argv:
            keys = [a for a in (keys or []) if a != "--no-questions"] or None
            cli.fetch_all(keys, with_questions=False)
        else:
            cli.fetch_all(keys)
        return 0
    if cmd == "questions":
        keys = [a for a in argv[2:] if not a.startswith("--")] or CATEGORY_KEYS
        for k in keys:
            res = cli.questions(k, refresh="--refresh" in argv)
            print(k, res["ok"], res["mode"], (res.get("error") or ""))
            if res.get("data"):
                for q in res["data"].get("questions", []):
                    print(f"  {q.get('slug')}  |  {q.get('text')}  |  {q.get('intent')}  |  {q.get('status')}")
            cli.sleep(0.35)
        return 0
    if cmd == "rankings":
        if len(argv) < 3:
            print("usage: genrank_client.py rankings <category_key> [--limit N] [--refresh]")
            return 1
        key = argv[2]
        limit = 10
        refresh = "--refresh" in argv
        if "--limit" in argv:
            limit = int(argv[argv.index("--limit") + 1])
        res = cli.rankings(key, limit=limit, refresh=refresh)
        _print({k: v for k, v in res.items() if k != "data"})
        if res.get("data"):
            for r in res["data"]["rankings"]:
                print(f"{r['rank']:>2}. {r['name']}  (score {r['score']}, prev {r['previous_rank']})")
        return 0
    if cmd == "check":
        _print(cli.check_for_new_week())
        return 0
    print("알 수 없는 명령:", cmd)
    return 1


if __name__ == "__main__":
    sys.exit(main(sys.argv))
