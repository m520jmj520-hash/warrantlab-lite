import streamlit as st
import pandas as pd
import data_sources_v12 as ds

st.set_page_config(page_title="WarrantLab Lite v1.7", page_icon="🎯", layout="wide")
st.title("🎯 WarrantLab Lite｜低價權證雷達")
st.caption("版本 v1.7｜一張價格顯示｜價格由低到高")

with st.sidebar:
    st.header("掃描條件")
    max_unit_price = st.number_input(
        "最高單位報價（元）", min_value=0.01, max_value=10.0,
        value=0.20, step=0.01, format="%.2f"
    )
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
            raise ValueError("資料模組回傳格式不正確")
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

# One lot = 1,000 warrant units. Keep the unit quote for filtering,
# but show the one-lot cash amount as the main price column.
for col in ["市場","權證代碼","權證名稱","標的名稱","權證類型","權證價格","價格口徑","成交量","委買價","委賣價","剩餘天數","履約價","行使比例","上市日期","到期日","有效槓桿","Delta","Theta","隱含波動率","資料時間"]:
    if col not in df.columns:
        df[col] = None

unit_price = pd.to_numeric(df["權證價格"], errors="coerce")
days = pd.to_numeric(df["剩餘天數"], errors="coerce")
df["單位報價（元）"] = unit_price
df["一張價格（元）"] = unit_price * 1000
df["委買一張（元）"] = pd.to_numeric(df["委買價"], errors="coerce") * 1000
df["委賣一張（元）"] = pd.to_numeric(df["委賣價"], errors="coerce") * 1000

mask = (
    df["市場"].isin(markets) &
    df["權證類型"].isin(types) &
    unit_price.notna() & (unit_price > 0) & (unit_price <= max_unit_price) &
    days.notna() & (days >= min_days)
)
result_df = df.loc[mask].copy()
result_df = result_df.sort_values(
    by=["一張價格（元）", "剩餘天數", "權證代碼"],
    ascending=[True, False, True],
    na_position="last"
)

a,b,c,d,e = st.columns(5)
a.metric("辨識資料", f"{len(df):,}")
b.metric("上市", f"{(df['市場']=='上市').sum():,}")
c.metric("上櫃", f"{(df['市場']=='上櫃').sum():,}")
d.metric("有官方價格", f"{unit_price.notna().sum():,}")
e.metric("符合條件", f"{len(result_df):,}")

st.subheader("低價權證清單")
st.caption("主價格為買進一張（1,000 單位）的估算金額；只使用欄名完全符合的官方收盤價。無法確認的價格會留白，不會用成交均價代替。")
display_cols = [
    "市場","權證代碼","權證名稱","標的名稱","權證類型",
    "一張價格（元）","單位報價（元）","價格口徑",
    "成交量","委買一張（元）","委賣一張（元）",
    "剩餘天數","履約價","行使比例","上市日期","到期日",
    "有效槓桿","Delta","Theta","隱含波動率","資料時間"
]
st.dataframe(result_df[display_cols], use_container_width=True, hide_index=True)
st.download_button(
    "下載排序後 CSV",
    result_df[display_cols].to_csv(index=False).encode("utf-8-sig"),
    "warrantlab_lite_one_lot_sorted.csv",
    "text/csv"
)
st.caption("一張價格＝單位報價×1,000。實際下單金額仍以券商委託畫面為準；官方收盤價不等於即時可成交價。")
st.caption("研究工具，不構成投資建議。權證仍可能大幅下跌或到期失去全部價值。")
