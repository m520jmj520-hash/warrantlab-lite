# WarrantLab Lite v1.1

獨立專案，不修改原 WarrantLab。

- 上市＋上櫃權證基本資料。
- 價格篩選 0.01～0.20 元，可調整。
- 剩餘天數至少 90 天，可調整。
- 認購／認售皆可選。
- 買賣價差只顯示，不作為淘汰條件。
- 上市每日成交資料沒有收盤價，若能取得成交金額與成交張數，僅計算成交均價並標示「非收盤」。
- 上櫃使用官方權證日收盤行情 Close 欄位（需依 API 實際欄位映射）。
- Greeks／IV／委買委賣缺資料時留空。

部署：上傳 app.py、data_sources.py、requirements.txt、README.md，Streamlit Main file path 設 app.py。

注意：此版本已做欄位對應修正與語法檢查，但仍需在 Streamlit Cloud 實際驗證官方 API 欄位內容。成交均價不能當作可成交報價。
