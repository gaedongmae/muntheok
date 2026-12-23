/* 「문턱」 클라이언트 앱 — 첫 HTML(SSR)을 그대로 두고, 이동수단·카테고리 전환과 경사로 측정만 덧붙인다.
   fixture 표시는 절대 숨기지 않는다: data.site.fixture 이면 화면 문구에 "API 키 연결 전 예시"가 유지된다. */
(function () {
  'use strict';
  var D = window.__MUNTHEOK__;
  if (!D) return;

  var PAGES = {
    pass: '통과', check: '확인 필요', block: '불통', unknown: '미확인'
  };

  function esc(s) {
    return String(s == null ? '' : s)
      .replace(/&/g, '&amp;').replace(/</g, '&lt;').replace(/>/g, '&gt;')
      .replace(/"/g, '&quot;').replace(/'/g, '&#39;');
  }
  function statusClass(s) {
    return { '통과': 'pass', '확인 필요': 'check', '불통': 'block', '미확인': 'unknown' }[s] || 'unknown';
  }
  function stamp(s, small) {
    return '<span class="stamp stamp-' + statusClass(s) + (small ? ' stamp-small' : '') + '">' + esc(s) + '</span>';
  }
  function modeDef(key) {
    for (var i = 0; i < D.modes.length; i++) if (D.modes[i].key === key) return D.modes[i];
    return D.modes[0];
  }
  function catDef(key) {
    for (var i = 0; i < D.categories.length; i++) if (D.categories[i].key === key) return D.categories[i];
    return D.categories[0];
  }
  function placeOf(slug) { return D.places[slug]; }
  function judgment(slug, modeKey) {
    var p = placeOf(slug);
    if (!p || !p.judgments || !p.judgments[modeKey]) {
      var m = modeDef(modeKey);
      return {
        overall: '미확인', mode_label: m.label, block_gates: [], check_gates: [],
        gates: m.gates.map(function (g) { return { key: g.key, label: g.label, status: '미확인', items: [] }; })
      };
    }
    return p.judgments[modeKey];
  }

  function gateBlockHTML(gate) {
    var items = (gate.items || []).map(function (it) {
      return '<li><span class="it-label">' + esc(it.label) + '</span> <span class="it-status st-' + statusClass(it.status || '미확인') + '">' +
        esc(it.status || '기록 없음') + '</span>' +
        (it.detail ? '<span class="it-detail"> — ' + esc(it.detail) + '</span>' : '') + '</li>';
    }).join('');
    return '<div class="gate gate-' + statusClass(gate.status) + '" data-gate="' + esc(gate.key) + '">' +
      '<div class="gate-head"><span class="gate-label">' + esc(gate.label) + '</span>' + stamp(gate.status) + '</div>' +
      '<ul class="gate-items">' + items + '</ul></div>';
  }

  function prevRankHTML(prev, rank) {
    if (prev == null) return '<span class="prev-new">지난주 순위 없음</span>';
    if (prev === rank) return '<span class="prev-same">지난주 ' + prev + '위 그대로</span>';
    if (prev > rank) return '<span class="prev-up">지난주 ' + prev + '위 → ▲' + (prev - rank) + '</span>';
    return '<span class="prev-down">지난주 ' + prev + '위 → ▼' + (rank - prev) + '</span>';
  }

  function verdictHTML(cat, modeKey) {
    var r = cat.rankings[0];
    if (!r) return '<p>이번 주 순위가 비어 있습니다.</p>';
    var j = judgment(r.slug, modeKey);
    var p = placeOf(r.slug);
    var gatesHtml = j.gates.map(gateBlockHTML).join('');
    var sentence;
    if (j.overall === '불통') {
      sentence = '1위 ' + esc(r.name) + '은(는) 「' + esc(j.mode_label) + '」 기준 <b>' + esc(j.block_gates.join('·')) + '</b> 관문이 불통입니다.';
    } else if (j.overall === '미확인') {
      sentence = '1위 ' + esc(r.name) + '은(는) 열린관광 공식 시설 정보를 아직 확인하지 못했습니다(미확인).';
    } else if (j.overall === '확인 필요') {
      sentence = '1위 ' + esc(r.name) + '은(는) 「' + esc(j.mode_label) + '」 기준 <b>' + esc(j.check_gates.join('·')) + '</b> 관문이 확인 필요입니다.';
    } else {
      sentence = '1위 ' + esc(r.name) + '은(는) 「' + esc(j.mode_label) + '」 기준 세 관문을 모두 통과했습니다.';
    }
    var tag = D.site.fixture ? ' <span class="tag-fixture">예시 순위</span>' : '';
    var link = 'place/' + encodeURIComponent(r.slug) + '.html';
    var prefix = document.body.dataset.page === 'home' ? '' : '../';
    return '<div class="verdict-top">' +
      '<div class="verdict-rank"><span class="rank-num">1</span><span class="rank-word">위</span></div>' +
      '<div class="verdict-name"><p class="kicker">이번 주 1위 판정 · ' + esc(cat.name_ko) + ' ' + tag + '</p>' +
      '<h2><a href="' + prefix + link + '">' + esc(r.name) + '</a></h2>' +
      '<p class="verdict-meta">점수 ' + esc(r.score) + ' · ' + prevRankHTML(r.previous_rank, r.rank) + ' · 측정 주 ' + esc(D.site.week_label) + ' · 출처: <a href="' + esc(cat.source_url) + '" target="_blank" rel="noopener nofollow">GenRank.com</a>' + (r.genrank_url ? ' · <a href="' + esc(r.genrank_url) + '" target="_blank" rel="noopener nofollow">GenRank.com 장소 페이지</a>' : '') + '</p></div>' +
      '<div class="verdict-stamp">' + stamp(j.overall) + '</div></div>' +
      '<div class="gates">' + gatesHtml + '</div>' +
      '<p class="verdict-line">' + sentence + '</p>' +
      '<div class="verdict-actions"><a class="btn btn-ink" href="#course">대신 갈 곳 보기 ↓</a>' +
      '<a class="btn" href="' + prefix + link + '">공식 정보 살펴보기 →</a></div>';
  }

  function buildCourse(cat, modeKey) {
    var items = cat.rankings.map(function (r) {
      var p = placeOf(r.slug);
      return { r: r, p: p, j: judgment(r.slug, modeKey), verified: !!(p && p.verified !== false) };
    });
    if (!items.length) return null;
    var first = items[0];
    var firstBlocked = (first.j.overall === '불통' || first.j.overall === '미확인');
    var cands = items.slice(1).filter(function (x) {
      return x.j.overall === '통과' || x.j.overall === '확인 필요';
    });
    cands.sort(function (a, b) {
      var ao = a.j.overall === '통과' ? 0 : 1, bo = b.j.overall === '통과' ? 0 : 1;
      return ao - bo || a.r.rank - b.r.rank;
    });
    var slots = ['오전', '점심·오후', '오후'];
    var stops = cands.slice(0, 3).map(function (c, i) {
      return {
        slot: slots[i] || '', rank: c.r.rank, slug: c.r.slug, name: c.r.name, overall: c.j.overall,
        gates: c.j.gates.map(function (g) { return { key: g.key, label: g.label, status: g.status }; }),
        phone: c.p && c.p.phone

      };
    });
    var note;
    if (!stops.length) {
      var rest = items.slice(1);
      var allUnknown = rest.length > 0 && rest.every(function (x) { return x.j.overall === '미확인'; });
      note = allUnknown
        ? '2위 이하 모두 이 프로토타입이 아직 열린관광 공식 시설 정보를 확인하지 못한 곳(미확인)이라 통과 여부를 가릴 수 없었습니다. 아래 통과표에서 2위 장소부터 전화로 입구·이동·화장실을 확인하세요.'
        : '차순위 중 공식 정보로 불통이 없는 곳이 없습니다. 전화로 확인할 질문을 들고 아래 장소부터 문의하세요.';
    } else if (firstBlocked) {
      var why = first.j.overall === '불통' ? '불통' : '공식 정보 미확인';
      note = '1위 ' + first.r.name + '은(는) ' + why + '이라 이번 주 코스에서 뺐습니다. 아래는 불통 관문이 없는 차순위로 짠 1일 코스입니다.';
    } else {
      note = '1위가 세 관문을 통과했습니다. 이어서 갈 차순위 두 곳을 더했습니다.';
    }
    return { note: note, stops: stops };
  }

  function courseHTML(cat, modeKey) {
    var c = buildCourse(cat, modeKey);
    if (!c) return '<p>이번 주 순위가 비어 있어 코스를 만들지 못했습니다.</p>';
    var prefix = document.body.dataset.page === 'home' ? '' : '../';
    var stops = c.stops.map(function (s) {
      var strip = s.gates.map(function (g) {
        return '<span class="mini-st ' + statusClass(g.status) + '"><span>' + esc(g.label) + '</span> ' + esc(g.status) + '</span>';
      }).join('');
      var maps = 'https://map.naver.com/p/search/' + encodeURIComponent(s.name);
      var phoneBtn = s.phone ? '<a class="btn btn-small" href="tel:' + esc(s.phone) + '">전화 ' + esc(s.phone) + '</a>' : '';
      return '<li class="stop"><p class="stop-slot">' + esc(s.slot) + ' · 차순위 ' + s.rank + '위</p>' +
        '<h3><a href="' + prefix + 'place/' + encodeURIComponent(s.slug) + '.html">' + esc(s.name) + '</a></h3>' +
        '<div class="mini-gates">' + strip + '</div>' +
        '<div class="stop-actions"><a class="btn btn-small" href="' + prefix + 'place/' + encodeURIComponent(s.slug) + '.html">통과표 보기</a>' +
        phoneBtn + '<a class="btn btn-small" href="' + maps + '" target="_blank" rel="noopener nofollow">길찾기</a></div></li>';
    }).join('');
    var fixtureNote = D.site.fixture ? ' <span class="hint">예시 순위 기준</span>' : '';
    return '<p class="course-note">' + esc(c.note) + '</p><ol class="stops">' + stops + '</ol>' +
      '<p class="course-foot">\'확인 필요\' 관문은 공식 표에 <b>미조사</b>로 남아 있는 항목입니다. 출발 전 아래 질문으로 전화 확인을 하세요.' + fixtureNote + '</p>';
  }

  function discoveryHTML(cat, modeKey) {
    var counts = D.discovery.per_category[cat.key].modes[modeKey];
    var stMap = {};
    D.stats.item_status_counts.forEach(function (x) { stMap[x.category + '|' + x.item] = x; });
    var inner = stMap['지체장애|내부 이동'] || { '미조사': 0 };
    var elev = stMap['지체장애|엘리베이터'] || { '있음': 0, '없음': 0, '미조사': 0 };
    var toilet = stMap['지체장애|화장실'] || { '있음': 0 };
    var total = D.discovery.verified_total;
    var top = D.discovery.per_category[cat.key];
    var fixtureNote = D.site.fixture ? '예시 순위 기준 · ' : '';
    var cross = '';
    if (!D.site.fixture) {
      var rest = D.discovery.top10_slots - D.discovery.verified_top10_slots;
      cross = '<li><b>열린관광 26곳 × 이번 주 상위 10곳(' + D.discovery.top10_slots + '칸) 교차 매칭 — 공식 정보 확인 ' + D.discovery.verified_top10_slots + '칸(장소 ' + D.discovery.verified_in_top10_unique + '곳)</b> — ' +
        esc(D.discovery.verified_top10_text || '') + '. 나머지 ' + rest + '칸은 ‘미확인’입니다.</li>' +
        '<li><b>상위 ' + D.site.ranking_depth + '곳까지 넓히면 26곳 중 ' + D.discovery.verified_matched_any + '곳이 순위 안에</b> — 공식 표의 ‘있음/없음/미조사’를 확인할 수 있는 곳이 그만큼 늘어납니다. 교차 매칭은 장소 이름(공백·괄호 제외) 대조입니다.</li>';
    }
    var rankNote = D.site.fixture ? 'API 키 연결 전 예시' : ('실제 응답, ' + D.site.week_label);
    return '<p class="kicker">이번 주에 확인된 것</p>' +
      '<div class="discovery-lead"><p class="big-num">' + total + '<span>곳</span></p>' +
      '<p class="big-label">열린관광 모두의 여행에서 <b>시설 항목까지 직접 확인한 장소</b> (2026-12-23 조회). 2022년 열린관광지 목록 CSV 112곳 중 주소·이름이 일치하는 15곳과, 포털에 등록된 유명 무장애 여행지 11곳입니다.</p></div>' +
      '<ul class="discovery-list">' +
      '<li><b>‘내부 이동’이 채워진 곳 0 / ' + total + '</b> — 지체장애 탭 ‘내부 이동’은 ' + inner['미조사'] + '곳 모두 ‘미조사’입니다.</li>' +
      '<li><b>‘엘리베이터’ 있음 ' + elev['있음'] + ' · 없음 ' + elev['없음'] + ' · 미조사 ' + elev['미조사'] + '</b> — ' + total + '곳 기준. 없음 ' + elev['없음'] + '곳은 야외 지형이라 엘리베이터가 없는 곳도 있습니다.</li>' +
      '<li><b>‘화장실’ 있음 ' + toilet['있음'] + ' / ' + total + '</b> — 장애인 화장실 항목은 26곳 모두 ‘있음’으로 적혀 있습니다.</li>' + cross +
      '<li><b>' + fixtureNote + esc(cat.name_ko) + ' 상위 ' + top.total_in_top10 + '곳</b> 중 공식 정보 확인 ' + top.verified_in_top10 + '/' + top.total_in_top10 +
      ' · ‘' + esc(modeDef(modeKey).label) + '’ 기준 3관문 모두 통과 ' + counts['통과'] + '곳 · 불통 ' + counts['불통'] + '곳 · 확인 필요 ' + counts['확인 필요'] + '곳 · 미확인 ' + (counts['미확인'] || 0) + '곳.</li>' +
      '</ul>' +
      '<p class="fine">산식: 2026-12-23 access.visitkorea.or.kr의 26개 장소 상세 페이지 ‘무장애 편의정보’ 표를 그대로 센 값입니다. 순위 쪽 숫자는 GenRank API v2 카테고리 순위(' + rankNote + ')의 상위 10개(교차 매칭은 상위 ' + D.site.ranking_depth + '곳)를 기준으로 판정 규칙을 적용해 셌습니다. ‘미조사’는 정보가 없다는 뜻이며 갈 수 없다는 뜻이 아닙니다.</p>';
  }

  function rankListHTML(cat, modeKey, selectedSlug, prefix) {
    if (!cat.rankings.length) return '<li class="rank-row"><div class="rank-btn">순위가 비어 있습니다.</div></li>';
    return cat.rankings.map(function (r) {
      var p = placeOf(r.slug) || {};
      var j = judgment(r.slug, modeKey);
      var gatesS = j.gates.map(function (g) {
        return '<span class="mini-st ' + statusClass(g.status) + '"><span>' + esc(g.label) + '</span> ' + esc(g.status) + '</span>';
      }).join('');
      var sel = r.slug === selectedSlug;
      var sub = p.region || (r.verified ? '' : '공식 시설 정보 미확인');
      return '<li class="rank-row' + (sel ? ' is-selected' : '') + '" data-slug="' + esc(r.slug) + '">' +
        '<button type="button" class="rank-btn" data-select="' + esc(r.slug) + '" aria-pressed="' + (sel ? 'true' : 'false') + '">' +
        '<span class="r-rank">' + r.rank + '</span>' +
        '<span class="r-name"><strong>' + esc(r.name) + '</strong><span class="r-sub">' + esc(sub) + '</span></span>' +
        '<span class="r-gates">' + gatesS + '</span>' +
        '<span class="r-overall">' + stamp(j.overall, true) + '</span>' +
        '<span class="r-go" aria-hidden="true">→</span></button></li>';
    }).join('');
  }

  function checkListHTML() {
    return '<ol class="checklist-list small">' + D.checklist.map(function (q, i) {
      return '<li><span class="num">' + (i + 1) + '</span><span>' + esc(q) + '</span></li>';
    }).join('') + '</ol>';
  }

  function placeDetailHTML(slug, modeKey, prefix) {
    var p = placeOf(slug);
    if (!p) return '';
    var j = judgment(slug, modeKey);
    if (p.verified === false) {
      var unvRank = p.ranks && p.ranks.length ? p.ranks.slice(0, 2).map(function (rk) {
        return '<a href="' + prefix + 'category/' + rk.key + '.html">' + esc(rk.name) + '</a> ' + rk.rank + '위 <span class="hint">(점수 ' + esc(rk.score) + ' · 전체 ' + rk.total + '곳)</span>';
      }).join(' · ') + (p.genrank_url ? ' · <a href="' + esc(p.genrank_url) + '" target="_blank" rel="noopener nofollow">GenRank.com 장소 페이지</a>' : '') : '';
      return '<div class="detail-head"><h3>' + esc(p.name) + '</h3>' + stamp('미확인') + '</div>' +
        '<p class="detail-lede">이 장소는 아직 열린관광 모두의 여행에서 시설 정보를 확인하지 못했습니다. <b>미확인은 갈 수 없다는 뜻이 아닙니다.</b></p>' +
        '<p>출발 전 방문처나 관광안내소에 전화로 입구·이동·화장실을 확인하세요. 아래 질문을 그대로 물어보면 됩니다.</p>' +
        checkListHTML() +
        '<p class="fine">GenRank.com 순위: ' + unvRank + '</p>' +
        '<p class="fine">공식 정보를 확인하려면 <a href="https://access.visitkorea.or.kr/main/main.do" target="_blank" rel="nofollow noopener">열린관광 모두의 여행</a>에서 장소 이름을 찾아보세요.</p>';
    }
    var gatesHtml = j.gates.map(gateBlockHTML).join('');
    var phoneBtn = p.phone ? '<a class="btn btn-small" href="tel:' + esc(p.phone) + '">전화 ' + esc(p.phone) + '</a>' : '';
    var maps = 'https://map.naver.com/p/search/' + encodeURIComponent(p.name);
    var fixtureHint = D.site.fixture ? '예시 순위' : '';
    var rankLine = '';
    if (p.ranks && p.ranks.length) {
      rankLine = p.ranks.slice(0, 2).map(function (rk) {
        return '<a href="' + prefix + 'category/' + rk.key + '.html">' + esc(rk.name) + '</a> ' + rk.rank + '위 <span class="hint">(점수 ' + esc(rk.score) + ' · 전체 ' + rk.total + '곳)</span>';
      }).join(' · ');
      if (p.ranks.length > 2) rankLine += ' 외 ' + (p.ranks.length - 2) + '개 카테고리';
    } else {
      rankLine = '이번 주 다섯 카테고리 상위 ' + D.site.ranking_depth + '곳 안에는 들지 않았습니다.';
    }
    var entityLink = p.genrank_url ? ' · <a href="' + esc(p.genrank_url) + '" target="_blank" rel="noopener nofollow">GenRank.com 장소 페이지</a>' : '';
    return '<div class="detail-head"><div><h3>' + esc(p.name) + '</h3><p class="detail-region">' + esc(p.region || '') + '</p></div>' + stamp(j.overall) + '</div>' +
      '<div class="gates gates-detail">' + gatesHtml + '</div>' +
      '<div class="detail-actions"><a class="btn btn-ink" href="' + prefix + 'place/' + encodeURIComponent(slug) + '.html">장소 전체 페이지 →</a>' +
      phoneBtn + '<a class="btn btn-small" href="' + maps + '" target="_blank" rel="noopener nofollow">길찾기</a>' +
      '<a class="btn btn-small" href="' + esc(p.source_url) + '" target="_blank" rel="nofollow noopener">공식 원문 보기</a></div>' +
      '<dl class="detail-facts">' +
      '<div><dt>주소</dt><dd>' + esc(p.address) + '</dd></div>' +
      '<div><dt>문의</dt><dd>' + esc(p.contact) + '</dd></div>' +
      '<div><dt>이용시간</dt><dd>' + esc(p.hours) + '</dd></div>' +
      '<div><dt>쉬는 날</dt><dd>' + esc(p.closed) + '</dd></div>' +
      '<div><dt>공식 정보</dt><dd>한국관광공사 열린관광 모두의 여행 · 수정일 ' + esc(p.updated_at) + ' 기준 · <a href="' + esc(p.source_url) + '" target="_blank" rel="nofollow noopener">원문 페이지</a></dd></div>' +
      '<div><dt>GenRank 순위</dt><dd>' + rankLine + entityLink + ' <span class="hint">' + fixtureHint + '</span></dd></div>' +
      '</dl>';
  }

  function setModeButtons(modeKey) {
    document.querySelectorAll('.mode-btn').forEach(function (b) {
      var on = b.dataset.mode === modeKey;
      b.classList.toggle('is-on', on);
      b.setAttribute('aria-pressed', on ? 'true' : 'false');
    });
    var q = document.getElementById('mode-question');
    if (q) q.textContent = modeDef(modeKey).question;
  }
  function setCategoryTabs(catKey) {
    document.querySelectorAll('.cat-btn').forEach(function (b) {
      var on = b.dataset.category === catKey;
      b.classList.toggle('is-on', on);
      b.setAttribute('aria-pressed', on ? 'true' : 'false');
    });
  }

  /* ------------------------------------------------------------ home/category */
  var state = {
    category: document.body.dataset.category || D.categories[0].key,
    mode: document.body.dataset.mode || 'wheelchair',
    slug: null
  };
  try {
    if (document.body.dataset.page === 'home') {
      var sm = localStorage.getItem('muntheok.mode.v1');
      var sc = localStorage.getItem('muntheok.category.v1');
      if (sm && D.modes.some(function (m) { return m.key === sm; })) state.mode = sm;
      if (sc && D.categories.some(function (c) { return c.key === sc; })) state.category = sc;
    }
  } catch (e) { /* localStorage 사용 불가 시 기본값 유지 */ }

  function currentCat() { return catDef(state.category); }
  function ensureSlug() {
    var cat = currentCat();
    if (!state.slug || !cat.rankings.some(function (r) { return r.slug === state.slug; })) {
      state.slug = cat.rankings.length ? cat.rankings[0].slug : null;
    }
  }

  function renderRankingArea() {
    var cat = currentCat();
    ensureSlug();
    var prefix = document.body.dataset.page === 'home' ? '' : '../';
    var list = document.getElementById('ranking-list');
    if (list) list.innerHTML = rankListHTML(cat, state.mode, state.slug, prefix);
    var detail = document.getElementById('place-detail');
    if (detail && state.slug) detail.innerHTML = placeDetailHTML(state.slug, state.mode, prefix);
    var rt = document.getElementById('ranking-title');
    if (rt) rt.textContent = cat.name_ko;
    var src = document.getElementById('ranking-source');
    if (src) {
      src.innerHTML = '순위 데이터: GenRank.com API v2 <code>GET /categories/' + esc(cat.key) + '/rankings?language=ko&amp;limit=' + esc(D.site.ranking_depth) + '</code> · 측정 주 ' + esc(D.site.week_label) +
        ' · <a href="' + esc(cat.source_url) + '" target="_blank" rel="noopener nofollow">GenRank.com ' + esc(cat.name_ko) + ' 페이지</a>' +
        (cat.edition_url ? ' · <a href="' + esc(cat.edition_url) + '" target="_blank" rel="noopener nofollow">이번 주 에디션</a>' : '');
    }
  }

  function renderHomeOrCategory() {
    var cat = currentCat();
    ensureSlug();
    setModeButtons(state.mode);
    if (document.body.dataset.page === 'home') setCategoryTabs(state.category);
    var v = document.getElementById('verdict-panel');
    if (v) v.innerHTML = verdictHTML(cat, state.mode);
    var c = document.getElementById('course-panel');
    if (c) c.innerHTML = courseHTML(cat, state.mode);
    var d = document.getElementById('discovery');
    if (d) d.innerHTML = discoveryHTML(cat, state.mode);
    renderRankingArea();
  }

  document.addEventListener('click', function (ev) {
    var modeBtn = ev.target.closest ? ev.target.closest('.mode-btn') : null;
    if (modeBtn) {
      var mk = modeBtn.dataset.mode;
      state.mode = mk;
      try { localStorage.setItem('muntheok.mode.v1', mk); } catch (e) {}
      if (document.body.dataset.page === 'place') {
        updatePlacePage(mk);
      } else {
        renderHomeOrCategory();
      }
      return;
    }
    var catBtn = ev.target.closest ? ev.target.closest('.cat-btn') : null;
    if (catBtn) {
      state.category = catBtn.dataset.category;
      state.slug = null;
      try { localStorage.setItem('muntheok.category.v1', state.category); } catch (e) {}
      renderHomeOrCategory();
      return;
    }
    var selBtn = ev.target.closest ? ev.target.closest('[data-select]') : null;
    if (selBtn) {
      state.slug = selBtn.dataset.select;
      renderRankingArea();
    }
  });

  /* ------------------------------------------------------------ place page */
  function updatePlacePage(modeKey) {
    var slug = document.body.dataset.slug;
    var p = placeOf(slug);
    if (!p) return;
    var j = judgment(slug, modeKey);
    setModeButtons(modeKey);
    var box = document.getElementById('place-gates');
    if (box) box.innerHTML = j.gates.map(gateBlockHTML).join('');
    var lede = document.querySelector('.hero-lede');
    if (lede && p.verified !== false) {
      lede.innerHTML = esc(p.name) + ' — ‘' + esc(modeDef(modeKey).label) + '’ 기준 <b>' + esc(j.overall) + '</b> <span class="hint">이동수단을 바꾸면 판정이 달라집니다.</span>';
    }
  }

  /* ------------------------------------------------------------ copy / print */
  function copyText(text) {
    if (navigator.clipboard && navigator.clipboard.writeText) {
      return navigator.clipboard.writeText(text).catch(function () { return legacyCopy(text); });
    }
    return Promise.resolve(legacyCopy(text));
  }
  function legacyCopy(text) {
    var ta = document.createElement('textarea');
    ta.value = text; ta.setAttribute('readonly', '');
    ta.style.position = 'fixed'; ta.style.left = '-9999px';
    document.body.appendChild(ta); ta.select();
    try { document.execCommand('copy'); } catch (e) {}
    document.body.removeChild(ta);
  }
  function checklistText(names) {
    var lines = ['[문턱] 출발 전 전화 확인 질문' + (names ? ' — ' + names : '')];
    D.checklist.forEach(function (q, i) { lines.push((i + 1) + '. ' + q); });
    lines.push('출처: GenRank.com · 한국관광공사 열린관광 모두의 여행');
    return lines.join('\n');
  }
  function flash(el, msg) {
    if (!el) return;
    el.textContent = msg;
    setTimeout(function () { if (el.textContent === msg) el.textContent = ''; }, 2400);
  }
  document.addEventListener('click', function (ev) {
    var t = ev.target.closest ? ev.target.closest('#copy-checklist, #copy-place-questions') : null;
    if (t) {
      var names = t.dataset.names || t.dataset.place || '';
      var st = document.getElementById('copy-state');
      copyText(checklistText(names)).then(function () { flash(st, '복사했습니다.'); }, function () { flash(st, '복사가 되지 않았습니다.'); });
      return;
    }
    if (ev.target.closest && ev.target.closest('#print-page')) window.print();
  });

  /* ------------------------------------------------------------ incline meter */
  function initMeter() {
    var app = document.getElementById('meter-app');
    if (!app) return;
    var angleEl = document.getElementById('tilt-angle');
    var ratioEl = document.getElementById('tilt-ratio');
    var verdictEl = document.getElementById('tilt-verdict');
    var slider = document.getElementById('tilt-slider');
    var sliderVal = document.getElementById('slider-val');
    var statusEl = document.getElementById('tilt-status');
    var sensorEl = document.getElementById('tilt-sensor');
    var startBtn = document.getElementById('tilt-start');
    var zeroBtn = document.getElementById('tilt-zero');
    var saveBtn = document.getElementById('tilt-save');
    var logEl = document.getElementById('tilt-log');
    var KEY = 'muntheok.tiltLog.v1';
    var current = 0, baseline = 0, sensorTilt = null, sensorActive = false;

    function fmt(n) { return (Math.round(n * 10) / 10).toFixed(1); }
    function ratioText(a) {
      if (a <= 0.05) return '1 : —';
      var t = Math.tan(a * Math.PI / 180);
      if (t <= 0) return '1 : —';
      return '1 : ' + (1 / t).toFixed(1);
    }
    function readLog() { try { return JSON.parse(localStorage.getItem(KEY) || '[]'); } catch (e) { return []; } }
    function renderLog() {
      if (!logEl) return;
      var list = readLog();
      if (!list.length) { logEl.innerHTML = '<li class="empty">아직 기록이 없습니다.</li>'; return; }
      logEl.innerHTML = list.map(function (x) {
        return '<li><span>' + esc(x.at) + (x.place ? ' · ' + esc(x.place) : ' · 현장') + '</span><span>' + fmt(x.angle) + '° · ' + esc(x.ratio) + '</span></li>';
      }).join('');
    }
    function setAngle(a, skipSlider) {
      current = Math.max(0, Math.min(45, a));
      if (!skipSlider) slider.value = Math.min(15, current);
      angleEl.textContent = fmt(current);
      if (sliderVal) sliderVal.textContent = fmt(Math.min(15, current)) + '°';
      ratioEl.textContent = ratioText(current);
      var v;
      if (current <= 4.8) v = '1:12 이내 — 완만한 경사입니다.';
      else if (current <= 7.1) v = '1:12를 넘었습니다 — 주의. 계단·우회 동선을 확인하세요.';
      else v = '1:8을 넘었습니다 — 위험. 휠체어·유모차는 우회로를 찾으세요.';
      verdictEl.textContent = v;
    }
    slider.addEventListener('input', function () {
      sensorActive = false;
      setAngle(parseFloat(slider.value), true);
      statusEl.textContent = '슬라이더로 맞춘 각도입니다.';
    });
    function onOrient(ev) {
      if (ev.beta == null && ev.gamma == null) return;
      var beta = ev.beta || 0, gamma = ev.gamma || 0;
      sensorEl.textContent = '센서: β ' + fmt(beta) + '° · γ ' + fmt(gamma) + '°';
      var br = beta * Math.PI / 180, gr = gamma * Math.PI / 180;
      var tilt = Math.acos(Math.max(-1, Math.min(1, Math.cos(br) * Math.cos(gr)))) * 180 / Math.PI;
      sensorTilt = tilt;
      zeroBtn.disabled = false;
      if (sensorActive) {
        setAngle(Math.max(0, Math.abs(tilt - baseline)), true);
        statusEl.textContent = '센서로 재는 중 — 폰을 경사로에 길게 눕혀 두세요.';
      }
    }
    startBtn.addEventListener('click', function () {
      if (typeof window.DeviceOrientationEvent === 'undefined') {
        statusEl.textContent = '이 브라우저에는 기울기 센서(DeviceOrientationEvent)가 없습니다. 아래 슬라이더로 각도를 맞춰 보세요.';
        return;
      }
      function begin() {
        sensorActive = true;
        sensorTilt = null;
        window.addEventListener('deviceorientation', onOrient, { passive: true });
        statusEl.textContent = '센서를 읽는 중입니다… 폰을 경사로에 길게 눕혀 두세요.';
        setTimeout(function () {
          if (sensorActive && sensorTilt === null) {
            sensorActive = false;
            statusEl.textContent = '기울기 센서 응답이 없습니다. 아래 슬라이더로 각도를 맞춰 보세요.';
          }
        }, 1800);
      }
      if (typeof DeviceOrientationEvent.requestPermission === 'function') {
        DeviceOrientationEvent.requestPermission().then(function (p) {
          if (p === 'granted') begin();
          else statusEl.textContent = '기울기 센서 권한이 거부되었습니다. 아래 슬라이더로 각도를 맞춰 보세요.';
        }).catch(function () {
          statusEl.textContent = '권한 요청에 실패했습니다. 아래 슬라이더로 각도를 맞춰 보세요.';
        });
      } else {
        begin();
      }
    });
    zeroBtn.addEventListener('click', function () {
      if (sensorTilt !== null) {
        baseline = sensorTilt;
        statusEl.textContent = '영점을 맞췄습니다. 이제 경사로 위에 폰을 두세요.';
      } else {
        statusEl.textContent = '센서 값을 먼저 읽어야 영점을 맞출 수 있습니다.';
      }
    });
    saveBtn.addEventListener('click', function () {
      var list = readLog();
      var d = new Date();
      var at = (d.getMonth() + 1) + '/' + d.getDate() + ' ' + String(d.getHours()).padStart(2, '0') + ':' + String(d.getMinutes()).padStart(2, '0');
      list.unshift({ angle: current, ratio: ratioText(current), at: at, place: app.dataset.place || '' });
      try { localStorage.setItem(KEY, JSON.stringify(list.slice(0, 8))); } catch (e) {}
      renderLog();
      statusEl.textContent = '이 각도를 기록했습니다. (이 브라우저에만 저장)';
    });
    renderLog();
    setAngle(0, true);
  }

  /* ------------------------------------------------------------ boot */
  var page = document.body.dataset.page;
  if (page === 'home' || page === 'category') {
    renderHomeOrCategory();
  } else if (page === 'place') {
    setModeButtons(state.mode);
  }
  initMeter();
})();
