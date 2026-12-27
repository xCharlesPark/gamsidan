/* 의사록: 회의록 본문을 원자료 저장소에서 바로 읽어 보여 주고, 그 안에서 찾습니다. */
(function () {
  var here = document.currentScript.dataset;
  var SPEAKER = /^\*\*○ ?([^*]+)\*\*(?: (.*))?$/;
  var LINK = /^- \[(.+)\]\((https:\/\/bookcouncil\.jongno\.go\.kr\/[^\s)]+)\)$/;
  // 발언자가 아니라 회의록 끝의 참석자 명단 제목
  var ROSTER = /^(출석|결석|청가|불참|기타참석자|의회사무국$|속기사$)/;
  var VOTES = "(표결 찬반 의원 성명)";

  function get(url) {
    return fetch(url).then(function (r) {
      if (!r.ok) throw new Error(r.status);
      return r.text();
    });
  }

  function source(file) {
    var path = file.split("/").map(encodeURIComponent).join("/");
    return get(here.source + path).catch(function (e) {
      if (!here.backup) throw e;
      return get(here.backup + path);
    });
  }

  function plain(line) {
    var m = LINK.exec(line);
    if (m) return m[1];
    return line.replace(/^#{1,2} /, "").replace(/\*\*([^*]+)\*\*/g, "$1");
  }

  /* 회의록 한 건을 화면 조각(blocks)과 검색 단위(parts)로 나눕니다. 글자는 고치지 않습니다. */
  function parse(text) {
    var lines = text.replace(/^\uFEFF/, "").split(/\r?\n/).map(function (x) { return x.trimEnd(); });
    var body = lines.slice(lines.indexOf("---") + 1);
    var blocks = [], parts = [], para = null, speeches = 0, headings = 0;
    var part = { a: "", s: "", t: [] };
    function begin(anchor, speaker) {
      if (part.t.length) parts.push(part);
      part = { a: anchor, s: speaker, t: [] };
    }
    function block(kind, line, id) { para = null; blocks.push({ kind: kind, lines: [line], id: id }); }
    function paragraph(line) {
      if (!para) { para = { kind: "p", lines: [] }; blocks.push(para); }
      para.lines.push(line);
      part.t.push(plain(line));
    }
    body.forEach(function (line) {
      var sp = SPEAKER.exec(line);
      if (!line) para = null;
      else if (line === "---") block("hr", "");
      else if (line.startsWith("## ")) {
        begin("a" + (++headings), "");
        part.t.push(line.slice(3));
        block("h3", line.slice(3), part.a);
      } else if (line.startsWith("# ")) {
        part.t.push(line.slice(2));
        block("title", line.slice(2));
      } else if (sp && ROSTER.test(sp[1])) {
        begin(part.a, "");
        part.t.push(plain(line));
        block("roster", line);
      } else if (sp) {
        begin("s" + (++speeches), sp[1]);
        block("speaker", line.slice(2, line.indexOf("**", 2)), part.a);
        if (sp[2]) paragraph(sp[2]);
      } else if (line === VOTES) {
        begin("votes", "");
        part.t.push(line);
        block("votes", line, "votes");
      } else paragraph(line);
    });
    if (part.t.length) parts.push(part);
    return { blocks: blocks, parts: parts.map(function (p) { return [p.a, p.s, p.t.join("\n")]; }) };
  }

  function inline(el, text) {
    text.split(/\*\*([^*]+)\*\*/).forEach(function (piece, i) {
      if (!piece) return;
      if (i % 2) { var b = document.createElement("b"); b.textContent = piece; el.append(b); }
      else el.append(piece);
    });
  }

  function render(blocks, target) {
    var all = document.createDocumentFragment();
    blocks.forEach(function (b) {
      var el = document.createElement(b.kind === "hr" ? "hr" : b.kind === "h3" ? "h3" : "p");
      if (b.id) el.id = b.id;
      if (b.kind === "speaker") {
        var a = document.createElement("a");
        a.href = "#" + b.id; a.textContent = b.lines[0]; el.append(a);
      } else if (b.kind === "h3" || b.kind === "title") el.textContent = b.lines[0];
      else b.lines.forEach(function (line, i) {
        if (i) el.append(document.createElement("br"), "\n");
        inline(el, line);
      });
      if (b.kind !== "p" && b.kind !== "h3" && b.kind !== "hr") el.className = "m-" + b.kind;
      all.append(el);
    });
    target.replaceChildren(all);
  }

  /* 회의별 페이지 */
  var bodyEl = document.getElementById("m-body");
  if (bodyEl) {
    source(bodyEl.dataset.file).then(function (text) {
      render(parse(text).blocks, bodyEl);
      bodyEl.removeAttribute("aria-busy");
      // 본문이 늦게 들어오므로 주소의 #위치로 다시 옮깁니다.
      if (location.hash) location.replace(location.hash);
    }).catch(function () {
      bodyEl.removeAttribute("aria-busy");
      bodyEl.querySelector("p").textContent = "회의록을 불러오지 못했습니다. 잠시 뒤 새로고침하거나 위의 원문 링크로 봐 주세요.";
    });
  }

  /* 목록 페이지의 검색 */
  var form = document.getElementById("search");
  if (!form) return;
  var $ = function (id) { return document.getElementById(id); };
  var q = $("q"), fs = $("f-session"), fc = $("f-committee");
  var list = $("list"), results = $("results"), status = $("status"), hits = $("hits"), more = $("more");
  var PAGE = 30, cache = {}, found = [], shown = 0, terms = [], run = 0;
  var meetings = Array.from(list.querySelectorAll("li[data-file]")).map(function (li) {
    return Object.assign({ url: li.querySelector("a").href }, li.dataset);
  });

  function load(m) {
    if (!cache[m.file]) {
      cache[m.file] = source(m.file).then(function (t) { return parse(t).parts; })
        .catch(function (e) { delete cache[m.file]; throw e; });
    }
    return cache[m.file];
  }

  /* 한꺼번에 몰리지 않게 여섯 건씩 읽습니다. */
  function loadAll(ms, progress) {
    var next = 0, done = 0, out = [];
    function worker() {
      if (next >= ms.length) return Promise.resolve();
      var i = next++;
      return load(ms[i]).then(function (parts) { out[i] = parts; progress(++done); return worker(); });
    }
    return Promise.all([1, 2, 3, 4, 5, 6].map(worker)).then(function () { return out; });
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
      a.href = h.m.url + (h.p[0] ? "#" + h.p[0] : "");
      var small = document.createElement("small"), b = document.createElement("b"), span = document.createElement("span");
      small.textContent = h.m.held.replace(/-/g, ".") + " · " + h.m.title + (h.m.provisional === "true" ? " · 임시회의록" : "");
      marked(b, h.p[1] || "안건·회의 정보");
      marked(span, snippet(h.p[2]));
      a.append(small, b, span); li.append(a); hits.append(li);
    });
    shown = Math.min(found.length, shown + PAGE);
    more.hidden = shown >= found.length;
  }

  function search() {
    var mine = ++run, words = q.value.trim();
    terms = words.toLowerCase().split(/\s+/).filter(Boolean);
    var url = new URL(location.href);
    [["q", words], ["session", fs.value], ["committee", fc.value]].forEach(function (p) {
      if (p[1]) url.searchParams.set(p[0], p[1]); else url.searchParams.delete(p[0]);
    });
    try { history.replaceState(null, "", url); } catch (e) { /* 주소를 못 바꿔도 검색은 됩니다 */ }
    results.hidden = !terms.length;
    list.hidden = !!terms.length;
    if (!terms.length) { filterList(); return; }
    hits.textContent = ""; more.hidden = true; status.textContent = "찾는 중입니다…";
    var targets = meetings.filter(function (m) {
      return (!fs.value || m.session === fs.value) && (!fc.value || m.committee === fc.value);
    });
    loadAll(targets, function (n) {
      if (mine === run) status.textContent = "회의록을 읽는 중입니다… " + n + "/" + targets.length;
    }).then(function (all) {
      if (mine !== run) return;
      found = []; shown = 0;
      all.forEach(function (parts, i) {
        parts.forEach(function (p) {
          var hay = (p[1] + "\n" + p[2]).toLowerCase();
          if (terms.every(function (t) { return hay.indexOf(t) >= 0; })) found.push({ m: targets[i], p: p });
        });
      });
      // 최근 회의 먼저, 같은 회의 안에서는 발언 순서대로 (정렬은 순서를 유지합니다)
      found.sort(function (a, b) { return a.m.held < b.m.held ? 1 : a.m.held > b.m.held ? -1 : 0; });
      status.textContent = found.length ? "'" + words + "' 검색 결과 " + found.length.toLocaleString("ko") + "곳, 최근 회의부터" : "'" + words + "'이(가) 나온 곳이 없습니다. 낱말을 줄이거나 회기와 회의를 '모두'로 바꿔 보세요.";
      show();
    }).catch(function () {
      if (mine === run) status.textContent = "회의록을 불러오지 못했습니다. 잠시 뒤 다시 찾아 주세요.";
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
