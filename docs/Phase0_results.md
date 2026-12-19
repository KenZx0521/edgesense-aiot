# Phase 0 驗收紀錄

2026-12-16 在 Ubuntu 24.04.5 LTS x86-64 主機執行 `make phase0`。批次為 `20261216T084630764592171Z`，開發映像為 `edgesense-dev:9559dcb453f2ef56`。五項均通過，可進入 Phase 1。

| 項目 | 實測結果 | 本機證據檔 |
| --- | --- | --- |
| P0-01 | 24 個可用邏輯處理器、125 GiB RAM、專案磁碟剩餘 2.5 TiB。Python 3.12.3、uv 0.10.9、CMake 3.28.3、DTC 1.7.0、Ninja 1.11.1。應用環境 33 個套件相依及指定匯入通過，UCI ZIP 與 SHA-256 通過 | `run.log`、`app-requirements.txt`、`uci.json`、`uci.sha256` |
| P0-02 | Zephyr v4.5.0，提交 `41d10b59730406bbab4ca9f1fbbe9e96aafb4966`。west 1.5.0、SDK 1.0.1、Arm GCC 14.3.0、QEMU 10.0.2。韌體環境 43 個套件相依通過 | `west-frozen.yml`、`zephyr-commit.txt`、`fw-requirements.txt` |
| P0-03 | `mps2/an385` 與 `nucleo_f439zi` 均產生 32 位元 Arm EABI5 ELF。QEMU 印出 `Hello World! mps2/an385` | `qemu.log`、`stm32.log`、`elf.txt`、`console.log`、兩個建置目錄中的 `zephyr/zephyr.elf` |
| P0-04 | MQTT 收到 `ok`、SQL 回傳 `1`、Grafana 13.4.0 的資料庫健康檢查為 `true`。MQTT 與資料庫未發布主機埠，測試容器已移除 | `run.log`、`grafana.json` |
| P0-05 | Ollama 0.40.22，兩個模型的完整 digest 均相符。D1-Omni 回覆 KEEP，三個機率均合法。Qwen2.5 完成生成並回覆 OK。未發布裝置命令 | `ollama-version.json`、`model-tags.json`、`decision.json`、`comparison.json` |

原始紀錄位於本機 `artifacts/phase0/20261216T084630764592171Z/`，不隨 Git 同步。請依 [README](../README.md) 在其他電腦重跑並保留各自的批次。

## 測量範圍

- D1-Omni 首次請求耗時 0.6054 秒，端點未另提供載入耗時。Qwen2.5 首次請求耗時 1.262 秒，回報載入耗時約 1.037 秒。此處為一次合成輸入，正式評估留待 Phase 4。
- 編譯時 Zephyr 略過版本較舊的 ccache。QEMU 未連接模擬網路。此批僅驗證工具鏈與範例，未測實板或網路功能，不列入 S1 至 S7 或 H1 至 H3。

## H753ZI 複驗

2026-12-19 執行 `make test-hello`，P0-03 通過。`mps2/an385` 與 `nucleo_h753zi` 均產生 32 位元 Arm ELF，QEMU 印出 `Hello World! mps2/an385`。證據在 `artifacts/phase0/20261219T071922947279055Z/`。

## 封裝複驗

已在原機執行 `make pack`、`make restore` 與 `make test`。五個映像均載入成功，12 項測試通過。另以空白資料目錄重測 UCI 下載及雜湊。尚未在第二台實體主機驗證。

本次 `artifacts/edgesense-phase0.tar` 的 SHA-256 為 `23d828234b8316e262b0cae2b541f414169126338e118fd6633177a7a1faa74b`。重新打包後應使用同次產生的 `.sha256` 檔驗證。
