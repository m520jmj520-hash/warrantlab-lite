import requests
import pandas as pd
from datetime import date

HEADERS = {"User-Agent": "Mozilla/5.0 WarrantLabLite/1.2"}
DATA_NOTES = (
"這是診斷版本。它會展示 API 真正回傳的欄位名稱與第一筆資料，避免猜測欄位。"
"官方公開資料未必提供即時委買委賣、完整 Greeks 或隱含波動率；缺少欄位留空。"
"不再用成交金額、成交量或成交均價推算權證價格；只接受欄名完全符合「收盤價／Close／ClosingPrice／ClosePrice」的欄位。缺少或低於 0.01 元的價格一律留空。欄位映射仍須以部署時診斷結果核對。"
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

def find_exact(row, terms):
    """只接受欄位名稱完全相符，避免把成交均價等欄位誤配成收盤價。"""
    if not isinstance(row, dict):
        return None, None
    normalized = {str(k).strip().lower(): (k, v) for k, v in row.items()}
    for term in terms:
        hit = normalized.get(str(term).strip().lower())
        if hit is not None:
            original_key, value = hit
            return value, str(original_key)
    return None, None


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
        # 價格欄位採「完全符合欄名」；不可用 substring，
        # 否則「成交均價」等欄位可能被誤認成「成交價」。
        price_value, price_field = find_exact(
            q, ["收盤價", "Close", "ClosingPrice", "ClosePrice"]
        )
        price = num(price_value)
        # 台灣權證報價不應出現 0.00001 這類小數；不確定時寧可留白。
        if price is not None and price < 0.01:
            price = None
        price_basis = f"官方收盤價（欄位：{price_field}）" if price is not None else None
        volume = num(find(q, ["成交張數", "成交股數", "TradingShares", "TradingVolume", "Volume"]))
        # Never synthesize a warrant quote from amount/volume.
        # A transaction average is not the official closing quote and can be misleading.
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
