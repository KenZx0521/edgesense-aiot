# EdgeSense AIoT

開發主機以 Ubuntu 24.04 LTS、x86-64 為基準。Phase 0 在 PC 上驗證 UCI 液壓資料、Zephyr 雙目標、三個本機服務與兩個 Ollama 模型。這一階段不需要 STM32、Pi 或 GPU。

本機已完成 [Phase 0 驗收與封裝複驗](docs/Phase0_results.md)、[Phase 1 無板驗收](docs/Phase1_results.md)及 [P2-01、P2-02 特徵驗收](docs/Phase2_results.md)。STM32 實板首幀 P1-10 仍待驗。

## 第一次使用

準備 Bash、GNU Make、curl、jq、OpenSSL、Git、Docker Engine（含 BuildKit）與支援 `up --wait` 的 Docker Compose。確認目前帳號可執行 `docker version` 和 `docker compose version`。建議至少 4 核心、16 GB RAM、60 GB 可用空間，並檢查 Docker 儲存區的剩餘容量。請先空出本機 13000 與 11434 埠。

```bash
# 在儲存庫根目錄執行
make phase0
```

第一次會下載 SDK、建立開發映像並執行 P0-01 至 P0-05。重新執行會沿用相符的映像、資料與模型快取。只要有一項失敗，指令即以非零狀態結束。每次執行都會印出 `artifacts/phase0/<UTC 批次>/`，可從 `run.log` 及下表核對證據。執行時請避免同時開啟另一批相同的服務。

| 指令 | 用途與證據 |
| --- | --- |
| `make setup` | 建置或選用開發映像，包含兩個 uv 環境、Zephyr、GNU Arm 與 SDK 的 QEMU |
| `make data` | P0-01 及 Phase 1 資料檢核與測資，輸出至 `artifacts/phase1/<UTC 批次>/` |
| `make toolchain` | P0-02 版號、SDK 路徑、`zephyr-commit.txt`、`west-frozen.yml`、`fw-requirements.txt` |
| `make test-hello` | P0-02 與 P0-03，保留兩份 Hello World ELF、建置紀錄、`elf.txt` 與 `console.log` |
| `make services` | P0-04 MQTT、SQL 和 `grafana.json`，測完關閉本批容器並移除測試卷 |
| `make models` | P0-05 `ollama-version.json`、`model-tags.json`、`decision.json` 與 `comparison.json` |
| `make test` | 執行 Python 驗證程式的 pytest 測試 |
| `make shell` | 以目前使用者進入開發容器，儲存庫掛載於 `/work`，預設使用韌體環境 |

只有 P0-01 至 P0-03 都通過才進入 Phase 1。五項通過才完成 Phase 0。Hello World 只驗證編譯及模擬，實板燒錄、UART 和網路另行驗收。詳見[規格書 02A–02E](docs/EdgeSense_Spec_v1.2.md)與[驗收清單](docs/EdgeSense_Acceptance_v1.2.md)。

## Phase 1 韌體與模擬

完成 P0-01 至 P0-03 後，在根目錄執行 `make phase1`。這會檢查資料、執行 pytest、乾淨建置兩個 Arm 目標，並跑 QEMU Ztest。不需開啟 MQTT 或 Ollama。每批證據位於指令印出的 `artifacts/phase1/<UTC 批次>/`。若要一併驗收 S2，可直接執行 `make test-fw`，詳見下方 Phase 2。

| 檔案 | 如何核對 |
| --- | --- |
| `uci.json`、`audit.json`、`labels.csv` | 來源與授權、各檔雜湊、列寬、列數、異常、首中末列及第 3 欄標籤。第 5 欄僅供分層。 |
| `slices.csv`、`replay.bin` | 原始列 1、2 共 120 幀的六通道筆數、秒序與 CRC。保留這組未注入故障的輸出供 P6-12 比對。 |
| `golden.bin`、`bad_crc.bin` | 合成向量，與 [tests/vectors](tests/vectors/) 逐位元組比對。 |
| `{gap,duplicate,second,crc}.{bin,json}` | 四個獨立故障串流及案例卡，均接上正常第 2 週期。 |
| `version.txt`、`sources.sha256`、`west-frozen.yml`、`{qemu,stm32}.log` | 共用韌體版本、原始碼、依賴與雙目標建置紀錄。 |
| `console.log`、`golden.csv`、`segments.csv`、`recovery.csv` | Arm 測試原始輸出、312 值比對、三種分段與四案解析率、拒收率及恢復位置。 |

### P1-10 實板收件

將 NUCLEO-F439ZI 的 ST-LINK CN1 接到主機。用 ST-LINK 將該批 `stm32/zephyr/zephyr.hex` 燒錄到板上，確認 USB VCP 路徑並關閉占用該埠的終端機。以下指令只開啟指定的串列埠，不會燒錄。

```bash
ls -l /dev/serial/by-id/
export BATCH=artifacts/phase1/20261216T091821980393366Z  # 換成 make phase1 印出的相對路徑
export PORT=/dev/ttyACM0                                # 換成實際 ST-LINK VCP
make board
```

USART3 使用 115200、8N1。VCP 僅傳二進位，板端以中斷和 4 KiB 環形緩衝收件。每個首次接受的有效幀會回傳 `ER`、16 字元韌體版本、由解析結果重建的 UART v1 幀。這個 1,286 B 的診斷回覆只用於 Phase 1，送入的 UART v1 仍為 1,268 B。主機逐項比對 `qemu_receipt.bin`，保留 `$BATCH/board/<UTC 時間>/` 下的 `device.json`、`received.bin` 和 `comparison.csv`。連續重測同一合成幀前先按板上 RESET，以免被去重。

實板收件成功後，可用 `make replay RUN_ID=3 START=1 CYCLES=2` 按原速重播 UCI。每秒送一幀並檢查回覆，保留 `artifacts/replays/3/` 下的重播資料和 `timing.csv`。1、2 留給固定測資，每次實際重播需指定新的 u32 編號。主機會拒絕已存在的批次目錄。

## Phase 2 無板特徵驗收

執行 `make phase2` 或 `make test-fw`。兩者都會重跑 Phase 1 無板測試，再比對 P2-01、P2-02 的 30 個完整週期。證據存於 `artifacts/phase2/<UTC 批次>/`。實板收件、原速長測、資源量測和 MQTT 另行驗收。

固定取 UCI 原始第 1–30 列，沿用測資批次 2。Python 從每列的 float32 原值以 NumPy float64 計算參考值。韌體對通過檢核及去重的每筆取樣更新 Welford 統計量，保留每秒六通道平均。每個週期收齊 60 個唯一秒序即輸出一次 24 個 float32。缺幀時只記錄診斷資訊。

通道順序固定為 PS1、PS2、EPS1、FS1、TS1、VS1，每通道依序為平均、母體標準差（`ddof=0`）、最小、最大。每項皆須符合 `abs(QEMU - 參考值) <= 0.0001 × max(1, abs(參考值))`。

| 檔案 | 如何核對 |
| --- | --- |
| `features_schema.json`、`features_reference.csv` | 週期清單、欄位順序、常數檢查及 30 × 24 個參考值。首欄 `cycle_id` 僅供對帳。 |
| `features.bin`、`fixtures.sha256`、`features.sha256` | 1,800 幀 UART v1、各測資及 Python 程式與參考值的雜湊。原有 `replay.bin` 仍為 120 幀。 |
| `console.log`、`features_diff.csv`、`features_summary.json` | QEMU 原始輸出、720 項誤差與上限、最大誤差位置、分段及故障重播與正常結果相同的週期。 |

## 帶到另一台電腦

可直接在新電腦取得同版儲存庫，執行 `make phase0`。若要沿用本機已建好的環境，先在原電腦執行下列指令。

```bash
make pack
```

將 `artifacts/edgesense-phase0.tar` 和 `artifacts/edgesense-phase0.tar.sha256` 複製到新電腦同版儲存庫的 `artifacts/`，然後執行下列指令。

```bash
make restore
make phase0
```

封裝檔含開發、Mosquitto、PostgreSQL、Grafana 和 Ollama 五個 Linux amd64 映像。還原時先驗證 SHA-256，再載入映像。程式碼由 Git 管理。依規格第 18 節，原始資料與模型權重獨立下載，第一次仍需連網。封裝不含主機 Docker、測試密碼、容器資料卷或本機虛擬環境。只從信任的來源載入。Arm64 的 Pi 部署留待 Phase 6。

開發映像標籤取自 Dockerfile、建置內容篩選、Python 與韌體鎖檔等輸入。重建會取得 Ubuntu 套件庫當時提供的更新版本。需要相同系統套件時請使用原機封裝檔。修改依賴後重新 `make phase0` 並重新打包。

## Python 與韌體

- 應用程式使用 Python 3.12，`pyproject.toml` 和 `uv.lock` 由 uv 管理。容器內使用 `source /opt/app/.venv/bin/activate`。在主機直接開發時可另行安裝 uv，執行 `uv sync --locked` 與 `uv run --locked python -m pytest`。新增相依用 `uv add`。
- 韌體環境位於 `/opt/fw`，以 `uv pip sync --require-hashes` 安裝 `firmware/requirements.lock`。鎖檔來源為 Zephyr v4.5.0 的 `scripts/requirements-base.txt`，範圍限建置所需。升級時可在 `make shell` 中執行 `uv pip compile "$ZEPHYR_BASE/scripts/requirements-base.txt" --generate-hashes --python-version 3.12 -o firmware/requirements.lock`。
- `firmware/west.yml` 只匯入 CMSIS、CMSIS 6 和 STM32 HAL。透過 `ZEPHYR_BASE` 與 `ZEPHYR_SDK_INSTALL_DIR` 指定映像內路徑。新增目標或功能時一併檢查 west 模組與 Python 依賴。

## 資料與服務邊界

- 原始檔 `data/raw/uci.zip` 取自 Helwig、Pignanelli、Schütze（2015），[Condition Monitoring of Hydraulic Systems](https://doi.org/10.24432/C5CW21)，[CC BY 4.0](https://creativecommons.org/licenses/by/4.0/)。保留原始檔，另取 PS1、PS2、EPS1、FS1、TS1、VS1 按秒切片並轉成小端序 float32。雜湊不符時先保留異常檔、查核來源，再移開舊檔重跑。
- MQTT 與 PostgreSQL 不發布主機埠。Grafana 僅在 `127.0.0.1:13000` 提供測試，隨機密碼不寫入 Git。此設定限容器內探測，P2-05 另設裝置帳號與主題權限。
- Ollama 僅在 `127.0.0.1:11434` 提供測試。容器結束後保留 `edgesense-p0-models` 卷。兩個模型都比對完整 digest，若上游標籤變動，須核實後更新 `scripts/check_models.py`。記錄第一次請求耗時及介面有提供的載入時間。合成輸入不會觸發 MQTT。
