# WarrantLab Lite｜低價權證雷達

獨立新專案，不會修改原本的 WarrantLab。

## 第一版條件
- 上市＋上櫃
- 權證價格 0.01～0.20 元（可調整）
- 剩餘天數至少 90 天（可調整）
- 認購、認售皆可選
- 買賣價差只記錄，不淘汰
- 有效槓桿、Delta、Theta、隱含波動率欄位保留；來源沒有提供就留空，不製造假數據

## 本機執行
```bash
pip install -r requirements.txt
streamlit run app.py
```

## Streamlit Cloud
建立新的 GitHub repository，將本資料夾四個檔案上傳，部署時 Main file path 設為 `app.py`。

## 官方資料來源
- TWSE 上市權證基本資料：`https://openapi.twse.com.tw/v1/opendata/t187ap37_L`
- TWSE 上市權證每日成交：`https://openapi.twse.com.tw/v1/opendata/t187ap42_L`
- TPEx 上櫃權證資料：`https://www.tpex.org.tw/openapi/v1/tpex_warrant`
- TPEx 上櫃權證發行資料：`https://www.tpex.org.tw/openapi/v1/tpex_warrant_issue`
- TPEx 上櫃權證收盤行情：`https://www.tpex.org.tw/openapi/v1/tpex_warrant_daily_quts`

## 限制
第一版尚未在你的 Streamlit Cloud 環境做實際連線驗證。官方免費公開資料不保證提供盤中即時委買委賣、完整 Greeks 和隱含波動率；程式不會用推估值冒充官方數據。若官方 API 欄位名稱或格式變更，需更新 `data_sources.py`。
