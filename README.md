# EdgeSense AIoT

開發主機以 Ubuntu 24.04 LTS、x86-64 為基準。Phase 0 在 PC 上驗證 UCI 液壓資料、Zephyr 雙目標、三個本機服務與兩個 Ollama 模型。這一階段不需要 STM32、Pi 或 GPU。

本機已完成 [Phase 0 驗收與封裝複驗](docs/Phase0_results.md)。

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
| `make data` | P0-01 主機資源、工具、套件匯入、`app-requirements.txt`、`uci.json`、`uci.sha256` |
| `make toolchain` | P0-02 版號、SDK 路徑、`zephyr-commit.txt`、`west-frozen.yml`、`fw-requirements.txt` |
| `make test-fw` | P0-02 與 P0-03，保留 `{qemu,stm32}/zephyr/zephyr.elf`、建置紀錄、`elf.txt` 與 `console.log` |
| `make services` | P0-04 MQTT、SQL 和 `grafana.json`，測完關閉本批容器並移除測試卷 |
| `make models` | P0-05 `ollama-version.json`、`model-tags.json`、`decision.json` 與 `comparison.json` |
| `make test` | 執行 Python 驗證程式的 pytest 測試 |
| `make shell` | 以目前使用者進入開發容器，儲存庫掛載於 `/work`，預設使用韌體環境 |

只有 P0-01 至 P0-03 都通過才進入 Phase 1。五項通過才完成 Phase 0。Hello World 只驗證編譯及模擬，實板燒錄、UART 和網路另行驗收。詳見[規格書 02A–02E](docs/EdgeSense_Spec_v1.2.md)與[驗收清單](docs/EdgeSense_Acceptance_v1.2.md)。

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

- 原始檔 `data/raw/uci.zip` 取自 Helwig、Pignanelli、Schütze（2015），[Condition Monitoring of Hydraulic Systems](https://doi.org/10.24432/C5CW21)，[CC BY 4.0](https://creativecommons.org/licenses/by/4.0/)。未修改原始內容。雜湊不符時先保留異常檔、查核來源，再移開舊檔重跑。通道筆數和資料品質留待 P1-01。
- MQTT 與 PostgreSQL 不發布主機埠。Grafana 僅在 `127.0.0.1:13000` 提供測試，隨機密碼不寫入 Git。此設定限容器內探測，P2-05 另設裝置帳號與主題權限。
- Ollama 僅在 `127.0.0.1:11434` 提供測試。容器結束後保留 `edgesense-p0-models` 卷。兩個模型都比對完整 digest，若上游標籤變動，須核實後更新 `scripts/check_models.py`。記錄第一次請求耗時及介面有提供的載入時間。合成輸入不會觸發 MQTT。
