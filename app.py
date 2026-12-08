import streamlit as st
import pandas as pd
from data_sources import load_all_warrants, DATA_NOTES

st.set_page_config(page_title="WarrantLab Lite v1.2", page_icon="🎯", layout="wide")
st.title("🎯 WarrantLab Lite｜低價權證雷達")
st.caption("版本 v1.2｜資料診斷版｜上市＋上櫃")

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

with st.spinner("正在取得並檢查官方資料…"):
    try:
        df, status, diagnostics = fetch_data()
    except Exception as e:
        df, status, diagnostics = pd.DataFrame(), {"程式錯誤": repr(e)}, {}

st.subheader("資料來源診斷")
with st.expander("展開官方資料診斷", expanded=True):
    for k, v in status.items():
        st.write(f"**{k}：** {v}")
    for market, info in diagnostics.items():
        st.markdown(f"**{market} 原始資料欄位**")
        st.write("基本資料欄位：", ", ".join(info.get("basic_keys", [])) or "無")
        st.write("行情資料欄位：", ", ".join(info.get("quote_keys", [])) or "無")
        st.write("基本資料第一筆：")
        st.json(info.get("basic_sample", {}))
        st.write("行情資料第一筆：")
        st.json(info.get("quote_sample", {}))
    st.info(DATA_NOTES)

if df.empty:
    st.error("目前沒有成功辨識任何權證。上方診斷區會顯示 API 原始欄位，方便精準修正。")
    st.stop()

for col in ["市場","權證代碼","權證名稱","標的名稱","權證類型","權證價格","價格口徑","成交量","委買價","委賣價","剩餘天數","履約價","行使比例","上市日期","到期日","有效槓桿","Delta","Theta","隱含波動率","資料時間"]:
    if col not in df:
        df[col] = None

valid = df.copy()
filtered = valid[
    valid["市場"].isin(markets) &
    valid["權證類型"].isin(types) &
    valid["權證價格"].notna() &
    (valid["權證價格"] > 0) &
    (valid["權證價格"] <= max_price) &
    valid["剩餘天數"].notna() &
    (valid["剩餘天數"] >= min_days)
].sort_values(["權證價格","剩餘天數"], ascending=[True,False])

a,b,c,d,e = st.columns(5)
a.metric("辨識權證", f"{len(valid):,}")
b.metric("上市", f"{(valid['市場']=='上市').sum():,}")
c.metric("上櫃", f"{(valid['市場']=='上櫃').sum():,}")
d.metric("有價格資料", f"{valid['權證價格'].notna().sum():,}")
e.metric("符合條件", f"{len(filtered):,}")

st.subheader("低價權證清單")
st.caption("買賣價差只顯示、不作為淘汰條件。若官方來源沒有欄位，會留空。")
cols = ["市場","權證代碼","權證名稱","標的名稱","權證類型","權證價格","價格口徑","成交量","委買價","委賣價","剩餘天數","履約價","行使比例","上市日期","到期日","有效槓桿","Delta","Theta","隱含波動率","資料時間"]
st.dataframe(filtered[cols], use_container_width=True, hide_index=True)
st.download_button("下載篩選結果 CSV", filtered.to_csv(index=False).encode("utf-8-sig"), "warrantlab_lite_results.csv", "text/csv")
st.caption("研究工具，不構成投資建議。低價權證仍可能大幅下跌或到期失去全部價值。")
