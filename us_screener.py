# -*- coding: utf-8 -*-
"""
알파노트 US — 미국 주도주 스크리너 (S&P 500 + 나스닥 100)

한국판 '주도섹터 필터링.py' 의 조건식을 그대로 옮겼다. 다른 점은 세 가지뿐이다.
  ① 1차 필터는 '지수 편입 종목 + 당일 거래대금 3억 달러 이상' (2026-12-24 사용자 결정).
     한국판의 시총 3천억↑·거래대금 300억↑(약 2,250만 달러)은 편입 종목이 전부 넘어서 거르는 힘이 없다.
     한국판처럼 RS 순위도 1차 필터를 통과한 종목 안에서 매긴다.
  ② 52주 고가 근접 조건은 원래 기준 0.75(고점 대비 -25% 이내) — 2026-12-24 사용자 결정.
     한국판의 0.65 는 한국 시장 조정 때문에 임시로 푼 값이라 미국에는 쓰지 않는다.
  ③ 한국 전용 자료가 필요한 '테마 지속성 점수'(외국인·기관 연속 매수, 신용잔고 등)는 없다.

[선정 조건]
  1차 : S&P 500 + 나스닥 100 편입 종목 중 당일 거래대금(종가×거래량) 3억 달러 이상
  RS  : 1차 필터 통과 종목 안에서 252거래일 수익률의 백분위(0~100). RS ≥ 50 만 통과.
  추세: 종가 > 50일선 > 150일선 > 200일선
        200일선이 1개월(22거래일) 전보다 높고, 그 기간 상승일 비율 70% 이상
        종가 ≥ 52주 저가 × 1.3,  종가 ≥ 52주 고가 × 0.75
  거래: 당일 거래량 > 5일 평균 거래량
  → 전부 통과한 종목을 거래대금 순으로 상위 50개까지.
  추세는 전부 통과했는데 거래량만 모자란 종목은 '거래량 대기' 참고 목록.

[실행]
  python us_screener.py                 # 새 거래일이 있으면 계산(빠진 날도 채움) → 사이트 갱신 → 텔레그램
  python us_screener.py --backfill 20   # 최근 20거래일을 다시 계산(처음 만들 때·조건을 바꿨을 때)
  python us_screener.py --no-telegram   # 텔레그램 없이
  python us_screener.py --force         # 가장 최근 거래일을 다시 계산
"""
import argparse
import datetime as dt
import json
import sys
from pathlib import Path
from zoneinfo import ZoneInfo

import pandas as pd

import us_data

BASE = Path(__file__).resolve().parent
DAYS_DIR = BASE / "data" / "days"
HISTORY_CSV = BASE / "data" / "us_leaders_history.csv"
SENT_PATH = BASE / "data" / "sent.json"
CONFIG_PATH = BASE / "config.json"          # {"site_url": "..."} — 사이트 주소(텔레그램 링크용), 없어도 된다

HIGH_52W_RATIO = 0.75       # 52주 고가 대비 -25% 이내
MIN_AMOUNT_M = 300          # 1차 필터: 당일 거래대금 하한(백만 달러) = 3억 달러
RS_MIN = 50
TOP_N = 50
MAX_CATCHUP = 15            # 한 번에 채우는 빠진 거래일 수 상한
NY = ZoneInfo("America/New_York")


# ------------------------------------------------------------------ 조건식
def check_minervini(df, rs_score):
    """한국판 check_minervini 와 같은 계산. df 는 기준일까지의 일봉(최근 300개).

    반환: (선정 여부, 거래량만 미달 여부, 세부 값 dict) — 자료가 모자라면 (False, False, None)
    """
    if len(df) < 260:
        return False, False, None
    close, vol = df["close"], df["volume"]
    ma_50 = close.rolling(50).mean().iloc[-1]
    ma_150 = close.rolling(150).mean().iloc[-1]
    ma_200_series = close.rolling(200).mean()
    ma_200 = ma_200_series.iloc[-1]
    ma_200_1m_ago = ma_200_series.iloc[-22]
    up_ratio = (ma_200_series.iloc[-22:].diff().dropna() > 0).mean()
    ma200_trend = (ma_200 > ma_200_1m_ago) and (up_ratio >= 0.7)

    vol_ma_5 = vol.rolling(5).mean().iloc[-1]
    recent = df.tail(260)
    high_52w, low_52w = recent["high"].max(), recent["low"].min()
    price, volume = close.iloc[-1], vol.iloc[-1]
    prev = close.iloc[-2]
    change = (price / prev - 1) * 100 if prev else 0.0

    trend_ok = bool(
        price > ma_150 and price > ma_200 and ma_150 > ma_200 and ma200_trend
        and ma_50 > ma_150 and ma_50 > ma_200 and price > ma_50
        and price >= low_52w * 1.3 and price >= high_52w * HIGH_52W_RATIO
        and rs_score is not None and rs_score >= RS_MIN
    )
    volume_ok = bool(volume > vol_ma_5)

    ma10 = close.rolling(10).mean()
    cross10 = bool(close.iloc[-2] < ma10.iloc[-2] and price > ma10.iloc[-1])
    info = {
        "close": round(float(price), 2),
        "volume": int(volume),
        "amount": round(float(price) * float(volume) / 1e6, 1),        # 거래대금(백만 달러)
        "change_ratio": round(float(change), 2),
        "vol_ratio": round(float(volume / vol_ma_5) * 100, 1) if vol_ma_5 else None,
        "from_high": round((float(price) / float(high_52w) - 1) * 100, 1),
        "ma10_cross": cross10,
    }
    return trend_ok and volume_ok, trend_ok and not volume_ok, info


def screen_day(day, prices, meta):
    """기준일(day) 하루치 선별. prices: {종목: 전체 일봉}, meta: {종목: 목록 정보}."""
    day = pd.Timestamp(day)
    cut = {}
    for tk, d in prices.items():
        d = d[d.index <= day]
        if len(d) and d.index[-1] == day:          # 그날 거래가 없던 종목은 뺀다
            cut[tk] = d.tail(300)
    universe_n = len(cut)
    # 1차 필터: 당일 거래대금 3억 달러 이상 (한국판의 '거래대금 300억↑' 자리)
    cut = {tk: d for tk, d in cut.items()
           if float(d["close"].iloc[-1]) * float(d["volume"].iloc[-1]) / 1e6 >= MIN_AMOUNT_M}

    # RS: 252거래일 수익률의 백분위 (한국판 get_252d_return 과 같은 식)
    rets = {}
    for tk, d in cut.items():
        c = d["close"]
        if len(c) >= 252 and c.iloc[-252]:
            rets[tk] = c.iloc[-1] / c.iloc[-252] - 1
    if not rets:
        return None
    rs = (pd.Series(rets).rank(pct=True) * 100)

    items, watch = [], []
    for tk, d in cut.items():
        r = rs.get(tk)
        if r is None or r < RS_MIN:
            continue
        ok, waiting, info = check_minervini(d, float(r))
        if not info or not (ok or waiting):
            continue
        m = meta.get(tk, {})
        row = {"ticker": tk, "name": m.get("name", tk), "sector": m.get("sector", "기타"),
               "industry": m.get("industry", ""), "rs_score": round(float(r), 1),
               "return_252d": round(float(rets[tk]) * 100, 2), **info}
        (items if ok else watch).append(row)

    items.sort(key=lambda x: -x["amount"])
    watch.sort(key=lambda x: -x["rs_score"])
    return {
        "date": day.strftime("%Y-%m-%d"),
        "generated": dt.datetime.now().strftime("%Y-%m-%d %H:%M"),
        "high_52w_ratio": HIGH_52W_RATIO,
        "universe_n": universe_n,
        "min_amount_m": MIN_AMOUNT_M,
        "filter_n": len(cut),                      # 1차 필터(거래대금) 통과 수
        "rs_n": int(len(rs)),
        "rs_pass_n": int((rs >= RS_MIN).sum()),
        "passed_n": len(items),                    # 상위 50개로 자르기 전 통과 수
        "items": items[:TOP_N],
        "watch": watch,
    }


# ------------------------------------------------------------------ 날짜
def last_closed_session():
    """지금 시점에 '끝난' 마지막 미국 거래일의 상한(뉴욕 날짜).

    미국 장중(뉴욕 16:20 전)에 돌면 오늘 일봉은 아직 만들어지는 중이므로 어제까지만 쓴다.
    """
    now = dt.datetime.now(NY)
    d = now.date()
    if now.time() < dt.time(16, 20):
        d -= dt.timedelta(days=1)
    return pd.Timestamp(d)


def trading_days(prices, upto):
    """거래일 달력: 종목 절반 이상이 거래된 날(휴장일·자료 구멍 제외)."""
    cnt = pd.Series(0, index=pd.DatetimeIndex([]), dtype=int)
    for d in prices.values():
        cnt = cnt.add(pd.Series(1, index=d.index), fill_value=0)
    days = cnt[cnt >= len(prices) * 0.5].index
    return [x for x in sorted(days) if x <= upto]


def saved_days():
    return sorted(p.stem for p in DAYS_DIR.glob("????????.json"))


def save_day(res):
    DAYS_DIR.mkdir(parents=True, exist_ok=True)
    p = DAYS_DIR / (res["date"].replace("-", "") + ".json")
    p.write_text(json.dumps(res, ensure_ascii=False, indent=1), encoding="utf-8")
    return p


def write_history_csv():
    """엑셀로 열어 볼 수 있는 누적 이력(선정 종목만). 엑셀에서 열어 둬 잠겨 있으면 건너뛴다."""
    rows = []
    for ymd in saved_days():
        d = json.loads((DAYS_DIR / f"{ymd}.json").read_text(encoding="utf-8"))
        for it in d["items"]:
            rows.append({"Date": d["date"], **{k: it.get(k) for k in (
                "ticker", "name", "sector", "industry", "amount", "change_ratio",
                "rs_score", "return_252d", "close", "volume")}})
    try:
        pd.DataFrame(rows).to_csv(HISTORY_CSV, index=False, encoding="utf-8-sig")
    except PermissionError:
        print(f"[이력] {HISTORY_CSV.name} 이 열려 있어 건너뜀(다음 실행 때 다시 만듭니다)")


# ------------------------------------------------------------------ 텔레그램
def build_message(res, streaks):
    d = dt.date.fromisoformat(res["date"])
    wd = "월화수목금토일"[d.weekday()]
    items = res["items"]
    L = [f"🇺🇸 <b>미국 주도주 선정 종목</b>", f"{d.month}/{d.day}({wd}) 미국 장 마감 기준 · S&amp;P 500 + 나스닥 100", ""]
    if not items:
        L.append("오늘은 조건을 통과한 종목이 없습니다.")
    else:
        n_new = sum(1 for it in items if streaks.get(it["ticker"], 1) <= 1)
        more = f" (통과 {res['passed_n']}개 중 거래대금 상위)" if res.get("passed_n", 0) > len(items) else ""
        L.append(f"<b>선정 {len(items)}개</b>{more} · 신규 {n_new}개")
        sec = pd.Series([it["sector"] for it in items]).value_counts()
        L.append("섹터: " + " · ".join(f"{k} {v}" for k, v in sec.head(5).items()))
        L.append("")
        L.append("<b>거래대금 순 상위 20</b>")
        for it in items[:20]:
            s = streaks.get(it["ticker"], 1)
            tag = "NEW" if s <= 1 else f"{s}일"
            amt = it["amount"]
            amt_txt = f"${amt / 1000:,.1f}B" if amt >= 1000 else f"${amt:,.0f}M"
            L.append(f"▫ <b>{it['ticker']}</b> {_esc(it['name'])} · {amt_txt} · {it['change_ratio']:+.1f}% · RS {it['rs_score']:.0f} · {tag}")
        cross = [it["ticker"] for it in items if it.get("ma10_cross")]
        if cross:
            L.append("")
            L.append("📈 <b>10일선 상향 돌파</b>: " + ", ".join(cross))
    L.append("")
    L.append(f"거래량 대기(추세 통과·거래량만 미달): {len(res['watch'])}개")
    url = _site_url()
    if url:
        L.append(f'\n<a href="{url}">알파노트 US 에서 전체 보기</a>')
    return "\n".join(L)


def _esc(s):
    return str(s).replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")


def _site_url():
    try:
        return json.loads(CONFIG_PATH.read_text(encoding="utf-8")).get("site_url") or ""
    except Exception:
        return ""


def send_telegram(res, streaks):
    """알파노트 봇(@alphanote_daily_bot) 개인 대화방으로 한 통. 같은 날짜는 두 번 보내지 않는다."""
    try:
        sent = json.loads(SENT_PATH.read_text(encoding="utf-8"))
    except Exception:
        sent = {}
    if sent.get("last") == res["date"]:
        print(f"[텔레그램] {res['date']} 는 이미 보냄 — 건너뜀")
        return
    msg = build_message(res, streaks)
    try:
        sys.path.insert(0, str(BASE.parent / "telegram"))
        from send_summary import CONFIG_PATH as TG_CONFIG, resolve_targets, send
        cfg = json.loads(TG_CONFIG.read_text(encoding="utf-8"))
        send(cfg, resolve_targets(cfg, "dm"), msg)
        SENT_PATH.write_text(json.dumps({"last": res["date"]}), encoding="utf-8")
    except BaseException as e:                     # send() 는 실패 시 SystemExit 을 던진다
        print(f"[텔레그램] 전송 실패: {e}")


# ------------------------------------------------------------------ 메인
def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--backfill", type=int, default=0, help="최근 N거래일을 다시 계산")
    ap.add_argument("--force", action="store_true", help="가장 최근 거래일을 다시 계산")
    ap.add_argument("--no-telegram", action="store_true")
    ap.add_argument("--dry-run", action="store_true", help="텔레그램 문구만 출력(발송·저장 없음)")
    a = ap.parse_args()

    # 빠른 확인: 새 거래일이 없으면 518종목 시세를 받지 않고 바로 끝낸다(예약 작업이 하루 여러 번 확인해도 가볍게).
    if not (a.backfill or a.force or a.dry_run):
        have0 = saved_days()
        spy = us_data._chart_api("SPY", days=12)
        if have0 and spy is not None and len(spy):
            done = [d for d in spy.index if d <= last_closed_session()]
            if done and done[-1].strftime("%Y%m%d") <= have0[-1]:
                print(f"[안내] 새 거래일 없음 — 가장 최근 {done[-1]:%Y-%m-%d} 은 이미 처리됨 (미국 휴장·주말이면 정상)")
                return 0

    universe, fetched = us_data.load_universe()
    meta = {u["ticker"]: u for u in universe}
    prices = us_data.download_prices(list(meta))
    if len(prices) < len(meta) * 0.9:
        print(f"[중단] 시세를 받은 종목이 너무 적습니다({len(prices)}/{len(meta)}). 결과를 만들지 않습니다.")
        return 2

    tdays = trading_days(prices, last_closed_session())
    if not tdays:
        print("[중단] 거래일을 찾지 못했습니다.")
        return 2
    latest = tdays[-1]
    have = set(saved_days())

    if a.backfill:
        targets = tdays[-a.backfill:]
    else:
        last_saved = max(have) if have else None
        if last_saved:
            targets = [d for d in tdays if d.strftime("%Y%m%d") > last_saved][-MAX_CATCHUP:]
        else:
            targets = tdays[-20:]                  # 첫 실행: 최근 20거래일을 채워 연속 등장이 바로 보이게
        if a.force and latest not in targets:
            targets.append(latest)

    if not targets:
        print(f"[안내] 새 거래일 없음 — 가장 최근 {latest:%Y-%m-%d} 은 이미 처리됨 (미국 휴장·주말이면 정상)")
        return 0

    latest_res = None
    for day in targets:
        res = screen_day(day, prices, meta)
        if res is None:
            print(f"[경고] {day:%Y-%m-%d} 계산 실패(수익률 자료 없음)")
            continue
        if a.dry_run:
            latest_res = res
            continue
        save_day(res)
        print(f"[선별] {res['date']}: 선정 {len(res['items'])}개(통과 {res['passed_n']}) · 거래량 대기 {len(res['watch'])}개 "
              f"· 대상 {res['universe_n']} → 거래대금 {res['filter_n']} → RS≥{RS_MIN} {res['rs_pass_n']}")
        if day == latest:
            latest_res = res

    import us_site
    if a.dry_run:
        if latest_res:
            print(build_message(latest_res, {}))
        return 0
    write_history_csv()
    streaks = us_site.build()
    if latest_res and not a.no_telegram:
        send_telegram(latest_res, streaks.get(latest_res["date"].replace("-", ""), {}))
    return 0


if __name__ == "__main__":
    sys.exit(main())
