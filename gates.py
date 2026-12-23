#!/usr/bin/env python3
"""「문턱」 3관문 판정 규칙과 1일 코스 생성.

무장애 정보의 출처: 한국관광공사 '열린관광 모두의 여행'(access.visitkorea.or.kr)
각 장소 상세 페이지의 '무장애 편의정보' 항목(지체장애·영유아가족·고령자 탭)을
그대로 읽어서 판정한다. 값은 있음 / 없음 / 미조사 세 가지뿐이며, 임의로 추정하지 않는다.

판정 원칙
- 관문별로 요구 항목이 모두 '있음' → 통과
- 하나라도 '없음' → 불통
- '없음'은 없고 하나라도 '미조사'(또는 항목 자체가 없음) → 확인 필요
- 공식 상세 기록이 없는 장소 → 미확인 (모든 관문 미확인)

이 파일의 규칙은 web/assets/app.js 의 판정 로직과 같은 규칙이며,
README의 '판정 규칙' 표에도 그대로 적는다.
"""

from copy import deepcopy

STATUS_PASS = "통과"
STATUS_CHECK = "확인 필요"
STATUS_BLOCK = "불통"
STATUS_UNKNOWN = "미확인"

# 각 요구사항: {"label": 표시 이름, "cat": 유형 탭, "name": 항목 이름}
# 또는 {"label": ..., "any": [{"cat":..., "name":...}, ...]} → 하나라도 있음이면 있음
MODES = [
    {
        "key": "wheelchair",
        "label": "휠체어",
        "short": "휠체어·전동스쿠터",
        "question": "바퀴로 입구까지 들어가고, 층을 옮기고, 장애인 화장실을 쓸 수 있나요?",
        "gates": {
            "entrance": {
                "label": "입구",
                "items": [
                    {"label": "주 출입 접근로", "cat": "지체장애", "name": "주 출입 접근로"},
                ],
            },
            "path": {
                "label": "이동",
                "items": [
                    {"label": "출입통로", "cat": "지체장애", "name": "출입통로"},
                    {"label": "엘리베이터", "cat": "지체장애", "name": "엘리베이터"},
                ],
            },
            "toilet": {
                "label": "화장실",
                "items": [
                    {"label": "화장실", "cat": "지체장애", "name": "화장실"},
                ],
            },
        },
    },
    {
        "key": "stroller",
        "label": "유모차",
        "short": "유모차·아기 동반",
        "question": "유모차로 턱 없이 들어가고, 유모차를 빌리고, 수유실·기저귀 교환대를 쓸 수 있나요?",
        "gates": {
            "entrance": {
                "label": "입구",
                "items": [
                    {"label": "주 출입 접근로", "cat": "지체장애", "name": "주 출입 접근로"},
                ],
            },
            "path": {
                "label": "이동",
                "items": [
                    {"label": "출입통로", "cat": "지체장애", "name": "출입통로"},
                    {"label": "유모차 대여", "cat": "영유아가족", "name": "유모차 대여"},
                ],
            },
            "toilet": {
                "label": "화장실",
                "items": [
                    {"label": "수유실", "cat": "영유아가족", "name": "수유실"},
                    {
                        "label": "기저귀 교환대·유아용 보조의자",
                        "any": [
                            {"cat": "영유아가족", "name": "기타상세"},
                            {"cat": "영유아가족", "name": "유아용 보조의자/침대"},
                        ],
                    },
                ],
            },
        },
    },
    {
        "key": "walker",
        "label": "보행기",
        "short": "보행기·지팡이·고령자",
        "question": "보행기나 지팡이로 들어가고, 휠체어를 빌릴 수 있고, 화장실을 쓸 수 있나요?",
        "gates": {
            "entrance": {
                "label": "입구",
                "items": [
                    {"label": "주 출입 접근로", "cat": "지체장애", "name": "주 출입 접근로"},
                ],
            },
            "path": {
                "label": "이동",
                "items": [
                    {"label": "출입통로", "cat": "지체장애", "name": "출입통로"},
                    {"label": "휠체어 대여", "cat": "고령자", "name": "휠체어 대여"},
                ],
            },
            "toilet": {
                "label": "화장실",
                "items": [
                    {"label": "화장실", "cat": "지체장애", "name": "화장실"},
                ],
            },
        },
    },
    {
        "key": "injury",
        "label": "임산부·부상",
        "short": "임산부·수술 후·일시 부상",
        "question": "잠깐 다친 몸으로 들어가고, 턱 없이 지나가고, 화장실을 쓸 수 있나요?",
        "gates": {
            "entrance": {
                "label": "입구",
                "items": [
                    {"label": "주 출입 접근로", "cat": "지체장애", "name": "주 출입 접근로"},
                ],
            },
            "path": {
                "label": "이동",
                "items": [
                    {"label": "출입통로", "cat": "지체장애", "name": "출입통로"},
                ],
            },
            "toilet": {
                "label": "화장실",
                "items": [
                    {"label": "화장실", "cat": "지체장애", "name": "화장실"},
                ],
            },
        },
    },
]

MODES_BY_KEY = {m["key"]: m for m in MODES}


def _find_item(place, cat, name):
    bf = place.get("barrier_free") or {}
    if isinstance(bf, dict):
        blk = bf.get(cat) or {}
        for it in blk.get("items", []):
            if it.get("name") == name:
                return it
        return None
    for p in bf:
        if p.get("category") == cat:
            for it in p.get("items", []):
                if it.get("name") == name:
                    return it
    return None


def _item_status(place, item):
    if "any" in item:
        sts = []
        for sub in item["any"]:
            it = _find_item(place, sub["cat"], sub["name"])
            sts.append(it.get("status") if it else None)
        if any(s == "있음" for s in sts):
            return "있음"
        if sts and all(s == "없음" for s in sts):
            return "없음"
        return "미조사"
    it = _find_item(place, item["cat"], item["name"])
    return it.get("status") if it else None


def judge_gate(place, gate):
    """관문 하나의 판정과 근거 항목을 돌려준다."""
    if not place:
        return {
            "status": STATUS_UNKNOWN,
            "items": [{"label": it["label"], "status": None, "detail": ""} for it in gate["items"]],
        }
    items = []
    for it in gate["items"]:
        st = _item_status(place, it)
        detail = ""
        pairs = []
        if "any" not in it:
            found = _find_item(place, it["cat"], it["name"])
            if found:
                detail = found.get("detail") or ""
                pairs = found.get("pairs") or []
        else:
            details = []
            for sub in it["any"]:
                found = _find_item(place, sub["cat"], sub["name"])
                if found and found.get("status") == "있음":
                    details.append(found.get("detail") or sub["name"] + " 있음")
            detail = " / ".join(d for d in details if d)
        items.append({"label": it["label"], "status": st, "detail": detail, "pairs": pairs})
    statuses = [i["status"] for i in items]
    if any(s == "없음" for s in statuses):
        status = STATUS_BLOCK
    elif statuses and all(s == "있음" for s in statuses):
        status = STATUS_PASS
    else:
        status = STATUS_CHECK
    return {"status": status, "items": items}


def judge_place(place, mode_key):
    """장소 하나를 이동수단 하나로 판정한다.

    place 가 없거나 verified=False(열린관광 공식 시설 정보를 확인하지 못한 장소) 면
    세 관문 모두 미확인으로 돌려준다.
    """
    mode = MODES_BY_KEY[mode_key]
    if not place or place.get("verified") is False:
        gates = [
            {"key": gkey, "label": mode["gates"][gkey]["label"], "status": STATUS_UNKNOWN,
             "items": [{"label": it["label"], "status": None, "detail": ""} for it in mode["gates"][gkey]["items"]]}
            for gkey in ("entrance", "path", "toilet")
        ]
        return {"mode": mode_key, "mode_label": mode["label"], "overall": STATUS_UNKNOWN,
                "gates": gates, "block_gates": [], "check_gates": []}
    gates = []
    for gkey in ("entrance", "path", "toilet"):
        g = mode["gates"][gkey]
        r = judge_gate(place, g)
        gates.append({"key": gkey, "label": g["label"], "status": r["status"], "items": r["items"]})
    if any(g["status"] == STATUS_BLOCK for g in gates):
        overall = STATUS_BLOCK
    elif all(g["status"] == STATUS_PASS for g in gates):
        overall = STATUS_PASS
    else:
        overall = STATUS_CHECK
    block_gates = [g["label"] for g in gates if g["status"] == STATUS_BLOCK]
    check_gates = [g["label"] for g in gates if g["status"] == STATUS_CHECK]
    return {
        "mode": mode_key,
        "mode_label": mode["label"],
        "overall": overall,
        "gates": gates,
        "block_gates": block_gates,
        "check_gates": check_gates,
    }


def judge_all_modes(place):
    return {m["key"]: judge_place(place, m["key"]) for m in MODES}


def build_course(rankings, places_by_slug, mode_key):
    """이번 주 1위가 불통·미확인이면, 불통 없는 차순위로 1일 코스를 짠다.

    rankings: [{'rank','slug','name',...}] (1위부터)
    반환: {'first': {judgment, ranking}, 'status', 'stops': [...], 'note'}
    """
    items = []
    for r in rankings:
        p = places_by_slug.get(r["slug"])
        j = judge_place(p, mode_key)
        items.append({"ranking": r, "judgment": j, "verified": p is not None})
    if not items:
        return None
    first = items[0]
    first_blocked = first["judgment"]["overall"] in (STATUS_BLOCK, STATUS_UNKNOWN)
    # 통과한 차순위: 불통 없음. 3관문 모두 통과를 먼저, 그다음 확인 필요.
    candidates = [x for x in items[1:] if x["judgment"]["overall"] in (STATUS_PASS, STATUS_CHECK)]
    candidates.sort(key=lambda x: (0 if x["judgment"]["overall"] == STATUS_PASS else 1, x["ranking"]["rank"]))
    stops = []
    for c in candidates[:3]:
        stops.append({
            "rank": c["ranking"]["rank"],
            "slug": c["ranking"]["slug"],
            "name": c["ranking"]["name"],
            "overall": c["judgment"]["overall"],
            "gates": [{"key": g["key"], "label": g["label"], "status": g["status"]} for g in c["judgment"]["gates"]],
            "verified": c["verified"],
        })
    # 오전·점심·오후 라벨
    slots = ["오전", "점심·오후", "오후"]
    for i, s in enumerate(stops):
        s["slot"] = slots[i] if i < len(slots) else ""
    if not stops:
        rest = items[1:]
        if rest and all(x["judgment"]["overall"] == STATUS_UNKNOWN for x in rest):
            note = (
                "2위 이하 모두 이 프로토타입이 아직 열린관광 공식 시설 정보를 확인하지 못한 곳(미확인)이라 "
                "통과 여부를 가릴 수 없었습니다. 아래 통과표에서 2위 장소부터 전화로 입구·이동·화장실을 확인하세요."
            )
        else:
            note = "차순위 중 공식 정보로 불통이 없는 곳이 없습니다. 전화로 확인할 질문을 들고 아래 장소부터 문의하세요."
    elif first_blocked:
        why = "불통" if first["judgment"]["overall"] == STATUS_BLOCK else "공식 정보 미확인"
        note = (
            f"1위 {first['ranking']['name']}은(는) {why}이라 이번 주 코스에서 뺐습니다. "
            "아래는 불통 관문이 없는 차순위로 짠 1일 코스입니다."
        )
    else:
        note = "1위가 세 관문을 통과했습니다. 이어서 갈 차순위 두 곳을 더했습니다."
    return {
        "first": {
            "rank": first["ranking"]["rank"],
            "slug": first["ranking"]["slug"],
            "name": first["ranking"]["name"],
            "overall": first["judgment"]["overall"],
            "block_gates": first["judgment"]["block_gates"],
            "check_gates": first["judgment"]["check_gates"],
            "verified": first["verified"],
        },
        "first_blocked": first_blocked,
        "stops": stops,
        "note": note,
    }
