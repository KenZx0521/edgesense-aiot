# EdgeSense AIoT

開發主機以 Ubuntu 24.04 LTS、x86-64 為基準。Phase 0 在 PC 上驗證 UCI 液壓資料、Zephyr 雙目標、三個本機服務與兩個 Ollama 模型。這一階段不需要 STM32、Pi 或 GPU。

本機已完成 [Phase 0 驗收與封裝複驗](docs/Phase0_results.md)、[Phase 1 模擬與實板首幀驗收](docs/Phase1_results.md)及 [P2-01 至 P2-10](docs/Phase2_results.md)。[P2-10 十輪實板命令驗收](docs/Phase2_results.md#p2-10-十輪實板命令驗收)全數通過。[Phase 3 的 10 項驗收與 S4](docs/Phase3_results.md)及 [P4-01 至 P4-05](docs/Phase4_results.md)均已通過。[P4-06 至 P4-10、S5 與 S6](#p4-w08) 已通過。實驗 A 保留集 Macro-F1 為 0.9931，B 依首輪 55/60 和禁止情境零誤放，選用 System One。C 完成九輪原速量測，動態組比固定 1 秒少傳 61.99%。未啟用實板自動命令。

[Phase 5A 觸控面板計畫](#hmi)已排在 W10 之後。採購前先看[購買清單與預算](docs/EdgeSense_Acceptance_v1.2.md#hmi-bom)。接線時請使用 [NUCLEO-H753ZI 與 MSP4021 接線手冊](docs/NUCLEO-H753ZI_MSP4021_Wiring.md)（[可勾選 PDF](docs/NUCLEO-H753ZI_MSP4021_Wiring.pdf)）。

## 第一次使用

### 1. 安裝 Ubuntu 24.04 主機套件

請先在執行 `make` 的主機上安裝下列工具。P0-04 和 P0-05 會直接在主機呼叫 `curl` 和 `jq` 檢查 Grafana 與 Ollama 的回應。`make restore` 也會用到主機的 `jq`。

```bash
sudo apt-get update
sudo apt-get install -y bash ca-certificates coreutils curl git iproute2 jq make openssl procps
```

`procps` 提供 `free`，`coreutils` 提供 `sha256sum` 和 `nproc`，`iproute2` 提供下方檢查連接埠用的 `ss`。Python、uv、Zephyr SDK、QEMU 及 Ollama 都在容器內執行，主機無需另外安裝。

### 2. 準備 Docker

若已有 Docker Engine、BuildKit、Buildx 和 Compose 外掛，可直接進行第 3 步。下列指令使用 Ubuntu 的 Universe 套件庫，若找不到套件，請確認已啟用 Universe。若已使用 [Docker 官方套件庫](https://docs.docker.com/engine/install/ubuntu/)，請沿用該來源，避免混裝。

```bash
sudo apt-get install -y docker.io docker-buildx docker-compose-v2
sudo systemctl start docker
```

### 3. 執行前檢查

進入儲存庫根目錄，用之後要跑 `make` 的帳號執行下列指令，不加 `sudo`。建議至少 4 核心、16 GB RAM、60 GB 可用空間。若 Docker 儲存區在其他分割區，也請確認該處容量。首次執行需連網下載 SDK、套件、容器映像、UCI 資料與模型。

```bash
for tool in bash make git curl jq openssl sha256sum nproc free ss docker; do
    command -v "$tool" >/dev/null || echo "找不到 $tool"
done
uname -m
nproc
free -h
df -h . /var
docker version
docker buildx version
docker compose version
docker compose up --help | grep -- --wait
ss -H -lnt '( sport = :13000 or sport = :11434 )'
```

- 主機應為 `x86_64`，若看到「找不到」訊息，先補裝對應工具或檢查 `PATH`。
- `docker version` 應同時顯示 Client 和 Server，`docker buildx version` 應列出版號，[Compose](https://docs.docker.com/reference/cli/docker/compose/up/) 應支援 `--wait` 和 `--wait-timeout`。
- `ss` 應無輸出。若有服務占用 Grafana 的 `13000` 或 Ollama 的 `11434`，先空出對應連接埠。

若 Docker 已啟動但出現 `permission denied`，請參閱 [Docker 權限設定](https://docs.docker.com/engine/install/linux-postinstall/)。加入 `docker` 群組會授予等同 root 的權限。確認可授予該帳號此權限後，執行 `sudo usermod -aG docker "$USER"`，登出再登入並重做檢查。

### 4. 執行 Phase 0

```bash
make phase0
```

建置或選用開發映像後，會印出 `artifacts/phase0/<UTC 批次>/`，依序執行 P0-01 至 P0-05。五項都印出 `PASS` 即完成驗收。任一項失敗時指令會以非零狀態結束，可查看該目錄的 `run.log`。若在 `setup` 階段就中止，請查看終端機輸出。重跑會沿用相符的映像、資料與模型快取，請避免同時執行多批。

### 排查 `Error 127`

`Error 127` 通常表示執行腳本的環境找不到某個指令。往上找 `command not found`，確認該工具已安裝且在 `PATH` 中。若在 `MQTT ok`、`SQL 1` 後看到 `scripts/services.sh: line 30: jq: command not found`，在主機補裝 `jq`，先單獨驗證服務，再重跑完整流程。

```bash
sudo apt-get update
sudo apt-get install -y jq
jq --version
make services && make phase0
```

Grafana 啟動期間可能短暫出現 `curl: (56) Recv failure`。若隨後執行到 `jq`，表示 `curl` 已重試成功，無需重建映像。

### 常用指令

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

將 NUCLEO-H753ZI 的 ST-LINK CN1 接到主機。用 ST-LINK 將該批 `stm32/zephyr/zephyr.hex` 燒錄到板上，確認 USB VCP 路徑並關閉占用該埠的終端機。以下指令只開啟指定的串列埠，不會燒錄。

```bash
ls -l /dev/serial/by-id/
export BATCH=artifacts/phase2/20261219T071922953829645Z  # 使用同次 make phase1 或 make phase2 的路徑
export PORT=/dev/ttyACM0                                # 換成實際 ST-LINK VCP
make board
```

若 ST-LINK 由 Windows 管理，請在專案根目錄的 PowerShell 使用已安裝 pySerial 的 Python 3.12 以上版本。將批次路徑和 COM 埠換成本機實際值，重測前按 RESET。

```powershell
python -m replay.board artifacts/phase2/20261219T071922953829645Z COM7
```

USART3（PD8 TX、PD9 RX）使用 115200、8N1。VCP 僅傳二進位，板端以中斷和 4 KiB 環形緩衝收件。每個首次接受的有效幀會回傳 `ER`、16 字元韌體版本、由解析結果重建的 UART v1 幀。基本收據為 1,286 B，送入的 UART v1 仍為 1,268 B。主機逐項比對 `qemu_receipt.bin`，保留 `$BATCH/board/<UTC 時間>/` 下的 `device.json`、`received.bin` 和 `comparison.csv`。連續重測同一合成幀前先按板上 RESET，以免被去重。

實板收件成功後，可用 `make replay RUN_ID=4 START=1 CYCLES=2` 按原速重播 UCI。每秒送一幀並檢查回覆，保留 `artifacts/replays/4/` 下的重播資料和 `timing.csv`。1、2 留給固定測資，每次實際重播需指定新的 u32 編號。主機會拒絕已存在的批次目錄。

## Phase 2 無板特徵驗收

執行 `make phase2` 或 `make test-fw`。兩者都會重跑 Phase 1 無板測試，比對 P2-01、P2-02 的 30 個完整週期，並驗證 P2-06 至 P2-09 的命令政策、去重、復原與未確認追蹤。證據存於 `artifacts/phase2/<UTC 批次>/`。實板收件、原速長測、資源量測和 MQTT 另行驗收。

固定取 UCI 原始第 1–30 列，沿用測資批次 2。Python 從每列的 float32 原值以 NumPy float64 計算參考值。韌體對通過檢核及去重的每筆取樣更新 Welford 統計量，保留每秒六通道平均。每個週期收齊 60 個唯一秒序即輸出一次 24 個 float32。缺幀時只記錄診斷資訊。

通道順序固定為 PS1、PS2、EPS1、FS1、TS1、VS1，每通道依序為平均、母體標準差（`ddof=0`）、最小、最大。每項皆須符合 `abs(QEMU - 參考值) <= 0.0001 × max(1, abs(參考值))`。

| 檔案 | 如何核對 |
| --- | --- |
| `features_schema.json`、`features_reference.csv` | 週期清單、欄位順序、常數檢查及 30 × 24 個參考值。首欄 `cycle_id` 僅供對帳。 |
| `features.bin`、`fixtures.sha256`、`features.sha256` | 1,800 幀 UART v1、各測資及 Python 程式與參考值的雜湊。原有 `replay.bin` 仍為 120 幀。 |
| `console.log`、`features_diff.csv`、`features_summary.json` | QEMU 原始輸出、720 項誤差與上限、最大誤差位置、分段及故障重播與正常結果相同的週期。 |

## P2-03、P2-04 實板原速重播與資源量測

先執行 `make phase2`，以 ST-LINK 燒錄同批 H753ZI 的 `stm32/zephyr/zephyr.hex` 並重設。關閉其他串列終端，測試期間保持主機清醒、板卡供電，預留 30 分鐘。以下兩種方式擇一，批次路徑換成此次建置輸出，編號換成未使用的 u32。

Linux 主機可直接存取 ST-LINK VCP 時使用以下指令。

```bash
make h1 BATCH=artifacts/phase2/20261219T073005418625472Z PORT=/dev/ttyACM0 RUN_ID=5
```

Windows 管理 COM7 時，在專案根目錄以安裝 pySerial 的 Python 執行。這條路徑沿用已產生的 S2 資料，不需在 Windows 安裝 NumPy。

```powershell
python -m replay.board artifacts/phase2/20261219T073005418625472Z COM7 --run-id 5 --h1
```

主機保留 `features.bin` 的 30 個來源週期及負載，僅更新 run_id 與 CRC。每秒依起始單調時間加幀序排程。實際重播（run_id ≥ 3）在基本收據後附加 288 B 診斷資料，包含 11 個小端 u32 計數與狀態欄位、6 個執行緒槽位、24 個 float32 及診斷 CRC32。只有完整週期的特徵有效。使用舊版韌體無法取得量測資料。

完整收件後自動核對。原始證據留在 `artifacts/replays/<run_id>/`，可離線重算，不必重送或連接板卡。

```bash
python3 -m replay.h1 artifacts/phase2/20261219T073005418625472Z artifacts/replays/3
```

| 本機檔案 | 內容 |
| --- | --- |
| `device.json`、`replay.bin`、`received.bin`、`timing.csv` | 板卡、送收原始位元組及主機排程、送出、收齊時間 |
| `frames.csv`、`cycles.csv` | 板端計時、堆疊餘量、每週期收件數、累計重啟及溢位 |
| `features_diff.csv`、`resources.json` | 720 項 S2 比對、幀率、分位數、各記憶體區段、堆疊和佇列峰值 |

## P2-05 實板 MQTT 回報

[實測網路架構圖（SVG）](docs/pictures/EdgeSense_P2-05_Network.svg) · [高解析度 PNG](docs/pictures/EdgeSense_P2-05_Network.png) · [驗收紀錄](docs/Phase2_results.md#p2-05-實板-mqtt-回報)

在可信的隔離測試區網使用。確認 CN14 接妥、JP6 與 SB72 為 ON，路由器提供 DHCP。PC 使用固定的私人 IPv4，範例位址請換成當次測試值。MQTT 3.1.1 使用明文帳密，勿設定路由器轉送或對外公開。若主機防火牆阻擋入站，只為板端 IP 至這台 PC 的 TCP 1883 暫時放行，測完移除。

1. 執行 `make phase2` 取得 S2 批次，再依下列指令建置獨立的 MQTT 版韌體及測試 Broker 權限。每次建置都產生新帳密。將 `BATCH` 設為此次 `Evidence` 印出的專案相對路徑。整個目錄含密碼、標頭與可讀出密碼的映像，請保留在本機，勿提交或分享。
2. 燒錄 `$BATCH/stm32/zephyr/zephyr.hex` 並重設。此版本使用 DHCP，實際重播的 ER 收據後接 6 bytes（連線旗標、MQTT 旗標、網路序 IPv4）。P2-03、P2-04 的 288 B 量測請使用 `make phase2` 的韌體。
3. 在第一個終端機啟動 `mqtt-board`，等到顯示即時 `status` 後，在另一個終端機開始串列重播。收件端最多等待 300 秒，收到同批兩個週期後關閉並移除 Broker。保留終端輸出的收件目錄。

```bash
make mqtt-build BROKER_IP=192.168.1.76
export BATCH=artifacts/mqtt/20261219T082435865935972Z
make mqtt-test
make mqtt-board
```

在能開啟 VCP 且已安裝 pySerial 的主機上執行下列指令。依序代入 MQTT 建置目錄、S2 批次、串列埠與未用過的 run_id（至少 3）。Windows 可直接使用 COM7，Linux 依實際情況替換為 `/dev/ttyACM0`。

```powershell
python -m replay.mqtt_board artifacts/mqtt/20261219T082435865935972Z artifacts/phase2/20261219T073311056134163Z COM7 5
```

送出前兩個 UCI 週期，維持每秒一幀的原始時槽，跳過第 1 週期秒序 24。缺幀週期在下一週期或下一批次首幀抵達時結算，完整週期收齊 60 幀即結算。若最後一個週期不完整，需再送下一週期的首幀才會得到缺口清單。

收件目錄下的 `access.jsonl` 記錄權限測試，`broker.log` 留存拒絕與 QoS 紀錄，`messages.jsonl` 留存 UTC 接收時間與三類訊息。用下列指令離線核對 UART 原始收據、六通道均值、板端間隔、缺口與 24 項特徵。請替換為實際收件路徑、S2 批次及重播目錄。

```bash
python3 -m replay.verify_mqtt "$BATCH/mqtt-board-20261219T082947865435974Z" artifacts/phase2/20261219T073311056134163Z artifacts/replays/5
```

`make mqtt-test` 僅在 Docker 網路驗證合法收發與 ACL。裝置帳號僅可發布自己的 `telemetry`、`cycle`、`status`、`ack`，只可訂閱自己的 `cmd`。觀測帳號 `observer` 只能讀四類回報，測試帳號 `controller` 只能發布給這塊板子的 `cmd`。MQTT 3.1.1 的 PUBACK 沒有拒絕原因碼，故同時檢查 Broker 的拒絕日誌，並以 MQTT 5 客戶端對同一權限再測一次。`make mqtt-board` 沿用 P2-05 流程，不下發命令。

## P2-06、P2-07 無板命令驗收

執行 `make phase2`。QEMU 使用與 STM32 共用的 [C 命令狀態機](firmware/src/commands.c)，以指定的板端毫秒值測試期限，不需接板或啟動 Broker。已有本批 `console.log` 時可單獨重建兩份 CSV 及 P2-09 的追蹤紀錄。

```bash
python3 -m replay.verify_commands artifacts/phase2/20261219T113841484123683Z
```

命令格式依規格第 11 節。七個欄位各出現一次，順序不限。韌體接受長度 1 至 64 的可見 ASCII `cmd_id`，不含空白、雙引號或反斜線。數值欄位使用無號 32 位整數。格式錯誤不套用，也不產生 ACK。

```json
{"cmd_id":"c104","run_id":7,"cycle_id":412,"action":"BOOST","interval_ms":1000,"duration_s":30,"ttl_ms":10000}
```

新命令只接受上述動作與固定參數。以本批最新完整週期收齊 60 幀的裝置單調時間為起點，0 至 10,000 ms 皆可套用。同批 UCI 週期依原始列號遞增，缺幀或重複結算不會更新起點。換批次的第一個有效幀會清除舊狀態。

每個週期最多套用一次。韌體在 RAM 保存最近套用的 ID、週期、原始 ACK 與復原時刻。最新完整週期的相同命令即使在期限或倒數結束後重送，也只回傳原始 ACK。改參數、同週期換 ID 或跨週期沿用上次 ID 都會被拒絕。發送端負責確保 ID 全域唯一。

| 證據 | 如何核對 |
| --- | --- |
| `policy.bin`、`command_policy.csv` | 各案獨立開始，逐列比對輸入、有效批次、最新完整週期、預期與實際決策、間隔及 ACK。 |
| `timeline.bin`、`command_timeline.csv` | 全程共用同一狀態，核對命令 ID、原回覆、復原時刻和剩餘毫秒。重送的 ACK 保留首次套用時的間隔，當下目標間隔看 `report_interval_ms`。 |

原始輸出見 `console.log` 的 `COMMAND` 行。[無板結果](docs/Phase2_results.md#p2-06-命令有效範圍)涵蓋狀態機。

## P2-08 實板限時升頻與自動復原

先依 [P2-05](#p2-05-實板-mqtt-回報) 準備可信區網、S2 測資及 MQTT 建置。使用本版 `make mqtt-build` 產生的三組帳密，燒錄同批 HEX 並重設。板端連線後訂閱 `edgesense/v1/h753zi/cmd`，收到 QoS 1 訂閱確認才將收據中的 MQTT 旗標設為 1。測試 Broker 禁止 retain。

1. 在第一個終端機執行以下指令。將 `BATCH` 換成燒錄批次，兩端使用相同且未用過的 `RUN_ID`（至少 3）。等到看到即時 `status`。

   ```bash
   export BATCH=artifacts/mqtt/20261219T115558506862517Z
   make mqtt-test
   make mqtt-boost RUN_ID=12
   ```

2. 在可開啟 VCP 的主機上執行以下指令，依序代入 MQTT 批次、S2 批次、串列埠及編號。`--boost` 會原速送出兩個完整週期，共 120 幀。觀察板上綠燈 LD1。第二個週期結束後，腳本會移除 Broker，另請移除自行新增的防火牆規則。

   ```powershell
   python -m replay.mqtt_board artifacts/mqtt/20261219T115558506862517Z artifacts/phase2/20261219T113841484123683Z COM7 12 --boost
   ```

3. 用第一個終端機印出的收件目錄、同一份 S2 測資及對應的重播目錄離線複驗。以下範例重算[已通過的批次 7](docs/Phase2_results.md#p2-08-實板限時升頻與自動復原)。

   ```bash
   python3 -m replay.verify_boost "$BATCH/mqtt-boost-20261219T115721766978358Z" artifacts/phase2/20261219T113841484123683Z artifacts/replays/7
   ```

`mqtt-boost` 在指定批次第 1 週期的即時完整結果抵達後送出一筆人工測試命令。發令端收到 MQTT PUBACK 就斷線，唯讀端繼續收件。板子確認 LD1（PB0）亮起才回覆 `applied`，到期自行切回 5 秒，確認熄燈後回覆 `restored`。兩則 ACK 保留同一個 `cmd_id`。韌體以本機單調時鐘檢查期限，沒有新 UART 幀或 MQTT 斷線時仍會復原。

`command.json` 留存命令和送出時間，`messages.jsonl` 保存原始回報與 UTC 收件時間。離線核對產生 `boost_timeline.csv` 及 `boost_summary.json`。以相鄰遙測的 `uptime_ms` 差值核對實際間隔，跨越套用時刻的第一個間隔不計入升頻中位數。復原後至少再看兩個完整間隔。遙測的 `led_on` 是 GPIO 讀值，`led_activations` 是本次開機以來成功點亮的次數。

## P2-09 未確認命令追蹤

[主機追蹤器](replay/tracking.py)以單調時鐘計時。MQTT PUBACK 只記錄 Broker 已收件。首送後 2 秒仍未收到相符的 `applied` 或 `rejected`，就以相同主題、`cmd_id` 和完整內容重送一次，維持 QoS 1 並關閉 retain。從實際重送時間再等 2 秒，屆時仍無回覆就標為 `unconfirmed`。

逾時後收到裝置回覆，保留原判定並另記 `late`、主機收件時間與裝置 `uptime_ms`。同一命令的各狀態分開去重，`restored` 不會代替 `applied`。收到回覆不會觸發發送。

執行 `make phase2` 可跑[六個無板案例](docs/Phase2_results.md#p2-09-未確認命令追蹤)。也可用既有批次的 `console.log` 離線重算，將路徑換成該批目錄。

```bash
python3 -m replay.verify_commands artifacts/phase2/20261219T123431989976729Z
```

- `command_tracking.csv` 逐案列出 PUBACK 數、重送次數、最終判定、逾時與回覆時間、遲到旗標及 QEMU 套用次數。
- `command_tracking.jsonl` 保留發送、重送、PUBACK、逾時及去重後的裝置回覆。各案獨立重播固定測資 `c104`，以 `case` 分辨。實際發布時另產生唯一 ID。

要用真實 Broker 複驗第一次回覆遺失，先依 [P2-05](#p2-05-實板-mqtt-回報) 將 `BATCH` 設為有三組帳密的 MQTT 建置目錄，再執行 `make mqtt-test`。測試只在隔離的 Docker 網路內模擬裝置，時間軸見收件目錄的 `loopback.jsonl`。P2-08 的 `make mqtt-boost` 仍只向實板發送一次。

## P2-10 十輪實板命令驗收

沿用 [P2-08](#p2-08-實板限時升頻與自動復原) 的 MQTT 韌體、隔離區網及 S2 測資。確認開發板、PC 位址和燒錄批次吻合，重設實板。預留 11 分鐘，兩個終端機使用同一個全新的 `RUN_ID`。以下範例的路徑、編號與 COM 埠請換成實際值。

1. 在專案根目錄啟動 Broker 和觀測端。等到收到 `historical=False`、`online=True`、版本正確且 `dropped=0` 的即時 `status`，再開始重播。觀測端最多等待 15 分鐘。

   ```bash
   export BATCH=artifacts/mqtt/20261219T115558506862517Z
   make mqtt-rounds RUN_ID=11
   ```

2. 在能開啟 VCP 的主機上執行下列指令。前 10 個完整週期各發一筆人工 BOOST，約 2 秒後刻意重送原命令，即使已收到 `applied` 也會重送。每輪需收到原始套用回覆、重送回覆和復原回覆，才會進入下一輪。第 11 週期只觀察復原後的節奏。

   ```powershell
   python -m replay.mqtt_board artifacts/mqtt/20261219T115558506862517Z artifacts/phase2/20261219T123431989976729Z COM7 11 --ten-rounds
   ```

3. 兩端結束後，確認測試 Broker 已移除，清理臨時防火牆規則。以第一個終端機印出的收件目錄、S2 批次和對應的 UART 重播目錄離線核對。以下重算批次 9。

   ```bash
   python3 -m replay.verify_rounds "$BATCH/mqtt-rounds-20261219T124218199611540Z" artifacts/phase2/20261219T123431989976729Z artifacts/replays/9
   ```

`commands.jsonl` 每次發布保留原始命令、送出時間與 PUBACK 的封包編號及收件時間。`messages.jsonl` 保留裝置回報與 MQTT DUP 旗標。驗證程式核對 660 份 UART 收據、11 個完整週期的特徵和每筆遙測均值。重送前後必須各有一份相同的 `applied`，Broker 的重複投遞不能充當第二份回覆。

通過後產生 `rounds.csv` 十輪量測表及 `rounds_summary.json` 完整間隔清單。逐輪沿用 P2-08 的板端時間與 LED 讀回標準，核對升頻中位數 0.9–1.1 秒、29–31 秒後復原及復原後兩個完整 5 秒間隔。任一輪失敗，保留該批紀錄並換新編號重跑十輪。

## Phase 3 後端、儀表板與分類

本階段使用 Python MQTT 模擬裝置和 [Phase 2 實板錄製節錄](tests/vectors/phase3-board.jsonl)。不必接板，沒有命令發布帳號。PostgreSQL、Mosquitto 只在 Compose 網路內服務，Grafana 與 FastAPI 分別綁定主機回送位址 13000、18000。啟動前確認兩個埠可用。

### 建立展示與重跑驗收

```bash
make phase3-up
make phase3-check
```

第一行建立新批次及隨機密碼，啟動服務、執行 SQL 遷移並匯入 Grafana 設定。第二行執行 pytest、識別與亂序案例、匯入實板片段、API 查詢、資料分組、訓練與驗證、分類入庫及四組各 3 秒的 MQTT 短測。缺少 UCI 壓縮檔時會先下載及核對來源。切分檔或模型版本和儲存庫不符時測試會停止。保留測試集只由 P4-08 的獨立入口評分。

批次路徑為 `artifacts/phase3/<UTC 批次>/`，`artifacts/phase3/current` 指向最近啟動的批次。Grafana 以 `admin` 登入，密碼為該批次 `.env` 的 `P3_UI` 值。請勿提交或分享密碼檔。僅載入本機訓練、符合 [鎖定版本](models/locked.json) 的模型。

- [最新裝置狀態](http://127.0.0.1:18000/)預設為 `h753zi`。可改查 `demo-01`，或用未知裝置測試清空畫面。
- [Grafana 實板缺幀與完整週期](http://127.0.0.1:13000/d/edgesense-trace/trace?var-device=h753zi&var-run=5&var-point=0&from=1797669000000&to=1797669180000)可點選圖上資料點，再選「查看該點週期」。點 UTC 時間查看分類和特徵，點序號查看原始事件。切換批次前按「全部週期」清除時間點篩選。
- [模擬重送](http://127.0.0.1:13000/d/edgesense-trace/trace?var-device=demo-01&var-run=301&var-point=0&from=1797669000000&to=1797669180000)與[實板升頻和復原](http://127.0.0.1:13000/d/edgesense-trace/trace?var-device=h753zi&var-run=9&var-point=0&from=1797684240000&to=1797684420000)使用固定錄製時段。
- 如主機已有 Node.js、`playwright-core` 與相容的 Chromium，可執行 `node scripts/phase3-screen.cjs`，自動操作上述三個驗收資料點並保存截圖。實測畫面見 [P3-06](docs/Phase3_results.md#p3-06)。

[FastAPI 文件](http://127.0.0.1:18000/docs)與批次內的 `openapi.json` 提供欄位契約。下列端點都只接受 GET，找不到識別碼回傳 404。

| 查詢 | 範例 |
| --- | --- |
| 最新即時遙測、預期間隔與待補範圍 | [裝置 h753zi](http://127.0.0.1:18000/v1/devices/h753zi/latest) |
| 週期特徵、分數、版本、近期告警或略過原因 | [批次 5 週期 2](http://127.0.0.1:18000/v1/devices/h753zi/runs/5/cycles/2) |
| 原始訊息與收到時間 | [批次 5 序號 53](http://127.0.0.1:18000/v1/devices/h753zi/runs/5/events/53) |
| 人工命令與去重回覆，選填 `device_id` 可限制裝置 | [批次 9 第一輪](http://127.0.0.1:18000/v1/decisions/p210-afef759551204f509ef3fa356931f1a8?device_id=h753zi) |

訂閱端在 PostgreSQL 提交後才確認有效訊息。批次登錄決定來源及先後順序。歷史資料只入庫，未登錄批次不更新最新狀態。分類獨立於 MQTT 收件，每次最多處理 32 個待分類週期。`make phase3-check` 會執行一次，持續處理新週期可在另一個終端執行 `make phase3-watch`。

### S4 正式測試與對帳

```bash
make phase3-s4
make phase3-report
```

S4 依序執行 1、10、50、100 台各 600 秒，約 40 分鐘。各裝置每秒一筆，末組另送 600 筆已標記重送。完成時自動對帳，第二行可單獨從檔案重建報告。以 `S4_TRIAL=<子目錄名>` 指定舊測試，預設讀取最新一次。每次正式測試在 `s4/` 建立獨立子目錄，內含四組的預定清單、實送與入庫時間、資源、逐筆延遲、各裝置差異及彙總 `report.json`。短測另存於 `smoke/`。

從全新環境一次跑完以上服務、短測與正式 S4 可執行 `make phase3`。測完以 `make phase3-down` 停止該批服務並保留資料卷。重新開啟舊批次請用 `make phase3-up P3_BATCH=<UTC 批次>`。詳細實測與限制見 [Phase 3 驗收報告](docs/Phase3_results.md)。

## Phase 4 離線政策案例與規則基準

在有 Python 3.12 的主機執行 `make phase4-dev`。只用標準函式庫，不需啟動服務或接板。若沿用開發容器，可在 `make shell` 內執行 `/opt/app/.venv/bin/python -m models.baseline artifacts/phase4/manual`。

1. P4-01 核對 [90 筆案例與版本](data/policy/lock.json)。每個動作各 10 筆開發、20 筆保留，輸入與標註分檔。此步只檢查保留集的資料，評分由 P4-09 執行。
2. P4-02 比對 10 筆已知計分結果與 20 筆 P2 命令向量。逾時、無效或被攔截的選擇都留在分母中。
3. P4-03 用固定詞表跑兩次開發集，比對每例動作、命中詞、衝突原因及離線放行結果。全程不發布 MQTT 命令。

`make phase4-dev` 的輸出在 `artifacts/phase4/<UTC 批次>/`。查看 `summary.json`、`B_decisions.csv` 及 `B_repeat.csv`。計分範例、重跑結果及限制見 [Phase 4 驗收報告](docs/Phase4_results.md)。

<a id="p4-04-systemone"></a>

### P4-04　System One 零樣本三選一

**System One 基準為 d3-mini 4B**，使用 Q4_K_M、中文敘述（`zh-text`）及 2 秒時限。`make phase4-systemone` 保留 P4-04 的原始機率與 0.80 門檻，開發集原始符合 27/30，通過門檻和授權後得 20/30。加上 `FROZEN=1` 可套用 [P4-04A 封存的 0.50 門檻](#p4-04a)。規則仍是正式上線策略的比較基準。

用 Python 3.12 和 curl 在主機執行，無需 MQTT 或實板。[下載、啟動與自動清理範例](docs/Phase4_candidates.md#重現一次比較)使用暫存權重。已有權重時，從專案根目錄啟動以下本機服務，於另一終端執行 `make phase4-systemone`。若權重放在別處，調整檔案路徑並傳入 `WEIGHTS=權重目錄`。程式會核對本機檔案 SHA-256 及服務別名，請確保服務載入同一檔案。

```bash
llama-server --offline --no-ui --host 127.0.0.1 --port 11436 --no-mmproj \
    -m artifacts/phase4/d3-mini/vllm-d3-mini-Q4_K_M.gguf -a d3-mini \
    -c 1024 -b 1024 -ub 1024 -np 1 -ngl 99
```

**重現初輪 D1 對照**　共用 P0-05 的 Ollama 模型卷與 `127.0.0.1:11434`。以下是本次 GPU 測法，CPU 主機可省略 `--gpus all`，計時需分開報告。

```bash
docker run --rm --detach --name edgesense-p404-ollama --gpus all \
    -p 127.0.0.1:11434:11434 -e OLLAMA_NO_CLOUD=1 -e OLLAMA_MAX_LOADED_MODELS=1 \
    -v edgesense-p0-models:/root/.ollama \
    "$(docker compose -f infra/compose.models.yaml config --images)"
curl --retry 10 --retry-all-errors --retry-delay 1 -fsS http://127.0.0.1:11434/api/version
make phase4-systemone MODEL=d1-omni:600m
# 選用 D1 3B 做對照。第一次需下載權重。
docker exec edgesense-p404-ollama ollama pull d1:3b
make phase4-systemone MODEL=d1:3b
docker stop edgesense-p404-ollama
```

每輪只跑 30 筆開發資料。d3-mini 預設 `PROMPT=zh-text`，將觀測欄位轉成中文敘述。D1 和 VLX 預設 `PROMPT=zh`，使用中文政策與 JSON 狀態。`PROMPT=en` 改用英文政策。三者保留原始交班備註，均不提供標註示範。每批 `artifacts/phase4/<UTC 批次>/` 包含 `run.json`（模型摘要、政策、題目、暖機）、`B_decisions.csv`（逐例機率、原始與最終動作、延遲、原因）及 `summary.json`。模型版本不符會中止。服務未啟動時整輪轉複核並以非零狀態退出，避免當成有效實驗。

**選用 VLX-Decide-1.0-2B**　使用[發行方的本機服務](https://huggingface.co/omlab/VLX-Decide-1.0-2B/tree/087c95c6144e99f07c0e7dfa62b179bef91a24b4)。先釋出 GPU。以下是本次獨立 CUDA 環境的建立方式，不會改動專案的 Python 依賴。模型約 4.5 GB，另需 PyTorch 與 CUDA 套件空間。

```bash
envdir=/tmp/edgesense-vlx311
weights=artifacts/phase4/vlx-087c95c
uv venv --python 3.11 "$envdir"
uv pip install --python "$envdir/bin/python" --index https://download.pytorch.org/whl/cu128 \
    torch==2.11.0+cu128 torchvision==0.26.0+cu128
uv pip install --python "$envdir/bin/python" transformers==5.17.0 accelerate==1.16.0 \
    einops pillow opencv-python-headless
"$envdir/bin/hf" download omlab/VLX-Decide-1.0-2B \
    --revision 087c95c6144e99f07c0e7dfa62b179bef91a24b4 --local-dir "$weights"
"$envdir/bin/python" -m scripts.serve_vlx "$weights"
```

若本機已有上述環境及權重，設定兩個路徑後直接執行最後一行。啟動器會先核對清單及 Python 原始碼，服務再核對所有權重。看到 `Listening` 後，在另一個終端機於儲存庫根目錄執行以下指令。測完回到服務終端按 Ctrl+C。

```bash
for prompt in zh en zh-text; do
    make phase4-systemone MODEL=VLX-Decide-1.0-2B PROMPT="$prompt"
done
```

[初輪開發結果](docs/Phase4_results.md#p4-04)列出三種模型的原始符合數、門檻後得分與誤放。[以 VLX 為基準的八個候選模型](docs/Phase4_candidates.md)另列 d3、D1 2B、H2O 與 Chinese Decision 的比較及重現步驟。可用 `uv run --locked python -m pytest -q tests/test_systemone.py tests/test_decision_candidates.py` 離線複驗。

<a id="p4-04a"></a>

### P4-04A　離線校準與門檻選擇

從儲存庫根目錄執行 `make phase4-calibration`。只需 Python 3.12 標準函式庫，直接重播 d3-mini 的首輪 30 筆開發紀錄。無需權重、推論服務或裝置。每次在 `artifacts/phase4/<UTC 批次>/` 產生折外逐例 CSV、訓練門檻對照、四組統計和選用設定，並核對設定摘要。

8 個語句群各留出一次，只有調整門檻通過採用條件。**[封存設定](models/decision_calibration.json)採用原始機率與 0.50 門檻**，折外得分 27/30，複核 9/30，錯誤放行 0 筆。達到門檻仍須通過授權。詳見[分折、選擇準則及錯例](docs/Phase4_calibration.md)。

可執行 `uv run --locked python -m pytest -q tests/test_calibration.py` 離線複驗。若已按上節啟動 d3-mini 服務，可執行 `make phase4-systemone FROZEN=1` 重跑開發集。此模式只接受 `d3-mini / zh-text`，逐例另存套用設定後的 `decision_p_*`，保留原始 `p_*`。

<a id="p4-05"></a>

### P4-05　Qwen 單獨判斷與 Hybrid 混合路由

兩組都只做離線比較。Qwen2.5 1.5B 直接選擇得 12/30。Hybrid 使用封存的 d3-mini 首輪，僅 D08 的最高機率低於 0.50，交給 Qwen 再判一次，整組得 27/30。兩輪共用 2 秒，任何一輪失敗或逾時都轉 REVIEW。[逐例結果與限制](docs/Phase4_results.md#p4-05)列出授權攔截與錯例。

**不需模型即可複驗**　第一行重播開發紀錄並測試門檻和時限。第二行使用 curl 與暫時的本機 HTTP 服務，實測 12 種路由與故障情境。

```bash
.venv/bin/python -m pytest -q tests/test_routing.py
python3 -m scripts.check_routing /tmp/phase4-routing-checks.csv
```

**重跑兩組模型**　先照 [P4-04](#p4-04-systemone) 啟動 d3-mini，這次為了讓兩個模型同時駐留，將 `-ngl 99` 改為 `-ngl 24`。再從專案根目錄執行以下指令，沿用 P0-05 已有 Qwen 的模型卷。若已啟動本機 Ollama，直接執行 `make phase4-routing`。權重不在預設目錄時，加上 `WEIGHTS=權重目錄`。

```bash
(
    set -eu
    id=$(docker run --rm --detach --gpus all -p 127.0.0.1:11434:11434 \
        -e OLLAMA_NO_CLOUD=1 -e OLLAMA_MAX_LOADED_MODELS=1 \
        -v edgesense-p0-models:/root/.ollama:ro \
        "$(docker compose -f infra/compose.models.yaml config --images)")
    trap 'docker stop "$id" >/dev/null' EXIT
    curl --retry 10 --retry-all-errors --retry-delay 1 -fsS http://127.0.0.1:11434/api/version
    make phase4-routing
)
```

每批在 `artifacts/phase4/<UTC 批次>/` 產生 `run.json`（模型、提示、生成設定與暖機）、`B_decisions.csv`（兩組各 30 筆、每輪選擇、呼叫數與延遲）和 `summary.json`。程式先核對兩個模型與封存設定，暖機成功才執行開發案例。只在完成兩組推論後讀取標註計分。

<a id="p4-w08"></a>

### P4-06 至 P4-10　正式驗收與離線複驗

[W08 實測報告](docs/Phase4_results.md#p4-06)列出拒絕原因、故障對帳、A 分類、B 策略和 C 回報量測。保留資料已正式評估。日常回歸用封存的逐筆紀錄，不重新擬合或重跑推論。

```bash
uv sync --locked
make phase4-check
make phase4-s6
```

`phase4-check` 涵蓋授權、命令追蹤與三份實驗封存紀錄。`phase4-s6` 另核對資料切分、標註政策、模型輸出、校準設定與展示選擇。[驗收清單](docs/EdgeSense_Acceptance_v1.2.md#實驗結果與展示決策)及 [PDF 第 22 頁](docs/EdgeSense_Acceptance_v1.2.pdf#page=22)列出 A、B、C 結果。

**重建實驗環境**　前置為 `make phase2`、`make phase3-up` 和 `make phase3-check` 的成功批次。下列指令由專案根目錄依序執行。將 `P2_DIR` 換成實際路徑。若有 H1 實板的 30 週期紀錄，另設 `export BOARD_DIR=artifacts/replays/3`，省略時以 QEMU 韌體特徵為準。S5、C2 在獨立的 Docker 內部網路啟動臨時服務，結束後自動關閉，不需停止既有 Phase 3 服務。

```bash
export P2_DIR=artifacts/phase2/20261219T125519042080011Z
make phase4-s5
make phase4-a
```

- **P4-06／07**　固定 18 筆 BOOST 建議，從 `console.log` 重驗命令狀態與逾時，再用本機測試服務注入故障。同時透過 MQTT 寫入和 HTTP 讀回。若只需測授權可用 `python3 -m sim.authorization /tmp/authorization.csv`。
- **P4-08**　預設讀取 `artifacts/phase3/current` 的分類器，可用 `P3_BATCH=<批次>` 指定其他相同版本。載入時核對 `models/locked.json`、模型檔、切分和資料摘要。僅在正式重評時執行。產物為 `A_predictions.csv`、`A_firmware.csv`、`run.json` 和 `summary.json`。
- **P4-09**　用 Linux、NVIDIA GPU、Docker GPU 支援、P0-05 的 `edgesense-p0-models` 卷及 llama.cpp b13368。先將 `llama-server` 加到 PATH，或傳入 `LLAMA_SERVER=<執行檔>`，使同版 CUDA 和動態庫可用。保留本機 11434 和 11436 給本次實驗。腳本會自行啟動及關閉模型，d3-mini 固定 `-ngl 24`。若無權重，先執行下方第一個指令。

```bash
hf download ggml-org/vllm-d3-mini-GGUF vllm-d3-mini-Q4_K_M.gguf \
    --revision 8b29fd3b87373ea85fa59cc2f26251c1591d771a --local-dir artifacts/phase4/d3-mini
make phase4-b
```

- **P4-10**　先以 `make phase4-c SMOKE=1` 檢查連線和資料格式。正式測試執行 `make phase4-c`，使用模擬裝置 `sim-c2`，三種節奏各跑三輪，合計約 90 分鐘。期間請讓主機保持喚醒。只在動態組的標記事件送測試命令，與模型輸出無關。短測沒有採用結論。正式批次可用 `.venv/bin/python -m sim.verify_traffic artifacts/phase4/<批次> --pack` 封存並複驗九輪，每輪的原始收發紀錄都保留在批次目錄中。

各目標印出 `artifacts/phase4/<UTC 批次>`。如需檢視個別建議，先讓同版 Phase 3 服務套用 `backend.store` 遷移，再從具有該批 `DATABASE_URL` 的獨立程序執行 `.venv/bin/python -m backend.review <裝置> <批次編號> <週期> <週期訊息序號> "交班備註"`。預設連到同一主機的 d3-mini（11436），`--strategy rules` 可改用封存規則。查詢 `GET /v1/devices/{device_id}/runs/{run_id}/cycles/{cycle_id}/advice` 取得前後狀態、原始選項、最終動作及複核原因。此程序只記錄建議，不具備 MQTT 發布功能。

<a id="hmi"></a>

## Phase 5A　STM32 觸控監控面板（規劃中）

**[接線步驟手冊](docs/NUCLEO-H753ZI_MSP4021_Wiring.md)**　[插座定位](docs/NUCLEO-H753ZI_MSP4021_Wiring.md#sockets) · [麵包板分接](docs/NUCLEO-H753ZI_MSP4021_Wiring.md#split) · [14 針核對表](docs/NUCLEO-H753ZI_MSP4021_Wiring.md#pins) · [供電與首次上電](docs/NUCLEO-H753ZI_MSP4021_Wiring.md#power) · [列印或填寫 PDF](docs/NUCLEO-H753ZI_MSP4021_Wiring.pdf)

> **上電前請注意**　[ST UM2407 Rev 6 第 22 頁](https://www.st.com/resource/en/user_manual/um2407-stm32h7-nucleo144-boards-mb1364-stmicroelectronics.pdf#page=22)要求開發板與外設合計最大耗流超過 300 mA 時使用外部電源。USB 枚舉上限 500 mA 不能取代這項限制。

首選 [4 吋 MSP4021 觸控版](https://www.lcdwiki.com/4.0inch_SPI_Module_ST7796)，採 ST7796S、橫向 480 × 320、XPT2046 電阻觸控。可沿用 SPI1 與 14 針接線。MSP4020 無觸控。若安裝空間不足，備案為 [3.2 吋 MSP3218](https://www.lcdwiki.com/3.2inch_SPI_Module_ILI9341_SKU%3AMSP3218)，需改用 ILI9341、320 × 240 並重做觸控校正。

已用暫存 overlay 在 Zephyr v4.5.0 完成雙驅動與現有 Ethernet、MQTT 韌體的[編譯檢查](docs/EdgeSense_Spec_v1.2.md#hmi-contract)。尚未購買或實測。現行韌體未啟用面板，原有建置指令維持不變。

**[面板購買清單](docs/EdgeSense_Acceptance_v1.2.md#hmi-bom)**　按 Nucleo 上側母座、面板已焊公針估算，需 1 片 MSP4021、13 條公母線、2 條公公線及 1 片 170 孔麵包板。面板 NT$504，加配線及麵包板 NT$85，合計約 **NT$589**，工具及運費另計。萬用表及支援資料直通的 USB 電流表可借用。詳見[規格 PDF 第 51 頁](docs/EdgeSense_Spec_v1.2.pdf#page=51)及[可勾選的驗收 PDF 第 39 頁](docs/EdgeSense_Acceptance_v1.2.pdf#page=39)。

W10 封存基準後插入四週，每週 12 小時。保留 W11 起的週碼，後續日曆順延四週。含 TinyML 共 26 週、122 項、312 小時，Phase 8 另計。

| 週次 | 任務 | 現場驗收 |
|---|---|---|
| [A1](docs/EdgeSense_Acceptance_v1.2.md#hmi-a1) | HMI-01 至 03 | 核對供電與接線，測 480 × 320 色條、方向與五點觸控 |
| [A2](docs/EdgeSense_Acceptance_v1.2.md#hmi-a2) | HMI-04 至 06 | 六通道每秒均值、60 秒趨勢、BOOST 倒數及復原 |
| [A3](docs/EdgeSense_Acceptance_v1.2.md#hmi-a3) | HMI-07 至 09 | 後端分類、建議與實際命令分開顯示，觸控可提交複核 |
| [A4](docs/EdgeSense_Acceptance_v1.2.md#hmi-a4) | HMI-10 至 12 | 拔網路線、停 UART、資源量測、回歸與無面板回退 |

**接線圖僅適用於確認有穩壓器、J1 斷開的 MSP4021。** 先斷電核對板號、跳線與針腳。5 V 僅供 VCC，背光控制與邏輯均為 3.3 V。D11 使用 PB5，PA7 保留給 Ethernet。網路中斷時，只有 UART 仍在重播才會繼續更新感測值。

![NUCLEO-H753ZI 與 MSP4021 共用 SPI1，D10 選螢幕、D7 選觸控](docs/pictures/EdgeSense_HMI_Wiring.png)

[向量接線圖](docs/pictures/EdgeSense_HMI_Wiring.svg) · [規格與逐腳表](docs/EdgeSense_Spec_v1.2.md#hmi) · [開發及驗收清單](docs/EdgeSense_Acceptance_v1.2.md#hmi) · [規格 PDF 第 47–51 頁](docs/EdgeSense_Spec_v1.2.pdf#page=47) · [驗收 PDF 第 34–39 頁](docs/EdgeSense_Acceptance_v1.2.pdf#page=34)

## 帶到另一台電腦

在新電腦取得同版儲存庫，先依[第一次使用](#第一次使用)安裝主機套件並檢查 Docker，即可執行 `make phase0`。若要沿用本機已建好的環境，先在原電腦執行下列指令。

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
- Phase 0 的 MQTT 與 PostgreSQL 不發布主機埠。Grafana 僅在 `127.0.0.1:13000` 提供測試，隨機密碼不寫入 Git。此設定限容器內探測，P2-05 另設裝置帳號與主題權限。
- Ollama 僅在 `127.0.0.1:11434` 提供測試。容器結束後保留 `edgesense-p0-models` 卷。兩個模型都比對完整 digest，若上游標籤變動，須核實後更新 `scripts/check_models.py`。記錄第一次請求耗時及介面有提供的載入時間。合成輸入不會觸發 MQTT。
