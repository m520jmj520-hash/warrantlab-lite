import streamlit as st
import pandas as pd
from data_sources import load_all_warrants, DATA_NOTES

st.set_page_config(page_title="WarrantLab Lite v1.2", page_icon="🎯", layout="wide")
st.title("🎯 WarrantLab Lite｜低價權證雷達")
st.caption("版本 v1.2.1｜回傳格式相容修正版")

with st.sidebar:
    st.header("掃描條件")
    max_price = st.number_input("最高權證價格（元）", min_value=0.01, max_value=10.0, value=0.20, step=0.01, format="%.2f")
    min_days = st.number_input("最低剩餘天數", min_value=1, max_value=730, value=90, step=1)
    markets = st.multiselect("市場", ["上市", "上櫃"], default=["上市", "上櫃"])
    types = st.multiselect("權證類型", ["認購", "認售"], default=["認購", "認售"])
    refresh = st.button("重新抓取官方資料", use_container_width=True)

@st.cache_data(ttl=180, show_spinner=False)
def fetch_data():
    return load_all_warrants()

if refresh:
    st.cache_data.clear()
    st.rerun()

status = {}
diagnostics = {}
df = pd.DataFrame()

with st.spinner("正在取得並檢查官方資料…"):
    try:
        result = fetch_data()
        # Backward-compatible: older data_sources.py returns (df, status);
        # diagnostic version returns (df, status, diagnostics).
        if isinstance(result, tuple) and len(result) == 3:
            df, status, diagnostics = result
        elif isinstance(result, tuple) and len(result) == 2:
            df, status = result
            diagnostics = {}
            status["版本提醒"] = "目前 data_sources.py 回傳舊版兩項格式；網站已相容顯示，但診斷樣本尚未提供。"
        else:
            raise ValueError(f"load_all_warrants() 回傳格式不正確：{type(result).__name__}")
    except Exception as e:
        st.error(f"資料讀取錯誤：{type(e).__name__}: {e}")
        st.stop()

st.subheader("資料來源診斷")
with st.expander("展開官方資料診斷", expanded=True):
    for k, v in status.items():
        st.write(f"**{k}：** {v}")
    if diagnostics:
        for market, info in diagnostics.items():
            st.markdown(f"**{market} 原始資料欄位**")
            st.write("基本資料欄位：", ", ".join(info.get("basic_keys", [])) or "無")
            st.write("行情資料欄位：", ", ".join(info.get("quote_keys", [])) or "無")
            st.write("基本資料第一筆：")
            st.json(info.get("basic_sample", {}))
            st.write("行情資料第一筆：")
            st.json(info.get("quote_sample", {}))
    else:
        st.warning("目前沒有收到 API 原始欄位診斷資料。請確認 GitHub 的 data_sources.py 也已更新為 v1.2。")
    st.info(DATA_NOTES)

if df is None or not isinstance(df, pd.DataFrame) or df.empty:
    st.error("目前沒有成功取得可用權證資料。")
    st.stop()

required = ["市場","權證代碼","權證名稱","標的名稱","權證類型","權證價格","價格口徑","成交量","委買價","委賣價","剩餘天數","履約價","行使比例","上市日期","到期日","有效槓桿","Delta","Theta","隱含波動率","資料時間"]
for col in required:
    if col not in df.columns:
        df[col] = None

filtered = df[
    df["市場"].isin(markets) &
    df["權證類型"].isin(types) &
    pd.to_numeric(df["權證價格"], errors="coerce").notna() &
    (pd.to_numeric(df["權證價格"], errors="coerce") > 0) &
    (pd.to_numeric(df["權證價格"], errors="coerce") <= max_price) &
    pd.to_numeric(df["剩餘天數"], errors="coerce").notna() &
    (pd.to_numeric(df["剩餘天數"], errors="coerce") >= min_days)
].copy()

a,b,c,d,e = st.columns(5)
a.metric("取得資料筆數", f"{len(df):,}")
b.metric("上市", f"{(df['市場']=='上市').sum():,}")
c.metric("上櫃", f"{(df['市場']=='上櫃').sum():,}")
d.metric("有價格資料", f"{pd.to_numeric(df['權證價格'],errors='coerce').notna().sum():,}")
e.metric("符合條件", f"{len(filtered):,}")

st.subheader("低價權證清單")
st.caption("買賣價差只顯示、不作為淘汰條件。缺少的官方數據留空。")
st.dataframe(filtered[required], use_container_width=True, hide_index=True)
st.download_button("下載篩選結果 CSV", filtered.to_csv(index=False).encode("utf-8-sig"), "warrantlab_lite_results.csv", "text/csv")
st.caption("研究工具，不構成投資建議。低價權證仍可能大幅下跌或到期失去全部價值。")
