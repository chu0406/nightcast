# 黑夜君臨 遺物種子工具（本機版）

只在自己的電腦上執行，網頁介面只開在 127.0.0.1。不碰遊戲或存檔。

## 啟動
- **Mac**：雙擊 `啟動.command`。第一次被系統擋下時，改在終端機執行一次 `bash 啟動.command`。需要 Xcode Command Line Tools。
- **Windows**：安裝 Python 3（安裝時勾選 Add to PATH），雙擊 `啟動.bat`。掃描程式已附在 `bin/solve.exe`（需支援 AVX2 的 CPU）。

## 使用順序
1. 重開遊戲，直接到收藏家看板買 10 顆新池大型原石。
2. 「輸入遺物」存成批次。
3. 「掃描」按開始。預設先試起始位置 4672，沒有再查完整範圍。
4. 「結果與路線」找目標、排路線，照步驟做並打勾。

## 兩台電腦分工
把 `user/批次/第N批.txt` 傳給另一台（用「匯入 .txt」），一台選前半、一台選後半。

## 版本控制
資料夾內已是 git repo。修改後：`git add -A && git commit -m "說明"`。

## 狀態
- 4672 只根據兩次紀錄，不保證固定。
- Windows 版目前只用 CPU；NVIDIA GPU 版尚未製作。
- 只支援收藏家看板的三詞條大型原石。
- 詞條權重資料來自 ip1259/Elden-Ring-Nightreign-Legal-Relic-Generator（v1.03.2+DLC）；原理參考 Smiunion/Omnitreign。公開發布前請先確認授權並註明出處。
