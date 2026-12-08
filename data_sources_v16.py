import requests
import pandas as pd
from datetime import date

HEADERS = {"User-Agent": "Mozilla/5.0 WarrantLabLite/1.9"}
TIMEOUT = 25

DATA_NOTES = (
    "v1.10 價格來源分市場處理。上櫃權證使用櫃買中心 tpex_warrant_daily_quts 的收市價，"
    "契約到期日改由 tpex_warrant_issue 發行基本資料讀取（官方欄位包含到期(履約截止)日期、"
    "最後交易日、上櫃日期）。上市權證的 t187ap42_L 只有成交金額與成交數量，不是收盤報價，"
    "因此上市價格仍留白，直到接通證交所官方收盤行情。無法確認的價格或到期日不推算。"
)

def get_json(url):
    r = requests.get(url, headers=HEADERS, timeout=TIMEOUT)
    r.raise_for_status()
    return r.json()

def records(payload):
    if isinstance(payload, list):
        return payload
    if isinstance(payload, dict):
        for key in ("data", "aaData", "result", "items"):
            value = payload.get(key)
            if isinstance(value, list):
                return value
    return []

def norm_key(value):
    return str(value).strip().replace(" ", "").replace("_", "").lower()

def exact_value(row, aliases):
    """欄名完全相符才取值，禁止 substring 模糊配對。"""
    if not isinstance(row, dict):
        return None, None
    lookup = {norm_key(k): (str(k), v) for k, v in row.items()}
    for alias in aliases:
        item = lookup.get(norm_key(alias))
        if item is not None:
            return item[1], item[0]
    return None, None

def number(value):
    try:
        s = str(value).replace(",", "").replace("%", "").strip()
        if s in ("", "-", "--", "None", "nan", "null"):
            return None
        return float(s)
    except Exception:
        return None

def parse_date(value):
    if value is None:
        return None
    s = str(value).strip()
    if s.lower() in ("", "-", "--", "none", "nan", "null"):
        return None

    # Handle numeric values such as 1151231, 1151231.0, 20261231.
    compact = s.replace("/", "").replace("-", "").replace(".", "")
    if compact.isdigit():
        if len(compact) == 7:  # ROC yyyMMdd
            try:
                return date(int(compact[:3]) + 1911, int(compact[3:5]), int(compact[5:7]))
            except ValueError:
                pass
        if len(compact) == 8:  # Gregorian yyyyMMdd
            try:
                return date(int(compact[:4]), int(compact[4:6]), int(compact[6:8]))
            except ValueError:
                pass

    # Handle ISO-like timestamps and date strings.
    parsed = pd.to_datetime(s, errors="coerce")
    if pd.isna(parsed):
        return None
    result = parsed.date()
    # If a year is ROC, pandas may parse it as a Gregorian year < 1911.
    if result.year < 1911:
        try:
            return date(result.year + 1911, result.month, result.day)
        except ValueError:
            return None
    return result

def pick(row, aliases):
    return exact_value(row, aliases)[0]

def code_of(row):
    value = pick(row, ["權證代號", "證券代號", "代號", "WarrantCode", "Code", "證券代碼"])
    return str(value).strip() if value is not None else ""

def warrant_type(row):
    # First use the official descriptive field if present.
    raw_values = []
    for field in [
        "權證類型", "認購售", "認購(售)", "種類", "權證種類",
        "認購(售)權證類型", "CallPut", "WarrantType"
    ]:
        value, _ = exact_value(row, [field])
        if value is not None:
            raw_values.append(str(value).strip())

    for value in raw_values:
        v = value.replace(" ", "").replace("　", "").lower()
        if any(token in v for token in ("認購", "買權", "call", "購")):
            return "認購"
        if any(token in v for token in ("認售", "賣權", "put", "售")):
            return "認售"
        if v in ("c", "買"):
            return "認購"
        if v in ("p", "賣"):
            return "認售"

    # Official TPEx warrant-code convention fallback:
    # 700000-739999 six-digit codes and suffix C/X/F are calls;
    # suffix P/U/T/B/Y/Q are puts. Use only these explicit patterns.
    code = code_of(row).upper()
    if code.isdigit() and len(code) == 6:
        try:
            n = int(code)
            if 700000 <= n <= 739999:
                return "認購"
        except ValueError:
            pass
    if len(code) == 6:
        suffix = code[-1]
        if suffix in ("C", "X", "F"):
            return "認購"
        if suffix in ("P", "U", "T", "B", "Y", "Q"):
            return "認售"
    return "未辨識"

def diag(basics, quotes):
    b = basics[0] if basics and isinstance(basics[0], dict) else {}
    q = quotes[0] if quotes and isinstance(quotes[0], dict) else {}
    return {
        "basic_keys": list(map(str, b.keys())),
        "quote_keys": list(map(str, q.keys())),
        "basic_sample": b,
        "quote_sample": q,
    }

def value_samples(rows, aliases, limit=8):
    values = []
    for row in rows:
        value, key = exact_value(row, aliases)
        if value is not None:
            values.append(str(value))
        if len(values) >= limit:
            break
    return values


def normalize_tpex(basics, quotes):
    quote_by_code = {}
    for row in quotes:
        code = code_of(row)
        if code:
            quote_by_code[code] = row

    today = date.today()
    output = []
    for basic in basics:
        code = code_of(basic)
        if not code:
            continue

        quote = quote_by_code.get(code, {})
        close_raw, close_key = exact_value(
            quote, ["收市價", "收盤價", "ClosingPrice", "ClosePrice", "Close"]
        )
        close_price = number(close_raw)
        # A warrant quote below NT$0.01 is not accepted as a valid listed quote.
        if close_price is not None and close_price < 0.01:
            close_price = None

        expiry = parse_date(pick(basic, [
            "到期(履約截止)日期", "到期(履約截止)日期(民國)", "到期日",
            "履約截止日", "最後交易日", "ExpiryDate"
        ]))
        listing = parse_date(pick(basic, [
            "上櫃日期", "上市日期", "掛牌日期", "發行日期", "ListingDate"
        ]))
        days = (expiry - today).days if expiry else None

        output.append({
            "市場": "上櫃",
            "權證代碼": code,
            "權證名稱": pick(basic, ["權證中文名稱", "權證簡稱", "權證名稱", "名稱", "WarrantName", "Name"])
                         or pick(quote, ["名稱", "權證名稱", "Name"]),
            "標的名稱": pick(basic, ["標的證券名稱", "標的名稱", "標的證券/指數", "UnderlyingName"]),
            "權證類型": warrant_type(basic),
            "權證價格": close_price,
            "價格口徑": f"官方收盤價（櫃買中心：{close_key}）" if close_price is not None else None,
            "成交量": number(pick(quote, ["成交量", "成交張數", "TradingVolume", "Volume"])),
            "委買價": None,
            "委賣價": None,
            "剩餘天數": days,
            "履約價": number(pick(basic, ["最新履約價格", "履約價格", "履約價", "StrikePrice"])),
            "行使比例": number(pick(basic, ["最新行使比例", "原始行使比例", "行使比例", "ExerciseRatio"])),
            "上市日期": listing,
            "到期日": expiry,
            "有效槓桿": None,
            "Delta": None,
            "Theta": None,
            "隱含波動率": None,
            "資料時間": pick(quote, ["資料日期", "交易日期", "Date", "TradeDate"]) or "櫃買中心最新日報",
        })
    return output

def normalize_twse_basic(basics):
    """上市基本資料只提供契約欄位；t187ap42_L 不含收盤價，不可當報價來源。"""
    today = date.today()
    output = []
    for basic in basics:
        code = code_of(basic)
        if not code:
            continue
        expiry = parse_date(pick(basic, [
            "履約截止日", "到期日", "最後交易日", "ExpiryDate"
        ]))
        listing = parse_date(pick(basic, [
            "上市日期", "掛牌日期", "ListingDate"
        ]))
        output.append({
            "市場": "上市",
            "權證代碼": code,
            "權證名稱": pick(basic, ["權證簡稱", "權證名稱", "證券名稱", "名稱", "WarrantName", "Name"]),
            "標的名稱": pick(basic, ["標的證券/指數", "標的證券", "標的名稱", "標的", "UnderlyingName"]),
            "權證類型": warrant_type(basic),
            "權證價格": None,
            "價格口徑": "尚未接通證交所官方收盤行情",
            "成交量": None,
            "委買價": None,
            "委賣價": None,
            "剩餘天數": (expiry - today).days if expiry else None,
            "履約價": number(pick(basic, ["最新履約價格", "履約價格", "履約價", "StrikePrice"])),
            "行使比例": number(pick(basic, ["最新標的履約配發數量", "最新行使比例", "行使比例", "ExerciseRatio"])),
            "上市日期": listing,
            "到期日": expiry,
            "有效槓桿": None,
            "Delta": None,
            "Theta": None,
            "隱含波動率": None,
            "資料時間": "證交所權證基本資料",
        })
    return output

def load_all_warrants():
    rows, status, diagnostics = [], {}, {}

    # TWSE basic records are useful for identifying listed warrants.
    try:
        twse_basic = records(get_json("https://openapi.twse.com.tw/v1/opendata/t187ap37_L"))
        twse_trade = records(get_json("https://openapi.twse.com.tw/v1/opendata/t187ap42_L"))
        parsed = normalize_twse_basic(twse_basic)
        rows.extend(parsed)
        diagnostics["上市 TWSE"] = diag(twse_basic, twse_trade)
        status["上市 TWSE"] = (
            f"基本資料 {len(twse_basic):,} 筆；每日成交資料 {len(twse_trade):,} 筆；"
            f"辨識資料 {len(parsed):,} 筆；官方收盤價 0 筆（成交資料不含收盤價）"
        )
    except Exception as exc:
        status["上市 TWSE"] = f"讀取失敗：{type(exc).__name__}: {exc}"

    # TPEx daily warrant close report contains the official close field.
    try:
        tpex_basic = records(get_json("https://www.tpex.org.tw/openapi/v1/tpex_warrant_issue"))
        tpex_quotes = records(get_json("https://www.tpex.org.tw/openapi/v1/tpex_warrant_daily_quts"))
        parsed = normalize_tpex(tpex_basic, tpex_quotes)
        rows.extend(parsed)
        diagnostics["上櫃 TPEx"] = diag(tpex_basic, tpex_quotes)
        diagnostics["上櫃 TPEx"]["type_samples"] = value_samples(
            tpex_basic, ["種類", "權證類型", "認購售", "認購(售)", "CallPut"]
        )
        diagnostics["上櫃 TPEx"]["expiry_samples"] = value_samples(
            tpex_basic, ["到期日", "到期(履約截止)日期", "履約截止日", "最後交易日"]
        )
        status["上櫃 TPEx"] = (
            f"基本資料 {len(tpex_basic):,} 筆；收盤行情 {len(tpex_quotes):,} 筆；"
            f"辨識資料 {len(parsed):,} 筆；官方收盤價 "
            f"{sum(row['權證價格'] is not None for row in parsed):,} 筆；"
            f"認購 {sum(row['權證類型']=='認購' for row in parsed):,} 筆；"
            f"認售 {sum(row['權證類型']=='認售' for row in parsed):,} 筆；"
            f"類型未辨識 {sum(row['權證類型']=='未辨識' for row in parsed):,} 筆；"
            f"到期日缺失 {sum(row['到期日'] is None for row in parsed):,} 筆"
        )
        diagnostics["上櫃 TPEx"]["code_samples"] = [
            str(row.get("權證代號", row.get("代號", ""))) for row in tpex_basic[:12]
        ]
    except Exception as exc:
        status["上櫃 TPEx"] = f"讀取失敗：{type(exc).__name__}: {exc}"

    frame = pd.DataFrame(rows)
    if not frame.empty:
        frame = frame.drop_duplicates(subset=["市場", "權證代碼"], keep="last")
    return frame, status, diagnostics
