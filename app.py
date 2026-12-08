import streamlit as st
import pandas as pd
import inspect
import data_sources_v12 as ds

st.set_page_config(page_title="WarrantLab Lite v1.4", page_icon="🎯", layout="wide")
st.title("🎯 WarrantLab Lite｜低價權證雷達")
st.caption("版本 v1.4｜回傳格式診斷與相容修正")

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

st.subheader("程式載入診斷")
st.write("實際載入模組路徑：", getattr(ds, "__file__", "未知"))
st.write("函式來源檔案：", inspect.getsourcefile(ds.load_all_warrants))

try:
    with st.spinner("正在取得官方資料…"):
        result = ds.load_all_warrants()
    if isinstance(result, tuple) and len(result) == 3:
        df, status, diagnostics = result
        st.success("資料模組回傳三項：資料、狀態、診斷。")
    elif isinstance(result, tuple) and len(result) == 2:
        df, status = result
        diagnostics = {}
        st.warning("目前實際執行的函式只回傳兩項。網站已自動相容，不會因此崩潰。")
        st.code(inspect.getsource(ds.load_all_warrants), language="python")
    else:
        st.error(f"函式回傳格式異常：{type(result).__name__}")
        st.stop()
except Exception as e:
    st.error(f"資料讀取錯誤：{type(e).__name__}: {e}")
    st.stop()

st.subheader("資料來源診斷")
with st.expander("官方 API 狀態與原始欄位", expanded=True):
    if isinstance(status, dict):
        for k, v in status.items():
            st.write(f"**{k}：** {v}")
    else:
        st.write(status)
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
        st.info("目前載入的資料函式沒有回傳診斷樣本。上方已顯示實際執行的函式原始碼。")
    st.info(getattr(ds, "DATA_NOTES", ""))

if not isinstance(df, pd.DataFrame) or df.empty:
    st.error("目前沒有取得可顯示的權證資料。")
    st.stop()

cols = ["市場","權證代碼","權證名稱","標的名稱","權證類型","權證價格","價格口徑","成交量","委買價","委賣價","剩餘天數","履約價","行使比例","上市日期","到期日","有效槓桿","Delta","Theta","隱含波動率","資料時間"]
for c in cols:
    if c not in df.columns:
        df[c] = None

price = pd.to_numeric(df["權證價格"], errors="coerce")
days = pd.to_numeric(df["剩餘天數"], errors="coerce")
mask = (
    df["市場"].isin(markets) &
    df["權證類型"].isin(types) &
    price.notna() & (price > 0) & (price <= max_price) &
    days.notna() & (days >= min_days)
)
result_df = df.loc[mask].copy()

a,b,c,d,e = st.columns(5)
a.metric("取得資料筆數", f"{len(df):,}")
b.metric("上市", f"{(df['市場']=='上市').sum():,}")
c.metric("上櫃", f"{(df['市場']=='上櫃').sum():,}")
d.metric("有價格資料", f"{price.notna().sum():,}")
e.metric("符合條件", f"{len(result_df):,}")

st.subheader("低價權證清單")
st.caption("價差僅顯示，不作為淘汰條件；缺少的資料不以估值填補。")
st.dataframe(result_df[cols], use_container_width=True, hide_index=True)
st.download_button("下載 CSV", result_df.to_csv(index=False).encode("utf-8-sig"), "warrantlab_lite_results.csv", "text/csv")
st.caption("研究工具，不構成投資建議。低價權證仍可能大幅下跌或到期失去全部價值。")
