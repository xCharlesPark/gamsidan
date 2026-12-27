/* 의사록 검색: 찾기를 누를 때 회기별 자료를 받아 브라우저 안에서 찾습니다. */
(function () {
  var form = document.getElementById("search");
  if (!form) return;
  var $ = function (id) { return document.getElementById(id); };
  var q = $("q"), fs = $("f-session"), fc = $("f-committee");
  var list = $("list"), results = $("results"), status = $("status"), hits = $("hits"), more = $("more");
  var base = form.dataset.base, sessions = form.dataset.sessions.split(",");
  var PAGE = 30, cache = {}, found = [], shown = 0, terms = [], run = 0;

  function load(s) {
    if (!cache[s]) {
      cache[s] = fetch(base + "search/" + s + ".json").then(function (r) {
        if (!r.ok) throw new Error(r.status);
        return r.json();
      }).catch(function (e) { delete cache[s]; throw e; });
    }
    return cache[s];
  }

  function filterList() {
    list.querySelectorAll(".m-session").forEach(function (sec) {
      var any = false;
      sec.querySelectorAll("li").forEach(function (li) {
        li.hidden = !!fc.value && li.dataset.committee !== fc.value;
        if (!li.hidden) any = true;
      });
      sec.hidden = !any || (!!fs.value && sec.dataset.session !== fs.value);
    });
  }

  function marked(el, text) {
    var low = text.toLowerCase(), i = 0;
    while (i < text.length) {
      var at = -1, len = 0;
      terms.forEach(function (t) {
        var p = low.indexOf(t, i);
        if (p >= 0 && (at < 0 || p < at || (p === at && t.length > len))) { at = p; len = t.length; }
      });
      if (at < 0) break;
      el.append(text.slice(i, at));
      var m = document.createElement("mark");
      m.textContent = text.slice(at, at + len);
      el.append(m);
      i = at + len;
    }
    el.append(text.slice(i));
  }

  function snippet(text) {
    var low = text.toLowerCase(), at = -1;
    terms.forEach(function (t) { var p = low.indexOf(t); if (p >= 0 && (at < 0 || p < at)) at = p; });
    var from = Math.max(0, at - 50), to = Math.min(text.length, Math.max(at, 0) + 130);
    return (from ? "… " : "") + text.slice(from, to).replace(/\n/g, " ") + (to < text.length ? " …" : "");
  }

  function show() {
    found.slice(shown, shown + PAGE).forEach(function (h) {
      var li = document.createElement("li"), a = document.createElement("a");
      a.href = base + h.m.id + "/" + (h.p[0] ? "#" + h.p[0] : "");
      var small = document.createElement("small"), b = document.createElement("b"), span = document.createElement("span");
      small.textContent = h.m.held.replace(/-/g, ".") + " · " + h.m.title + (h.m.provisional ? " · 임시회의록" : "");
      marked(b, h.p[1] || "안건·회의 정보");
      marked(span, snippet(h.p[2]));
      a.append(small, b, span); li.append(a); hits.append(li);
    });
    shown = Math.min(found.length, shown + PAGE);
    more.hidden = shown >= found.length;
  }

  function search() {
    var mine = ++run, text = q.value.trim().toLowerCase();
    terms = text.split(/\s+/).filter(Boolean);
    var url = new URL(location.href);
    [["q", q.value.trim()], ["session", fs.value], ["committee", fc.value]].forEach(function (p) {
      if (p[1]) url.searchParams.set(p[0], p[1]); else url.searchParams.delete(p[0]);
    });
    try { history.replaceState(null, "", url); } catch (e) { /* 주소를 못 바꿔도 검색은 됩니다 */ }
    results.hidden = !terms.length;
    list.hidden = !!terms.length;
    if (!terms.length) { filterList(); return; }
    hits.textContent = ""; more.hidden = true; status.textContent = "찾는 중입니다…";
    Promise.all((fs.value ? [fs.value] : sessions).map(load)).then(function (all) {
      if (mine !== run) return;
      found = []; shown = 0;
      all.forEach(function (ms) {
        ms.forEach(function (m) {
          if (fc.value && m.committee !== fc.value) return;
          m.parts.forEach(function (p) {
            var hay = (p[1] + "\n" + p[2]).toLowerCase();
            if (terms.every(function (t) { return hay.indexOf(t) >= 0; })) found.push({ m: m, p: p });
          });
        });
      });
      // 최근 회의 먼저, 같은 회의 안에서는 발언 순서대로 (정렬은 순서를 유지합니다)
      found.sort(function (a, b) { return a.m.held < b.m.held ? 1 : a.m.held > b.m.held ? -1 : 0; });
      status.textContent = found.length ? "'" + q.value.trim() + "' 검색 결과 " + found.length.toLocaleString("ko") + "곳, 최근 회의부터" : "'" + q.value.trim() + "'이(가) 나온 곳이 없습니다. 낱말을 줄이거나 회기와 회의를 '모두'로 바꿔 보세요.";
      show();
    }).catch(function () {
      if (mine === run) status.textContent = "검색 자료를 불러오지 못했습니다. 잠시 뒤 다시 찾아 주세요.";
    });
  }

  form.addEventListener("submit", function (e) { e.preventDefault(); search(); });
  q.addEventListener("input", function () { if (!q.value.trim()) search(); });
  [fs, fc].forEach(function (s) { s.addEventListener("change", search); });
  more.addEventListener("click", show);
  var params = new URLSearchParams(location.search);
  q.value = params.get("q") || ""; fs.value = params.get("session") || ""; fc.value = params.get("committee") || "";
  if (fs.selectedIndex < 0) fs.value = "";
  if (fc.selectedIndex < 0) fc.value = "";
  if (q.value || fs.value || fc.value) search();
})();
