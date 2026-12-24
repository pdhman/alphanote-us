# -*- coding: utf-8 -*-
"""
알파노트 US — 데이터 수집 (대상 종목 목록 + 일봉 시세)

1) 대상 종목(유니버스): S&P 500 + 나스닥 100 (겹치는 종목은 한 번만)
   - 원천: 위키백과 구성종목 표. 받아 오면 data/universe.json 에 저장해 두고,
     다음에 위키백과가 막히면(429 등) 저장해 둔 목록을 그대로 쓴다.
2) 일봉 시세: 야후 파이낸스(yfinance 일괄 내려받기 → 빠진 종목만 차트 API 로 한 번 더)
   - 한국판(네이버 일봉)과 같게 '액면분할만 반영, 배당은 반영하지 않은' 가격을 쓴다.
"""
import io
import json
import time
import datetime as dt
from pathlib import Path

import pandas as pd
import requests

BASE = Path(__file__).resolve().parent
DATA = BASE / "data"
UNIVERSE_PATH = DATA / "universe.json"

UA = {"User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
                    "(KHTML, like Gecko) Chrome/120.0 Safari/537.36"}
SP500_URL = "https://en.wikipedia.org/wiki/List_of_S%26P_500_companies"
NDX_URL = "https://en.wikipedia.org/wiki/List_of_NASDAQ-100_companies"

# 섹터 이름을 한글로. S&P 500 은 GICS, 나스닥 100 전용 종목은 ICB 분류라 둘 다 받는다.
SECTOR_KO = {
    # GICS
    "Information Technology": "정보기술", "Health Care": "헬스케어", "Financials": "금융",
    "Consumer Discretionary": "경기소비재", "Communication Services": "커뮤니케이션",
    "Industrials": "산업재", "Consumer Staples": "필수소비재", "Energy": "에너지",
    "Utilities": "유틸리티", "Real Estate": "부동산", "Materials": "소재",
    # ICB (나스닥 100 표)
    "Technology": "정보기술", "Telecommunications": "커뮤니케이션", "Basic Materials": "소재",
}


def _read_tables(url):
    r = requests.get(url, headers=UA, timeout=30)
    r.raise_for_status()
    return pd.read_html(io.StringIO(r.text))


def _col(df, *names):
    """열 이름에 각주([2] 등)가 붙어 있어도 찾는다."""
    for c in df.columns:
        base = str(c).split("[")[0].strip()
        if base in names:
            return c
    return None


def _fetch_universe():
    rows = {}
    # --- S&P 500 ---
    sp = next(t for t in _read_tables(SP500_URL) if _col(t, "Symbol") is not None and len(t) > 400)
    c_sym, c_name = _col(sp, "Symbol"), _col(sp, "Security")
    c_sec, c_ind = _col(sp, "GICS Sector"), _col(sp, "GICS Sub-Industry")
    for _, r in sp.iterrows():
        tk = str(r[c_sym]).strip().upper()
        rows[tk] = {"ticker": tk, "name": str(r[c_name]).strip(),
                    "sector_en": str(r[c_sec]).strip(), "industry": str(r[c_ind]).strip(),
                    "sp500": True, "ndx": False}
    n_sp = len(rows)
    # --- 나스닥 100 ---
    nd = next(t for t in _read_tables(NDX_URL) if _col(t, "Ticker") is not None and len(t) > 90)
    c_sym, c_name = _col(nd, "Ticker"), _col(nd, "Company")
    c_sec, c_ind = _col(nd, "ICB Industry", "GICS Sector"), _col(nd, "ICB Subsector", "GICS Sub-Industry")
    n_nd = 0
    for _, r in nd.iterrows():
        tk = str(r[c_sym]).strip().upper()
        n_nd += 1
        if tk in rows:
            rows[tk]["ndx"] = True          # 겹치는 종목은 S&P(GICS) 분류를 그대로 쓴다
            continue
        rows[tk] = {"ticker": tk, "name": str(r[c_name]).strip(),
                    "sector_en": str(r[c_sec]).strip() if c_sec is not None else "",
                    "industry": str(r[c_ind]).strip() if c_ind is not None else "",
                    "sp500": False, "ndx": True}
    if n_sp < 480 or n_nd < 95:
        raise RuntimeError(f"구성종목 수가 이상합니다 (S&P {n_sp}, 나스닥100 {n_nd})")
    items = sorted(rows.values(), key=lambda x: x["ticker"])
    for it in items:
        it["sector"] = SECTOR_KO.get(it["sector_en"], it["sector_en"] or "기타")
    return items


def load_universe(max_age_days=1):
    """대상 종목 목록. 저장본이 하루 안쪽이면 그대로 쓰고, 아니면 새로 받는다(실패 시 저장본)."""
    cached = None
    if UNIVERSE_PATH.exists():
        try:
            cached = json.loads(UNIVERSE_PATH.read_text(encoding="utf-8"))
        except Exception:
            cached = None
    today = dt.date.today()
    if cached:
        age = (today - dt.date.fromisoformat(cached["fetched"])).days
        if age < max_age_days:
            return cached["items"], cached["fetched"]
    try:
        items = _fetch_universe()
        DATA.mkdir(parents=True, exist_ok=True)
        UNIVERSE_PATH.write_text(json.dumps({"fetched": today.isoformat(), "items": items},
                                            ensure_ascii=False, indent=1), encoding="utf-8")
        print(f"[목록] S&P 500 + 나스닥 100 = {len(items)}종목 (새로 받음)")
        return items, today.isoformat()
    except Exception as e:
        if cached:
            print(f"[목록] 새로 받기 실패({e}) → {cached['fetched']} 저장본 {len(cached['items'])}종목 사용")
            return cached["items"], cached["fetched"]
        raise


def yahoo_symbol(ticker):
    """BRK.B → BRK-B (야후 표기)."""
    return ticker.replace(".", "-")


def _chart_api(sym, days=800):
    """야후 차트 API 직접 호출(일괄 내려받기에서 빠진 종목용). 실패하면 None."""
    url = f"https://query1.finance.yahoo.com/v8/finance/chart/{sym}"
    p2 = int(time.time())
    p1 = p2 - days * 86400
    try:
        r = requests.get(url, headers=UA, timeout=20,
                         params={"period1": p1, "period2": p2, "interval": "1d", "events": "split"})
        res = r.json()["chart"]["result"][0]
        ts = res.get("timestamp") or []
        q = res["indicators"]["quote"][0]
        off = res["meta"].get("gmtoffset", -18000)
        idx = pd.to_datetime([t + off for t in ts], unit="s").normalize()
        df = pd.DataFrame({"open": q["open"], "high": q["high"], "low": q["low"],
                           "close": q["close"], "volume": q["volume"]}, index=idx)
        return df.dropna(subset=["close"])
    except Exception:
        return None


def download_prices(tickers, period="3y"):
    """{종목: DataFrame(open, high, low, close, volume; 날짜 인덱스)}.

    지난 거래일 채우기까지 하려면 260거래일 + 여유가 필요해 넉넉히 3년치를 받는다.
    """
    import yfinance as yf
    syms = {t: yahoo_symbol(t) for t in tickers}
    out = {}
    try:
        raw = yf.download(list(syms.values()), period=period, interval="1d", auto_adjust=False,
                          group_by="ticker", threads=True, progress=False)
    except Exception as e:
        print(f"[시세] 일괄 내려받기 실패: {e}")
        raw = None
    if raw is not None and not raw.empty:
        for t, s in syms.items():
            try:
                d = raw[s][["Open", "High", "Low", "Close", "Volume"]].copy()
            except Exception:
                continue
            d.columns = ["open", "high", "low", "close", "volume"]
            d = d.dropna(subset=["close"])
            if len(d):
                d.index = pd.to_datetime(d.index).tz_localize(None).normalize()
                out[t] = d
    missing = [t for t in tickers if t not in out]
    if missing:
        print(f"[시세] 일괄에서 빠진 {len(missing)}종목 → 차트 API 로 재시도: {', '.join(missing[:15])}"
              + (" …" if len(missing) > 15 else ""))
        for t in missing:
            d = _chart_api(syms[t])
            if d is not None and len(d):
                out[t] = d
            time.sleep(0.2)
    still = [t for t in tickers if t not in out]
    print(f"[시세] {len(out)}/{len(tickers)}종목 수신" + (f" (실패: {', '.join(still)})" if still else ""))
    return out


if __name__ == "__main__":
    items, fetched = load_universe(max_age_days=0)
    print(len(items), "종목 ·", fetched)
    print(pd.Series([i["sector"] for i in items]).value_counts().to_string())
    px = download_prices([i["ticker"] for i in items[:8]] + ["BRK.B"])
    for k, v in list(px.items())[:3]:
        print(k, len(v), v.tail(2).to_string())
