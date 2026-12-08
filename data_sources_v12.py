import requests
import pandas as pd
from datetime import date

HEADERS = {"User-Agent": "Mozilla/5.0 WarrantLabLite/1.2"}
DATA_NOTES = (
"這是診斷版本。它會展示 API 真正回傳的欄位名稱與第一筆資料，避免猜測欄位。"
"官方公開資料未必提供即時委買委賣、完整 Greeks 或隱含波動率；缺少欄位留空。"
"TWSE t187ap42_L 的「成交張數」欄位實際以權證單位數回傳，成交均價應為成交金額 ÷ 該欄位，不可再乘 1,000；此值仍是成交均價，不是收盤價或即時可成交報價。"
)

def get_json(url):
    r = requests.get(url, headers=HEADERS, timeout=25)
    r.raise_for_status()
    return r.json()

def records(x):
    if isinstance(x, list):
        return x
    if isinstance(x, dict):
        for k in ("data", "aaData", "result", "items"):
            if isinstance(x.get(k), list):
                return x[k]
    return []

def find(row, terms):
    if not isinstance(row, dict):
        return None
    pairs = [(str(k).strip().lower(), v) for k, v in row.items()]
    for term in terms:
        t = term.lower()
        for k, v in pairs:
            if k == t:
                return v
        for k, v in pairs:
            if t in k:
                return v
    return None

def num(x):
    try:
        s = str(x).replace(",", "").replace("%", "").strip()
        if s in ("", "-", "--", "None", "nan", "null"):
            return None
        return float(s)
    except Exception:
        return None

def dt(x):
    if x is None:
        return None
    s = str(x).replace("/", "").replace("-", "").strip()
    try:
        if len(s) == 7 and s.isdigit():
            return date(int(s[:3]) + 1911, int(s[3:5]), int(s[5:7]))
        if len(s) == 8 and s.isdigit():
            y = int(s[:4])
            y = y + 1911 if y < 1911 else y
            return date(y, int(s[4:6]), int(s[6:8]))
        return pd.to_datetime(x, errors="coerce").date()
    except Exception:
        return None

def code_of(row):
    return str(find(row, ["權證代號", "證券代號", "代號", "WarrantCode", "Code"]) or "").strip()

def type_of(row):
    value = str(find(row, ["權證類型", "認購售", "認購(售)", "CallPut", "WarrantType", "種類"]) or "")
    low = value.lower()
    if "認售" in value or "put" in low or value == "售":
        return "認售"
    if "認購" in value or "call" in low or value == "購":
        return "認購"
    return "未辨識"

def normalize(basics, market, quotes=None):
    qmap = {}
    for q in quotes or []:
        code = code_of(q)
        if code:
            qmap[code] = q
    out = []
    today = date.today()
    for r in basics:
        code = code_of(r)
        if not code:
            continue
        q = qmap.get(code, {})
        expiry = dt(find(r, ["履約截止日", "到期日", "最後交易日", "ExpiryDate"]))
        listing = dt(find(r, ["上市日期", "上櫃日期", "掛牌日期", "ListingDate"]))
        days = (expiry - today).days if expiry else None
        price = num(find(q, ["收盤價", "Close", "ClosingPrice", "成交價", "LastPrice"]))
        price_basis = "官方收盤價" if price is not None else None
        volume = num(find(q, ["成交張數", "成交股數", "TradingShares", "TradingVolume", "Volume"]))
        amount = num(find(q, ["成交金額", "TransactionAmount", "TradeValue"]))
        if price is None and market == "上市" and amount is not None and volume is not None and volume > 0:
            price = amount / volume
            price_basis = "成交均價（數量欄位為單位數，非收盤）"
        out.append({
            "市場": market, "權證代碼": code,
            "權證名稱": find(r, ["權證簡稱", "權證名稱", "證券名稱", "名稱", "WarrantName", "Name"]),
            "標的名稱": find(r, ["標的證券/指數", "標的證券", "標的名稱", "標的", "UnderlyingName"]),
            "權證類型": type_of(r),
            "權證價格": price, "價格口徑": price_basis,
            "成交量": volume,
            "委買價": num(find(q, ["委買價", "買進價", "買價", "BestBidPrice", "BestBid"])),
            "委賣價": num(find(q, ["委賣價", "賣出價", "賣價", "BestAskPrice", "BestAsk"])),
            "剩餘天數": days,
            "履約價": num(find(r, ["最新履約價格", "履約價格", "履約價", "StrikePrice"])),
            "行使比例": num(find(r, ["最新標的履約配發數量", "最新行使比例", "行使比例", "執行比例", "ExerciseRatio"])),
            "上市日期": listing, "到期日": expiry,
            "有效槓桿": num(find(q, ["有效槓桿", "EffectiveLeverage"])),
            "Delta": num(find(q, ["Delta", "delta"])),
            "Theta": num(find(q, ["Theta", "theta"])),
            "隱含波動率": num(find(q, ["隱含波動率", "ImpliedVolatility", "IV"])),
            "資料時間": find(q, ["資料日期", "交易日期", "Date", "TradeDate"]) or "官方公開資料"
        })
    return out

def diag(basic, quote):
    b = basic[0] if basic and isinstance(basic[0], dict) else {}
    q = quote[0] if quote and isinstance(quote[0], dict) else {}
    return {
        "basic_keys": [str(k) for k in b.keys()],
        "quote_keys": [str(k) for k in q.keys()],
        "basic_sample": b,
        "quote_sample": q
    }

def load_all_warrants():
    rows, status, diagnostics = [], {}, {}
    try:
        b = records(get_json("https://openapi.twse.com.tw/v1/opendata/t187ap37_L"))
        q = records(get_json("https://openapi.twse.com.tw/v1/opendata/t187ap42_L"))
        parsed = normalize(b, "上市", q)
        rows += parsed
        diagnostics["上市 TWSE"] = diag(b, q)
        status["上市 TWSE"] = (
            f"基本資料 {len(b):,} 筆；每日成交資料 {len(q):,} 筆；"
            f"辨識資料 {len(parsed):,} 筆；有價格 {sum(x['權證價格'] is not None for x in parsed):,} 筆"
        )
    except Exception as e:
        status["上市 TWSE"] = f"讀取失敗：{repr(e)}"
    try:
        b = records(get_json("https://www.tpex.org.tw/openapi/v1/tpex_warrant"))
        q = records(get_json("https://www.tpex.org.tw/openapi/v1/tpex_warrant_daily_quts"))
        parsed = normalize(b, "上櫃", q)
        rows += parsed
        diagnostics["上櫃 TPEx"] = diag(b, q)
        status["上櫃 TPEx"] = (
            f"基本資料 {len(b):,} 筆；收盤行情 {len(q):,} 筆；"
            f"辨識資料 {len(parsed):,} 筆；有價格 {sum(x['權證價格'] is not None for x in parsed):,} 筆"
        )
    except Exception as e:
        status["上櫃 TPEx"] = f"讀取失敗：{repr(e)}"
        try:
            b = records(get_json("https://www.tpex.org.tw/openapi/v1/tpex_warrant_issue"))
            q = records(get_json("https://www.tpex.org.tw/openapi/v1/tpex_warrant_daily_quts"))
            parsed = normalize(b, "上櫃", q)
            rows += parsed
            diagnostics["上櫃 TPEx 備援"] = diag(b, q)
            status["上櫃 TPEx 備援"] = (
                f"基本資料 {len(b):,} 筆；行情 {len(q):,} 筆；辨識資料 {len(parsed):,} 筆"
            )
        except Exception as e2:
            status["上櫃 TPEx 備援"] = f"讀取失敗：{repr(e2)}"
    df = pd.DataFrame(rows)
    if not df.empty:
        df = df.drop_duplicates(subset=["市場", "權證代碼"], keep="last")
    return df, status, diagnostics
