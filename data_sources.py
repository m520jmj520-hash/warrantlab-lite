import requests
import pandas as pd
from datetime import date

HEADERS = {"User-Agent": "Mozilla/5.0 WarrantLabLite/1.0"}
DATA_NOTES = (
"第一版使用 TWSE／TPEx 官方公開資料。公開 API 的欄位與更新頻率不一定包含盤中即時委買委賣、"
"完整 Greeks 或隱含波動率；缺少的數值會留空，不會用估計值冒充官方報價。價格可能是盤後資料，"
"請以資料時間及券商下單畫面為準。"
)

def get_json(url):
    r = requests.get(url, headers=HEADERS, timeout=25)
    r.raise_for_status()
    return r.json()

def records(x):
    if isinstance(x, list): return x
    if isinstance(x, dict):
        for k in ("data","aaData","result","items"):
            if isinstance(x.get(k), list): return x[k]
    return []

def find(row, terms):
    if not isinstance(row, dict): return None
    for term in terms:
        for k,v in row.items():
            if term.lower() in str(k).lower(): return v
    return None

def num(x):
    try:
        s=str(x).replace(",","").strip()
        if s in ("","-","--","None","nan"): return None
        return float(s)
    except: return None

def dt(x):
    if x is None: return None
    s=str(x).replace("/","").strip()
    try:
        if len(s)==7 and s.isdigit():
            return date(int(s[:3])+1911,int(s[3:5]),int(s[5:7]))
        if len(s)==8 and s.isdigit():
            y=int(s[:4]); y = y+1911 if y<1911 else y
            return date(y,int(s[4:6]),int(s[6:8]))
        return pd.to_datetime(x,errors="coerce").date()
    except: return None

def normalize(basics, market, quotes=None):
    qmap={}
    for q in quotes or []:
        code=str(find(q,["權證代號","證券代號","代號"]) or "").strip()
        if code: qmap[code]=q
    out=[]
    today=date.today()
    for r in basics:
        code=str(find(r,["權證代號","證券代號","代號"]) or "").strip()
        if not code: continue
        q=qmap.get(code,{})
        expiry=dt(find(r,["到期日","履約截止日","最後交易日"]))
        listing=dt(find(r,["上市日期","上櫃日期","掛牌日期"]))
        days=(expiry-today).days if expiry else None
        typ=str(find(r,["權證類型","認購售","認購(售)","種類"]) or "")
        wtype="認售" if ("認售" in typ or "售" in typ or "Put" in typ) else ("認購" if ("認購" in typ or "購" in typ or "Call" in typ) else "未辨識")
        out.append({
          "市場":market,"權證代碼":code,
          "權證名稱":find(r,["權證簡稱","權證名稱","證券名稱","名稱"]),
          "標的名稱":find(r,["標的證券","標的名稱","標的"]),
          "權證類型":wtype,
          "權證價格":num(find(q,["收盤價","成交價","最後成交價","權證收盤價"])),
          "成交量":num(find(q,["成交股數","成交數量","成交量","成交張數"])),
          "委買價":num(find(q,["委買價","買進價","買價"])),
          "委賣價":num(find(q,["委賣價","賣出價","賣價"])),
          "剩餘天數":days,
          "履約價":num(find(r,["最新履約價格","履約價格","履約價"])),
          "行使比例":num(find(r,["最新行使比例","行使比例","執行比例"])),
          "上市日期":listing,"到期日":expiry,
          "有效槓桿":None,"Delta":None,"Theta":None,"隱含波動率":None,
          "資料時間":"官方公開資料（盤後／依來源更新頻率）"
        })
    return out

def load_all_warrants():
    rows=[]; status={}
    try:
        b=records(get_json("https://openapi.twse.com.tw/v1/opendata/t187ap37_L"))
        q=records(get_json("https://openapi.twse.com.tw/v1/opendata/t187ap42_L"))
        rows += normalize(b,"上市",q)
        status["上市 TWSE"]=f"基本資料 {len(b)} 筆；每日成交資料 {len(q)} 筆"
    except Exception as e: status["上市 TWSE"]=f"讀取失敗：{e}"
    try:
        try:
            b=records(get_json("https://www.tpex.org.tw/openapi/v1/tpex_warrant"))
            endpoint="tpex_warrant"
        except Exception:
            b=records(get_json("https://www.tpex.org.tw/openapi/v1/tpex_warrant_issue"))
            endpoint="tpex_warrant_issue"
        try: q=records(get_json("https://www.tpex.org.tw/openapi/v1/tpex_warrant_daily_quts"))
        except Exception: q=[]
        rows += normalize(b,"上櫃",q)
        status["上櫃 TPEx"]=f"基本資料 {len(b)} 筆（{endpoint}）；收盤行情 {len(q)} 筆"
    except Exception as e: status["上櫃 TPEx"]=f"讀取失敗：{e}"
    df=pd.DataFrame(rows)
    if not df.empty: df=df.drop_duplicates(subset=["市場","權證代碼"],keep="last")
    return df,status
