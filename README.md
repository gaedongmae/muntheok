# 문턱 — 3관문 통과표

**AI 6곳이 추천한 1위 명소, 부모님 휠체어·아이 유모차로 정말 들어갈 수 있나요?**
GenRank.com의 AI 추천 순위를 **한국관광공사 열린관광 공식 무장애 정보**와 엮어 **입구 · 이동 · 화장실 3관문**으로 판정하고, 불통·미확인 1위 대신 통과한 차순위로 **1일 코스**를 짭니다. 현장에서는 폰 기울기 센서로 **경사로 각도**를 잽니다.

> **지금 상태: 실제 GenRank.com API v2 응답 연동 완료 (live 모드).**
> 측정 주 **2026-52주 (2026-12-20 측정)** · 방법론 **v7.2** · 2026-12-23 밤 KST에 실제 API로 받아 `cache/live/`에 저장한 응답을 그대로 화면에 보여 줍니다. 순위·점수·이전 순위는 모두 실제 값이고, fixture(예시) 배너와 ‘API 키 연결 전 예시’ 표시는 사라졌습니다. **무장애 시설 정보 26곳은 한국관광공사 열린관광 모두의 여행에서 2026-12-23에 직접 조회한 실제 값**이며, 지어낸 값은 0건입니다.

- **라이브 데모**: https://gaedongmae.github.io/muntheok/
- **저장소**: https://github.com/gaedongmae/muntheok
- 소스: 이 저장소 루트 (`build_site.py`, `gates.py`, `genrank_client.py`, `verify_site.py`)
- 정적 사이트 산출물: `web/` — sitemap **79개 URL** = `index.html` 1 + `about.html` 1 + `category/*.html` 5 + `mobility/*.html` 4 + `place/*.html` **68** (열린관광 검증 26곳 + GenRank 상위 10곳에만 나오는 미확인 42곳) + OG 카드 1개
- 검증: `verify_site.py` 43개 항목 전부 PASS (2026-12-23, `SITE_URL=https://gaedongmae.github.io/muntheok` 재빌드 후. 스크린샷은 실행 시 `downloads/`에 생성되며 저장소에는 넣지 않음)
- API 키: 셸 환경변수 `GENRANK_API_KEY`로만 읽음. 저장소·JSON·HTML·로그에 키 접두사 문자열 **0건**(검증 스크립트가 매번 확인).

---

## 1. 쓰는 사람과 여는 순간

- **누가**: 부모님(휠체어·보행기)을 모시는 40~60대 자녀, 유모차를 끄는 부모, 임산부·수술 후 보행 약자
- **여는 순간**: 금요일 밤 10시, "이번 주말 어디 가지?" — AI가 1위로 꼽은 명소를 보며 "엄마 휠체어로 입구부터 화장실까지 되나?"를 확인할 때
- **첫 화면**: 이동수단 버튼 하나(휠체어/유모차/보행기/임산부·부상)를 고르면 1위 판정·1일 코스·상위 10곳 통과표가 바로 바뀐다. 선택은 `localStorage`에 남아 다시 열어도 유지된다.
- **다음 할 일이 화면 안에서 이어짐**: 길찾기 딥링크 · 전화(`tel:`) · 전화 질문 5개 복사 · 체크리스트 인쇄 · 장소 상세 · GenRank.com 카테고리/장소/질문 원문 링크

## 2. 실행 방법

```bash
python3 genrank_client.py fetch   # 실제 API → cache/live/ (순위 5개×상위 100곳, /runs, /categories, 질문 5개)
SITE_URL=https://gaedongmae.github.io/muntheok python3 build_site.py   # web/ 정적 사이트 생성 (cache/live 실제 응답 → live 모드)
python3 server.py                 # http://127.0.0.1:8080/ (web/ 정적 서빙)
# 브라우저 검증 + 스크린샷 (Chromium/Playwright 필요)
SITE_URL=https://gaedongmae.github.io/muntheok python3 verify_site.py
```

환경변수 (`.env.example` 참고 — `.env*`는 `.gitignore`, 키를 코드·저장소·화면에 넣지 않는다):

| 이름 | 언제 | 뜻 |
|---|---|---|
| `GENRANK_API_KEY` | 선택 | GenRank API v2 키. 없으면 fixture 모드로 돌아간다. 있을 때만 서버에서 호출 |
| `SITE_URL` | 선택 | 배포 주소. canonical·og:image·sitemap 절대 URL에 사용. 기본 `https://muntheok.example` |

- 키가 있으면: `cache/live/`가 있으면 그것을 읽어 `live` 모드로 빌드한다(빌드 중 API 호출 없음). 새로 받으려면 `python3 genrank_client.py fetch`.
- 키가 없으면: `cache/fixture/`(스키마 동일 예시값)로 `fixture` 모드 빌드 (노란 배너 + ‘API 키 연결 전 예시’ 표시).

## 3. GenRank.com API v2 사용 (실제 호출 기록)

- 문서: https://www.genrank.com/api/v2/docs.md (v2.13.1), Base `https://www.genrank.com/api/v2`, 모든 라우트 GET
- 헤더: `Authorization: Bearer $GENRANK_API_KEY`, `language=ko` 필수. **브라우저에서 직접 호출하지 않는다**(CORS 없음) — 서버에서만.
- 개발 트랙 한도: 분당 30 / 하루 1,000 / 한 달 10,000 (2026-12-23 `X-Quota-*` 헤더로 잔여 확인).
- 응답 처리: `ETag`/`If-None-Match`(304 → 저장해 둔 실제 응답 재사용), 429는 `Retry-After`/`retry_after_seconds` 대기 후 제한 재시도, 5xx 백오프, 오류 본문 `{error, code}`를 그대로 예외로 전달.

### 2026-12-23 밤 실제 수집 결과 (`cache/live/`)

| 파일 | 응답 | 실제 내용 |
|---|---|---|
| `runs.json` | `GET /runs?language=ko&weeks=4&scope=national` | 최신 완료 주 **2026-12-20** (`completed`, 질문 2,938/2,938). 이전 주 12-13·12-06·11-29 모두 completed |
| `rankings-{key}.json` ×5 | `GET /categories/{key}/rankings?language=ko&limit=100` | 측정 주 2026-12-20 · 이전 주 2026-12-13 · 방법론 v7.2. 화면은 **상위 10곳**만 표시, **상위 100곳**은 열린관광 26곳과의 교차 매칭에 사용 |
| `categories.json` | `GET /categories?language=ko&limit=1000` | 전체 622개 카테고리 중 대상 5개의 질문 수·브랜드 수·영문 이름 |
| `questions-{key}.json` ×5 | `GET /categories/{key}/questions?language=ko&limit=200` | 질문 **26개**(활성 21 · 은퇴 5) 슬러그·문장·가중 점수(`rank.score`) |
| `state.json` | — | mode `live` · week_start 2026-12-20 · previous_week 2026-12-13 · methodology 7.2 · runs 요약 |

- 아직 호출하지 않은 경로: `GET /questions/{slug}/results`(질문 수만큼 쿼터 차감), `GET /entities/{id}/overview` — 다음 단계.

### 대상 카테고리 5개 (API가 준 실제 이름·규모)

| key | 이름(ko) | 질문(활성) | 브랜드 | 1위 (2026-52주) |
|---|---|---:|---:|---|
| `places-travel-attractions` | 관광 명소 | 6 | 667 | N서울타워 (122.0321) |
| `places-travel-parks` | 국립공원 | 3 | 125 | 옐로스톤 국립공원 (136.9635) |
| `places-travel-unesco` | 유네스코 유산 | 3 | 168 | 제주 화산섬과 용암동굴 (105.7591) |
| `places-travel-mountains` | 산 및 등산로 | 5 | 235 | 설악산 (172.3882) |
| `places-travel-islands` | 섬 | 4 | 252 | 제주 (132.951) |

### 화면에 연결한 GenRank.com 개별 링크 (응답의 슬러그 그대로)

| 링크 종류 | 형식 | 어디에 |
|---|---|---|
| 카테고리 | `https://www.genrank.com/ko-kr/c/{key}` | 모든 카테고리·장소 페이지의 출처 줄, 홈 출처 목록 |
| 이번 주 에디션 | `https://www.genrank.com/ko-kr/w/2026-52/c/{key}` | 카테고리 페이지 출처 줄·순위 밑 줄 (측정 주와 연결) |
| 장소(브랜드) | `https://www.genrank.com/ko-kr/e/{percent-encoded slug}` (예: `/ko-kr/e/n%EC%84%9C%EC%9A%B8%ED%83%80%EC%9B%8C`) | 1위 판정 카드, 장소 상세 패널, 장소 페이지의 순위 목록 |
| 질문 | `https://www.genrank.com/ko-kr/q/{slug}` (예: `/ko-kr/q/unesco-world-heritage-sites-visit-ko`) | 카테고리 페이지 ‘이 순위를 만든 질문’ 목록 (질문 26개 전부 링크) |

- 측정 주 표기: `2026-52주 (2026-12-20 측정)` — 헤더·판정 카드·순위 밑 줄·푸터·OG 카드에 표시.
- 화면 고정 표기: **출처: GenRank.com** · `AI 6곳이 답변에서 언급한 횟수로 만든 순위이며 품질·판매 순위가 아닙니다.`

### fixture 모드와 실제 모드 구분

| `genrank_client.py` 결과 `mode` | 조건 | 화면 |
|---|---|---|
| `fixture` | 키 없음 | 노란 배너 + `API 키 연결 전 예시` 태그. 합성 값은 카테고리 순위·점수·이전 순위뿐 |
| `live` | 키 있음, API 또는 `cache/live/` 실제 응답 | 배너 없음, 측정 주·출처 표시 |
| `stale_cache` | 키 있음, API 오류, 이전 실제 캐시 존재 | "이전에 저장한 실제 응답" 안내 + 오류 코드 |
| `error` | 키 있음, API 오류, 실제 캐시 없음 | 오류 문구·`Retry-After` 안내 (fixture로 슬쩍 대체하지 않음) |

## 4. 데이터 출처와 검증

### 4.1 한국관광공사 열린관광지목록 CSV (확보·확인 완료)

- 공공데이터포털 파일데이터 **15105717 한국관광공사_열린관광지목록**(2022-08-04판), 로그인 없이 다운로드 성공
  - 페이지 https://www.data.go.kr/data/15105717/fileData.do → `atchFileId=FILE_000000002596656`, `fileDetailSn=1` → `GET https://www.data.go.kr/cmm/cmm/fileDownload.do?...` (HTTP 200, 100,480바이트, 캡차 없음)
- **112행 × 6컬럼**: `순번, 지역분류, 관광지명, 설명, 주소, 연락처`
- 지역분류: 전라권 44 · 경상권 19 · 강원권 17 · 충청권 15 · 수도권 13 · 제주권 4 (같은 이름 1건: 남원관광지)
- 인코딩: 실제 바이트는 CP949 (HTTP 헤더는 UTF-8로 잘못 적혀 있었음). 원본과 UTF-8 변환본을 함께 둠
- **시설 항목 없음**: 이 CSV에는 입구·경사로·화장실 같은 무장애 시설 필드가 없다 → 목록 대조에만 쓰고, 판정에는 쓰지 않았다.

### 4.2 열린관광 모두의 여행 상세 페이지 (시설 검증)

- 공공데이터포털의 무장애 여행 정보 OpenAPI(15101897)는 `serviceKey`가 필요해 이번 스파이크에서는 호출하지 않았다.
- 대신 같은 기관의 공식 공개 포털 `https://access.visitkorea.or.kr` 에서 **26개 장소의 상세 페이지**를 사람이 보는 방식으로 열어, ‘무장애 편의정보’ 표(항목·상태·상세 내용)를 그대로 옮겼다.
  - robots.txt: `User-agent: * / Disallow: /*search*` → **`/search` 경로는 한 번도 호출하지 않았다.** 사용한 것은 robots가 허용하는 지역별 목록(`POST /map/ajax/getLocationBfAreaList.do`)과 상세(`GET /ms/detail.do?cotId=…`)뿐. 요청 간 0.4초 대기, 응답은 `data/_raw/_portal_cache/`에 보관.
  - 장소마다 `source_url`(상세 주소), `cotId`, 포털의 ‘수정일’(대부분 2026.12.18), 조회 시각을 `data/verified_places.json`에 기록.
- **26곳** = 2022 CSV 목록과 이름·주소가 일치하는 15곳 + 포털에는 등록된 유명 무장애 여행지 11곳(국립중앙박물관, 서울숲, 경복궁, 북촌한옥마을, 성산일출봉, 한라산, 광안리해수욕장, 태종대, 설악산 국립공원(외설악), 설악산 케이블카, 안목해변).
- 지어낸 무장애 정보는 **0건**. ‘미조사’는 ‘확인 필요’로만 표시한다.
- 상세 기록: `data/verification_notes.md`, `data/verified_places.json`, `data/verified_stats.json`, `data/kto_open_tourism_summary.json`

### 4.3 실제 데이터에서 나온 발견

**(a) 열린관광 26곳 공식 표 그대로**

| 항목(지체장애 탭 외) | 있음 | 없음 | 미조사 |
|---|---:|---:|---:|
| 화장실 (지체장애) | 26 | 0 | 0 |
| 주 출입 접근로 (지체장애) | 22 | 0 | 4 |
| 출입통로 (지체장애) | 18 | 3 | 5 |
| 엘리베이터 (지체장애) | 5 | 3 | 18 |
| 내부 이동 (지체장애) | 0 | 0 | **26** |
| 수유실 (영유아가족) | 13 | 3 | 10 |
| 유모차 대여 (영유아가족) | 13 | 4 | 9 |
| 유아용 보조의자/침대 (영유아가족) | 1 | 5 | 20 |

**(b) 실제 GenRank 순위(2026-52주)와 열린관광 26곳 교차 매칭**

- 다섯 카테고리 **상위 10곳(50칸)** 중 공식 시설 정보가 확인된 곳은 **5칸(5곳)**: 국립중앙박물관(관광 명소 2위) · 서울숲(3위) · 경복궁(7위) · 설악산 국립공원(국립공원 2위) · 한라산(산 및 등산로 5위). 나머지 45칸은 **미확인**이다.
- **상위 100곳**까지 넓히면 열린관광 26곳 중 **13곳**이 순위 안에 들어온다: 위 5곳 + 전주 한옥마을(관광 명소 13위) · 북촌한옥마을(21위) · 성산일출봉(26위) · 순천만습지(국립공원 34위) · 광안리해수욕장(43위) · 남이섬(섬 45위) · 안목해변(78위) · 순천만국가정원(99위).
- 교차 매칭 규칙: 장소 이름에서 괄호 설명과 공백을 뺀 값 비교 (`설악산 국립공원(외설악)` ↔ `설악산 국립공원`, `북촌한옥마을` ↔ `북촌 한옥마을`). 표기가 달라도 같은 곳이면 연결되고, 이름이 같아도 다른 대상이면(예: 산 카테고리의 `설악산` vs 국립공원 카테고리의 `설악산 국립공원`) 연결하지 않는다.
- 상위 10곳 기준 판정(휠체어):

| 카테고리 | 공식 정보 확인 | 통과 | 확인 필요 | 불통 | 미확인 |
|---|---:|---:|---:|---:|---:|
| 관광 명소 | 3/10 | 1 (국립중앙박물관) | 2 (서울숲·경복궁) | 0 | 7 |
| 국립공원 | 1/10 | 0 | 1 (설악산 국립공원) | 0 | 9 |
| 유네스코 유산 | 0/10 | 0 | 0 | 0 | 10 |
| 산 및 등산로 | 1/10 | 0 | 1 (한라산) | 0 | 9 |
| 섬 | 0/10 | 0 | 0 | 0 | 10 |

- 그래서 이번 주 1일 코스는 **관광 명소**만 3곳(국립중앙박물관 → 서울숲 → 경복궁)이고, 국립공원(설악산 국립공원)과 산 및 등산로(한라산)는 1곳, 유네스코 유산과 섬은 ‘2위 이하 모두 미확인’이라 코스를 만들지 않고 전화 확인 질문만 안내한다. 다섯 카테고리 1위는 모두 미확인이라 모두 코스에서 빠진다.

→ 첫 화면 ‘이번 주에 확인된 것’에 숫자·산식·표본(26곳)·조회일을 함께 박아 두었다.

## 5. 3관문 판정 규칙 (`gates.py` ↔ `web/assets/app.js` 동일 규칙)

공식 표의 **있음 / 없음 / 미조사**만 읽는다. 이동수단별로 요구 항목이 모두 ‘있음’이면 **통과**, 하나라도 ‘없음’이면 **불통**, ‘없음’ 없이 ‘미조사’가 있으면 **확인 필요**, 공식 기록이 없거나 이 프로토타입이 확인하지 못한 장소(`verified=false`)는 **미확인**(갈 수 없다는 뜻 아님).

| 이동수단 | 입구 | 이동 | 화장실 |
|---|---|---|---|
| 휠체어 | 지체장애·주 출입 접근로 | 지체장애·출입통로 + 엘리베이터 | 지체장애·화장실 |
| 유모차 | 지체장애·주 출입 접근로 | 지체장애·출입통로 + 영유아가족·유모차 대여 | 영유아가족·수유실 + (기타상세 또는 유아용 보조의자/침대 중 하나) |
| 보행기 | 지체장애·주 출입 접근로 | 지체장애·출입통로 + 고령자·휠체어 대여 | 지체장애·화장실 |
| 임산부·부상 | 지체장애·주 출입 접근로 | 지체장애·출입통로 | 지체장애·화장실 |

**1일 코스**: 1위가 불통·미확인이면 제외 → 2~10위 중 불통 관문이 없는 곳을 ‘통과’ 우선, 그다음 ‘확인 필요’ 순위순으로 세 곳 → 오전·점심·오후 배치. ‘확인 필요’로 들어간 곳은 전화 질문 5개로 확인하도록 안내. 차순위가 모두 미확인이면 코스를 만들지 않고 그 사실을 그대로 적는다.

**경사로 각도 측정**: `DeviceOrientationEvent`(β·γ로 기울기 계산, iOS는 `requestPermission()`, ‘영점 맞추기’ 지원) + **PC 데모용 슬라이더(0~15°)**. 각도·비율(1:12 환산)·참고 기준(1:12 ≈ 4.8°) 안내. 기록은 `localStorage`(최대 8개)에만 저장.

## 6. 화면·SEO·접근성

- **정적/SSR 호환**: 79개 페이지에 판정·본문이 첫 HTML에 들어 있음. JS는 이동수단·카테고리 전환, 장소 선택, 경사로 측정만 덧붙임(JS 없이도 읽힘).
- **페이지별 주소·메타**: `/`, `/about.html`, `/category/{key}.html` ×5, `/mobility/{mode}.html` ×4, `/place/{slug}.html` ×68(검증 26 + 상위 10곳의 미확인 42; 미확인 장소의 슬러그는 GenRank 엔티티 슬러그를 퍼센트 인코딩). 각 페이지 `title`·`meta description`·`canonical`·`og:*`·`twitter:card`·JSON-LD.
- `robots.txt`(전체 허용) · `sitemap.xml`(79 URL, 한글 슬러그 퍼센트 인코딩) · `og/og-home.png`(1200×630, 이번 주 1위의 실제 판정 스탬프) · `favicon.svg`
- 접근성: 시맨틱 heading/landmark, `aria-pressed`, `aria-live`, skip link, 터치 44px↑, `:focus-visible`, `prefers-reduced-motion`, 대비(먹색 #1B1A17 ↔ 종이 #F4F0E4 약 15:1, 빨강 #B53328 ↔ 종이 약 5.6:1).
- **디자인 금지 요소 점검**: 그라데이션 0건 · 이모지 0건 · 좌측 색 띠 카드 0건 · 비슷한 카드 격자 없음(괘선·표·도장 중심) · 유리 효과 0건 · `box-shadow` 0건 · “AI 기반/한눈에/인사이트/스마트한” 우리 문구 0건(장소 소개의 ‘한눈에’는 공식 소개 글 원문임을 명시). 팔레트: 미색 종이 `#F4F0E4` · 먹색 `#1B1A17` · 노란 문턱 `#E0A800` · 빨강 `#B53328`.
- 모바일 390×844: 가로 넘침 없음(검증 통과).

## 7. 안정성

- 키는 `GENRANK_API_KEY` 환경변수만 읽고 로그·파일·화면·`data.js`에 넣지 않음. `.env*`는 gitignore, `.env.example`만 둠. 제출 전 키 접두사 문자열 검색 **0건** 확인(검증 스크립트 1번 항목).
- 상태 표기: fixture / live / stale_cache(이전 주 기준) / error(오류·Retry-After). 빈 결과·오류 시 페이지가 깨지지 않게 처리.
- 304(ETag): 저장해 둔 실제 응답이 요청한 `limit`보다 적은 행만 가지고 있으면 ETag 없이 다시 받도록 처리(상위 10곳 캐시와 상위 100곳 요청이 어긋나지 않게).
- 정적 사이트라 런타임 장애가 없고, 갱신은 `python3 genrank_client.py fetch && python3 build_site.py`. `/runs`의 `completed`로 새 주 감지(`check_for_new_week()`).

## 8. 주간 갱신과 이어서 할 일

1. `python3 genrank_client.py fetch` → `python3 build_site.py` → `python3 verify_site.py` (일요일 KST 00:00 시작 새 에디션이 `completed`되면. 일요일은 분·일 한도가 기본값으로 내려가는 점 유의)
2. `GET /questions/{slug}/results`로 질문 소수만 읽어(질문 수만큼 쿼터 차감) **AI 6곳 답변 원문에서 ‘무장애·경사로·휠체어·유모차·수유실’을 말한 답의 수**를 세어 발견 카드에 추가
3. `GET /entities/{id}/overview`로 공동언급(co-mention)을 받아 1일 코스를 보강
4. 한국관광공사 무장애 여행 정보 OpenAPI(15101897) 활용신청을 하면 같은 공식 항목을 자동 동기화해 26곳 → 전국으로 확장 (CSV 112곳 기준선은 확보됨)
5. ~~배포 후 `SITE_URL` 실제 주소로 재빌드 → GitHub 공개~~ → **완료**: GitHub Pages https://gaedongmae.github.io/muntheok/ (주간 갱신 시 `SITE_URL=https://gaedongmae.github.io/muntheok python3 build_site.py` → `verify_site.py` → `web/`을 `gh-pages` 브랜치에 반영)

## 9. 파일 구조

```
work/genrank_2027/muntheok/
├─ README.md                  ← 이 문서
├─ genrank_client.py          ← GenRank API v2 어댑터(fixture/live/stale/error, ETag·429, questions)
├─ make_fixture.py            ← 스키마 동일 fixture 생성기 → cache/fixture/
├─ gates.py                   ← 3관문 판정·1일 코스 규칙
├─ build_site.py              ← 정적 사이트 빌더 (web/)
├─ server.py                  ← web/ 정적 서버
├─ verify_site.py             ← Playwright 검증·스크린샷 (live 모드 기준)
├─ verify_result.json         ← 마지막 검증 결과
├─ .env.example / .gitignore
├─ cache/
│  ├─ state.json              ← mode live · week · methodology · runs 요약
│  ├─ live/                   ← 실제 API 응답: rankings 5(상위 100곳) · categories · runs · questions 5
│  └─ fixture/                ← 키 없을 때 쓰는 예시 응답
├─ data/
│  ├─ kto_open_tourism_20220804.csv / .utf8.csv
│  ├─ kto_open_tourism_summary.json
│  ├─ verified_places.json    ← 26곳 공식 무장애 정보 + 원문 URL + 수정일
│  ├─ verified_stats.json
│  ├─ verification_notes.md
│  └─ _raw/                   ← 받은 원문·파서 (포털 캐시 `_portal_cache/`·원본 HTML·헤더는 .gitignore로 저장소에서 제외)
└─ web/                       ← 빌드 산출물
   ├─ index.html, about.html, robots.txt, sitemap.xml, favicon.svg
   ├─ category/*.html (5), mobility/*.html (4), place/*.html (68)
   ├─ assets/ style.css, print.css, app.js, data.js
   └─ og/og-home.html, og-home.png
```

## 10. 한계와 면책

- ‘미조사’는 **정보가 없다**는 뜻이지 갈 수 없다는 뜻이 아닙니다. ‘미확인’은 이 프로토타입이 아직 그 장소의 공식 시설 정보를 확인하지 못했다는 뜻입니다.
- 공식 조사 시점(장소별 수정일) 이후 시설이 바뀌거나 고장 날 수 있어 출발 전 전화 확인을 안내합니다.
- GenRank 순위는 매주 바뀝니다. 지금 화면은 **2026-52주 (2026-12-20 측정)** 응답이며, 이전 주 순위 차이(`previous_rank`)도 API 응답 그대로입니다. 순위는 품질·판매 순위가 아닙니다.
- GenRank.com 데이터 라이선스: 출처 표기 “Source: GenRank.com” / “출처: GenRank.com”. 본 프로토타입은 지수 전체를 재판매하지 않습니다.
- 무장애 정보(한국관광공사 열린관광 모두의 여행)는 지자체·시설이 제공한 공식 조사 결과이며, 서비스가 이를 보증하지 않습니다.

**출처: GenRank.com** · 무장애 정보: 한국관광공사 열린관광 모두의 여행(access.visitkorea.or.kr) · 목록: 공공데이터포털 한국관광공사_열린관광지목록(15105717)

## 라이선스

- 이 저장소의 코드는 [MIT License](LICENSE)로 배포합니다.
- 순위·측정 주 데이터의 출처는 GenRank.com이며, 무장애 시설 정보의 출처는 한국관광공사 열린관광 모두의 여행입니다. 각 데이터의 권리는 원 제공자에게 있습니다.
