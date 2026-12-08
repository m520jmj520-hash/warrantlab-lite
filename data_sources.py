import requests
import pandas as pd
from datetime import date
import re

HEADERS = {"User-Agent": "Mozilla/5.0 WarrantLabLite/1.1"}
DATA_NOTES = (
"上市 TWSE t187ap42_L 僅提供成交金額與成交張數，沒有直接提供收盤價；若資料可用，程式以成交金額 ÷ 成交單位數計算成交均價，"
"並明確標示為「成交均價（非收盤）」供初篩，不能視為收盤價或即時可成交價格。"
"上櫃 TPEx 權證日收盤行情若成功對應 Close 欄位，則使用官方收盤價。"
"免費官方公開資料未必提供盤中即時委買委賣及完整 Greeks；缺少欄位留空，不用估值冒充報價。"
)

def get_json(url):
    r=requests.get(url,headers=HEADERS,timeout=25)
    r.raise_for_status()
    return r.json()

def records(x):
    if isinstance(x,list): return x
    if isinstance(x,dict):
        for k in ("data","aaData","result","items"):
            if isinstance(x.get(k),list): return x[k]
    return []

def find(row, terms):
    if not isinstance(row,dict): return None
    # exact/substring case-insensitive matching
    pairs=[(str(k).strip().lower(),v) for k,v in row.items()]
    for term in terms:
        t=term.lower()
        for k,v in pairs:
            if k==t: return v
        for k,v in pairs:
            if t in k: return v
    return None

def num(x):
    try:
        s=str(x).replace(",","").replace("%","").strip()
        if s in ("","-","--","None","nan","null"): return None
        return float(s)
    except: return None

def dt(x):
    if x is None: return None
    s=str(x).replace("/","").replace("-","").strip()
    try:
        if len(s)==7 and s.isdigit():
            return date(int(s[:3])+1911,int(s[3:5]),int(s[5:7]))
        if len(s)==8 and s.isdigit():
            y=int(s[:4]); y=y+1911 if y<1911 else y
            return date(y,int(s[4:6]),int(s[6:8]))
        return pd.to_datetime(x,errors="coerce").date()
    except: return None

def code_of(r):
    value=find(r,["權證代號","證券代號","WarrantCode","SecuritiesCompanyCode","Code"])
    return str(value or "").strip()

def type_of(r):
    value=str(find(r,["權證類型","認購售","認購(售)","CallPut","WarrantType","種類"]) or "")
    if any(x in value.lower() for x in ("認售","售","put","bear")): return "認售"
    if any(x in value.lower() for x in ("認購","購","call","bull")): return "認購"
    return "未辨識"

def normalize(basics, market, quotes=None):
    qmap={}
    for q in quotes or []:
        code=code_of(q)
        if code: qmap[code]=q
    out=[]
    today=date.today()
    for r in basics:
        code=code_of(r)
        # Taiwan warrant security codes are normally 6 alphanumeric chars; reject non-warrant rows
        if not re.fullmatch(r"[0-9A-Za-z]{5,7}",code): continue
        q=qmap.get(code,{})
        expiry=dt(find(r,["履約截止日","到期日","最後交易日","ExpiryDate"]))
        listing=dt(find(r,["上市日期","上櫃日期","掛牌日期","ListingDate"]))
        days=(expiry-today).days if expiry else None

        price=num(find(q,["收盤價","Close","ClosingPrice","成交價","LastPrice"]))
        price_basis="官方收盤價" if price is not None else None

        volume=num(find(q,["成交張數","成交股數","TradingShares","TradingVolume","Volume"]))
        # TWSE warrant daily transaction file: amount and lots, no closing price.
        amount=num(find(q,["成交金額","TransactionAmount","TradeValue"]))
        if price is None and market=="上市" and amount is not None and volume is not None and volume>0:
            # amount in NTD / (lots * 1,000 warrant units) = average transaction price per warrant
            price=amount/(volume*1000.0)
            price_basis="成交均價（非收盤）"

        out.append({
          "市場":market,"權證代碼":code,
          "權證名稱":find(r,["權證簡稱","權證名稱","證券名稱","名稱","WarrantName","Name"]),
          "標的名稱":find(r,["標的證券/指數","標的證券","標的名稱","標的","UnderlyingName"]),
          "權證類型":type_of(r),
          "權證價格":price,"價格口徑":price_basis,
          "成交量":volume,
          "委買價":num(find(q,["委買價","買進價","買價","BestBidPrice","BestBid"])),
          "委賣價":num(find(q,["委賣價","賣出價","賣價","BestAskPrice","BestAsk"])),
          "剩餘天數":days,
          "履約價":num(find(r,["最新履約價格","履約價格","履約價","StrikePrice"])),
          "行使比例":num(find(r,["最新標的履約配發數量","最新行使比例","行使比例","執行比例","ExerciseRatio"])),
          "上市日期":listing,"到期日":expiry,
          "有效槓桿":num(find(q,["有效槓桿","EffectiveLeverage"])),
          "Delta":num(find(q,["Delta","delta"])),
          "Theta":num(find(q,["Theta","theta"])),
          "隱含波動率":num(find(q,["隱含波動率","ImpliedVolatility","IV"])),
          "資料時間":find(q,["資料日期","交易日期","Date","TradeDate"]) or "官方最新公開資料"
        })
    return out

def load_all_warrants():
    rows=[]; status={}
    try:
        basic=records(get_json("https://openapi.twse.com.tw/v1/opendata/t187ap37_L"))
        trade=records(get_json("https://openapi.twse.com.tw/v1/opendata/t187ap42_L"))
        twse=normalize(basic,"上市",trade)
        rows+=twse
        status["上市 TWSE"]=f"原始基本資料 {len(basic):,} 筆；成交資料 {len(trade):,} 筆；辨識權證 {len(twse):,} 檔；有價格 {sum(x['權證價格'] is not None for x in twse):,} 檔"
    except Exception as e: status["上市 TWSE"]=f"讀取失敗：{e}"
    try:
        basic=records(get_json("https://www.tpex.org.tw/openapi/v1/tpex_warrant"))
        quotes=records(get_json("https://www.tpex.org.tw/openapi/v1/tpex_warrant_daily_quts"))
        tpex=normalize(basic,"上櫃",quotes)
        rows+=tpex
        status["上櫃 TPEx"]=f"原始基本資料 {len(basic):,} 筆；收盤行情 {len(quotes):,} 筆；辨識權證 {len(tpex):,} 檔；有價格 {sum(x['權證價格'] is not None for x in tpex):,} 檔"
    except Exception as e:
        status["上櫃 TPEx"]=f"讀取失敗：{e}"
        try:
            basic=records(get_json("https://www.tpex.org.tw/openapi/v1/tpex_warrant_issue"))
            quotes=records(get_json("https://www.tpex.org.tw/openapi/v1/tpex_warrant_daily_quts"))
            tpex=normalize(basic,"上櫃",quotes)
            rows+=tpex
            status["上櫃 TPEx 備援"]=f"辨識權證 {len(tpex):,} 檔；有價格 {sum(x['權證價格'] is not None for x in tpex):,} 檔"
        except Exception as e2: status["上櫃 TPEx 備援"]=f"讀取失敗：{e2}"
    df=pd.DataFrame(rows)
    if not df.empty: df=df.drop_duplicates(subset=["市場","權證代碼"],keep="last")
    return df,status
