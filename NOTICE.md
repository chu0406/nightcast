# Nightcast：出處與聲明

## 授權
Nightcast（以下稱本專案）以 GNU General Public License v3.0 釋出，全文見 `LICENSE`。
Copyright (C) 2026 本專案作者

## 使用到的資料與程式
| 內容 | 來源 | 授權 |
|---|---|---|
| 詞條名稱、權重與互斥群組（`core/data.h`、`core/deep_data.h`、`data/詞條清單.txt`、`data/深夜詞條.txt`） | [ip1259/elden-ring-nightreign-legal-relic-generator](https://github.com/ip1259/elden-ring-nightreign-legal-relic-generator)，經整理轉換格式 | GPL-3.0 |
| QR code 產生器（`data/qrcode.js`） | [qrcode-generator](http://www.d-project.com/)，Copyright (c) 2009 Kazuhiko Arase | MIT |
| 網頁版照片辨識的模型（`docs/ocr/det.bin`、`rec.bin`、`chars.txt`，gzip 壓縮，內容未修改） | [PaddleOCR](https://github.com/PaddlePaddle/PaddleOCR) PP-OCRv3，ONNX 版取自 [RapidOCR](https://github.com/RapidAI/RapidOCR)（rapidocr-onnxruntime 1.2.3） | Apache-2.0 |
| 網頁版的模型執行程式（`docs/ocr/ort.mjs`、`ort.bin`，後者為 gzip 壓縮的 wasm） | [ONNX Runtime Web](https://github.com/microsoft/onnxruntime) 1.31.1，Copyright (c) Microsoft Corporation | MIT |
| 網頁版「用手機拍」的裝置連線（`docs/p2p/trystero.mjs`，用 esbuild 打包，內容未修改） | [trystero](https://github.com/dmotz/trystero) 0.27.1，Copyright (c) Dan Motzenbecker；內含 [@noble/secp256k1](https://github.com/paulmillr/noble-secp256k1)，Copyright (c) Paul Miller | MIT |
| 深夜原石的抽獎結構與機率（數值參考，未使用其程式碼） | [tijmen/nightreign-relic-optimizer](https://github.com/tijmen/nightreign-relic-optimizer)、[dremary/Night-vassal](https://github.com/dremary/Night-vassal)；抽取順序為本專案在 PS5 上實測 | — |
| 亂數演算法 | SFMT19937（Mutsuo Saito、Makoto Matsumoto），本專案自行實作 | — |

## 致謝
「知道亂數種子與位置，就能規劃遺物路線」的想法，受 Smillick 的 [Omnitreign](https://github.com/Smiunion/Omnitreign) 啟發。本專案改用玩家手動輸入的遺物反推種子，不讀網路封包。
本專案的程式為自行撰寫，未包含 Omnitreign 的程式碼，也與其作者無隸屬關係。
發布前已與 Smillick 聯繫，並取得他的同意。感謝他的分享！

## 免責聲明
- 本專案是玩家自製的非官方工具，與 FromSoftware、Bandai Namco、Sony 皆無關聯，也未獲其認可或贊助。
- 遊戲名稱、商標、詞條文字與遊戲資料的權利屬於各自的權利人。
- 本工具不修改、不讀取遊戲程式或存檔。是否符合遊戲與平台的使用條款，請使用者自行判斷。
- 本軟體按現狀提供，不附帶任何擔保；預測可能因遊戲更新或操作失誤而失準，消耗的遊戲資源由使用者自行承擔。
