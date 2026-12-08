import streamlit as st
import pandas as pd
import inspect
import data_sources_v12 as ds

st.set_page_config(page_title="WarrantLab Lite v1.5", page_icon="🎯", layout="wide")
st.title("🎯 WarrantLab Lite｜低價權證雷達")
st.caption("版本 v1.5｜修正成交均價單位｜價格由低到高排序")

with st.sidebar:
    st.header("掃描條件")
    max_price = st.number_input("最高權證價格（元）", min_value=0.01, max_value=10.0, value=0.20, step=0.01, format="%.2f")
    min_days = st.number_input("最低剩餘天數", min_value=1, max_value=730, value=90, step=1)
    markets = st.multiselect("市場", ["上市", "上櫃"], default=["上市", "上櫃"])
    types = st.multiselect("權證類型", ["認購", "認售"], default=["認購", "認售"])
    refresh = st.button("重新抓取官方資料", use_container_width=True)

if refresh:
    st.cache_data.clear()
    st.rerun()

@st.cache_data(ttl=180, show_spinner=False)
def fetch_data():
    return ds.load_all_warrants()

with st.spinner("正在取得官方資料…"):
    try:
        result = fetch_data()
        if isinstance(result, tuple) and len(result) == 3:
            df, status, diagnostics = result
        elif isinstance(result, tuple) and len(result) == 2:
            df, status = result
            diagnostics = {}
        else:
            raise ValueError(f"資料模組回傳格式異常：{type(result).__name__}")
    except Exception as e:
        st.error(f"資料讀取錯誤：{type(e).__name__}: {e}")
        st.stop()

with st.expander("資料來源狀態與欄位診斷", expanded=False):
    if isinstance(status, dict):
        for k, v in status.items():
            st.write(f"**{k}：** {v}")
    if diagnostics:
        for market, info in diagnostics.items():
            st.markdown(f"**{market} 原始欄位**")
            st.write("基本資料：", ", ".join(info.get("basic_keys", [])))
            st.write("行情資料：", ", ".join(info.get("quote_keys", [])))
    st.info(ds.DATA_NOTES)

if not isinstance(df, pd.DataFrame) or df.empty:
    st.error("目前沒有取得可用權證資料。")
    st.stop()

columns = ["市場","權證代碼","權證名稱","標的名稱","權證類型","權證價格","價格口徑","成交量","委買價","委賣價","剩餘天數","履約價","行使比例","上市日期","到期日","有效槓桿","Delta","Theta","隱含波動率","資料時間"]
for col in columns:
    if col not in df.columns:
        df[col] = None

df["權證價格_排序"] = pd.to_numeric(df["權證價格"], errors="coerce")
df["剩餘天數_排序"] = pd.to_numeric(df["剩餘天數"], errors="coerce")

mask = (
    df["市場"].isin(markets) &
    df["權證類型"].isin(types) &
    df["權證價格_排序"].notna() &
    (df["權證價格_排序"] > 0) &
    (df["權證價格_排序"] <= max_price) &
    df["剩餘天數_排序"].notna() &
    (df["剩餘天數_排序"] >= min_days)
)
result_df = df.loc[mask].sort_values(
    by=["權證價格_排序", "剩餘天數_排序", "權證代碼"],
    ascending=[True, False, True],
    na_position="last"
).drop(columns=["權證價格_排序", "剩餘天數_排序"])

price_numeric = pd.to_numeric(df["權證價格"], errors="coerce")
a,b,c,d,e = st.columns(5)
a.metric("辨識資料", f"{len(df):,}")
b.metric("上市", f"{(df['市場']=='上市').sum():,}")
c.metric("上櫃", f"{(df['市場']=='上櫃').sum():,}")
d.metric("有價格資料", f"{price_numeric.notna().sum():,}")
e.metric("符合條件", f"{len(result_df):,}")

st.subheader("低價權證清單")
st.caption("已按權證價格由低到高排序；同價時剩餘天數較長者優先。價差只顯示、不作為淘汰條件。")
st.dataframe(result_df[columns], use_container_width=True, hide_index=True)
st.download_button("下載排序後 CSV", result_df.to_csv(index=False).encode("utf-8-sig"), "warrantlab_lite_sorted.csv", "text/csv")
st.caption("上市資料的成交均價不是收盤價，也不保證目前可成交；上櫃資料若有官方收盤價則使用收盤價。低價權證仍可能大幅下跌或到期失去全部價值。")
