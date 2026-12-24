# -*- coding: utf-8 -*-
"""
알파노트 US — 사이트 생성기

data/days/YYYYMMDD.json (하루치 선별 결과) → docs/ 아래 정적 사이트.
  docs/index.html              화면 틀 + 가장 최근 날짜 자료(바로 보이게 내장)
  docs/data/days/YYYYMMDD.js   날짜별 자료 — 날짜를 바꿀 때 그날 것만 불러온다
                               (script 태그로 불러와서 파일을 더블클릭해 열어도 동작)

연속 등장 일수는 여기서 매번 전체 날짜를 훑어 다시 센다(과거 날짜를 다시 계산해도 어긋나지 않게).
모양은 한국판 알파노트 종목탐색 리포트(make_report.py)와 맞췄다.
"""
import json
from pathlib import Path

BASE = Path(__file__).resolve().parent
DAYS_DIR = BASE / "data" / "days"
DOCS = BASE / "docs"
OUT_DAYS = DOCS / "data" / "days"
KR_URL = "https://pdhman.github.io/report-summary/index.html"


def _load_days():
    days = []
    for p in sorted(DAYS_DIR.glob("????????.json")):
        try:
            days.append((p.stem, json.loads(p.read_text(encoding="utf-8"))))
        except Exception as e:
            print(f"[사이트] {p.name} 읽기 실패: {e}")
    return days


def compute_streaks(days):
    """{날짜: {종목: 연속 등장 일수}} — 저장된 거래일 순서 기준(빈 날이 끼면 끊긴다)."""
    out, prev = {}, {}
    for ymd, d in days:
        cur = {it["ticker"]: prev.get(it["ticker"], 0) + 1 for it in d.get("items", [])}
        out[ymd] = cur
        prev = cur
    return out


def _write_if_changed(path, text):
    if path.exists() and path.read_text(encoding="utf-8") == text:
        return False
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding="utf-8")
    return True


def build():
    days = _load_days()
    if not days:
        print("[사이트] 자료 없음 — 건너뜀")
        return {}
    streaks = compute_streaks(days)
    changed = 0
    latest_js = ""
    for ymd, d in days:
        day = dict(d)
        day["items"] = [{**it, "streak": streaks[ymd].get(it["ticker"], 1)} for it in d.get("items", [])]
        payload = json.dumps(day, ensure_ascii=False, separators=(",", ":"))
        js = f'window.US_DAY=window.US_DAY||{{}};window.US_DAY["{ymd}"]={payload};'
        changed += _write_if_changed(OUT_DAYS / f"{ymd}.js", js)
        latest_js = js
    dates = [ymd for ymd, _ in reversed(days)]              # 최신 먼저
    html = (TEMPLATE
            .replace("/*__DATES__*/", f"window.US_DATES={json.dumps(dates)};")
            .replace("/*__LATEST__*/", latest_js.replace("</", "<\\/"))
            .replace("__KR_URL__", KR_URL))
    _write_if_changed(DOCS / "index.html", html)
    _write_if_changed(DOCS / ".nojekyll", "")
    print(f"[사이트] docs/index.html 갱신 — {len(days)}일치(최신 {dates[0]}), 날짜 파일 {changed}개 변경")
    return streaks


TEMPLATE = r"""<!doctype html>
<html lang="ko"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<title>알파노트 US — 미국 주도주</title>
<meta name="description" content="S&P 500 · 나스닥 100 종목을 미너비니 추세 템플릿으로 매일 선별하는 미국 주도주 스크리너">
<script>(function(){try{var t=localStorage.getItem('theme');if(t)document.documentElement.dataset.theme=t;}catch(e){}})();</script>
<style>
  :root { --bg:#f6f7f9; --panel:#ffffff; --ink:#1a1d21; --muted:#6b7280;
    --line:#e6e8eb; --accent:#3b5bdb; --up:#e03131; --down:#1971c2;
    --vz1:#2a78d6; --vz2:#008300; --vz3:#e87ba4; --vz4:#eda100;
    --vz5:#1baf7a; --vz6:#eb6834; --vz7:#4a3aa7; --vz8:#e34948; }
  @media (prefers-color-scheme: dark) {
    :root { --bg:#0f1216; --panel:#171b21; --ink:#e8eaed; --muted:#9aa2ad;
      --line:#252b33; --accent:#748ffc; --up:#ff6b6b; --down:#4dabf7;
      --vz1:#3987e5; --vz2:#008300; --vz3:#d55181; --vz4:#c98500;
      --vz5:#199e70; --vz6:#d95926; --vz7:#9085e9; --vz8:#e66767; }
  }
  :root[data-theme="dark"] { --bg:#0f1216; --panel:#171b21; --ink:#e8eaed; --muted:#9aa2ad;
    --line:#252b33; --accent:#748ffc; --up:#ff6b6b; --down:#4dabf7;
    --vz1:#3987e5; --vz2:#008300; --vz3:#d55181; --vz4:#c98500;
    --vz5:#199e70; --vz6:#d95926; --vz7:#9085e9; --vz8:#e66767; }
  :root[data-theme="light"] { --bg:#f6f7f9; --panel:#ffffff; --ink:#1a1d21; --muted:#6b7280;
    --line:#e6e8eb; --accent:#3b5bdb; --up:#e03131; --down:#1971c2;
    --vz1:#2a78d6; --vz2:#008300; --vz3:#e87ba4; --vz4:#eda100;
    --vz5:#1baf7a; --vz6:#eb6834; --vz7:#4a3aa7; --vz8:#e34948; }
  * { box-sizing:border-box; }
  body { margin:0; background:var(--bg); color:var(--ink);
    font-family:-apple-system,"Segoe UI","Malgun Gothic",sans-serif; line-height:1.5; }
  a { color:inherit; }
  .topbar { position:sticky; top:0; z-index:40; border-bottom:1px solid var(--line);
    background:color-mix(in srgb,var(--panel) 92%,transparent); backdrop-filter:blur(10px); }
  .topbar .in { max-width:960px; margin:0 auto; padding:10px 20px; display:flex; align-items:center; gap:12px; }
  .brand { font-weight:800; font-size:17px; letter-spacing:-.01em; text-decoration:none; }
  .brand b { color:var(--accent); }
  .topbar .sp { flex:1 1 auto; }
  .pill { text-decoration:none; font-size:12.5px; font-weight:600; color:var(--muted);
    border:1px solid var(--line); border-radius:999px; padding:6px 12px; background:var(--panel); white-space:nowrap; }
  .pill:hover { color:var(--accent); border-color:var(--accent); }
  #theme-toggle { width:34px; height:34px; border-radius:50%; border:1px solid var(--line); background:var(--panel);
    font-size:15px; line-height:1; cursor:pointer; padding:0; }
  #theme-toggle:hover { border-color:var(--accent); }
  .wrap { max-width:960px; margin:0 auto; padding:24px 20px 60px; }
  header.hd { border-bottom:1px solid var(--line); padding-bottom:18px; margin-bottom:18px; }
  .eyebrow { color:var(--accent); font-weight:600; font-size:13px; letter-spacing:.02em; }
  h1 { margin:6px 0 4px; font-size:28px; letter-spacing:-.01em; }
  .date { color:var(--muted); font-size:15px; font-weight:500; }
  .gen { font-size:12px; }
  .datepick { display:flex; align-items:center; gap:8px; flex-wrap:wrap; margin-bottom:16px; }
  .dp-date { border:1px solid var(--line); background:var(--panel); color:var(--ink); border-radius:10px;
    padding:7px 10px; font:inherit; font-size:13.5px; font-variant-numeric:tabular-nums; color-scheme:light dark; }
  .dp-btn { border:1px solid var(--line); background:var(--panel); color:var(--muted); border-radius:10px;
    min-width:36px; height:34px; padding:0 12px; font-family:inherit; font-size:13px; font-weight:600; cursor:pointer; }
  .dp-btn:hover:not(:disabled) { color:var(--accent); border-color:var(--accent); }
  .dp-btn:disabled { opacity:.3; cursor:default; }
  .cards { display:grid; grid-template-columns:repeat(4,1fr); gap:12px; margin-bottom:20px; }
  .card { background:var(--panel); border:1px solid var(--line); border-radius:12px; padding:16px; }
  .card .k { color:var(--muted); font-size:13px; margin-bottom:6px; }
  .card .v { font-size:26px; font-weight:700; }
  .card .v span { font-size:14px; font-weight:500; color:var(--muted); margin-left:2px; }
  h2 { font-size:17px; margin:26px 0 12px; }
  .h2sub { color:var(--muted); font-weight:500; font-size:13px; }
  .tablewrap { overflow-x:auto; border:1px solid var(--line); border-radius:12px; background:var(--panel); }
  table { width:100%; border-collapse:collapse; font-size:14px; min-width:760px; }
  thead th { text-align:left; color:var(--muted); font-weight:600; font-size:12px;
    padding:8px 8px; border-bottom:1px solid var(--line); white-space:nowrap; }
  thead th.sortable { cursor:pointer; user-select:none; }
  thead th.sortable:hover { color:var(--accent); }
  thead th.sorted { color:var(--ink); }
  tbody td { padding:5px 8px; border-bottom:1px solid var(--line); vertical-align:middle; }
  tbody tr:last-child td { border-bottom:none; }
  .num { text-align:right; font-variant-numeric:tabular-nums; white-space:nowrap; }
  .rank { color:var(--muted); width:28px; }
  .empty { text-align:center; color:var(--muted); padding:28px 12px; font-size:14px; }
  .name { white-space:nowrap; max-width:200px; overflow:hidden; text-overflow:ellipsis; }
  .name .tk { font-weight:700; text-decoration:none; }
  .name .tk:hover { color:var(--accent); text-decoration:underline; }
  .name .co { color:var(--muted); font-size:12px; margin-left:6px; }
  .strong { font-weight:700; }
  .up { color:var(--up); font-weight:600; }
  .down { color:var(--down); font-weight:600; }
  .ind { color:var(--muted); font-size:13px; white-space:nowrap; overflow:hidden; text-overflow:ellipsis; max-width:190px; }
  .ind b { color:var(--ink); font-weight:600; }
  .badge { display:inline-block; font-size:11px; font-weight:700; padding:3px 8px; border-radius:20px; white-space:nowrap; }
  .badge.new { background:color-mix(in srgb,var(--accent) 18%,transparent); color:var(--accent); }
  .badge.streak { background:color-mix(in srgb,var(--up) 16%,transparent); color:var(--up); }
  .chart-card { background:var(--panel); border:1px solid var(--line); border-radius:12px; padding:18px 20px; }
  .pie-box { display:flex; align-items:center; gap:26px; flex-wrap:wrap; }
  .pie-box svg { width:220px; height:220px; flex:0 0 auto; }
  .pie-pct { font-size:13px; font-weight:700; fill:#fff; text-anchor:middle; dominant-baseline:middle;
    paint-order:stroke; stroke:rgba(0,0,0,.45); stroke-width:2px; }
  .pie-legend { flex:1 1 220px; min-width:220px; }
  .lg-row { display:flex; align-items:center; gap:10px; padding:5px 0; font-size:13.5px; }
  .lg-swatch { width:12px; height:12px; border-radius:3px; flex:0 0 auto; }
  .lg-name { color:var(--ink); overflow:hidden; text-overflow:ellipsis; white-space:nowrap; flex:1 1 auto; }
  .lg-val { color:var(--muted); font-variant-numeric:tabular-nums; white-space:nowrap; }
  .bar-row { display:grid; grid-template-columns:150px 1fr 44px; align-items:center; gap:12px; padding:7px 0; }
  .bar-label { font-size:13.5px; color:var(--ink); overflow:hidden; text-overflow:ellipsis; white-space:nowrap; }
  .bar-label small { color:var(--muted); margin-left:6px; }
  .bar-track { background:color-mix(in srgb,var(--line) 60%,transparent); border-radius:6px; height:12px; }
  .bar-fill { background:var(--vz1); height:12px; border-radius:0 4px 4px 0; }
  .bar-val { text-align:right; font-variant-numeric:tabular-nums; color:var(--muted); font-size:13px; }
  details.rules { background:var(--panel); border:1px solid var(--line); border-radius:12px; padding:12px 16px; margin-bottom:8px; font-size:13.5px; }
  details.rules summary { cursor:pointer; font-weight:600; color:var(--muted); }
  details.rules ul { margin:10px 0 2px; padding-left:20px; }
  details.rules li { margin:3px 0; }
  footer { margin-top:30px; }
  .muted { color:var(--muted); font-size:12px; }
  #view { animation:fadein .18s ease; }
  @keyframes fadein { from { opacity:0; } to { opacity:1; } }
  @media (max-width:640px) { .cards { grid-template-columns:repeat(2,1fr); } .bar-row { grid-template-columns:110px 1fr 34px; }
    .pill .long { display:none; } h1 { font-size:24px; } }
</style>
</head><body>
<div class="topbar"><div class="in">
  <a class="brand" href="index.html">알파노트 <b>US</b></a>
  <span class="sp"></span>
  <a class="pill" href="__KR_URL__"><span class="long">한국판 </span>알파노트 →</a>
  <button id="theme-toggle" aria-label="테마 전환">🌓</button>
</div></div>

<div class="wrap">
  <header class="hd">
    <div class="eyebrow">미너비니 추세 템플릿 · 자동 스크리너 · S&amp;P 500 + 나스닥 100</div>
    <h1>미국 주도주</h1>
    <div class="date" id="dateline">-</div>
  </header>

  <div class="datepick">
    <input type="date" class="dp-date" aria-label="날짜 선택">
    <button class="dp-btn dp-prev" aria-label="이전 날짜">&#9664;</button>
    <button class="dp-btn dp-next" aria-label="다음 날짜">&#9654;</button>
    <button class="dp-btn dp-latest">최신으로</button>
  </div>

  <div id="view"><p class="muted">불러오는 중…</p></div>

  <footer>
    <p class="muted">본 자료는 자동 생성된 참고 자료이며 투자 권유가 아닙니다. · RS: 1차 필터(거래대금) 통과 종목 안에서 1년 수익률의 백분위(0~100)
      · 거래대금 단위: 백만 달러 · 시세: 야후 파이낸스(미국 장 마감 기준, 액면분할 반영) · 날짜는 미국 현지 거래일</p>
  </footer>
</div>

<script>/*__DATES__*/</script>
<script>/*__LATEST__*/</script>
<script>
(function(){
  var DS = window.US_DATES || [];           // YYYYMMDD, 최신 먼저
  var DAY = window.US_DAY = window.US_DAY || {};
  var cur = 0, sortKey = 'amount', sortDir = -1, shown = null;
  var WD = ['일','월','화','수','목','금','토'];

  function esc(s){ return String(s == null ? '' : s).replace(/&/g,'&amp;').replace(/</g,'&lt;').replace(/>/g,'&gt;').replace(/"/g,'&quot;'); }
  function isNum(x){ return typeof x === 'number' && isFinite(x); }
  function fInt(x){ return isNum(x) ? Math.round(x).toLocaleString('en-US') : '-'; }
  function f2(x){ return isNum(x) ? x.toLocaleString('en-US', {minimumFractionDigits:2, maximumFractionDigits:2}) : '-'; }
  function f1(x){ return isNum(x) ? x.toFixed(1) : '-'; }
  function chg(x){ if(!isNum(x)) return '<td class="num">-</td>';
    var c = x > 0 ? 'up' : (x < 0 ? 'down' : 'flat'); return '<td class="num ' + c + '">' + (x > 0 ? '+' : '') + x.toFixed(2) + '%</td>'; }
  function iso(y){ return y.slice(0,4) + '-' + y.slice(4,6) + '-' + y.slice(6); }
  function tkLink(t){ return '<a class="tk" target="_blank" rel="noopener" href="https://www.tradingview.com/chart/?symbol=' + encodeURIComponent(t) + '">' + esc(t) + '</a>'; }

  function load(ymd, cb){
    if(DAY[ymd]) return cb(DAY[ymd]);
    var s = document.createElement('script');
    s.src = 'data/days/' + ymd + '.js';
    s.onload = function(){ cb(DAY[ymd] || null); };
    s.onerror = function(){ cb(null); };
    document.head.appendChild(s);
  }

  function pie(items){
    var cnt = {}, total = items.length;
    items.forEach(function(it){ cnt[it.sector] = (cnt[it.sector] || 0) + 1; });
    var arr = Object.keys(cnt).map(function(k){ return [k, cnt[k]]; }).sort(function(a, b){ return b[1] - a[1]; });
    if(arr.length > 7){ var rest = arr.slice(7).reduce(function(s, a){ return s + a[1]; }, 0); arr = arr.slice(0, 7).concat([['기타', rest]]); }
    var cx = 110, cy = 110, R = 100, r = 55, ang = -90, parts = '', legend = '';
    arr.forEach(function(a, i){
      var frac = a[1] / total, a0 = ang * Math.PI / 180, a1 = (ang + frac * 360) * Math.PI / 180;
      ang += frac * 360;
      var pct = frac * 100, tip = esc(a[0] + ' · ' + a[1] + '개 (' + pct.toFixed(1) + '%)'), col = 'var(--vz' + (i + 1) + ')';
      if(frac >= 0.999){
        parts += '<circle cx="' + cx + '" cy="' + cy + '" r="' + (R + r) / 2 + '" fill="none" stroke="' + col + '" stroke-width="' + (R - r) + '"><title>' + tip + '</title></circle>';
      } else {
        var p = function(rad, an){ return (cx + rad * Math.cos(an)).toFixed(2) + ' ' + (cy + rad * Math.sin(an)).toFixed(2); };
        var large = frac > 0.5 ? 1 : 0;
        parts += '<path d="M' + p(R, a0) + ' A' + R + ' ' + R + ' 0 ' + large + ' 1 ' + p(R, a1) + ' L' + p(r, a1) + ' A' + r + ' ' + r + ' 0 ' + large + ' 0 ' + p(r, a0) + ' Z" fill="' + col + '" stroke="var(--panel)" stroke-width="2"><title>' + tip + '</title></path>';
      }
      if(pct >= 8){ var am = (a0 + a1) / 2, mid = (R + r) / 2;
        parts += '<text x="' + (cx + mid * Math.cos(am)).toFixed(1) + '" y="' + (cy + mid * Math.sin(am)).toFixed(1) + '" class="pie-pct">' + pct.toFixed(0) + '%</text>'; }
      legend += '<div class="lg-row"><span class="lg-swatch" style="background:' + col + '"></span><span class="lg-name">' + esc(a[0]) + '</span><span class="lg-val">' + a[1] + '개 · ' + pct.toFixed(1) + '%</span></div>';
    });
    return { html: '<div class="pie-box"><svg viewBox="0 0 220 220" role="img" aria-label="섹터 분포 도넛 차트">' + parts + '</svg><div class="pie-legend">' + legend + '</div></div>', n: Object.keys(cnt).length };
  }

  function streakBars(items){
    var d = items.filter(function(it){ return (it.streak || 1) >= 2; })
      .sort(function(a, b){ return (b.streak - a.streak) || (b.amount - a.amount); }).slice(0, 10);
    if(!d.length) return '<p class="muted">2일 이상 연속 등장한 종목이 없습니다.</p>';
    var mx = d[0].streak;
    return d.map(function(it){
      return '<div class="bar-row" title="' + esc(it.name) + ' · ' + it.streak + '일 연속"><div class="bar-label">' + esc(it.ticker) + '<small>' + esc(it.name) + '</small></div>'
        + '<div class="bar-track"><div class="bar-fill" style="width:' + (it.streak / mx * 100).toFixed(0) + '%"></div></div><div class="bar-val">' + it.streak + '일</div></div>';
    }).join('');
  }

  var COLS = [['amount','거래대금(백만$)'],['change_ratio','등락률'],['rs_score','RS'],['return_252d','1년 수익률'],['close','종가($)']];

  function mainTable(items){
    var rows = items.slice().sort(function(a, b){
      var x = a[sortKey], y = b[sortKey];
      if(typeof x === 'string') return sortDir * x.localeCompare(y);
      return sortDir * ((x || 0) - (y || 0));
    });
    var th = '<th>#</th><th class="sortable' + (sortKey === 'ticker' ? ' sorted' : '') + '" data-k="ticker">종목' + arrow('ticker') + '</th>';
    COLS.forEach(function(c){ th += '<th class="num sortable' + (sortKey === c[0] ? ' sorted' : '') + '" data-k="' + c[0] + '">' + c[1] + arrow(c[0]) + '</th>'; });
    th += '<th class="sortable' + (sortKey === 'sector' ? ' sorted' : '') + '" data-k="sector">섹터 · 산업' + arrow('sector') + '</th>'
        + '<th class="sortable' + (sortKey === 'streak' ? ' sorted' : '') + '" data-k="streak">등장' + arrow('streak') + '</th>';
    var body = rows.map(function(it, i){
      var st = it.streak || 1;
      var badge = st <= 1 ? '<span class="badge new">NEW</span>' : '<span class="badge streak">' + st + '일 연속</span>';
      return '<tr><td class="rank">' + (i + 1) + '</td>'
        + '<td class="name" title="' + esc(it.name) + '">' + tkLink(it.ticker) + '<span class="co">' + esc(it.name) + '</span></td>'
        + '<td class="num strong">' + fInt(it.amount) + '</td>' + chg(it.change_ratio)
        + '<td class="num">' + f1(it.rs_score) + '</td>'
        + '<td class="num">' + (isNum(it.return_252d) ? it.return_252d.toFixed(1) + '%' : '-') + '</td>'
        + '<td class="num">' + f2(it.close) + '</td>'
        + '<td class="ind" title="' + esc(it.industry) + '"><b>' + esc(it.sector) + '</b>' + (it.industry ? ' · ' + esc(it.industry) : '') + '</td>'
        + '<td class="st">' + badge + '</td></tr>';
    }).join('');
    if(!body) body = '<tr><td colspan="9" class="empty">이 날은 조건을 통과한 종목이 없습니다.</td></tr>';
    return '<div class="tablewrap"><table id="main"><thead><tr>' + th + '</tr></thead><tbody>' + body + '</tbody></table></div>';
  }
  function arrow(k){ return sortKey === k ? (sortDir < 0 ? ' ▼' : ' ▲') : ''; }

  function watchTable(d){
    var w = d.watch || [];
    var note = d.high_52w_ratio ? ' · 52주 고가 대비 -' + Math.round((1 - d.high_52w_ratio) * 100) + '% 이내 기준' : '';
    var body;
    if(!w.length){ body = '<p class="muted">추세 조건을 통과하고 거래량만 미달인 종목이 없습니다.</p>'; }
    else {
      body = '<div class="tablewrap"><table><thead><tr><th>종목</th><th class="num">종가($)</th><th class="num">등락률</th><th class="num">RS</th>'
        + '<th class="num">거래량/5일평균</th><th class="num">52주 고가 대비</th><th>섹터</th></tr></thead><tbody>'
        + w.map(function(it){
            return '<tr><td class="name" title="' + esc(it.name) + '">' + tkLink(it.ticker) + '<span class="co">' + esc(it.name) + '</span></td>'
              + '<td class="num">' + f2(it.close) + '</td>' + chg(it.change_ratio) + '<td class="num">' + f1(it.rs_score) + '</td>'
              + '<td class="num">' + (isNum(it.vol_ratio) ? it.vol_ratio.toFixed(0) + '%' : '-') + '</td>'
              + '<td class="num">' + (isNum(it.from_high) ? (it.from_high > 0 ? '+' : '') + it.from_high.toFixed(1) + '%' : '-') + '</td>'
              + '<td class="ind">' + esc(it.sector) + '</td></tr>';
          }).join('') + '</tbody></table></div>';
    }
    return '<section><h2>거래량 대기 종목 <span class="h2sub">(' + w.length + '개 · 추세 조건 통과 · 거래량만 미달' + note + ')</span></h2>' + body
      + '<p class="muted">참고 목록입니다. 거래량이 5일 평균을 넘는 날 선정 종목으로 올라옵니다. RS 높은 순.</p></section>';
  }

  function render(d){
    var v = document.getElementById('view');
    if(!d){ v.innerHTML = '<p class="muted">이 날짜의 자료를 불러오지 못했습니다.</p>'; return; }
    shown = d;
    var items = d.items || [], n = items.length;
    var nNew = items.filter(function(it){ return (it.streak || 1) <= 1; }).length;
    var avg = n ? items.reduce(function(s, it){ return s + it.rs_score; }, 0) / n : NaN;
    var p = n ? pie(items) : null;
    var dt = new Date(+d.date.slice(0,4), +d.date.slice(5,7) - 1, +d.date.slice(8,10));
    document.getElementById('dateline').innerHTML = esc(d.date) + ' (' + WD[dt.getDay()] + ') 미국 장 마감 기준 <span class="gen">(생성 ' + esc(d.generated) + ' 한국 시간)</span>';
    var pct = d.high_52w_ratio ? Math.round((1 - d.high_52w_ratio) * 100) : 25;
    var amtTxt = isNum(d.min_amount_m) ? (d.min_amount_m >= 100 ? (d.min_amount_m / 100) + '억 달러' : d.min_amount_m + '백만 달러') : '';
    var more = (d.passed_n > n) ? ' <span class="h2sub">· 조건 통과 ' + d.passed_n + '개 중 거래대금 상위 ' + n + '개</span>' : '';
    v.innerHTML =
      '<section class="cards">'
      + '<div class="card"><div class="k">선정 종목</div><div class="v">' + n + '<span>개</span></div></div>'
      + '<div class="card"><div class="k">신규 진입</div><div class="v">' + nNew + '<span>개</span></div></div>'
      + '<div class="card"><div class="k">평균 RS 점수</div><div class="v">' + (isNum(avg) ? avg.toFixed(1) : '-') + '</div></div>'
      + '<div class="card"><div class="k">섹터 수</div><div class="v">' + (p ? p.n : 0) + '<span>개</span></div></div>'
      + '</section>'
      + '<details class="rules"><summary>선정 조건 보기 (대상 ' + fInt(d.universe_n) + '종목' + (amtTxt ? ' → 거래대금 ' + amtTxt + ' 이상 ' + fInt(d.filter_n) : '') + ' → RS 50 이상 ' + fInt(d.rs_pass_n) + ' → 조건 통과 ' + fInt(d.passed_n) + ')</summary><ul>'
      + '<li><b>대상</b>: S&amp;P 500 + 나스닥 100 편입 종목</li>'
      + (amtTxt ? '<li><b>1차 필터</b>: 당일 거래대금(종가 × 거래량) ' + amtTxt + ' 이상</li>' : '')
      + '<li><b>RS 50 이상</b>: ' + (amtTxt ? '1차 필터를 통과한 종목' : '대상 종목') + ' 안에서 1년(252거래일) 수익률이 상위 절반</li>'
      + '<li><b>정배열</b>: 종가 &gt; 50일선 &gt; 150일선 &gt; 200일선</li>'
      + '<li><b>200일선 상승</b>: 1개월 전보다 높고, 그 기간 중 70% 이상의 날에 올랐을 것</li>'
      + '<li><b>52주 저가 대비 +30% 이상</b>, <b>52주 고가 대비 -' + pct + '% 이내</b></li>'
      + '<li><b>거래량</b>: 당일 거래량 &gt; 5일 평균 (이것만 모자라면 아래 \'거래량 대기\')</li>'
      + '<li>통과 종목을 거래대금 순으로 최대 50개까지 싣습니다. 한국판 알파노트 주도주와 같은 조건식입니다.</li>'
      + '</ul></details>'
      + '<section><h2>선정 종목 <span class="h2sub">(머리글을 누르면 정렬)</span>' + more + '</h2><div id="tbl">' + mainTable(items) + '</div></section>'
      + '<section><h2>섹터 분포</h2><div class="chart-card">' + (p ? p.html : '<p class="muted">데이터 없음</p>') + '</div></section>'
      + '<section><h2>연속 등장 종목 <span class="h2sub">(2일 이상)</span></h2><div class="chart-card">' + streakBars(items) + '</div></section>'
      + watchTable(d);
  }

  document.addEventListener('click', function(e){
    var th = e.target.closest ? e.target.closest('#main th.sortable') : null;
    if(!th || !shown) return;
    var k = th.getAttribute('data-k');
    if(k === sortKey){ sortDir = -sortDir; } else { sortKey = k; sortDir = (k === 'ticker' || k === 'sector') ? 1 : -1; }
    document.getElementById('tbl').innerHTML = mainTable(shown.items || []);
  });

  function q(s){ return document.querySelector(s); }
  function show(i){
    cur = Math.max(0, Math.min(DS.length - 1, i));
    var ymd = DS[cur];
    q('.dp-date').value = iso(ymd);
    q('.dp-prev').disabled = (cur === DS.length - 1);
    q('.dp-next').disabled = (cur === 0);
    q('.dp-latest').disabled = (cur === 0);
    try { history.replaceState(null, '', '#' + ymd); } catch(e) {}
    load(ymd, function(d){ if(DS[cur] === ymd) render(d); });
  }

  function themeCur(){ var t = document.documentElement.dataset.theme; if(t) return t;
    return (window.matchMedia && matchMedia('(prefers-color-scheme: dark)').matches) ? 'dark' : 'light'; }
  function themeSync(){ q('#theme-toggle').textContent = themeCur() === 'dark' ? '\u2600\uFE0F' : '\uD83C\uDF19'; }
  q('#theme-toggle').addEventListener('click', function(){
    var next = themeCur() === 'dark' ? 'light' : 'dark';
    document.documentElement.dataset.theme = next;
    try { localStorage.setItem('theme', next); } catch(e) {}
    themeSync();
  });
  themeSync();

  if(!DS.length){ document.getElementById('view').innerHTML = '<p class="muted">아직 자료가 없습니다.</p>'; return; }
  var inp = q('.dp-date');
  inp.min = iso(DS[DS.length - 1]); inp.max = iso(DS[0]);
  inp.addEventListener('change', function(){
    if(!inp.value) return;
    var ymd = inp.value.replace(/-/g, ''), i = DS.indexOf(ymd);
    if(i === -1){ for(var k = 0; k < DS.length; k++){ if(DS[k] <= ymd){ i = k; break; } } if(i === -1) i = DS.length - 1; }
    show(i);
  });
  q('.dp-prev').addEventListener('click', function(){ show(cur + 1); });
  q('.dp-next').addEventListener('click', function(){ show(cur - 1); });
  q('.dp-latest').addEventListener('click', function(){ show(0); });
  var h = location.hash.slice(1);
  show(h && DS.indexOf(h) !== -1 ? DS.indexOf(h) : 0);
})();
</script>
</body></html>
"""


if __name__ == "__main__":
    build()
