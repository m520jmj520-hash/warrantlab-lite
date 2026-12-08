import streamlit as st
import pandas as pd
from data_sources import load_all_warrants, DATA_NOTES

st.set_page_config(page_title="WarrantLab Lite", page_icon="🎯", layout="wide")
st.title("🎯 WarrantLab Lite｜低價權證雷達")
st.caption("獨立新專案｜上市＋上櫃低價權證掃描器")

with st.sidebar:
    st.header("掃描條件")
    max_price = st.number_input("最高權證價格（元）", 0.01, 10.0, 0.20, 0.01, format="%.2f")
    min_days = st.number_input("最低剩餘天數", 1, 730, 90)
    markets = st.multiselect("市場", ["上市", "上櫃"], ["上市", "上櫃"])
    types = st.multiselect("權證類型", ["認購", "認售"], ["認購", "認售"])
    refresh = st.button("重新抓取官方資料", use_container_width=True)

@st.cache_data(ttl=300, show_spinner=False)
def fetch():
    return load_all_warrants()

if refresh:
    st.cache_data.clear()
    st.rerun()

with st.spinner("正在取得官方權證資料…"):
    try:
        df, status = fetch()
    except Exception as e:
        df, status = pd.DataFrame(), {"系統": str(e)}

with st.expander("資料來源狀態與限制", expanded=False):
    for k, v in status.items():
        st.write(f"**{k}：** {v}")
    st.info(DATA_NOTES)

if df.empty:
    st.error("目前沒有取得可用資料。請稍後重試；不會使用假資料填補。")
    st.stop()

for col in ["市場","權證代碼","權證名稱","標的名稱","權證類型","權證價格","價格口徑","成交量","委買價","委賣價","剩餘天數","履約價","行使比例","上市日期","到期日","有效槓桿","Delta","Theta","隱含波動率","資料時間"]:
    if col not in df:
        df[col] = None

valid = df[df["權證代碼"].astype(str).str.match(r"^[0-9A-Za-z]{5,7}$", na=False)].copy()
result = valid[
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
e.metric("符合條件", f"{len(result):,}")

st.subheader("低價權證清單")
st.caption("買賣價差只顯示、不作為淘汰條件。上市資料若僅能取得成交金額與成交張數，價格會標示為成交均價，不冒充收盤價。")
cols = ["市場","權證代碼","權證名稱","標的名稱","權證類型","權證價格","價格口徑","成交量","委買價","委賣價","剩餘天數","履約價","行使比例","上市日期","到期日","有效槓桿","Delta","Theta","隱含波動率","資料時間"]
st.dataframe(result[cols], use_container_width=True, hide_index=True)
st.download_button("下載 CSV", result.to_csv(index=False).encode("utf-8-sig"), "warrantlab_lite_results.csv", "text/csv")

st.subheader("資料完整度")
st.write(f"有效權證辨識：{len(valid):,} 檔；有價格資料：{valid['權證價格'].notna().sum():,} 檔；缺價格：{valid['權證價格'].isna().sum():,} 檔。")
st.caption("研究工具，不構成投資建議。低價權證仍可能大幅下跌或到期失去全部價值。")
