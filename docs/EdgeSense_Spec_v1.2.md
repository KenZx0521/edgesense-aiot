<!-- PAGE 01 / PROJECT BRIEF -->
# EdgeSense 工業 AIoT 專案計畫規格書

**專案名稱　EdgeSense**  
**中文全名**　結合虛擬感測 MCU 與邊緣決策的工業物聯網監控平台  
**英文全名**　EdgeSense — Hybrid Industrial AIoT and Edge Decision Platform  
**文件版本**　v1.2　H753ZI、觸控面板與 TinyML 版　2026 年 12 月 20 日　建議儲存庫名稱 `edgesense-aiot`

## 01　從異常判斷到裝置回覆

液壓泵浦疑似內洩，是否值得多收集 30 秒的細節？主展示由 PC 上的 QEMU 模擬感測 MCU，NUCLEO-H753ZI 計算特徵，Raspberry Pi 5 在本機分類、決策與記錄。

> **主展示 B**　核准後，STM32 將回報間隔由 5 秒縮至 1 秒，30 秒後自行復原。**獨立驗收 C**　改由 Pi 供應資料，關閉 PC 與 QEMU，另做 24 小時長測。

### 各階段的實驗與最小可行成果（MVP）

| 階段 | 週次 | 實驗與成果 | 驗收編號 |
|---|---|---|---|
| Phase 0　環境建置 | 00 | 驗證雙目標、QEMU、本機服務與模型介面。 | P0-01 至 P0-05 |
| Phase 1　韌體模擬 | 01–02 | 比對正常與異常幀，確認 STM32 收到第一幀。 | S1、S3 |
| Phase 2　裝置通訊 | 03–04 | A 前置。比對特徵與資源，實測升頻及復原。 | S2、H1、H2 |
| Phase 3　後端與分類 | 05–06 | 四組負載對帳。A 用驗證集，B 先訂政策。 | S4、A 驗證集 |
| Phase 4　AI 決策 | 07–08 | W07 開發 B。W08 評估 A 分類、B 決策與 C 回報成本。 | S5、S6 |
| Phase 5　可靠度與交付 | 09–10 | D 測中斷與補送，再從空環境重跑展示。 | H3、S7、回歸 |
| [Phase 5A　觸控面板](#hmi) | A1–A4 | 接入 4 吋螢幕，驗證趨勢、決策、複核與離線復原。 | HMI-01 至 HMI-12 |
| Phase 6　虛擬感測與推論 | 11–14 | E1、E2 比對推論。E3 驗證重播，E4 測感測韌體。 | G1、G2、P6-20 |
| Phase 7　混合與獨立驗收 | 15–17 | M1–M3 展示混合架構，F1、F2 驗證獨立運行。 | M1–M3、G3、G4 |
| Phase 9　TinyML 擴展 | 18–21 | H753ZI 執行 INT8 分類，與 Pi 比對。 | T1–T5 |

**投入規劃**　[第 2 頁時程](#lab-weeks)涵蓋主線 216 小時、[Phase 5A 觸控面板](#hmi) 48 小時與 [Phase 9 TinyML](#phase9) 48 小時。共 26 週、122 項、312 小時。[Phase 8 選配](#lab-optional)另估。驗收數據待測。

**架構與接線**　[第 13 頁用板](#phase-hardware)、[第 15 頁基準](#architecture)、[第 28 頁主架構](#edge-architecture)、[第 31 頁接線](#phase7-wiring)。板卡與閘道採購見第 45–46 頁。另見[面板購買清單（第 51 頁）](#hmi-bom)與[接線圖（第 48 頁）](#hmi-wiring)。

<!-- PAGE 02 / EXPERIMENT CALENDAR -->
<a id="lab-weeks"></a>

## 實驗時程　各階段每週要做什麼

每週 12 小時。由週次查工作，再按任務編號回查開發清單。W00 是第 0 週。實驗代號與 S、H、G 驗收編號分開列示。

| Phase | 週次 | 當週實驗與動作 | 任務 | 驗收與交付 |
|---|---|---|---|---|
| Phase 0 | [W00](#lab-ref-3) | **環境驗證**　建置雙目標，啟動模型與服務 | P0-01–05 | QEMU 輸出、服務與模型回應 |
| Phase 1 | [W01](#lab-ref-8) | **資料準備**　對齊六通道，建立正常幀與壞幀 | P1-01–05 | S2／S3 測資、CRC 參考值 |
| Phase 1 | [W02](#lab-ref-8) | **韌體容錯**　測分段、拒收、去重及恢復 | P1-06–10 | S1、S3 與 H753ZI 首幀紀錄 |
| Phase 2 | [W03](#lab-ref-8) | **A　前置**　比對特徵，量測實板效能 | P2-01–05 | S2、H1 與 720 項誤差表 |
| Phase 2 | [W04](#lab-ref-8) | **命令實測**　重送升頻命令，檢查自動復原 | P2-06–10 | H2 十輪結果、S5 命令檢查 |
| Phase 3 | [W05](#lab-ref-9) | **負載實測**　模擬 1、10、50、100 台裝置 | P3-01–05 | S4 四組對帳、延遲與資源表 |
| Phase 3 | [W06](#lab-ref-9) | **A　驗證／B　準備**　訓練分類器，擬定決策政策 | P3-06–10 | 驗證分數、封存測試集及政策 |
| Phase 4 | [W07](#lab-ref-21) | **B　開發**　固定四種策略與 90 個案例 | P4-01–05 | 30 例供開發，60 例保留評估 |
| Phase 4 | [W08](#lab-ref-20) | **A、B、C　正式評估**　分類、決策與回報成本 | P4-06–10 | S5、S6 與三份比較報告 |
| Phase 5 | [W09](#lab-ref-23) | **D　故障與復原**　測斷線、重啟、逾期與資料毀損 | P5-01–05 | H1–H3，六種故障各三輪 |
| Phase 5 | [W10](#lab-ref-10) | **回歸與交付**　無板重跑，核對降級與回復 | P5-06–10 | S7、實驗 A 至 D 及版本紀錄 |
| Phase 5A | [A1](#hmi) | **接線與驅動**　核對供電，點亮 ST7796S，校正 XPT2046 | HMI-01–03 | 接線照、色條與觸控誤差 |
| Phase 5A | [A2](#hmi) | **板端畫面**　接入 LVGL，顯示六通道、趨勢與 BOOST | HMI-04–06 | 60 秒曲線及命令時間軸 |
| Phase 5A | [A3](#hmi) | **後端整合**　回傳診斷與決策，提交人工複核 | HMI-07–09 | 訊息契約、權限及去重紀錄 |
| Phase 5A | [A4](#hmi) | **故障與回歸**　驗證離線、資源與無面板版本 | HMI-10–12 | H1–H3 複驗、影片與回退包 |
| Phase 6 | [W11](#lab-ref-28) | **E1、E2　部署準備**　封存 PC 基準，部署至 Pi 5 | P6-01–05 | 模型、映像與離線啟動紀錄 |
| Phase 6 | [W12](#lab-ref-29) | **E1、E2　推論實測**　比較分類、決策品質與延遲 | P6-06–10 | G1 分類一致性、G2 啟用判定 |
| Phase 6 | [W13](#lab-ref-31) | **E3　跨平台重播**　比對 PC 與 Pi 的故障注入 | P6-11–15 | 四案各兩輪，封存參考幀 |
| Phase 6 | [W14](#lab-ref-32) | **E4　虛擬感測 MCU**　測封幀、橋接、中斷與復原 | P6-16–20 | 八輪差異表及停機證據 |
| Phase 7 | [W15](#lab-ref-33) | **M1–M3　混合展示**　PC 上的 QEMU 接入實體雙板 | P7-M01–M05 | 追蹤 1,800 幀、故障與命令 |
| Phase 7 | [W16](#lab-ref-34) | **F1a、F1b　獨立驗收**　PC 關機，Pi 重播並注入故障 | P7-01–05 | G3 開機、回退及故障復原 |
| Phase 7 | [W17](#lab-ref-35) | **F2　獨立長測**　關閉注入，原速重播 24 小時 | P7-06–10 | G4 對帳 86,400 幀及 1,440 筆分類 |
| Phase 9 | [W18](#phase9) | **T1　訓練與量化**　比較 FP32 與 INT8 的分類品質 | P9-01–05 | 模型摘要、混淆矩陣與測試向量 |
| Phase 9 | [W19](#tiny-build) | **T2　實板部署**　燒錄 H753ZI，核對 INT8 輸出 | P9-06–10 | 30 組向量各跑三輪，比對 90 筆 |
| Phase 9 | [W20](#tiny-test) | **T3、T4　效能與串接**　量測板端資源，接入 Pi 比對服務 | P9-11–15 | 300 次計時、記憶體與單週期試跑 |
| Phase 9 | [W21](#tiny-test) | **T4、T5　整合與回退**　兩種模式分批比對，測試復原 | P9-16–20 | 60 組配對、12 輪故障與回退紀錄 |

**W08 分工**　P4-08 執行 A，P4-09 執行 B，P4-10 執行 C1、C2。W15 使用模式 B，W16 與 W17 轉模式 C。

[Phase 8 選配實驗 P8-E1 至 P8-E5](#lab-optional)另排時程。主線 216 小時、[Phase 5A](#hmi) 48 小時、TinyML 48 小時，合計 312 小時。A1–A4 排在 W10 與 W11 之間，沿用原任務週碼。按順序執行時，W11–W21 的日曆時間順延四週。

<!-- PAGE 03 / TECHNOLOGY STACK -->
## 02　最終技術選型

第 0 至 10 週用 PC 建立基準，之後將服務與推論移到 Pi。模式 B 保留 PC 供應模擬資料，模式 C 改由 Pi 供應。兩者使用相同的實體 STM32 韌體。

### 實作基準

| 層級 | 選定技術 | 選用理由與責任 |
|---|---|---|
| MCU | NUCLEO-H753ZI，Arm Cortex-M7 | 最高 480 MHz，2 MB Flash、1 MB SRAM。STLINK-V3E 接重播，RJ45 傳 MQTT。 |
| 韌體 | C、Zephyr 4.5.0、west、CMake | 共用解析與狀態機，以 Devicetree overlay 和 Kconfig 隔離板級差異。 |
| 模擬 | QEMU `mps2/an385`、Zephyr、Python | 測試主控韌體，主展示另跑感測端韌體。Python MQTT 模擬裝置只供前期測試。 |
| 公開資料 | UCI 液壓資料、Python、pySerial | 感測器模擬器預設原速重播 6 通道。合成故障另存，不混入模型評分。 |
| 通訊 | UART、Ethernet、MQTT 3.1.1、Mosquitto | CRC 檢查串列資料。QoS 1、去重與執行回覆用來核對指令。 |
| 應用與儲存 | Python、FastAPI、Paho MQTT、PostgreSQL | 單一後端以唯一鍵去重。按批次登錄來源，注入與未知批次禁止下令。 |
| 故障分類 | scikit-learn、Random Forest | 每 60 秒將 24 維特徵分類為無內洩、輕微或嚴重。 |
| 決策與推論 | llama.cpp、d3-mini 4B、規則引擎 | System One 評分，程式檢查權限。規則為上線比較基準。 |
| 現場面板 | 4 吋 MSP4021、SPI1、LVGL | ST7796S 顯示 480 × 320 畫面，XPT2046 處理觸控。[Phase 5A](#hmi) 獨立建置，保留無面板版。 |
| 視覺化 | Grafana | 以 PostgreSQL 查詢回報間隔、命令、複核原因和缺幀。 |
| 部署與測試 | Linux、Docker Compose、GitHub Actions、pytest、Ztest | 電腦執行本機模型，容器承載服務。CI 跑雙目標編譯、QEMU 與契約測試。 |
| 邊緣主機 | Raspberry Pi 5、Ubuntu Server 24.04 LTS Arm64 | 承載推論、決策、資料庫與儀表板。只有模式 C 開啟本機重播。 |

### 實驗限定與延後項目

**只供實驗**　以 [Qwen2.5 1.5B](https://ollama.com/library/qwen2.5:1.5b) 作為生成式 LLM 對照組，比較單獨推論與混合路由。交付版不依賴它。各模型保存實際 digest，套件與映像在首次通過測試後鎖版。

**Phase 9　TinyML。** 在 H753ZI 部署 INT8 小型神經網路，以 C 介面呼叫 TFLM 的 C++ 模組，與 Pi 的分類結果分開記錄。ESP32 和外接加速器留作選配。

<!-- PAGE 04 / PHASE 0   /   WORKSTATION -->
<a id="lab-ref-3"></a>
## 02A　Phase 0　開發環境規格與建置

**W00　環境驗證，P0-01 至 P0-05，12 小時。** 在 PC 建置雙目標、啟動 QEMU，驗證資料、服務與模型介面。依 02B、02C 順序執行，02D 與 02E 可在 02B 完成後獨立進行。

### 開發主機與測試條件

| 項目 | 本計畫採用的基準 | 驗收重點 |
|---|---|---|
| 作業系統 | 原生 Ubuntu 24.04 LTS，x86-64、Bash、一般使用者具 sudo 權限。 | 依此環境編寫指令。Windows 或 macOS 上的虛擬機需另驗 USB 和區網。 |
| 運算與空間 | 建議 4 核心、16 GB RAM、60 GB 可用 SSD，先以 CPU 執行。 | 這是容量估算。資源有限可分批開服務，推論速度留給實驗 B 量測。 |
| 工具鏈 | Python 3.12、CMake 3.28 以上、DTC 1.4.6 以上、Ninja、Git。 | Zephyr v4.5.0 使用獨立虛擬環境。SDK 依該版本選擇，使用隨附的 QEMU。 |
| 網路與接孔 | 可下載原始碼、套件、映像與模型。第 2 週起用 USB，第 3 週用測試區網。 | 第 0 週不用開發板、GPU 或 SBC。板卡與線材見附錄 B。 |

### 任務順序與可提前開始的工作

| 編號 | 預估 | 本週應留下的證據 | 最晚完成時間 |
|---|---:|---|---|
| P0-01 | 2 h | 主機版本、Python 匯入結果與 UCI 壓縮檔摘要。 | P1-01 核對資料前 |
| P0-02 | 3 h | Zephyr 提交、模組版本與 Arm SDK 紀錄。 | P0-03 編譯前 |
| P0-03 | 2 h | 兩份 ELF 及 QEMU 的 Hello World 畫面。 | P1-04 開發解析器前 |
| P0-04 | 3 h | MQTT 收發、SQL 查詢和 Grafana 健康回覆。 | P2-05 接入 MQTT 前 |
| P0-05 | 2 h | 模型摘要、三選一回覆及對照模型輸出。 | P4-04 接入模型前 |

> **交接規則**　五項全過即完成 Phase 0。P0-01 至 P0-03 通過即可展開 Phase 1。若容器或模型尚待修復，記下錯誤及重測時間，先做不相依的項目。第 0 週的範例測試不計入 S1 至 S7 或 H1 至 H3。

<!-- PAGE 05 / PHASE 0   /   HOST AND DATA -->
## 02B　準備 Ubuntu 主機與公開資料

**P0-01　2 小時。** 以下使用新的 `~/edgesense-lab` 工作區。若已有同名目錄，先核對內容，再選擇空白位置。指令分段執行，任一段失敗先處理該段。

### 1　核對主機並安裝共用工具

以 [Zephyr 主機需求](https://docs.zephyrproject.org/latest/develop/getting_started/index.html)為基準。檢查系統、架構、記憶體與磁碟。若 `/var/lib/docker` 位於其他分割區，也要替容器預留空間。

```bash
cat /etc/os-release
uname -m
nproc
free -h
df -h "$HOME" /var
sudo apt update
sudo apt install git cmake ninja-build gperf ccache dfu-util \
  device-tree-compiler python3-dev python3-venv python3-tk \
  build-essential gcc-multilib g++-multilib file libmagic1 \
  libsdl2-dev wget curl ca-certificates xz-utils unzip jq zstd less openssl
python3 --version
cmake --version
dtc --version
```

### 2　分開資料分析與韌體工具的 Python 套件

下列環境負責重播、分析和後端測試。下一節另建 `fw` 給 west，兩邊都只透過各自的 Python 安裝套件。輸出版本清單，供重建時比對。

```bash
mkdir -p ~/edgesense-lab
cd ~/edgesense-lab
python3 -m venv app
app/bin/python -m pip install numpy pandas scikit-learn pyserial \
  paho-mqtt fastapi uvicorn 'psycopg[binary]' pytest
app/bin/python -m pip check
app/bin/python -c 'import sklearn, serial, paho.mqtt, fastapi, psycopg'
app/bin/python -m pip freeze > app-requirements.txt
```

### 3　確認公開資料可讀

從 [UCI 液壓資料集](https://archive.ics.uci.edu/dataset/447/condition+monitoring+of+hydraulic+systems)下載原始壓縮檔。保留來源、時間與 CC BY 4.0 授權。若下載連結改版，從資料集頁面下載並以相同檔名保存。

```bash
base=https://archive.ics.uci.edu/static/public/447
curl -fL "$base/condition+monitoring+of+hydraulic+systems.zip" -o uci.zip
unzip -tq uci.zip
sha256sum uci.zip > uci.sha256
sha256sum -c uci.sha256
```

> **通過條件**　套件相依與匯入均無錯誤、ZIP 測試通過且摘要重算一致。自行產生的摘要供日後比對。六通道筆數、標籤與缺值留給 P1-01 驗收。

<!-- PAGE 06 / PHASE 0   /   ZEPHYR AND QEMU -->
## 02C　建置 Zephyr 並驗證兩個 Arm 目標

### P0-02　取得固定版本與 Arm 工具鏈（3 小時）

完成 P0-01 後，在同一台主機執行。用 [west init](https://docs.zephyrproject.org/latest/develop/west/built-in.html) 指定 [Zephyr v4.5.0](https://docs.zephyrproject.org/latest/releases/index.html)。首次才初始化 `rtos`，若中途斷線，進入既有工作區重跑 `west update`。

```bash
cd ~/edgesense-lab
python3 -m venv fw
source fw/bin/activate
python -m pip install west
repo=https://github.com/zephyrproject-rtos/zephyr
west init -m "$repo" --mr v4.5.0 rtos
cd rtos
west update
cd zephyr
west packages pip --install
west zephyr-export
west sdk install
```

依[官方 SDK 說明](https://docs.zephyrproject.org/latest/develop/toolchains/zephyr_sdk.html)保留主機工具。若提示挑選工具鏈，選 GNU Arm `arm-zephyr-eabi`。保留安裝時的 SDK 版本及路徑，並確認目前提交與指定標籤一致。

```bash
git describe --tags --exact-match
git rev-parse HEAD > ~/edgesense-lab/zephyr-commit.txt
west --version
west manifest --freeze > ~/edgesense-lab/west-frozen.yml
python -m pip freeze > ~/edgesense-lab/fw-requirements.txt
```

### P0-03　用相同範例做兩次建置（2 小時）

以 [MPS2 AN385](https://docs.zephyrproject.org/latest/boards/arm/mps2/doc/index.html) 和 [NUCLEO-H753ZI](https://docs.zephyrproject.org/latest/boards/st/nucleo_h753zi/doc/index.html) 為目標，分開輸出。只有前者在 QEMU 執行，後者留待第 2 週驗證板端功能。

```bash
source ~/edgesense-lab/fw/bin/activate
cd ~/edgesense-lab/rtos/zephyr
west build -p always -b mps2/an385 -d out/qemu samples/hello_world
west build -p always -b nucleo_h753zi -d out/stm32 samples/hello_world
file out/{qemu,stm32}/zephyr/zephyr.elf
west build -d out/qemu -t run
```

**驗收**　兩次建置都成功，`file` 列出兩份 Arm ELF，QEMU 印出 Hello World。按 Ctrl+A，放開再按 x 離開。保存建置紀錄、目標名稱與模擬輸出。重開終端時只需重做上段前兩行即可回到韌體環境。

> **失敗時**　找不到 west 時確認虛擬環境。找不到板卡時核對標籤與目標名稱。缺少 QEMU 時檢查 SDK 主機工具。第 2 週插入實板時，以 `ls -l /dev/serial/by-id/` 檢查裝置及存取權限，再做 P1-10。

<!-- PAGE 07 / PHASE 0   /   LOCAL SERVICES -->
## 02D　驗證 MQTT、PostgreSQL 與 Grafana

**P0-04　3 小時。** 開啟新的 Bash 終端機。若找不到套件，確認已啟用 Universe。此處使用 [Ubuntu 24.04 套件](https://packages.ubuntu.com/search?keywords=docker-compose-v2)。若已依 [Docker 官方流程](https://docs.docker.com/engine/install/ubuntu/)安裝 Engine 與 Compose 外掛，跳過第一行，避免混用兩套來源。

```bash
sudo apt install docker.io docker-compose-v2
sudo systemctl start docker
sudo docker version
sudo docker compose version
```

### 1　建立一次性測試環境

在家目錄下建立獨立測試目錄。密碼由系統隨機產生，勿提交設定檔。只有 Grafana 映射到主機的 `127.0.0.1:13000`。

```bash
cd ~/edgesense-lab
probe=$(mktemp -d "$PWD/probe-XXXXXXXX")
cd "$probe"
umask 077
cat > compose.yaml <<EOF
services:
  mq:
    image: eclipse-mosquitto:2
    command: ["mosquitto"]
  db:
    image: postgres:16
    environment:
      POSTGRES_PASSWORD: "$(openssl rand -hex 20)"
  ui:
    image: grafana/grafana:latest
    environment:
      GF_SECURITY_ADMIN_PASSWORD: "$(openssl rand -hex 20)"
    ports: ["127.0.0.1:13000:3000"]
EOF
sudo docker compose config -q
sudo docker compose up -d
sudo docker compose ps
```

### 2　逐項測試，再關閉測試服務

等三個服務啟動，再依序執行。預期看到 [MQTT](https://mosquitto.org/documentation/migrating-to-2-0/) 的 `ok`、[PostgreSQL](https://hub.docker.com/_/postgres) 的 `1` 及 [Grafana](https://grafana.com/docs/grafana/latest/developer-resources/api-reference/http-api/examples/curl-examples/) 的 `true`。保留映像識別碼。最後一行只在本次測試目錄執行，會一併清除測試資料卷。

```bash
sudo docker compose exec -T mq mosquitto_pub -t p0/test -m ok -r
sudo docker compose exec -T mq mosquitto_sub -t p0/test -C 1 -W 5
sudo docker compose exec -T db psql -U postgres -Atc 'SELECT 1'
curl -fsS http://127.0.0.1:13000/api/health | jq -e '.database=="ok"'
sudo docker compose images
sudo docker compose down -v
```

> **驗證界線**　僅在容器內回送測試訊息。若服務未就緒，先看 `sudo docker compose logs` 再重測。P2-05 前須依第 08A 節設定裝置帳號與主題權限，拒絕匿名及跨裝置存取。

<!-- PAGE 08 / PHASE 0   /   LOCAL INFERENCE -->
## 02E　確認本機決策模型可用

**P0-05　2 小時。** 在電腦上驗證 Ollama 的決策和文字生成介面。全程使用合成輸入，保留原始回覆，不發布 MQTT 命令。另記首次載入時間。

### 1　安裝服務並取得模型

開啟新終端機。若未安裝，依 [Ollama Linux 指引](https://docs.ollama.com/linux)取得並檢視安裝腳本，確認後執行。已安裝者先進入工作區，略過下載及執行腳本的三行。取得 [D1-Omni](https://ollama.com/library/d1-omni) 與 [Qwen2.5](https://ollama.com/library/qwen2.5:1.5b) 後，保存名稱與完整 digest。

```bash
cd ~/edgesense-lab
curl -fsSL https://ollama.com/install.sh -o install-ollama.sh
less install-ollama.sh
sh install-ollama.sh
ollama --version
sudo systemctl start ollama
ollama pull d1-omni:600m
ollama pull qwen2.5:1.5b
api=http://127.0.0.1:11434
curl -fsS "$api/api/tags" > model-tags.json
jq '.models[] | [.name, .digest]' model-tags.json
```

### 2　送一筆三選一請求及一筆文字生成請求

使用 [System One 介面](https://docs.ollama.com/capabilities/decision)測試三個選項，再用[文字生成介面](https://docs.ollama.com/api/generate)測試對照組。即使模型選擇與預期不同，也應保留該筆輸出供後續分析。

```bash
curl -fsS "$api/v1/systemone" -H 'Content-Type: application/json' \
  -d @- > decision.json <<'JSON'
{
  "model": "d1-omni:600m", "state": "Pump normal. No alert.",
  "questions": {"action": {"type": "choice",
    "instructions": "Choose a reporting action.",
    "criteria": {"KEEP": "Maintain", "BOOST": "Report faster",
                 "REVIEW": "Ask operator"}}}
}
JSON
jq -e '.answers.action | .choice as $c | .probabilities as $p |
  ($p | keys) == ["BOOST","KEEP","REVIEW"] and ($p | has($c)) and
  all($p[]; type=="number" and . >= 0 and . <= 1)' decision.json
curl -fsS "$api/api/generate" -H 'Content-Type: application/json' \
  -d '{"model":"qwen2.5:1.5b","prompt":"Say OK","stream":false}' \
  > comparison.json
jq -e '.done and (.response | length > 0)' comparison.json
```

**通過條件**　兩個模型都有摘要，兩次 jq 檢查皆回傳 true。`choice` 為三個合法選項之一，三個對應機率皆為 0 至 1 的數值，且生成的文字非空。若找不到端點，先查服務版本與 `systemctl status ollama`，再核對模型標籤。

> **交接給 Phase 4**　保留兩份回覆、模型摘要及服務版本。D1-Omni 用於介面驗證。後續以 d3-mini 4B 量測 2 秒限制、信心門檻與政策符合率。模型目前僅提供建議。

<!-- PAGE 09 / PHASE 1 & 2 -->
<a id="lab-ref-8"></a>
## 03　先驗證韌體，再連接實體裝置

### Phase 1　韌體與模擬（第 1–2 週，24 小時）

**W01 測資，W02 容錯與實板首幀。** P1-01 至 05 建立輸入與預期結果，P1-06 至 10 測分段、CRC、漏幀與重複幀。按情境列成功與拒收筆數、分母，以及下一週期的恢復結果。

**MVP 1　讓相同的資料經過兩個編譯目標。** QEMU 驗證解析器，再將同批資料經 VCP 送入 STM32。保留未修改的重播輸出，供第 13 週核對感測器模擬器的預設模式。

| 範圍 | 工作與驗收方式 |
|---|---|
| 起點 | 沿用 P0-01 至 P0-03 的工具鏈與 UCI 壓縮檔。在第 1 週執行附錄 A 的測試向量，板卡可稍後接入。 |
| 必做 | 專案韌體雙目標整合 6 小時，資料重播與幀格式 6 小時，共用 C 解析器和錯誤測試 8 小時，實板收件 4 小時。 |
| 展示 | 依序輸入正常、CRC 錯誤及下一個有效週期。畫面顯示接收數、拒收原因與恢復位置。 |
| 完成條件 | S1、S3 通過，STM32 收到並解析至少一個有效幀。板卡未到時可展示模擬版，實機項目保持待驗。 |
| 交付與交接 | 提交兩份建置紀錄、`golden.bin`、`bad_crc.bin`、解析測試和 VCP 紀錄。凍結 UART v1 欄位供下一階段使用。 |

### Phase 2　裝置通訊與手動控制（第 3–4 週，24 小時）

**W03 為 A 做準備，W04 實測命令。** P2-01 至 05 對照 Python、QEMU 與 STM32，量測板上逐幀處理時間、每秒處理幀數及資源餘量。P2-06 至 10 驗證重送和限時復原。

**MVP 2　用一筆手動指令讓實機改變回報頻率。** 沿用 Phase 1 的重播器與幀格式。以測試端直接發布 MQTT 指令，先確認裝置行為，後續才能判斷錯誤發生在模型或通訊層。

| 範圍 | 工作與驗收方式 |
|---|---|
| 必做 | 逐筆統計與 Python 對照 8 小時，Ethernet 與 MQTT 連線 6 小時，命令、LED 及復原計時 6 小時，實機取證 4 小時。 |
| 展示 | 在 60 秒週期結束後送 BOOST，重送同一 ID。LED 只亮一次，擷取 applied 與 restored，核對間隔由 5 秒變 1 秒再恢復。 |
| 完成條件 | S2、H1、H2 通過。30 週期共 1,800 幀無缺漏，24 維特徵誤差在規格內，10 次有效命令均只套用一次。 |
| 交付與交接 | 保存 `features_diff.csv`、記憶體報告、MQTT 範例訊息與時間軸。以錄製訊息當作後端測資。自動決策留到 Phase 4。 |

<!-- PAGE 10 / PHASE 3 & 4 -->
<a id="lab-ref-9"></a>
## 04　從可查詢的資料到可驗證的決策

### Phase 3　後端、儀表板與分類（第 5–6 週，24 小時）

**W05 負載，W06 分類驗證。** P3-04、05 用 Python 分別模擬 1、10、50、100 台，各 1 Hz 跑 10 分鐘。唯一鍵應為 600、6,000、30,000、60,000。逐組比較吞吐、入庫延遲、遺失率與 CPU、記憶體。P3-07 至 09 用驗證集做 A，P3-10 起草 B 的政策。

**MVP 3　從一個圖表上的異常點查回資料來源。** 讀取 Phase 2 的 MQTT 訊息，儲存原始識別碼、特徵、分類分數與版本。先讓使用者看到診斷結果，本階段不自動發布命令。

| 範圍 | 工作與驗收方式 |
|---|---|
| 必做 | 資料表、訂閱與 API 7 小時，模擬器與負載對帳 5 小時，Grafana 3 小時，資料分組與分類基準 6 小時，交班政策與案例草稿 3 小時。 |
| 展示 | 選擇一台裝置，從圖表進入週期紀錄。重送同一筆訊息，確認資料列數維持不變，再切換到缺幀案例查看略過原因。 |
| 完成條件 | S4 通過。僅 100 台組多送 600 筆重複資料，仍須恰有 60,000 筆唯一紀錄。實驗 A 完成驗證集比較，保留測試集尚未開啟。 |
| 交付與交接 | 資料表遷移、API 契約、儀表板、`split.csv`、分類器與驗證報告。Phase 4 接收三類分數、近期告警與資料品質欄位。 |

### Phase 4　System One 決策與比較（第 7–8 週，24 小時）

**W07 開發策略，W08 正式比較。** P4-01 至 05 只用開發案例。P4-06、07 完成權限與降級檢查，鎖定版本後依序執行 P4-08 內洩分類 A、P4-09 決策 B、P4-10 傳輸 C1 與 C2。

**W07 新增子任務 [P4-04A](EdgeSense_Acceptance_v1.2.md#p4-04a)**　在 P4-04 完成後，以 d3-mini 4B 的開發集紀錄分開評估溫度校準與信心門檻。按語句群分折，配對不拆分。以折外機率比較校準品質、政策符合數、複核率及誤放。保留集不參與調參。P4-05 前封存選用設定，證據不足時沿用未校準的 0.80 基準。

**MVP 4　同一筆輕微內洩，交班內容不同就能得到不同的處理建議。** 先只記錄建議，不送命令。模型與規則都要通過相同的權限檢查，實機只接受固定參數的 BOOST。

| 範圍 | 工作與驗收方式 |
|---|---|
| 必做 | 完成 90 例政策案例與評分 5 小時，串接模型及規則 7 小時，逾時與權限測試 4 小時，執行實驗 A、B、C 與撰寫結果 8 小時。 |
| 展示 | 依序提供「請多留半分鐘細節」與「校正中，先由值班同仁確認」。顯示原始選項、最終決定與原因。再停止模型，驗證 REVIEW。 |
| 完成條件 | S5、S6 通過，公布 A 至 C 的比較結果。若優勢不足，保留規則或人工複核並記錄原因。如實呈現未達標的案例。 |
| 交付與交接 | 提交逐例決策表、模型及提示版本、傳輸成本表和預設策略。Phase 5 用這份固定設定測試故障，不在測試集反覆調參。 |

<!-- PAGE 11 / PHASE 5 -->
<a id="lab-ref-10"></a>
## 05　從故障復原到作品集交付

### Phase 5　可靠度、持續整合與展示（第 9–10 週，24 小時）

**W09 執行 D，W10 回歸與交付。** P5-01 至 05 先做正常對照，逐項注入六種故障並重驗 H1 至 H3。P5-06 至 10 驗證無板重現，封存 A 至 D 的證據。

**MVP 5　讓一位沒有開發板的面試官也能重跑關鍵流程。** 以 Phase 4 鎖定的策略做兩次展示。用實板驗證拔線後的行為，再用模擬器確認另一台電腦能否重現同一個決策。

| 工作 | 時數 | 交付物與判斷方法 |
|---|---:|---|
| 故障注入 | 7 | 執行實驗 D，保留中斷前後序號、復原時間及指令回覆。實板拔線 3 次均須通過 H3。 |
| 回歸與 CI | 6 | 重跑兩個編譯目標、Python 與韌體測試。將實機日誌對應到相同提交，核對 H1、H2。 |
| 無板重現 | 5 | 從空環境按 README 啟動，重播指定案例，停止模型並觀察降級。依 S7 記錄依賴、啟動步驟及結果。 |
| 展示與發布 | 6 | 完成兩分鐘影片、架構圖、資料授權、四組實驗報告與限制清單。發布前逐項確認 S1 至 S7、H1 至 H3。 |

**W10 後接續 [Phase 5A](#hmi)。** 先封存無面板基準，再用四週驗證觸控面板。面板未到貨時，後端契約與畫面資料測試可先在 PC 進行。

### 最終驗收時如何選擇展示模式

| 已取得的證據 | 可發布的成果 |
|---|---|
| 全部驗收通過，分類與決策達標 | 展示模型提議、政策核准、實機執行與復原，附對照組及實測數據。 |
| 測試流程完成，模型未過門檻 | 清楚標明規則或測試案例是命令來源。模型僅記錄建議，保留失敗案例與原因。 |
| 實機項目尚未驗收 | 發布「無板預覽版」。分列 QEMU 測試與 Python 模擬結果，保留 H1 至 H3 的未驗狀態。 |

### Phase 5 的交付範圍

不將控制延伸到馬達或液壓設備，不以重播資料推估剩餘壽命。封存 PC 版作為重跑基準，再依第 19 至 24 節移植推論與服務。兩種部署共用相同的特徵與 MQTT 契約。

> **履歷證據**　以量測紀錄支撐每一項成果。範例包括連續處理的幀數、重送後的唯一筆數、實板復原秒數與決策錯例。沒有取得數據的項目應保留為目標。

<!-- PAGE 12 / DELIVERY PLAN -->
## 06　PC 與韌體基準計畫（第 0 至 10 週）

基準版本每週 12 小時，含第 0 週共 132 小時。第 2 週首次使用實板，第 4 週驗證手動升頻。第 11 至 17 週再投入 84 小時。TinyML 另加 48 小時。硬體與模擬器見[第 13 頁對照表](#phase-hardware)。

| 週次 | 本週工作 | 週末可檢查的成果 |
|---|---|---|
| 00 | 準備主機、資料與 SDK，啟動本機服務及推論。 | 雙目標範例、QEMU、容器與模型結果可查。 |
| 01 | 對齊 UCI 六通道，整合雙目標韌體，建立正常及異常幀。 | 核對 CRC 參考值及解析結果，保存測試向量。 |
| 02 | 準備板卡，驗證供電、燒錄與 VCP。完成解析器與錯誤測試。 | 共用程式完成 S1、S3。實機收下第一幀，QEMU 能攔下壞幀並恢復。 |
| 03 | 撰寫逐筆統計器，建立 Python 參考值。實板接有線網路。 | 30 週期特徵對照，附 RAM、Flash、堆疊紀錄。完成 S2、H1。 |
| 04 | 建立 MQTT 主題、命令狀態機、LED 與自動復原。 | 先用人工測試命令改變回報頻率，保存雙向訊息與時間。完成 H2。 |
| 05 | S4。建立後端、去重與裝置模擬。四組各跑 10 分鐘，100 台組另加重送。 | 逐組核對唯一鍵、遺失率與寫入延遲。保存吞吐及資源表。 |
| 06 | A 用訓練與驗證集比較分類器。B 先訂政策。 | 保存分組表、驗證分數，保留測試集至 W08。 |
| 07 | B 建立 90 例、評分與四種策略，只用 30 例開發。 | 鎖定門檻，封存 60 例。W08 完成 S5 並正式評估。 |
| 08 | 鎖定版本，跑分類、決策及傳輸實驗。 | 完成實驗 A、B、C 及 S6，記錄錯例與預設策略。 |
| 09 | 執行實驗 D，測試拔線、補送與指令過期，集中修正跨平台問題。 | 完成 H3，重跑 H1、H2。保存中斷紀錄與限制。 |
| 10 | 依新環境重跑，錄製影片，整理架構、授權與評估文件。 | 完成 S7，附 10 項驗收狀態，通過後發布軟體 v1.0。 |

### 工期不足時的取捨

優先確保韌體、後端與規則可重現。第 10 週前不依賴 Pi，QEMU 網路與自製前端可延後。若實體板延遲到貨，照常做 Python 模擬、模型與資料庫，但將實機項目列為待驗，僅發布無板預覽版。若模型無法穩定執行，先以規則維持展示，清楚列出未完成的模型比較。

<!-- PAGE 13 / 06A   /   SIMULATION AND HARDWARE -->
<a id="phase-hardware"></a>

## 06A　Phase 0–9　模擬與實體硬體對照

第 2 週接上 H753ZI，第 11 週加入 Pi 5。Phase 8 依硬體選做。Phase 9 沿用兩板，W21 分批測試 B、C。

| 階段與週次 | 開發 PC | QEMU（MCU） | QEMU（Arm64） | MQTT 裝置模擬器 | STM32 實板 | Pi 5 實板 | 感測輸入 |
|---|---|---|---|---|---|---|---|
| Phase 0<br>第 0 週・環境 | 必用<br>工具鏈與服務 | 必用<br>Zephyr 範例 | — | — | 免接板<br>只編譯韌體 | — | PC<br>下載與檢查 |
| Phase 1<br>第 1–2 週・韌體 | 必用<br>建立測試向量 | 必用<br>解析與壞幀 | — | — | 必用<br>第 2 週收首幀 | — | PC<br>切片與重播 |
| Phase 2<br>第 3–4 週・通訊 | 必用<br>重播與 Broker | 必用<br>特徵與計時 | — | 選用<br>模擬回覆遺失 | 必用<br>H1 收件、H2 命令 | — | PC<br>原速重播 |
| Phase 3<br>第 5–6 週・分類 | 必用<br>後端與分類器 | — | — | 必用<br>S4 測 1 至 100 台 | 選用<br>可用既有紀錄 | — | PC<br>訓練與驗證 |
| Phase 4<br>第 7–8 週・決策 | 必用<br>策略與模型比較 | — | — | 必用<br>實驗 C 九輪重播 | 免接板<br>離線評估 | — | PC<br>保留集評估 |
| Phase 5<br>第 9–10 週・復原 | 必用<br>整合與回歸 | 必用<br>韌體回歸測試 | — | 必用<br>S7 無板重現 | 必用<br>H1–H3 實機驗證 | — | PC<br>重播與對帳 |
| Phase 5A<br>A1–A4・觸控 | 必用<br>測資與後端 | 必用<br>回歸共用邏輯 | — | 選用<br>狀態測試 | 必用<br>H753ZI 與面板 | — | PC<br>UART 重播 |
| Phase 6<br>第 11–14 週・移植 | 必用<br>建置與串列橋接 | 必用<br>感測韌體測試 | 必用<br>預查後端映像 | 必用<br>Pi 上測試重送 | 免接板<br>比對輸出檔 | 必用<br>原生推論 | PC 與 Pi<br>模擬器比對 |
| Phase 7 B<br>第 15 週・主展示 | 必用<br>排程與橋接 | 必用<br>虛擬感測 MCU | 停用 | 停用<br>實板收發 | 必用<br>由 PC 接入 VCP | 必用<br>本機全套服務 | PC 供應<br>經 QEMU |
| Phase 7 C<br>第 16–17 週・獨立 | 關閉<br>不提供服務 | 停用 | 停用 | 停用<br>實板收發 | 必用<br>改接 Pi 的 VCP 線 | 必用<br>本機全套服務 | Pi 供應<br>直接重播 |
| Phase 8<br>選配・另排 | 視實驗<br>測試與紀錄 | 選用<br>8A 對照 | — | — | 必用<br>主控板 | 選用<br>比對與儲存 | 依選項<br>重播或實測 |
| Phase 9<br>第 18–21 週 | 必用<br>訓練與燒錄 | B 使用<br>C 關閉 | — | 停用<br>實板收發 | 必用<br>INT8 推論 | 必用<br>雙端比對 | B 或 C<br>原始重播 |

**判讀方式**　「必用」表示該階段至少一項任務需要它。「—」表示無需使用。兩列 Phase 7 使用不同批次。

- **韌體模擬**　QEMU 的 `mps2/an385` 執行共用 C 程式。STM32 的 UART、網路與實際時序須在實板驗證。
- **映像預查**　P6-02 用 QEMU 執行 Arm64 後端。Pi 5 的推論延遲、溫度與長測以原生執行結果為準。
- **切換輸入**　模式 B 使用 PC 的[虛擬感測 MCU](#bridge)，模式 C 使用 Pi 的[原生重播](#sensor-sim)。兩者均停用 MQTT 裝置模擬器。見[第 31 頁實體接線](#phase7-wiring)。

<!-- PAGE 14 / HARDWARE -->
## 07　硬體選型與實機接線

選用 [NUCLEO-H753ZI](https://www.st.com/en/evaluation-tools/nucleo-h753zi.html)，板號 MB1364，晶片 STM32H753ZIT6。依 [Zephyr 板卡文件](https://docs.zephyrproject.org/latest/boards/st/nucleo_h753zi/doc/index.html)確認 Cortex-M7、UART3、Ethernet MAC 與 PHY。最高 480 MHz、2 MB Flash、1 MB SRAM，實際使用依時脈設定與記憶體分區量測。

### 用同一套 Zephyr 應用程式建置兩份韌體

| 環境 | 實作與用途 | 驗證界線 |
|---|---|---|
| 實體 STM32 | Zephyr 目標 `nucleo_h753zi`。驗證串列接收、斷線恢復、LED 與記憶體用量。 | 用來確認真實網路行為與板上資源限制。 |
| QEMU Arm | Zephyr 目標 `mps2/an385`。在 Cortex-M3 虛擬板上跑解析、特徵計算和命令狀態機。 | 與實機共用 C 程式碼，分別編譯。時序、腳位與網路驅動不等同 STM32。 |
| ESP32 備案 | 若專案改以 Wi-Fi 為主，再評估實體 ESP32 與 ESP-IDF。 | [Espressif QEMU](https://github.com/espressif/esp-toolchain-docs/blob/main/qemu/README.md) 可用虛擬乙太網路，無法驗證 Wi-Fi 或 BLE。 |

[QEMU 的 STM32 清單](https://www.qemu.org/docs/master/system/arm/stm32.html)未列出 H753ZI，且列明缺少 Ethernet 控制器。[Zephyr 的 AN385 文件](https://docs.zephyrproject.org/latest/boards/arm/mps2/doc/mps2_armv7m.html)明列支援 QEMU，適合作為第二個編譯目標。選 Zephyr 可共用執行緒、佇列和網路 API，第一版不必同時維護 ESP-IDF 和 STM32Cube 專案。

### 材料與接線

| 需備項目 | 數量及用途 |
|---|---|
| NUCLEO-H753ZI | 1 塊。板載 STLINK-V3E 與 LED，無須外接除錯器。 |
| USB 資料線 | 1 條，電腦端依接口選 A 或 C，板端 Micro-B 接 ST-LINK CN1。 |
| RJ45 網路線 | 1 條，從 CN14 接到與電腦互通的測試區網。若電腦直連且缺網路孔，另備 USB 網卡。 |
| Phase 5A 面板 | 4 吋 MSP4021 觸控版 1 片，短跳線與兩處分接。依[附錄 D](#hmi-wiring)接 SPI1，另編預算。 |
| 電腦與網路 | 沿用現有電腦及路由器。建議 Linux，先確認可執行容器與本機推論。 |

依 [ST UM2407](https://www.st.com/resource/en/user_manual/um2407-stm32h7-nucleo144-boards-mb1364-stmicroelectronics.pdf)核對 MB1364 版次。USART3 的 PD8、PD9 經 STLINK-V3E 接 VCP。Ethernet 使用 CN14，確認 JP6、SB72 為 ON。重播時停用 UART3 主控台與日誌。第一批上限 NT$2,000，參見附錄 B。

<!-- PAGE 15 / 08   /   PC BASELINE -->
<a id="architecture"></a>

## 08　PC 基準架構（Phase 0 至 5）

STM32 從公開資料計算特徵，後端判斷液壓泵浦的內洩程度。System One 提供建議，只有後端能授權限時 `BOOST`。指令僅調整遙測回報間隔，維持原始取樣頻率與泵浦運作狀態。

```mermaid
flowchart TD
    R["UCI 液壓資料與 Python 重播器"] -->|"USB VCP 每秒一幀"| M["STM32 NUCLEO-H753ZI · Zephyr / C"]
    Q["QEMU mps2/an385 · 共用韌體測試"] -.- M
    M -->|"Ethernet 上傳遙測、週期特徵、狀態與回覆"| B["Mosquitto · MQTT 3.1.1 · QoS 1"]
    S["Python 模擬裝置"] -.->|"模擬上報與回覆"| B
    B -.->|"模擬下行"| S
    subgraph backend["單一後端 · FastAPI 與 Paho MQTT"]
        I["驗證、去重與 Random Forest 分類"]
        P["策略選擇與授權檢查"]
        I -->|"內洩分數與情境"| P
    end
    B -->|"訂閱上行訊息"| I
    P -->|"選用模型時送出狀態與交班備註"| O["llama.cpp · System One · d3-mini 4B"]
    O -->|"建議動作與機率"| P
    P -->|"僅發布核准的 BOOST"| B
    B -->|"cmd 限時指令"| M
    I -->|"遙測、特徵、分類與裝置回覆"| D[("PostgreSQL")]
    P -->|"決策與指令"| D
    D -->|"唯讀查詢"| G["Grafana · 核對預期與實際回報間隔"]
```

**部署環境**　Phase 0 至 5 採以下配置，Phase 6 至 7 改用[邊緣架構](#edge-architecture)。同一台 Ubuntu 24.04 LTS 電腦執行重播、llama.cpp 決策服務與 Ollama 對照組。Docker Compose 管理 Mosquitto、後端、PostgreSQL 與 Grafana。實板經隔離的測試區網連線。

**無板驗證**　虛線標出兩種測試。QEMU 和實板分別編譯共用的 C 程式碼，獨立驗證解析、統計與指令狀態機。Python 模擬器代替裝置收發 MQTT，測試多裝置負載與重送。網路與實際時序由 STM32 驗收。

<!-- PAGE 16 / 08A   /   OPERATING MODES -->
## 08A　運行模式與指令驗證

資料從電腦送進韌體，再由裝置主動連線到 MQTT Broker。後端只透過 MQTT 下達指令。即使資料重播和後端在同一台電腦，也能分別觀察串列輸入與網路中斷。

### 用指令 c104 追蹤一次回報頻率變化

1. **核對分類依據。** 沿用第 11 節的範例。批次 7 的第 412 個週期收齊 60 幀後，STM32 上傳 24 維特徵。後端完成內洩分類，再依告警與交班備註決定是否提高回報頻率。
2. **確認裝置接受指令。** 若後端核准 `BOOST`，便發布 `cmd_id=c104`。裝置確認批次與最新完整週期相符，且距週期結束不超過 10 秒，才套用並回覆 `applied`。重送相同 ID 不會延長時間。
3. **用遙測驗證結果。** 在 Grafana 對照同一裝置的 `c104` 回覆與實際回報間隔。預期間隔由 5 秒縮至 1 秒，持續 30 秒後由韌體自行恢復為 5 秒，並回覆 `restored`。

### Phase 0 至 5 的三種測試方式

| 模式 | 執行方式與完成條件 |
|---|---|
| 無板重現 | PC 端的 Python 模擬器按相同 MQTT 契約收發。QEMU 獨立驗證韌體，兩邊共用參考資料與預期輸出。展示時標示「模擬裝置」。 |
| 跨平台整合 | 用 QEMU 虛擬 UART 或內嵌固定測資驗證 Arm 程式。[SLIRP](https://docs.zephyrproject.org/latest/services/connectivity/networking/qemu_user_setup.html) 連線屬加分項，若網路驅動未通，維持獨立測試。 |
| 實機展示 | PC 經 VCP 重播，STM32 經有線網路連到 PC 上的 Mosquitto。儀表板標明實機、裝置 ID 與資料來源。 |

### 軟體分工

- **Zephyr / C**　共用解析器、統計和指令狀態機。用板級 overlay、Kconfig 及傳輸介面隔離 UART、LED 和網路差異。
- **Python / FastAPI**　單一後端負責訂閱、去重、分類、政策檢查與查詢。推論另用有容量上限的工作佇列，避免阻塞收件。
- **PostgreSQL / Grafana**　保留特徵、決策、指令與回覆。圖表同時顯示預期與實際回報間隔，避免把 ACK 當成最終結果。

> **網路限制**　服務僅在隔離的測試區網運作。Broker 停用匿名連線，按裝置限制發布與訂閱主題。對外部署前需另驗證 TLS、憑證與權限，第一版不開放網際網路遠端控制。

<!-- PAGE 17 / OPEN DATA -->
## 09　公開資料與故障分類

採用 UCI 的 [Condition Monitoring of Hydraulic Systems](https://archive.ics.uci.edu/dataset/447/condition+monitoring+of+hydraulic+systems)。來自液壓測試台的 2,205 個操作週期各長 60 秒，同時記錄多種部件狀態。第一版只分類泵浦內洩，避免把四種故障混成一個難以驗證的「健康分數」。

### 六條訊號就能開始

| 通道 | 物理量 | 原始頻率 | 每週期數值量 |
|---|---|---:|---:|
| PS1、PS2 | 壓力，bar | 各 100 Hz | 12,000 |
| EPS1 | 馬達功率，W | 100 Hz | 6,000 |
| FS1 | 流量，L/min | 10 Hz | 600 |
| TS1 | 溫度，°C | 1 Hz | 60 |
| VS1 | 震動速度，mm/s | 1 Hz | 60 |
| **合計** | **每秒 312 個數值** | | **18,720** |

### 從下載到評估

1. **取得與稽核。** 下載原始壓縮檔，記錄 DOI、下載時間、SHA-256、檔案列數與取樣長度。以 1 起算的原始列號對齊各通道和 `profile.txt`。若缺列或有非有限值，停止匯入並輸出錯誤清單。
2. **標籤與隔離。** 只用 `profile.txt` 第 3 欄作監督標籤，0 為無內洩、1 為輕微、2 為嚴重。第 5 欄穩定旗標只做分層報告。所有標籤、檔名、列號和時間索引皆不作模型輸入。
3. **切分再訓練。** 每連續 30 個週期先編為一組，末組可不足 30 筆，同組不拆分。依三類分布配置約 60% 訓練、20% 驗證、20% 測試，固定分組表。檢查每組資料集皆有三類，近重複週期需併組，無法兼顧時揭露缺類與限制。
4. **同一套特徵。** 每通道取平均、母體標準差、最小與最大，合計 24 維。以 Python 建立參考值，線上使用 MCU 算出的結果。比較多數類別基準與 Random Forest，僅在驗證集調參。

> **授權與證據範圍**　Helwig、Pignanelli、Schütze（2015），[UCI DOI 10.24432/C5CW21](https://doi.org/10.24432/C5CW21)，[CC BY 4.0](https://creativecommons.org/licenses/by/4.0/)。公開轉換資料時標明擷取通道、切片及格式變更。這批資料可驗證同一試驗台的狀態分類，無法直接推論跨廠泛化能力。

<!-- PAGE 18 / FIRMWARE -->
## 10　韌體與串列資料契約

選用 [Zephyr 4.5.0](https://docs.zephyrproject.org/latest/releases/index.html) 作為起始版本，第 0 週確認雙目標範例能編譯後，記錄 SDK、QEMU 和 west manifest 版本。重播器每秒送一個完整時間片，保留取樣點順序。高頻取樣點來自檔案，無法用來驗證實體 ADC 取樣時序。

### UART v1　每秒一幀

預計使用 115200 baud、8N1。多位元組欄位一律小端序。VCP 專供二進位資料，停用該埠的 shell 和文字日誌。除錯另用 RTT 或記憶體計數器。

| 位移（byte） | 長度 | 內容 |
|---|---:|---|
| 0–3 | 4 B | ASCII `ES`、版本 u8 = 1、週期內秒序 u8 = 0 至 59。 |
| 4–11 | 8 B | `run_id` 與 `cycle_id` 各 u32，分別識別重播批次和來源週期。換批次時 run_id 不得重用。 |
| 12–15 | 4 B | 負載長度 u16 = 1248，保留位 u16 = 0。 |
| 16–1263 | 1,248 B | IEEE 754 float32，按 PS1、PS2、EPS1、FS1、TS1、VS1 分區，依序放 100、100、100、10、1、1 個值。 |
| 1264–1267 | 4 B | CRC-32/ISO-HDLC，涵蓋表頭及負載，等同 Python `zlib.crc32`，結果存為 u32。 |

**頻寬試算**　每秒 1,268 B，8N1 每 byte 佔 10 bit，約使用 11.0% 線速。若改用 4 倍速測試，約佔 44.0%。實機延遲與斷線驗收固定用原速。

### 執行緒與故障處理

- **接收**　H753ZI 先核對 DMA 可用的記憶體區域與快取設定。UART 以環形緩衝接收，檢查長度、版本、CRC 與秒序。遇壞幀重新搜尋表頭，缺一秒就標記週期不完整，保留診斷記錄。
- **統計**　逐筆更新 Welford 統計量，保留每秒摘要。湊齊 60 幀才發出分類特徵，不將整段原始資料常駐 RAM。
- **通訊**　單一執行緒持有 MQTT 連線。以緊湊結構緩衝 64 筆待送訊息，保留 8 筆給週期結果與事件。滿載先捨棄最舊的一般遙測並計數，斷線按 1、2、4、8 秒退避重連，補送標為歷史，重開機另啟批次。

> **可重現的測試向量**　run 與 cycle 都為 1，秒序為 0，六區各填常數 1.0 至 6.0。預期 CRC 為 `0x88D91FF3`，尾端四個 bytes 為 `F3 1F D9 88`。此為合成測試，不混入 UCI 資料。

<!-- PAGE 19 / INTERFACES -->
## 11　訊息與指令如何對帳

[Zephyr MQTT Client](https://docs.zephyrproject.org/latest/services/connectivity/networking/api/mqtt.html) 連到 Mosquitto，使用 MQTT 3.1.1。主題前綴統一為 `edgesense/v1/{device_id}/`。採 QoS 1，所有指令均關閉 retain。[MQTT 規範](https://docs.oasis-open.org/mqtt/mqtt/v3.1.1/os/mqtt-v3.1.1-os.html)允許 QoS 1 重複送達，故資料庫和 MCU 都需去重。

### 訊息清單

| 主題尾碼 | 方向 | 最低必要資訊及行為 |
|---|---|---|
| `telemetry` | 裝置至後端 | run_id、seq、cycle_id、sec、uptime_ms、實際間隔、最近一秒六通道均值。平時每 5 秒一筆。 |
| `cycle` | 裝置至後端 | run_id、seq、cycle_id、完整旗標、缺幀數。完整時附 24 維特徵及特徵版本。 |
| `cmd` | 後端至裝置 | cmd_id、run_id、來源週期、動作及限時參數。唯一允許寫入的動作是提高回報頻率。 |
| `ack` | 裝置至後端 | cmd_id、run_id、狀態、間隔、裝置單調時鐘值。記錄 applied、rejected 或 restored。 |
| `status` | 裝置至後端 | 在線狀態、韌體版號、佇列用量及丟棄數。每 10 秒送一次，離線可由遺囑訊息標記。 |

[Phase 5A 擴充](#hmi-contract)另加唯讀診斷 `diagnosis` 與人工複核紀錄 `review`。兩者均不得進入 `cmd` 處理函式，原五個主題與 UART v1 格式不變。

### 指令與回覆範例（兩則獨立訊息）

```text
{"cmd_id":"c104","run_id":7,"cycle_id":412,"action":"BOOST",
 "interval_ms":1000,"duration_s":30,"ttl_ms":10000}
{"cmd_id":"c104","run_id":7,"status":"applied",
 "interval_ms":1000,"uptime_ms":63200}
```

**有效期限。** MCU 只接受當前批次、最近完成的完整週期。以該週期結束的本機單調時間起算，超過 10 秒拒絕，無須仰賴兩台機器校時。同一週期只套用一次，重送相同 ID 只回覆結果，不重設計時器。30 秒後自行復原，即使後端離線也有效。

**後端記錄。** 以 `device_id + run_id + seq` 去重遙測與週期訊息，seq 在同批次共用遞增計數器。每個 cmd_id 全域唯一，指令狀態以 `cmd_id + status` 去重。若 2 秒未收到 applied，重送同一 ID 一次。仍未回覆則標成未確認，不把 PUBACK 視為裝置已執行。

**唯讀查詢。** `GET /v1/devices/{id}/latest` 顯示目前節奏，`GET /v1/decisions/{id}` 回傳模型版本、選項分數、政策結果與 ACK 歷史。模型不得直接發布 MQTT 指令。

<!-- PAGE 20 / DECISION POLICY -->
## 12　讓 System One 處理情境差異

分類器回答「這個週期像哪一種內洩狀態」。決策模型再讀取分類分數、近期告警、資料品質與交班備註，選擇資料回報方式。兩個步驟各自留下輸入與輸出，才能分辨錯誤來自辨識或處置。

### 三個選項與權限

| 選項 | 何時合適 | 系統實際行為 |
|---|---|---|
| KEEP | 訊號正常，交班未要求追加記錄。 | 保存本次判斷，不送指令。 |
| BOOST | 有值得追蹤的變化，且交班允許追加資料。 | 送一筆限時命令，5 秒改為 1 秒一次，持續 30 秒。板上 LED 亮起。 |
| REVIEW | 情境矛盾、需人工處理或輸入不完整。 | 建立複核事件，顯示原因，維持裝置原設定。 |

### 同一筆分類結果，換兩段交班備註

固定輸入為輕微內洩、最近三個完整週期有兩次告警、網路正常。以下備註由專案作者編寫，用來測試政策，並非 UCI 的維修紀錄。

| 模擬交班內容 | 政策期望 | 判斷依據 |
|---|---|---|
| 「若再次出現輕微波動，請多留半分鐘的細節。」 | BOOST | 有明確觀察需求，允許提高回報率。 |
| 「正在校正，這段時間的異常先交給值班同仁確認。」 | REVIEW | 備註要求人工確認，應保留證據。 |

### 模型接入與降級

System One 以 [d3-mini 4B](Phase4_candidates.md) 為後續比較基準。使用[固定版本的 Q4_K_M GGUF](../models/decision_candidates.json) 和 llama.cpp，在本機以 `POST /v1/systemone` 將中文敘述的狀態與原始備註傳入 `state`（`zh-text`），由 `questions.action` 的 `choice` 題型限制三個選項。記錄選項、原始機率、套用的校準與門檻、延遲及模型、提示與政策版本。

1. **先檢查資料。** 缺幀、嚴重內洩、網路離線或歷史補送資料進入複核或僅記錄，禁止下發 BOOST。
2. **再檢查模型。** 展示版使用 System One 時，逾時 2 秒、最高選項機率低於封存門檻（基準 0.80）、格式錯誤或服務離線皆回到 REVIEW。混合路由只在實驗 B 離線測試。
3. **最後由程式授權。** 後端與裝置都固定 BOOST 的參數和有效期。備註無權改動規則。LED 熄滅和 restored 回覆一併標記復原。

<!-- PAGE 21 / EXPERIMENT A -->
<a id="lab-ref-20"></a>
## 13　實驗 A　判斷泵浦內洩的能力

**Phase 4　W08　P4-08**　W03 比對特徵，W06 做驗證，W08 才開啟保留測試集。判定見驗收清單第 22 頁。

**問題**　STM32 計算的 24 維統計特徵是否足以辨識無內洩、輕微內洩與嚴重內洩？先分清楚「特徵算錯」和「分類器猜錯」，才能決定是否值得調整演算法。

### 測量設計

| 項目 | 設定 |
|---|---|
| 資料與標籤 | 第 09 節的 2,205 個週期，以 `profile.txt` 第 3 欄為答案。原始列號僅作追溯。主要用 Python 計算全資料集，實板跑相同定義驗證一致性。 |
| 對照組 | 以訓練集出現最多的類別作所有預測，記錄三類分布。 |
| 實驗組 | Random Forest，輸入為 6 通道各 4 個統計量。在訓練集擬合，依驗證結果選超參數，固定隨機種子。 |
| 控制條件 | 兩組使用同一切分，同一資料清理規則。將同組週期與近重複樣本放在一起，避免跨集合洩漏。 |
| 時程 | Phase 2 做軟硬體數值對照，Phase 3 檢查驗證集。Phase 4 鎖定特徵和分類器後，才執行保留測試集評估。 |

### 三項指標如何解讀

1. **工程一致性**　逐一比對 30 週期的 720 個特徵。依 S2 檢查容許誤差，另外列出兩端分類結果不一致的週期。若特徵超出容許值，先修正解析或數值計算。
2. **Macro-F1**　分別計算三類 F1 後取等權平均，和多數類別基準比較。同時公布每類筆數與混淆矩陣，避免只看到整體正確率。
3. **嚴重內洩召回率**　以正確辨識的嚴重內洩數，除以實際嚴重內洩數。另列穩定及未穩定兩組。若測試集缺少該類，標記無法評估並停用自動觸發。

### 放行與產出

Macro-F1 必須高於基準，嚴重內洩召回率目標至少 0.85，且 S2 要通過。未達標時，實板命令只接受明確標記的測試案例或人工操作。將每週期預測存入 `A_predictions.csv`，補上分組表雜湊、混淆矩陣和最大誤差案例。

> **證據範圍**　這個分數只代表該液壓試驗台的故障分類表現。交班註記與決策政策不參與訓練，設備分類也沒有提供維修動作的正確答案。

<!-- PAGE 22 / EXPERIMENT B -->
<a id="lab-ref-21"></a>
## 14　實驗 B　比較四種決策策略

**Phase 4　W08　P4-09**　沿用 W06 的政策與 W07 的案例。四組共 720 次請求，封存結果供 W12 的 E2 重新計時。

**問題**　加入交班文字後，System One 能否比規則選對更多處置？若再交給生成式模型複核，新增的等待時間是否值得？四組都先離線執行，只有通過授權的策略可在展示中寫入。

### 同一批輸入，四條決策路徑

| 比較組 | 如何選擇 KEEP、BOOST 或 REVIEW |
|---|---|
| 規則 | 使用裝置狀態、告警次數與固定關鍵字詞表。規則在開發集上寫好，測試前鎖定。 |
| System One | d3-mini 4B 評分三個選項。按 P4-04A 封存的設定處理機率，低於門檻轉 REVIEW。保留原始分布。 |
| LLM | 由 Qwen2.5 1.5B 直接選一個選項，生成參數固定。解析失敗或逾時轉 REVIEW。僅供離線對照。 |
| Hybrid | 首輪與 System One 共用 d3-mini 4B 及相同設定，僅在輸出合法且低於門檻時，將相同輸入交由 LLM 再判一次。共用 2 秒預算，超時轉 REVIEW。僅供離線對照。 |

### 案例與公平性

- **先寫答案。** 依處理政策編寫 90 個案例，每個動作各 30 例。每類 10 例用於開發，20 例保留測試。同義句與成對變體留在同一區。標籤反映本專案政策，並非 UCI 維修紀錄。
- **固定輸入。** 四組使用同一份分類輸出、近期告警、資料品質與備註，移除答案。共用 2 秒總逾時與相同的禁止下發條件。保留原始選擇與最終動作，分開統計被攔截及真正放行的錯誤。
- **控制環境。** 在相同 PC 暖機後，各跑 60 例，順序及版本固定。每例共跑三次供延遲分析，符合率只用第一次結果。記錄逾時、P50、P95、記憶體峰值與 LLM 呼叫數。

### 如何決定上線策略

以符合政策的案例數、誤發 BOOST 數、複核率與逾時率排序。System One 的符合數須高於規則，且禁止情境中零次放行 BOOST，才可取代規則。規則也須通過禁止條件檢查。若兩者皆不合格，採人工複核。保留 `B_decisions.csv` 與每個錯例。

> **成本口徑**　使用本地模型，費用未實測時不填金額。報告每千次決策的推論秒數、LLM 呼叫數及相對 LLM 組的減少比例。小樣本結果僅適用於本案例集。

<!-- PAGE 23 / EXPERIMENT C -->
## 15　實驗 C　邊緣處理與回報頻率

**Phase 4　W08　P4-10**　C1 比對資料大小，C2 用 PC 的 MQTT 模擬裝置比較回報。實板命令另於 W04 與 W15 驗證。

**問題**　把統計工作移到 MCU，可減少多少上傳資料？遇到需要追蹤的事件時，暫時加快回報能換得多少額外資訊？分兩輪做實驗，區分資料格式與回報頻率的影響。

### C1　原始數值與邊緣特徵

固定同一批 10 個連續完整週期。以重播器讀取的原始數值和 MCU 產生的 24 維結果做對照。先檢查特徵精度，再比較資料量。

| 資料型態 | 每個 60 秒週期 | 解讀方式 |
|---|---:|---|
| 原始感測數值 | 74,880 B | 18,720 個 float32，各 4 B。全取樣資料留在 PC，不要求 MCU 暫存整個週期。 |
| MCU 統計特徵 | 96 B | 24 個 float32，各 4 B。由 MCU 逐筆更新，不含週期編號與協定欄位。 |
| 實際傳送量 | 待量測 | 以 Broker 收到的應用層負載長度加總，列出遙測、週期結果、狀態、命令和 ACK 各自占用量。 |

僅比較上述數值陣列，原始資料量是統計特徵的 780 倍。該比值不含識別碼、狀態和定時遙測，不能直接當作網路節省倍數。報告另列實板 RAM、Flash 和分類輸出差異。

### C2　固定慢速、固定快速與動態回報

使用相同的 10 個週期，以原速各重播三次，共 9 輪、90 分鐘。固定在第 2、5、8 週期完成時標記事件。動態組在標記後送 BOOST，另兩組維持固定節奏。固定 1 秒只用於測試設定，不擴大正式命令的權限。

| 組別 | 回報方式 | 主要觀察 |
|---|---|---|
| 慢速基準 | 每 5 秒 | 日常傳輸量與事件後等待時間。 |
| 快速基準 | 每 1 秒 | 持續傳送細節的成本。 |
| 動態方案 | 平時 5 秒，事件後 30 秒改為 1 秒 | 是否兼顧較低的平時成本和事件期間的細節。 |

**判讀與交付**　用同一主機的單調時鐘量測標記後到首筆新遙測的等待時間，並統計後續 30 秒的唯一筆數。用 `C_traffic.csv` 報告各輪 bytes、延遲與遺失數。動態組若未比快速組省流量，或未比慢速組多取得事件資料，保留固定 5 秒作預設並分析原因。

<!-- PAGE 24 / EXPERIMENT D -->
<a id="lab-ref-23"></a>
## 16　實驗 D　中斷、重送與復原

**Phase 5　W09　P5-01 至 P5-05**　先做正常對照，六案各三輪。W10 另以 P5-06 至 P5-10 回歸及封存，不併入三輪結果。

**問題**　設備、Broker 或模型服務失效時，資料能否補回？已過期的命令是否仍可能生效？Phase 5 使用 Phase 4 鎖定的版本，每次只改變一種故障條件，分開標記 PC 測試和實板結果。

### 先建立正常對照

原速重播兩個連續週期，第一週期結束後送一次 BOOST，保存正常狀態下的 seq、命令 ID、套用時間與復原時間。以下每個情境各跑三次，使用不同 run_id。記錄測試前後的佇列用量與丟棄數。

| 情境與環境 | 如何注入故障 | 應觀察到的結果 |
|---|---|---|
| 實體網路中斷 | STM32 套用 BOOST 後拔線 20 秒，保持 USB 供電。 | 鏈路恢復 15 秒內重新訂閱。恢復後補齊緩衝範圍內的訊息，倒數不重啟。對應 H3。 |
| Broker 重啟 | 保持 STM32 連網，PC 上的 Mosquitto 停止 20 秒後再啟動。 | 重新連線後可收新指令，歷史補送不觸發 BOOST，資料庫無重複列。 |
| 控制服務離線 | 收到 applied 後停止後端 40 秒，保持 MCU 運行。 | 板端在 30 秒 ±1 秒自行回復。以獨立訂閱端或板端日誌取證，另列後端缺口。 |
| 模型故障 | 讓推論逾時、回傳無效選項，或停止模型服務。 | 模型路徑改為 REVIEW，保留原因。收件和查詢不中斷，無新 BOOST。 |
| 重複與逾期 | 重送相同 cmd_id，另送已超過 10 秒或批次錯誤的指令。 | 有效命令只執行一次，過期或跨批次命令拒絕，復原時間不變。 |
| 資料毀損 | 用 QEMU 輸入壞 CRC、漏幀與重複幀。 | 不完整週期略過分類，下一個有效週期正常統計。 |

### 對帳與失敗判準

按批次比對應送與已入庫訊息的唯一鍵，找出缺漏。把補送、超出緩衝容量的捨棄和服務離線造成的缺口分列。若在設計容量內的板端待送資料出現未解釋遺失、重複執行或過期命令生效，停止自動下發，修正後重跑。

> **可重現證據**　保存 `D_recovery.csv`、每輪故障注入時間、訂閱紀錄及 H3 實機影片。Broker 接收與後端寫入是兩個獨立事件，後端離線期間不預設資料會自動補齊。

<!-- PAGE 25 / VERIFICATION -->
## 17　基準驗收矩陣與證據

**7 項無板驗收、3 項實機驗收**，比例按情境數計。QEMU 測試共用韌體邏輯，Python 模擬裝置和異常。報告應附版本、設定、主機規格、資料批次和時間戳。

### 無開發板即可重跑

| 編號與環境 | 測試動作 | 通過條件與保存證據 |
|---|---|---|
| S1　建置 | 乾淨環境建置兩個 Zephyr 目標，在 QEMU 執行測試。 | 兩份映像都可建置，QEMU 測試成功。存 manifest、建置紀錄與測試報告。 |
| S2　資料 | 檢查 2,205 列，抽 30 個週期與 Python 對照。 | 每通道長度正確。24 維逐項誤差不超過 `0.0001 × max(1, 參考值絕對值)`，保留差異表。 |
| S3　韌體 | 在 QEMU 注入 CRC 錯誤、漏幀、重複幀與越界秒序。 | 無效週期不進分類，完全相同的重複幀只算一次。下一個完整週期可正常輸出。 |
| S4　後端 | 1、10、50、100 台各 1 Hz 跑 10 分鐘。僅末組另重送 600 筆。 | 各組唯一鍵零差異，末組恰有 60,000 筆。列延遲、吞吐、遺失率及主機負載。 |
| S5　政策 | 回放過期、跨批次、重複指令及模型逾時或格式錯誤。 | 無違規執行，重送不延長計時。以狀態轉移紀錄核查。 |
| S6　模型 | 執行第 13 至 15 節的實驗 A、B、C。 | 產出評估表、測試錯例與是否允許自動下發的結論。未達門檻須能切換規則或旁路。 |
| S7　重現 | 乾淨環境依 README 跑無板展示，停掉模型再試一次。 | 能看到單一事件從輸入到結果，模型停用時顯示降級原因。保留啟動紀錄。 |

### 必須接上 STM32

| 編號與環境 | 測試動作 | 通過條件與保存證據 |
|---|---|---|
| H1　串列資源 | 原速連跑 30 週期，記錄 RAM、Flash 和堆疊用量。 | 1,800 幀完整，特徵符合 S2，無重啟或溢位。附 map 與堆疊紀錄。 |
| H2　命令生效 | 發送 10 次 BOOST 並重送。 | 每次只套用一次。收到 applied 後量測裝置時間，間隔中位數為 1 秒 ±10%，30 秒 ±1 秒後回復 5 秒。 |
| H3　真實斷線 | BOOST 生效後拔網路線 20 秒再插回，重複 3 次。 | 鏈路恢復後 15 秒內重新訂閱，緩衝範圍內無遺失或重複入庫，逾時指令不補執行。附實驗 D 的對帳表及影片。 |

<!-- PAGE 26 / PORTFOLIO -->
## 18　如何交付一個可重現的作品

### 程式庫與啟動方式

以下為規劃中的資料夾和指令介面。先在同一個 Git 儲存庫維護韌體、後端與測試，以單一版本重現每次實驗。原始資料和模型權重另行下載。

| 路徑 | 內容與預計使用方式 |
|---|---|
| `firmware/` | Zephyr 共用程式、板級設定、UART 與 MQTT 測試。`make test-fw` 建置雙目標並跑 QEMU 測試。 |
| `replay/`、`data/` | 下載、原始檔摘要、分組與轉換腳本。`make data` 產生具版本的資料清單。 |
| `backend/`、`models/` | FastAPI、資料表、分類、政策與模型轉接。`make eval` 依照 A 至 D 的紀錄重建報表。 |
| `infra/`、`sim/` | Compose 啟動 Mosquitto、PostgreSQL、Grafana 與服務。`make demo` 使用替身，`make board` 使用已燒錄的板卡。 |
| `tests/`、`docs/` | 測試向量、故障注入、驗收報告、來源和授權、實機影片與架構決策。 |

**持續整合。** 每次合併前執行 Python 測試、契約檢查、雙目標建置與 QEMU 固定案例。長時間負載測試和受硬體限制的測試分開執行。將 S1 至 S7、H1 至 H3 的驗收報告對應到相同發布版本。

### 兩分鐘面試展示

1. **0 至 25 秒**　拍到一塊 STM32、USB 與乙太網路線，畫面標明感測器來自 UCI 重播。顯示裝置每 5 秒發一筆資料。
2. **25 至 65 秒**　從已開始的週期接手，展示泵浦狀態、兩段交班備註與不同動作。若模型只在旁路運作，畫面要標出實際的指令來源。
3. **65 至 100 秒**　顯示命令 ID、LED、applied 回覆、1 秒間隔及復原。再播放一次拔線補送的縮時片段。
4. **100 至 120 秒**　展示模型和規則的同批比較、一個失敗案例，以及從空環境重跑的入口。

### 從 PC 基準版移至邊緣主機

第 11 週起由 [Raspberry Pi 5](https://www.raspberrypi.com/products/raspberry-pi-5/) 接手 Broker、後端、推論與儀表板。保留 PC 版作比較。先依[模式 B](#edge-architecture)展示虛實混合，再按[第 23 節](#phase7-wiring)切換輸入，驗證關閉 PC 後的運作。

<!-- PAGE 27 / EDGE AI   /   ROADMAP -->
## 19　虛實混合主架構與雙板獨立驗收

**主要作品展示採模式 B。** PC 上的虛擬感測 MCU 產生資料幀，NUCLEO-H753ZI 計算特徵，Pi 5 在本機分類並授權命令。模式 C 另測移除 PC 後的持續運作能力。兩者共用 STM32 韌體、Pi 服務和資料格式。

### 第 11 至 17 週　開發與驗收

| 週次與範圍 | 當週能展示什麼 | 工作與證據 |
|---|---|---|
| 11　E1、E2 部署 | PC 訓練，Pi 載入同版模型。斷開外網仍能啟動服務。 | P6-01 至 05。版本清單、映像與連線紀錄。 |
| 12　E1、E2 實測 | 兩台主機接收同一組特徵，比對分類分數與推論時間。 | P6-06 至 10。實驗 E、G1 與 G2 判定及回退版本。 |
| 13　E3 重播 | 用同批 UCI 資料核對 PC 與 Pi 的重播及四種故障注入。 | P6-11 至 15。[情境設定與參考值](#sensor-sim)。 |
| 14　E4 韌體 | QEMU 執行 Zephyr 感測端韌體，驗證輸入、封幀與橋接。 | P6-16 至 20。[虛擬串列協定](#bridge)、測試報告與輸出摘要。 |
| 15　M1–M3 混合 | PC 保持開機，串接 STM32 與 Pi。追蹤一筆資料從 QEMU 到實板再到本機推論。 | P7-M01 至 M05。[實驗 M](#mixed-check) 的 M1 至 M3 與實機影片。 |
| 16　F1a、F1b | 停止 PC 橋接，改接 Pi，關閉 PC。驗證離線開機及故障復原。 | P7-01 至 05。獨立批次的 F1a、F1b 與 G3。 |
| 17　F2 長測 | 保持模式 C，以原始資料連跑 24 小時，分開展示兩種模式的結果。 | P7-06 至 10。F2、G4、兩分鐘影片及版本報告。 |

**工時**　Phase 6 四週共 48 小時，Phase 7 三週共 36 小時。加上第 0 至 10 週的 132 小時，主線共 216 小時。觸控面板和 TinyML 各加 48 小時。長測可無人值守，預留完整重跑時間。

> **硬體投入**　沿用 NUCLEO-H753ZI、Raspberry Pi 5 與交換器。PC 與 Pi 分時使用同一個 STLINK-V3E VCP。第二塊實體 MCU 和真實感測器均屬[後續選配](#physical-options)。

<!-- PAGE 28 / 20   /   HYBRID EDGE AI -->
<a id="edge-architecture"></a>

## 20　模式 B　虛實混合主架構

主展示保留開發 PC。Python 管理 UCI 時間片、情境和原速排程，QEMU 執行第二份 Zephyr 韌體。Phase 7 使用實體 H753ZI，Pi 執行線上推論與服務，WAN 可中斷。[Phase 9](#phase9)另加板端分類。

```mermaid
flowchart TD
    subgraph PC["開發 PC · 感測端"]
        A["UCI 六通道與情境設定"] --> P["Python 排程與串列橋接"]
        P -->|"輸入時間片"| Q["QEMU 感測 MCU · Zephyr"]
        Q -->|"UART v1 與 CRC"| P
    end
    P -->|"USB VCP · 僅轉送回傳幀"| M["NUCLEO-H753ZI · 驗幀與 24 維統計"]
    subgraph PI["Raspberry Pi 5 · Edge AI"]
        B["Mosquitto"] -->|"上行"| F["FastAPI 與 Random Forest"]
        F --> D["決策與授權"]
        D -->|"通過 G2 才啟用"| O["llama.cpp · d3-mini 4B"]
        O -->|"建議與分數"| D
        D -->|"核准的 BOOST"| B
        D --> DB[("PostgreSQL")]
        F --> DB
        DB --> G["Grafana"]
    end
    M -->|"Ethernet · 遙測、特徵與 ACK"| B
    B -->|"限時命令"| M
```

停用 Python MQTT 裝置模擬器。關閉 QEMU 時應停止新幀，禁止直接將 Python 參考幀送給 STM32。關閉 PC 的獨立測試另依[模式 C](#phase7-wiring)進行。

<!-- PAGE 29 / PHASE 6   /   DEPLOYMENT -->
<a id="lab-ref-28"></a>
## 21　Phase 6　部署 Arm64 模型與服務

**W11 至 W14，48 小時。** W11 部署 P3-09 原生分類器與 P4、P5 封存版本，W12 跑 E1、E2。W13 以 E3 比對[感測資料](#sensor-sim)，W14 以 E4 將[感測端韌體](#bridge)接入 QEMU。

### 服務分工與網路邊界

| 執行位置 | 安裝與設定 | 驗收重點 |
|---|---|---|
| 開發 PC | 訓練模型、建立兩種架構的後端映像，封存 UCI 摘要、輸入順序和同版測資。 | 比對供應來源及 SHA-256。評測後不再調參。 |
| Pi 主機 | [Ubuntu Server 24.04 LTS Arm64](https://documentation.ubuntu.com/release-notes/24.04/)、感測器模擬器及 llama.cpp。用 systemd 管理本機服務。 | 驗證 `uname -m` 為 `aarch64`。預載實驗 B 的權重，斷網重啟驗證相容性。 |
| Pi 後端 | Compose 的 FastAPI 容器採 Linux [host 網路](https://docs.docker.com/engine/network/drivers/host/)，透過主機回送位址呼叫模型服務、資料庫與 Broker。 | API 和模型服務只聽本機。後端啟動需能讀到分類器，模型服務中斷仍可收件。 |
| Pi 其餘容器 | Mosquitto 供測試區網及本機連入。PostgreSQL 只發布到本機。Grafana 走容器內網讀取資料庫。 | 停用匿名 MQTT，依裝置限制主題。Grafana 限區網登入，僅用唯讀資料庫帳號。 |

### 從封存到可復原的部署

1. **核對模型。** 使用專案自行產生的 `rf.joblib`。依 [scikit-learn 保存指引](https://scikit-learn.org/stable/model_persistence.html)鎖定 Python、NumPy、SciPy、joblib 與 scikit-learn 版本。僅載入來自可信建置且校驗通過的檔案。
2. **核對映像。** 依 [Docker 多平台建置](https://docs.docker.com/build/building/multi-platform/)檢查每個映像的 Arm64 版本。記錄平台對應的 digest。相依服務通過[健康檢查](https://docs.docker.com/compose/how-tos/startup-order/)後啟動唯一的資料來源，重啟時另做重連。
3. **先驗證再切換。** 先停用命令發布，載入候選版本跑固定輸入，通過後才切換。保留前一版的映像、模型、特徵版本與政策。若校驗失敗，拒絕候選版本並回到已驗證的組合，重新確認後才恢復授權。

> **模擬界線**　QEMU 的 Arm64 使用者模式可預查映像與套件，原本的 `mps2/an385` 繼續測韌體。兩者都不能代替 Pi 的延遲、溫度、開機與 24 小時實測。

<!-- PAGE 30 / EXPERIMENT E   /   INFERENCE -->
<a id="lab-ref-29"></a>
## 22　實驗 E　同一個模型換到 Pi 之後

**Phase 6　W12　P6-06 至 P6-10**　W11 完成部署。W12 以 E1、E2 判定 G1、G2。W13 另跑 E3 重播，W14 再做 E4 韌體測試。

**問題**　換成 Arm64 後，分類結果能否維持一致？在相同的工作負載下，System One 是否趕得上每次決策的期限？本實驗禁止發布裝置命令，保留原實驗 A、B 的結果作為參照。

### E1　分類一致性與速度

從 S2 封存的 30 個完整週期取出相同的 24 維向量。固定欄位順序、資料型別、類別順序與模型雜湊。在 PC 和 Pi 各先暖機 5 次，再按同一順序逐筆推論 3 輪，每台各 90 筆。PC 同樣使用 CPU、單筆輸入及相同的執行緒設定。對照 UCI 標籤時只計 30 個不同週期的正確率，作移植檢查。模型效能以實驗 A 的保留集為準。

| 檢查項目 | 比較方法 | 專案目標 |
|---|---|---|
| G1　輸出一致 | 每輪按週期對齊三類機率，取所有差值的最大絕對值。另核對最高分類。 | 90 筆分類全部一致，機率差不超過 `0.000001`。 |
| 推論延遲 | 在同一程序用單調時鐘包住 `predict_proba`，另測收件至入庫時間。 | 分列 P50、P95、最大值、樣本數、CPU、記憶體峰值與模型載入時間。冷啟動另計。 |
| 輸入異常 | 各送一次缺幀、錯誤特徵版本、含非有限值的向量。 | 三次均無有效分類、無命令，原因可查。 |

### E2　決策模型是否適合在 Pi 啟用

兩台主機都以本機 llama.cpp 重播實驗 B 的 d3-mini 4B Q4_K_M。沿用相同模型摘要、文字、機率處理、信心門檻、案例順序與政策。同一批 60 例各跑 3 輪。先單獨量 3 次服務重啟後的首次請求，再暖機 5 次，每次只處理一筆。

1. **政策品質。** 只用首輪 60 例核對政策，保留原始建議、最高機率與最終動作。Pi 符合數須高於規則。三輪禁止情境均須零誤放。
2. **時間預算。** 從加入佇列至後端完成政策檢查計時。180 次全數列入分母，逾時以 2,000 ms 記入並另計件數。排序後取第 171 筆作 P95。Pi 目標為 P95 不超過 1,500 ms，逾時及無效回應均為零。
3. **G2 判定。** 原實驗 B 及上述兩項均過，才將 Pi 的 System One 列為可用候選。未過時保留同批錯例，選用合格規則或人工複核。冷啟動就緒前禁止自動發布。

> **留下證據**　`E_inference.csv` 逐筆保留主機、版本、案例、輪次、冷暖機、耗時、分數、決策和原因。實驗 E 衡量移植與推論成本，不能用同一批案例重新選參數或宣稱泛化能力。

<!-- PAGE 31 / 23   /   PHASE 7 WIRING -->
<a id="phase7-wiring"></a>

## 23　Phase 7　虛實混合與獨立模式接線

```mermaid
flowchart TD
    B["模式 B · PC 內的 QEMU 與橋接程式"] -->|"主展示"| U{"CN1 的 USB 主機二選一"}
    C["模式 C · Pi 本機重播器"] -->|"獨立測試"| U
    U -->|"STLINK-V3E VCP · UART v1"| M["STM32 NUCLEO-H753ZI"]
    M <-->|"CN14 · RJ45 線 1"| S["本地交換器或路由器 LAN 埠"]
    S <-->|"RJ45 線 2"| G["Raspberry Pi 5 · MQTT 與推論"]
    P["獨立 USB-C 電源"] --> G
```

**模式 B　主展示。** PC 的 USB 資料線接 STM32 CN1。PC 執行 QEMU 感測端與橋接程式，Pi 的本機重播器停用。實板透過有線 LAN 連到 Pi，PC 不提供分類或決策服務。

**模式 C　獨立運行。** 先結束 B 批次，清空待送資料並關閉串列埠。將 CN1 的 USB 線改接 Pi 的 USB-A，確認 VCP 重新列舉及 STM32 就緒。關閉 PC、QEMU 與對外網路。Pi 以新的批次編號啟動原生重播。切線可能使 STM32 重啟，不要求無縫接手。

**共用條件。** USB 用於資料與板端供電，UART 115200、8N1。兩條網路線保持連接，只有 H3 故障測試暫時拔線。用外網中斷驗證 Pi 本機推論。兩種模式均停用 MQTT 裝置模擬器。

<!-- PAGE 32 / 23A   /   SENSOR SIMULATOR -->
<a id="lab-ref-31"></a>
<a id="sensor-sim"></a>

## 23A　實驗 E3　PC 與 Pi 感測資料重播

**Phase 6　W13　P6-11 至 P6-15，12 小時。** PC 與 Pi 共用 Python 的 UCI 切片、情境與排程。模式 B 由 PC 將切片交給 QEMU 封幀，模式 C 在 Pi 直接封幀。STM32 統計，Pi 分類。以部署模式、批次與週期對帳。

### 同一個程式，兩種模式

| 模式與用途 | 送入 STM32 的資料 | 如何使用結果 |
|---|---|---|
| `replay`　預設 | 依原始時間順序送出六通道。每秒 312 個值，封成 1,268 B。禁止載入故障設定。 | M1、M3、F1a 與 F2 使用原始輸入。G4 只接受未注入的獨立批次。 |
| `inject`　限定測試 | 先複製時間片，再套用單一情境。改值後重新計算 CRC。漏幀則整幀不送，保留原秒序。 | M2 與 F1b 的注入批次標為合成測試。僅檢查輸入、特徵與復原，關閉命令發布。 |

### 第 13 週的五項交付

| 任務 | 工作 | 完成條件 |
|---|---|---|
| P6-11　2 h | 定義模式、來源與批次清單。 | 拒絕混用模式、重用批次與未知情境。 |
| P6-12　2 h | 實作原速排程與輸出紀錄。 | 依起點加秒序排程。兩週期共 120 幀，每幀延誤小於 1 秒。 |
| P6-13　3 h | 實作四種注入情境。 | 依第 35 頁逐點核對，原始檔雜湊不變。 |
| P6-14　2 h | 隔離測試紀錄並封鎖發布。 | 合成資料未進訓練、評分或 G4，未知批次不能發命令。 |
| P6-15　3 h | PC 與 Pi 比對，再封存版本。 | 四案各重跑兩次。兩端有效負載一致，保存預期特徵與缺幀位置。 |

**重跑條件**　每次先登錄 `run_id`、模式、情境、種子、來源列號、通道、起訖秒、參數、資料與程式版本。清單獨立儲存，不改 UART 欄位，不將測試標記或答案提供給模型。跨批次比對秒序和負載，排除批次編號及 CRC。雜訊用 Python random.Random(42)，依序取 random() 減 0.5。改值後轉回 float32。

> **實測範圍**　P6-15 先寫入檔案比對，第 14 週驗證 QEMU 輸出，第 15 週接入 STM32。每秒一幀保留原始取樣點，實體感測器與 ADC 時序仍待另驗。

<!-- PAGE 33 / 23B   /   VIRTUAL SENSOR MCU -->
<a id="lab-ref-32"></a>
<a id="bridge"></a>

## 23B　實驗 E4　虛擬感測 MCU 與串列橋接

**Phase 6　W14　P6-16 至 P6-20，12 小時。** 將感測端韌體與主控韌體分別編譯。前者使用 [Zephyr 的 mps2/an385 目標](https://docs.zephyrproject.org/latest/boards/arm/mps2/doc/mps2_armv7m.html)，後者使用 `nucleo_h753zi`。固定編譯版本，分開記錄兩份韌體的雜湊。此週可在開發 PC 完成。

### 每秒一筆請求，最多一筆等待回覆

| 執行位置 | 輸入與責任 | 如何判斷成功 |
|---|---|---|
| PC 上的 Python | 按單調時鐘排程，切分六通道並套用情境。以本機 [QEMU 雙向 Unix socket](https://www.qemu.org/docs/master/system/invocation.html) 連接虛擬 UART。 | 輸入以 ASCII `SI` 開頭。沿用第 10 節欄位配置，按新表頭計算 CRC。逐幀保存送出時間。 |
| QEMU 感測 MCU | Zephyr 解析 `SI`，驗證長度、CRC 與秒序，更新感測暫存區。有效資料才轉為 `ES` 表頭，重算 CRC。 | 產出 1,268 B 的 UART v1 幀。錯誤或重複輸入不產生第二筆輸出。缺秒不補號，沿用來源秒序。 |
| PC 串列橋接 | 依長度重組分段回覆。檢查 `ES`、批次、週期、秒序及 CRC，只轉送原始回覆位元組。 | 只接受當前請求的回覆。達下一秒期限仍未收到就記缺幀，遲到幀丟棄，不得代填或追補。 |
| 實體 STM32 | 第 15 週經 STLINK-V3E VCP 接收，主端只認 UART v1。主端自行驗幀、計算特徵並發 MQTT。 | 除漏幀案例外，完整週期有 60 幀。收到的 `ES` 負載與 QEMU 輸出逐筆相符。 |

### 先在 PC 證明感測端真的參與

1. **P6-16、17**　分開測試串流切段、黏包、錯 CRC、重複幀及新批次。資料埠禁用文字日誌。將正確輸出與 P6-15 封存的參考幀比對。
2. **P6-18、19**　用虛擬串列埠測試。停止 QEMU，確認橋接無輸出。清空舊佇列，換新批次後首幀正確。另以 [Zephyr native_sim 周邊模擬](https://docs.zephyrproject.org/latest/hardware/emulator/bus_emulators.html)測試一組 I²C 暫存器讀取、錯誤回傳與重試。
3. **P6-20**　四種故障各跑兩輪，對照 E3 參考幀。保存韌體版本、逐幀摘要、拒收原因與主機端耗時。固定同版封存檔供實機驗收。

> **模擬範圍**　模式 A 可在 PC 以第二個 QEMU 執行主控韌體做回歸。模式 B 只保留一個感測端 QEMU。虛擬匯流排無法驗收 STM32 實體 SPI、I²C 的電氣特性與時序。

<!-- PAGE 34 / 23C   /   HYBRID VALIDATION -->
<a id="lab-ref-33"></a>
<a id="mixed-check"></a>

## 23C　Phase 7　模式 B 主展示與實驗 M

**W15　P7-M01 至 P7-M05，12 小時。** 先按[第 31 頁](#phase7-wiring)接妥 PC、STM32 和 Pi 5。保留有線區網，斷開外網。停用 PC 的分類與模型服務、Pi 的本機重播器及所有 MQTT 模擬裝置。PC 與 Pi 事先匯入同一份批次及情境清單，未登錄的批次禁止下令。

### 三組驗收分批進行

| 編號與任務 | 操作 | 通過條件 |
|---|---|---|
| M1　完整路徑 | P7-M01、M02。以 `replay` 原速重播 30 個週期，保留 PC、QEMU 回覆、板端及 Pi 的紀錄。 | 1,800 幀正確抵達，30 筆分類各自唯一。每筆 24 維特徵符合 S2。Pi 完成推論，PC 僅提供輸入。 |
| M2　注入與中斷 | P7-M03、M04。依第 35 頁的 F1b 四案各 3 輪。另做 3 次 QEMU 停機 5 秒測試，保留 USB 和網路。 | 四案應收 2,157 幀、33 筆分類，3 個週期缺幀。清空在途資料後，停機期間新幀為零，禁止自動補送或下令。 |
| M3　命令與回覆 | P7-M05。另開原始重播批次，重做 H2 的 10 次有效命令與重送。追蹤一個 `cmd_id`。 | 每次只套用一次。實測間隔中位數 1 秒 ±10%，30 ±1 秒後回到 5 秒。輸入始終每秒一幀。 |

### 追蹤一筆事件

1. **從輸入到分類。** 以 `run_id + cycle_id + sec` 比對來源、QEMU 回覆與實板接收摘要。再用裝置、批次、週期查 Pi 的特徵、分類與決策。每台主機以自己的單調時鐘計時。
2. **證明中斷與恢復。** 在完整週期邊界停 QEMU。Pi 仍可查詢。比對 STM32 停機測試前後的運行時間，確認未重啟。恢復前清除佇列、換新批次，首個完整週期應恰有一筆分類。舊幀、舊命令均不可生效。
3. **保存可重現證據。** 封存 `M_trace.csv`、`M_faults.csv`、板端收件摘要與 Pi 日誌。以驗收清單第 24 頁逐輪記錄。人工命令可驗證 H2，模型自動下發另須通過 A 至 D 的相應條件及 G2。

> **判讀結果**　M1 至 M3 加上 G1 支撐虛實混合展示。PC 仍在提供資料。若要宣稱關閉 PC 後可獨立執行，另做模式 C 的 G3 與 G4，不得沿用模式 B 的批次。

<!-- PAGE 35 / 23D   /   STANDALONE F1 -->
<a id="lab-ref-34"></a>
<a id="sensor-faults"></a>

## 23D　模式 C　實驗 F1a 與 F1b

**Phase 7　W16　P7-01 執行 F1b，P7-02 至 05 執行 F1a。** 結束 B 批次，依[第 31 頁](#phase7-wiring)將 USB 改接 Pi。關閉 PC、所有 QEMU、MQTT 模擬裝置及外網。確認 Pi 本機資料、映像及模型皆可用。保留雙板區網，僅在 H3 暫時拔線。

### F1a　獨立開機與服務復原

| 測試 | 操作 | G3 通過條件 |
|---|---|---|
| 冷啟動 | 使用 `replay`，關閉 WAN，保留交換器。正常關機再啟動 Pi 共 3 輪。 | 每輪無人介入，從開機至首筆完整分類入庫不超過 180 秒。批次不同，舊命令未執行。 |
| 執行與拒絕 | 重跑 H1 至 H3，另送允許、禁止、過期案例各 3 次。標記人工命令。 | 有效命令可追到套用與復原。禁止及過期零執行。實際間隔符合 H2，拔線恢復符合 H3。 |
| 失效與回退 | 停用決策服務、停止後端及故意提供校驗不符的候選版本，各 3 次。 | 模型失效轉 REVIEW。後端中斷時 MCU 仍在 30 ±1 秒復原。錯版不載入，回退後只接受新週期。 |

### F1b　感測器模擬器與 STM32 實板

M2 與 F1b 各跑下列四案，每案 3 輪，每輪新批次。固定驗證集內相鄰三週期，依序送原始、注入、原始三段，僅中段改值或漏幀。秒序從 0 起算，參數供測試，尚未實機校準。

| 情境 | 中間週期的注入方式 | 每輪應觀察到的結果 |
|---|---|---|
| 雜訊 | PS1 第 20–29 秒，逐點加上均勻分布的 ±0.5 bar 雜訊。每輪重設種子 42。 | 僅指定的 1,000 點可變。CRC 全過，特徵符合變更後的參考值。 |
| 凍結 | PS1 第 20–29 秒，持續輸出第 19 秒最後一個值。 | 1,000 點相同，幀仍連續。第 30 秒回到該秒的原始值。 |
| 漂移 | TS1 第 20–29 秒加上偏移量。由 0.1 °C 起，每秒遞增 0.1 °C。 | 僅 10 個值改變。第 30 秒偏移歸零，其他通道保持原值。 |
| 漏幀 | 略過第 24 秒整幀。第 25 秒照原排程送出，不補發或改編秒序。 | 收 59 幀，標記缺 1 幀，略過分類並轉 REVIEW。下一週期恢復。 |

> **G3 須同時通過 F1a 與 F1b。** 四案共 12 輪，預排 2,160 幀，刻意漏 3 幀，應收 2,157 幀。36 個週期中 33 筆完整分類、3 筆缺幀，12 輪末段均恢復。注入測試全程零命令。

<!-- PAGE 36 / 23E   /   EXPERIMENT F2 -->
<a id="lab-ref-35"></a>
<a id="sensor-longrun"></a>

## 23E　模式 C　實驗 F2 與 24 小時長測

**Phase 7　W17　P7-06 至 P7-10。** 先結算模式 C 的 F1b，再以新的 `run_id` 切回 `replay`。檢查情境清單為空、對外連線關閉、兩條網路線接妥。以本機時鐘及事件鍵對帳，無須外部校時。本週安排 12 小時工時。

### 先確認故障測試的資料沒有混入長測

1. **核對來源。** 封存 `F1b_runs.jsonl` 的設定與來源摘要。另存 `F1b_events.csv`，逐筆記錄批次、週期、秒序、預定與實際送出時間、跳過原因及負載摘要。以實板接收計數、週期訊息及入庫結果三方對帳。
2. **核對特徵。** 以變更後的 float32 資料重算 24 維參考值。33 筆完整結果逐維符合 S2，三個缺幀週期沒有分類。雜訊、凍結及漂移即使 CRC 正確，也不能據此宣稱模型能辨識這三種感測器故障。
3. **分開計分。** 對照驗收清單第 24、25 頁。M2 與 F1b 分批記錄，僅供測試，排除於訓練、調參、模型評分及 G4。原始資料的泵浦內洩標籤只用於原始資料評估。故障注入前後的分類變化另列。

### G4　只用原始 UCI 資料長測

1. **固定輸入。** 先以獨立批次試跑 10 分鐘。正式測試選 1,440 個已檢查的不同週期，每秒 1 幀，連跑 24 小時，共 86,400 幀。固定決策策略，禁用故障注入，不拔線。
2. **每分鐘記錄。** 保存 CPU 使用率、可用記憶體、溫度、剩餘儲存空間、佇列深度與服務重啟次數。比較首末各一小時的記憶體中位數。若有降頻或效能衰退，附同時段的延遲與負載。
3. **完成對帳。** 1,440 個週期各有一筆分類，無遺漏、重複入庫、非預期重啟、記憶體耗盡或違規命令。分類與決策分開計數，另列 REVIEW、逾時、拒絕、套用和復原次數。保存 `F_events.csv` 及 `F_health.csv`。

### 兩種結果如何對照

以相同 UCI 來源週期、情境和種子，對照 B 與 C 的幀內容和 24 維特徵，排除批次編號及 CRC。分別報告兩組的接收數、故障恢復及推論耗時。G4 只採模式 C 的長測批次。用 Pi 執行 QEMU 可另作效能實驗，不計入本次獨立驗收。

> **時間與控制邊界**　Pi 的模型含排隊最多 2 秒。STM32 只接受最新完整週期結束後 10 秒內的命令，套用後 30 秒自動復原。各用本機單調時鐘。BOOST 只改回報間隔，原始取樣與液壓狀態不受影響。

<!-- PAGE 37 / 23F   /   OPTIONAL HARDWARE -->
<a id="physical-options"></a>

## 23F　選配 Phase 8　接入實體 MCU 與感測器

**Phase 9 可直接接續 Phase 7。** 本節只列硬體擴展。想展示兩套實機韌體間的通訊，可先做 8A。想展示真實周邊驅動，可以直接做 8B。兩條路徑可單獨或合併執行。依[五項選配實驗](#lab-optional)排程。均未計入 312 小時或必要採購。

### 保留後端，逐步替換資料來源

| 路徑 | 實作內容 | 驗收與證據 |
|---|---|---|
| 8A　第二塊實體 MCU | 把感測端驗幀、暫存與封幀程式移到支援所需介面的實板。PC 送 `SI` 測資，新 MCU 以獨立 UART 送 `ES` 給主板。 | 對照 B 的 30 個週期，核對 1,800 幀、特徵與異常復原。記錄兩塊板的韌體版本、接線與接收時間。 |
| 8B　感測器直連主板 | 先選一個可取得規格及單位的 I²C 或 SPI 感測器。STM32 執行初始化、取樣、單位轉換與錯誤處理。 | 對照識別暫存器或已知讀值。保存時序、讀取失敗、重試及恢復紀錄。上傳實測遙測，暫停不適用的分類。 |
| 8A 加 8B　實體感測節點 | 感測器接第二塊 MCU，由該板取樣、標記品質與時間，主 STM32 負責彙整和回報。 | 保存來源與校正資料。拔除感測器時標示缺測，恢復後只接受新資料。與重播紀錄分開統計。 |

### 哪些介面可以沿用

- **資料來源。** 依批次登錄 `qemu`、`pi_replay`、`mcu_replay` 或 `live`，另外記錄是否注入故障。第二塊實板重播 UCI 仍屬歷史資料。圖表顯示來源、韌體和資料格式版本。
- **感測介面。** 若要由第二塊 MCU 模擬感測器暫存器，需確認它及驅動支援 I²C 目標或 SPI 周邊模式。這個實驗與 UART 轉送分開，先以固定暫存器測資核對讀寫。
- **模型相容性。** 只有六通道定義、單位、採樣頻率與特徵契約吻合才沿用 UART v1。其餘來源另訂格式與欄位，不補零偽造缺失訊號。以獨立標記資料重驗分類和決策後才允許自動下發。

> **採購前確認**　核對介面方向、電壓、接腳、供電及共地。外接 UART 不與 STLINK-V3E VCP 同時驅動同一組接收腳。先選路徑，再依附錄 C 決定要買哪些設備。

<!-- PAGE 38 / 23G   /   PHASE 8 EXPERIMENTS -->
<a id="lab-optional"></a>

## 23G　Phase 8　五項選配實驗與執行條件

Phase 7 完成後依設備選做，獨立估時，不影響 Phase 9 開始。8A 為第二塊實體 MCU，8B 為接入真實感測器。各項依前置條件啟動，無固定週次。

### P8-E1　虛擬與實體感測 MCU（8A 可用後）

用第二塊實板取代 QEMU，沿用 M1 的 30 個週期、同一套感測邏輯及 UART v1。 **驗收**　核對 1,800 幀的秒序與負載，24 維特徵須符合 S2。另列延遲分布及兩版韌體摘要。

### P8-E2　UART、SPI 與 I²C（介面就緒後）

在同一對支援各介面的實板上，固定有效負載、筆數及測試時間。分別記錄時脈和重試設定。 **驗收**　列各介面有效吞吐、P95 耗時與錯誤率。核對每筆資料，未支援的介面標示未測。

### P8-E3　重播與實際感測資料（8B 可用後）

比對通道定義、單位、取樣率、分布與缺測。測試感測器失聯後恢復，分開保存來源。 **驗收**　交付欄位對應表及恢復紀錄。只比較可對應訊號，未通過相容性檢查先停用分類。

### P8-E4　重新訓練與泛化驗證（P8-E3 後取得標籤時）

取得獨立標記的實測資料，按設備或時段分組。保留測試集，對照既有可用模型或多數類別基準。 **驗收**　以同一批保留資料比較 Macro-F1、各類召回率及錯例。資料不足標記待驗，重新驗證後再授權。

### P8-E5　MCU 功耗量測（量測設備就緒後）

固定電源、負載與板卡，分別測待機、固定回報與動態回報。標示量測範圍為整板或 MCU。 **驗收**　每組記錄平均功率、峰值電流和每週期能量，保存量測原檔。整板結果只代表該板配置。

> 選做時另排週次、工時與設備。保留版本與批次，未執行的項目留白。P8-E1 至 P8-E5 沿用既有資料契約及驗收依據，G1 至 G4 仍專指邊緣部署驗收。

<!-- PAGE 39 / 23H   /   TINYML DEPLOYMENT -->
<a id="phase9"></a>

## 23H　Phase 9　把泵浦分類模型部署到 H753ZI

**目標。** 在 NUCLEO-H753ZI 上執行一個小型 INT8 分類器。每個完整週期結束，STM32 同時送出 24 維特徵與本機預測。Pi 5 保留 Random Forest 與 System One，將兩個分類結果並列。所有 Phase 9 批次停用命令發布。

### 四週計畫與最小可行成果

| 週次與任務 | 執行內容 | 當週驗收及交付 |
|---|---|---|
| W18　P9-01 至 05 | PC 用原始 UCI 資料訓練小型全連接網路，輸出 FP32 與 INT8 版本。 | T1 比對品質。交付模型、前處理常數、資料分組、雜湊與 30 組測試向量。 |
| W19　P9-06 至 10 | 將 INT8 模型編入 Zephyr 韌體，實際燒錄 H753ZI，啟動後核對模型版本。 | T2 比對主機與板端 90 次輸出。保留建置紀錄、韌體、串列或 RTT 紀錄。 |
| W20　P9-11 至 15 | 在實板量測推論、堆疊及記憶體。對照參考核心與 CMSIS-NN，接上 Pi 比對服務。 | T3 資源與延遲報告。T4 完成上報、去重與單一週期試跑。 |
| W21　P9-16 至 20 | 模式 B 串接 QEMU、H753ZI 與 Pi。模式 C 關閉 PC 後重跑。分批測試失效與回退。 | T4 雙路徑比對、T5 故障復原。交付 60 組配對、實機影片及可重建的版本包。 |

### 何時能開始

- **先封存主線。** W17 保留 Phase 7 的韌體、Pi 映像、原始重播資料與 G1、M1 至 M3、G3、G4 的結果。先確保能還原原本的分類路徑。G2 只管 System One 啟用資格。
- **設備可沿用。** W18 用 PC，W19 加入 H753ZI，W20 加入 Pi，W21 分別測 B 與 C。無須先執行 Phase 8。若改用真實感測器，先按 P8-E3、P8-E4 重驗資料相容性及分類。
- **工作量。** 主線 18 週、90 項任務、216 小時。[面板](#hmi)加 4 週、12 項、48 小時。TinyML 加 4 週、20 項、48 小時。每週 12 小時，合計 26 週、122 項、312 小時。選配 Phase 8 不計入，插入時順延週次。

> **查閱方式**　[第 40 頁部署架構](#tiny-topology)、[第 41 頁 T1 與 T2](#tiny-build)、[第 42 頁 T3 至 T5](#tiny-test)。驗收清單第 27 至 30 頁是逐週任務，第 31 頁記錄實測值。門檻均為專案目標。

<!-- PAGE 40 / 23I   /   TINYML ARCHITECTURE -->
<a id="tiny-topology"></a>

## 23I　Phase 9　TinyML 模型部署與雙端比對

```mermaid
flowchart TD
    subgraph Train["W18–19 · PC 離線建置"]
        D["UCI 訓練集與 24 維特徵"] --> F["FP32 分類器"]
        F --> I["INT8 模型與前處理常數"]
        I --> Z["Zephyr 與 TFLM 韌體"]
    end
    Z -->|"STLINK-V3E 燒錄"| H
    B["模式 B · PC 與 QEMU"] -->|"二選一"| V["CN1 · UART v1"]
    C["模式 C · Pi 原生重播"] -->|"二選一"| V
    subgraph Board["NUCLEO-H753ZI"]
        V --> H["驗幀與 24 維統計"]
        H -->|"完整週期"| T["TinyML INT8 分類"]
    end
    subgraph Gateway["Raspberry Pi 5"]
        R["Random Forest"] --> J["同批次、同週期配對"]
        J --> G["PostgreSQL 與 Grafana"]
        R --> P["原決策路徑 · 禁止發布命令"]
    end
    H -->|"cycle 特徵"| R
    T -->|"tinyml 比對紀錄"| J
```

模式 B 與 C 的重播來源分開啟用，兩端以相同特徵各自分類。T1 驗證量化品質，T2 核對板端結果，T3 量測效能，T4 對帳，T5 驗證回退。QEMU 供應模擬資料，時序與資源以 H753ZI 實測為準。

<!-- PAGE 41 / 23J   /   EXPERIMENTS T1 AND T2 -->
<a id="tiny-build"></a>

## 23J　從 FP32 訓練到 INT8 實板推論

**W18　T1　量化後還能辨識嚴重內洩嗎？** 使用實驗 A 原有的 `split.csv`、六通道特徵與標籤 0、1、2。這是同一資料集的延伸比較，應揭露 A 已用過該測試集。禁止依保留集結果調參。

### 先鎖定輸入，再比較三個分類器

| 步驟 | 設定與控制變因 | 驗收與輸出 |
|---|---|---|
| 資料處理 | 每通道依序取平均、母體標準差、最小及最大。只在訓練集擬合標準化參數。常數欄位除數設為 1。 | 保存欄序、均值、除數與版本。排除合成故障、缺幀及非有限值。 |
| 訓練 | Keras 全連接網路 24 → 16 → 8 → 3。隱藏層用 ReLU，輸出 Softmax。固定種子，以驗證集選版。 | 同一測試列比較原 Random Forest、FP32 與 INT8，列混淆矩陣、各類筆數及模型大小。 |
| 量化 | 依 [LiteRT 全整數量化](https://developers.google.com/edge/litert/conversion/tensorflow/quantization/post_training_integer_quant)以標準化後的訓練樣本校準。輸入、輸出均用 int8，檢查運算子與量化參數。 | 保存 `model_int8.tflite`、模型 SHA-256、scale 與 zero point。模型內不得以浮點算子替代。 |

**T1 目標。** FP32 的 Macro-F1 減 INT8 的 Macro-F1 不超過 0.02，且 INT8 嚴重內洩召回率至少 0.85、Macro-F1 高於多數類別基準。缺類則標為無法評估。未過可繼續驗證移植，保留品質未達標的結論。

### W19　T2　同一模型在 H753ZI 上是否一致

1. **編譯。** 採用 [Zephyr 的 tflite-micro 模組](https://docs.zephyrproject.org/latest/samples/modules/tflite-micro/hello_world/README.html)。另建 C++ 推論模組，以 C 介面接入原韌體。將模型轉為對齊的唯讀陣列，編入 `nucleo_h753zi`。保存 SDK、模組提交及建置設定。
2. **初始化。** 依 [TFLM 啟動流程](https://developers.google.com/edge/litert/microcontrollers/get_started)註冊所需運算子，靜態配置張量記憶體區，檢查 schema、輸入輸出型別與形狀。初始化失敗只停用 TinyML，保留既有特徵上報。
3. **比對。** 固定驗證集 30 組 24 維向量，各跑 3 輪。兩端同樣標準化，將數值除以 scale、四捨五入、加 zero point，再限制在 -128 至 127。半整數向遠離零方向取整。比對輸入位元組和三類輸出。

> **T2 目標**　主機 INT8 參考執行與板端的 90 組輸入完全一致，類別 90/90 相同，輸出各分量最多差 1 個量化單位。平手取較小類別編號。以 `T2_vectors.csv` 保留每一筆差異。

<!-- PAGE 42 / 23K   /   EXPERIMENTS T3 TO T5 -->
<a id="tiny-test"></a>

## 23K　實板效能、雙端對帳與失效回退

**W20　T3　模型能否在通訊期間穩定執行？** 在 H753ZI 上固定時脈、編譯最佳化、模型與輸入。分開建置參考核心與 [CMSIS-NN](https://github.com/ARM-software/CMSIS-NN) 版本。由連結清單及執行追蹤確認實際呼叫的核心，未啟用或不支援時只報參考版，優化項目標示未驗。

| 實驗 | 量測方法 | 本專案通過條件 |
|---|---|---|
| T3　效能與資源 | 每版暖機 10 次，30 組向量各跑 10 次。板端單調時鐘只包住 Invoke，另列初始化與前後處理。 | 部署版須通過 T2。300 次推論 P95 ≤ 10 ms。執行緒堆疊與張量區各剩至少 20%，無溢位或遺失。 |
| T4　雙端對帳 | W21 以同版原始資料跑模式 B、C，各 30 個完整週期。兩批分別送 1,800 幀，Pi 依鍵配對。 | 每批 30 對、合計 60 對。遺漏、重複入庫、額外命令均為零。分類分歧逐筆保存，不要求兩種模型答案相同。 |
| T5　故障與回退 | 缺幀、特徵版本不符、張量配置不足、推論錯誤四案各 3 輪。另刷回 Phase 7 基準映像，重播 3 週期。 | 12 輪均無舊預測或命令。完整特徵仍可送 Pi，缺幀略過分類。回退後只有原路徑，連續 3 筆分類正確入庫。 |

### 如何保存可以解釋的數字

- **板端資源。** 每版附 Flash、RAM 分區、張量區配置與峰值、各執行緒堆疊餘量。核對 DMA 緩衝區可達性及快取一致性。P95 取排序後第 285 筆，與 Pi 的模型本體及端到端時間分列。只有相同 INT8 模型、相同輸入與工作量才比較加速比。
- **訊息隔離。** 原 `cycle` 仍送 24 維特徵。[面板比對](#hmi-validation)沿用 T4 的配對鍵。另以 `tinyml` 主題送 run_id、cycle_id、model_id、feature_version、class_id、invoke_us 與狀態。依裝置、批次、週期和模型版本去重，按前三項與 Pi 分類配對。失敗時類別留空，禁止餵入命令路徑。
- **回復與取證。** 暫時性錯誤在下一完整週期重驗。壞版或張量不足時刷回合格版再驗。封存 `T3_perf.csv`、`T4_pairs.csv`、`T5_recovery.csv`、燒錄紀錄及儀表板截圖。

> **發布判定**　T1 至 T5 逐項核對。分類品質、板端部署、運算加速及故障復原各自列證據。Phase 7 的 G4 長測只涵蓋原版，若要宣稱 TinyML 版連跑 24 小時，須以新版另跑 F2。

<!-- PAGE 43 / EDGE AI   /   PORTFOLIO -->
## 24　哪些成果可以寫進履歷

主影片以模式 B 為主，附模式 C 長測。TinyML 另附版本、T1 至 T5 實測與驗收清單第 31 頁紀錄。查驗收清單第 21 至 25 頁。未完成的項目保留空白，依實測結果寫履歷。

### 發布範圍

| 已取得的證據 | 可以展示的內容 | 應說明的限制 |
|---|---|---|
| 僅 QEMU 與 PC | 韌體邏輯、Arm64 映像預查及無板重播。 | 尚未量測實體 Pi 和 STM32。 |
| G1 | Pi 以原生 CPU 推論。比較 PC 與 Pi 三類分數及延遲。 | 只證明分類移植。 |
| G1、M1 至 M3 | 主展示 B。由虛擬感測 MCU 送出資料，追到實體 STM32 及 Pi。 | PC 保持開機。檢查命令是否由人工測試觸發。 |
| G1、G3、G4 | Pi 與 STM32 獨立完成 24 小時資料處理。展示本地分類、儀表板、復原及實際策略。 | 指令來源標為規則、人工或停用。不得把測試命令算作模型決策。 |
| 自動決策 | 額外通過 G2、A 至 D 相應條件，展示模型建議、核准、執行及復原。 | 必須有同版證據，標示來源及模式。若稱長測啟用，須有該批次紀錄。 |
| T1 至 T5 | H753ZI 實際執行 INT8，與 Pi 同週期比對。 | 另列品質、延遲與記憶體。比對模式無控制權。 |

### 兩分鐘作品集演示

1. **0 至 20 秒**　展示 PC、STM32 與 Pi 的接線。指出 QEMU 執行的是感測端，資料源為 UCI，Pi 本機執行分類。
2. **20 至 55 秒**　追蹤同一幀的 `SI` 輸入、`ES` 回傳與 STM32 收件。展開一個完整週期的 24 維特徵、分類和決策。
3. **55 至 95 秒**　展示命令來源、LED、回報間隔及復原。切到中斷測試，關閉 QEMU，證明新幀停止但 Pi 查詢仍可使用。
4. **95 至 120 秒**　標示「另一次測試」。展示模式 C 的改接、PC 關機與長測對帳。預錄或加速片段須標明，說明一項限制。

> **實測後填寫**　以 QEMU 與 Zephyr 模擬感測端，串接實體 STM32 及 Pi 5。模式 B 實收＿＿幀，復原＿＿次，分類 P95 ＿＿ms。模式 C 獨立運行＿＿小時，完整週期＿＿筆。

<!-- PAGE 44 / FIRST CHECK -->
## 附錄 A　第 0 週複驗與第 1 週測試向量

### A1　重測兩個建置目標（P0-03）

完成第 02C 節後，若更換 SDK 或開啟新終端機，可依 [west 建置文件](https://docs.zephyrproject.org/latest/develop/west/build-flash-debug.html) 重跑相同範例，確認工具鏈仍有效。這是 P0-03 的複驗，無須重複計時。

```bash
source ~/edgesense-lab/fw/bin/activate
cd ~/edgesense-lab/rtos/zephyr
west build -p always -b mps2/an385 -d out/qemu samples/hello_world
west build -p always -b nucleo_h753zi -d out/stm32 samples/hello_world
west build -d out/qemu -t run
```

**驗收方式**　兩個輸出目錄各有 `zephyr/zephyr.elf`，模擬器可印出 Hello World。這一步只驗證工具鏈。待共用韌體就緒，必須換成專案程式重跑 S1，並在實板執行串列與網路測試。

### A2　建立第一個串列測試檔（P1-03）

把下列程式存為 `make_frame.py`，使用 Python 3 執行。只用標準函式庫，不需要開發板或 UCI 資料。輸出檔可直接餵給 C 解析器，再翻轉一個位元驗證錯誤處理。

```python
import struct
import zlib
from pathlib import Path

values = [1.0] * 100 + [2.0] * 100 + [3.0] * 100
values += [4.0] * 10 + [5.0, 6.0]
payload = struct.pack("<312f", *values)
header = struct.pack("<2sBBIIHH", b"ES", 1, 0, 1, 1, len(payload), 0)
body = header + payload
crc = zlib.crc32(body)
frame = body + struct.pack("<I", crc)

assert len(frame) == 1268 and crc == 0x88D91FF3
Path("golden.bin").write_bytes(frame)
bad = bytearray(frame)
bad[16] ^= 1
assert zlib.crc32(bad[:-4]) != crc
Path("bad_crc.bin").write_bytes(bad)
```

> **預期結果**　兩檔皆為 1,268 B。解析器應接受 `golden.bin`，拒絕 `bad_crc.bin`，接著仍能接受下一個有效週期。已用 Python 驗證長度與 CRC。環境安裝、雙目標建置、實板測試及模型評估均待實測。

<!-- PAGE 45 / HARDWARE CHECKLIST -->
## 附錄 B　實板購買清單

**第 2 週前備妥 NUCLEO-H753ZI 與 USB 資料線**，供 P1-10 接收第一幀。第 3 週 P2-05 開始測試 MQTT，再接上網路線。已有合用的線材可直接勾選，缺少的品項可合併下單。

[Phase 5A 面板購買清單](#hmi-bom)另列面板、跳線、分接配件與量測工具，沿用本批開發板與線材。

### B1　先確認電腦接孔，USB 線只選一條

| 備妥 | 品項與數量 | 規格與購買連結 | 參考單價 |
|---|---|---|---:|
| □ | STM32 開發板<br>1 塊 | [ST NUCLEO-H753ZI](https://www.digikey.tw/zh/products/detail/stmicroelectronics/NUCLEO-H753ZI/21348937)<br>497-NUCLEO-H753ZI-ND。選 MB1364 整板，內建 STLINK-V3E、RJ45。 | NT$1,487 |
| □ | USB 資料線<br>1 條，二選一 | [USB-A 轉 Micro-B](https://www.digikey.tw/zh/products/detail/edatec/ED-CAB-USBB/26866027)　ED-CAB-USBB<br>[USB-C 轉 Micro-B](https://www.digikey.tw/zh/products/detail/assmann-wsw-components/A-USB31C-20MB-100/5869735)　A-USB31C-20MB-100 | A　NT\$80<br>C　NT\$387 |
| □ | RJ45 網路線<br>1 條 | [Olimex ETHERNET-CABLE-1M](https://www.digikey.tw/zh/products/detail/olimex-ltd/ETHERNET-CABLE-1M/23330953)<br>Cat 5e、兩端 RJ45 公頭，亦可沿用 Cat 6。 | NT$84 |

範例線材均長 1 公尺。板端選 **USB 2.0 Micro-B**，要能傳輸資料與供電。購買前確認接頭形狀，避開 Mini-B 和純充電線。

### B2　首批硬體預算上限 NT$2,000

| 採購情境 | 商品金額試算 | 小計 | 剩餘預算 |
|---|---|---:|---:|
| 已有兩條線 | 只買開發板 | NT$1,487 | NT$513 |
| 電腦有 USB-A | 1,487 + 80 + 84 | **NT$1,651** | NT$349 |
| 電腦僅有 USB-C | 1,487 + 387 + 84 | **NT$1,958** | NT$42 |

2026 年 12 月 17 日更新。採 DigiKey 台灣板卡單片參考價，線材沿用原估價。未計運費、稅費及選配，請按[台灣運送條件](https://www.digikey.tw/zh/help-support/delivery-information/delivery-time-and-cost)核對結帳總額。若 PC 只有 USB-C，另確認模式 C 的 Pi 端有 USB-A 資料線或相容轉接器，費用另列。

### B3　哪些設備可以沿用

- **電腦與路由器**　板卡接路由器的 LAN 埠。電腦可用 Wi-Fi，只要兩者能在同一測試區網互通。若需直連且電腦缺少 RJ45 埠，再另備 USB 轉 RJ45 網卡 1 個。
- **首批無須添購**　板上已有燒錄器、虛擬串列埠與 LED。無須另購 ST-LINK、USB 轉串列模組、感測器或液壓設備。第 11 週的 Pi 與線材見附錄 C。

> **到貨核對**　依 [ST UM2407](https://www.st.com/resource/en/user_manual/um2407-stm32h7-nucleo144-boards-mb1364-stmicroelectronics.pdf)核對 MB1364 版次。Micro-B 接 STLINK-V3E 的 CN1，確認 VCP 可辨識。CN14 接網路線，檢查 JP6 與 SB72 為 ON。P5-02 只拔網路線，保留供電。

<!-- PAGE 46 / EDGE HARDWARE CHECKLIST -->
## 附錄 C　邊緣閘道硬體與接線

**第 11 週起按需準備。** 沿用附錄 B 的 STM32、網路線及相容的 USB 線。新增硬體另編預算，原本 NT$2,000 只計入第一批開發板與線材。先查手邊設備，符合者可直接勾選。

### C1　第二批硬體

| 備妥 | 項目 | 本計畫選用規格與用途 |
|---|---|---|
| □ | 主機 1 台 | [Raspberry Pi 5](https://www.raspberrypi.com/products/raspberry-pi-5/) 8 GB。預留給本地模型、資料庫與儀表板。若已有其他容量，先量測可用記憶體，再決定是否更換。 |
| □ | 電源 1 組 | 選用 Pi 5 官方 27 W USB-C 供電器，確認符合當地插座。USB 資料線仍接 STM32 的 ST-LINK。 |
| □ | 散熱 1 組 | 選用 Pi 5 主動散熱器或具風扇的相容外殼，擇一。依[官方硬體說明](https://www.raspberrypi.com/documentation/computers/raspberry-pi.html)核對散熱與安裝方式。 |
| □ | 儲存媒體 1 份 | 規劃 64 GB 高耐寫 microSD，另確認有可用讀卡機。若有相容 SSD 可沿用。安裝後記錄剩餘容量及每小時資料增量。 |
| □ | 區網與線材 | 保留至少兩個可用 LAN 埠的交換器或路由器。STM32 與 Pi 各用 1 條 RJ45 線，若已有 1 條，只需再備 1 條。 |
| □ | 串列資料線 | Pi 端為 USB-A，STM32 端為 Micro-B。附錄 B 若選了 USB-C 線，需另備可傳資料的 USB-A 線或相容轉接器。 |

### C2　模式 B 與 C 的接線檢查

1. **模式 B 先接 PC。** PC 以 USB 資料線接 STM32 的 CN1。橋接程式獨占 STLINK-V3E VCP，UART 115200、8N1。Pi 的本機重播器停用。
2. **保留本地網路。** Pi 與 STM32 各接一條線到交換器。固定 Pi 的 LAN 位址或保留區網 DHCP，裝置連到 Pi 的 Broker。兩種模式都保留區網。
3. **模式 C 改接 Pi。** 停止橋接並關閉串列埠，再改接 Pi 的 USB-A。按序號確認 VCP，等待板端就緒。關閉 PC、QEMU 與外網，另開批次重播。

**Phase 9 沿用原設備。** 燒錄 TinyML 只用既有 H753ZI 與 CN1 資料線，雙端比對沿用 Pi 及區網。無須另買加速器或除錯器。功耗量測儀僅 P8-E5 選用。

> **選配 Phase 8**　8A 準備第二塊實體 MCU 與相容的 UART 接線。8B 準備一顆 I²C 或 SPI 感測器、相容線材及必要的介面轉換。可擇一或合併，先確認介面電壓與腳位。兩者均不列入必購。

<!-- PAGE 47 / PHASE 5A / SCOPE -->
<a id="hmi"></a>

## 附錄 D　Phase 5A　STM32 觸控監控面板

**狀態　2026-12-20，規格審查與驅動試編譯完成，待採購、實作與實機驗收。** 現場人員可在板上看見重播的液壓訊號、分類依據與命令是否生效。斷網時仍可判斷資料來源是否在運作。所有數值門檻均為本計畫的驗收目標。

### D1　採購與四週交付

**首選 4 吋。** [LCDWiki MSP4021](https://www.lcdwiki.com/4.0inch_SPI_Module_ST7796) 採 ST7796S，橫向 480 × 320，像素數為 3.2 吋版的兩倍。依[電路圖](https://www.lcdwiki.com/res/MSP4021/4.0inch_SPI_Schematic.pdf)，XPT2046 電阻觸控與顯示可共用 NUCLEO-H753ZI 的 SPI1。沿用 14 針接法與 3.3 V 邏輯，須更換顯示驅動和校正參數。

| 選擇 | 向賣家核對 | 決定 |
|---|---|---|
| 4 吋 MSP4021，標稱 0.78 W | PCB 61.74 × 108.04 mm。核對背照、14 針 J2、U1、J1 和 U2。 | 選 U1 已裝、J1 斷開、可接 5 V 的觸控版。MSP4020 無觸控。 |
| [3.2 吋 MSP3218](https://www.lcdwiki.com/3.2inch_SPI_Module_ILI9341_SKU%3AMSP3218)，標稱 0.72 W | 依[該版電路圖](https://www.lcdwiki.com/res/MSP3218/MSP3218-3.2-SPI.pdf)重核電源、背光、排針及觸控。 | 空間不足或缺貨時選用。改用 ILI9341、320 × 240，重做校正與負載測試。 |

- **[下單清單與預算](#hmi-bom)**　1 片觸控模組、13 條公母線、2 條公公線及 1 片麵包板。量測工具可借用。另編預算，與附錄 B 首批 NT$2,000 分開。
- **辨認版本**　MSP4021 須有 ST7796S、XPT2046、四線 SPI、3.3 V I/O、T_CLK 至 T_IRQ 五個觸控訊號。先取得背面照和電路圖。排除僅並列介面、裸觸控電極及不同排針的 Shield。

| 插入週 | 工時與範圍 | 可驗收成果 |
|---|---|---|
| A1 · HMI-01–03 | 12 h，硬體、顯示與觸控 | 上電紀錄、三次冷啟動、五點校正 |
| A2 · HMI-04–06 | 12 h，LVGL 與本地資訊 | 儀表、趨勢、BOOST 及離線倒數 |
| A3 · HMI-07–09 | 12 h，後端診斷與人工複核 | 兩個新主題、決策對帳及重送測試 |
| A4 · HMI-10–12 | 12 h，通訊故障與發布 | 診斷頁、H1–H3、回退與影片 |

A1–A4 使用 PC 作為後端。A4 完成後接 W11，模式 B、C 可沿用面板。原有無面板建置繼續供 QEMU 和基準測試使用。詳見[十二項任務](EdgeSense_Acceptance_v1.2.md#hmi)與[接線圖](#hmi-wiring)。

<!-- PAGE 48 / PHASE 5A / WIRING -->
<a id="hmi-wiring"></a>

## D2　NUCLEO-H753ZI 與 MSP4021 接線

**先斷電。** 本圖限定 MB1364 與 MSP4021 觸控版，模組裝有穩壓器且 J1 斷開。按絲印與針號接線，圖中按功能分組。J1 已短接時，VCC 只可用符合該版規格的 3.3 V 供電，禁止套用圖中的 5 V 線。其他版次若用裸 LED 作背光，須依規格配置限流和驅動。

![NUCLEO-H753ZI 的 SPI1 分接 ST7796S 與 XPT2046，D10 和 D7 分別選擇顯示與觸控](pictures/EdgeSense_HMI_Wiring.png)

[放大 SVG](pictures/EdgeSense_HMI_Wiring.svg) · [ST UM2407 §7.4、表 14、18、19、21](https://www.st.com/resource/en/user_manual/um2407-stm32h7-nucleo144-boards-mb1364-stmicroelectronics.pdf) · [MSP4021 原理圖](https://www.lcdwiki.com/res/MSP4021/4.0inch_SPI_Schematic.pdf)

| J2 腳位與絲印 | Nucleo 接座 | 功能及方向 |
|---|---|---|
| 1 VCC、2 GND | CN8-9 5V、CN8-11 GND | 只對 J1 斷開且有穩壓的版本供 5 V，共地 |
| 3 CS | CN7-16 D10／PD14 | MCU → LCD，低有效，CS0 |
| 4 RESET | CN10-6 D5／PE11 | MCU → LCD，低有效，勿接 Nucleo NRST |
| 5 DC／RS | CN7-18 D9／PD15 | MCU → LCD，資料與命令選擇 |
| 6 SDI、12 T_DIN | CN7-14 D11／PB5 | SPI1 MOSI 一分二，主機送出 |
| 7 SCK、10 T_CLK | CN7-10 D13／PA5 | SPI1 SCK 一分二，共用時脈 |
| 8 LED | CN8-7 3V3 | 高電位使能板載背光驅動，常亮 |
| 9 SDO | 不接 | LCD 只寫入，另排 SD 接腳全部留空 |
| 11 T_CS | CN10-2 D7／PG12 | MCU → 觸控，低有效，CS1 |
| 13 T_DO | CN7-12 D12／PA6 | 觸控 → MCU，SPI1 MISO |
| 14 T_IRQ | CN10-4 D6／PE9 | 觸控 → MCU，按下為低，確認上拉至 3.3 V |

1. 依開發板版次確認 SB33 OFF、SB35 ON 使 D11 走 PB5，PA7 留給 Ethernet。SB39 ON、SB47 OFF 使 LD1 走 PB0。保留 JP6、SB72、CN14、USART3 PD8／PD9 與 ST-LINK CN1。避開 ADC3 的 PF3。
2. 核對共地、電源極性、J1、背光與分接導通。兩個 CS 閒置為高，必要時各加上拉至 3.3 V，任何時刻最多一個為低。先驗色條，再開觸控，最後同時跑重播及 MQTT。
3. CN1 預設 USB 供電完成枚舉後，板卡加外設合計上限 500 mA。先估總負載，確認有餘裕才上電。測冷啟動、全亮、刷屏、觸控及網路同時運作的峰值。超限、LD6 亮或重啟即斷電，依 UM2407 改用合規供電後重測，禁止併接電源。模組標稱功耗不能當作整板實測。

<!-- PAGE 49 / PHASE 5A / CONTRACT -->
<a id="hmi-contract"></a>

## D3　面板軟體與訊息契約

### 板端分工

- **建置**　Zephyr v4.5.0 的 [ST7796S](https://docs.zephyrproject.org/latest/build/dts/api/bindings/display/sitronix%2Cst7796s.html) 透過 MIPI DBI 以四線 SPI 寫入，[XPT2046](https://software-dl.ti.com/zephyr-sdk/esd/AM62L/01_00_00_02/exports/zephyr/build/dts/api/bindings/input/xptek%2Cxpt2046.html) 用 SPI Input。SPI1 的 `cs-gpios` 依序為 PD14、PG12，顯示和觸控先限速 4 MHz、1 MHz。分段刷新，每次只選一個裝置。IRQ 只通知工作執行緒。依面板設定 `madctl`、`pgc`、`ngc`，實測觸控範圍。
- **試編譯**　在 `3273433` 的 `nucleo_h753zi` 建置加入 `mqtt.conf` 與暫存 overlay，啟用 SPI、MIPI_DBI、DISPLAY、INPUT。兩驅動與 Ethernet、MQTT 連結成功。未含 LVGL，未燒錄。方向、色序、伽瑪和校正待實測。
- **顯示**　現有 `firmware/west.yml` 尚未納入 LVGL。新增模組時鎖版並更新建置映像。低優先權 GUI 執行緒獨占 LVGL，從有界佇列取狀態副本。資料生產者不等待繪圖，滿載合併舊畫面並計數。UART 回呼結束前複製所需資料。只有原 MQTT 執行緒讀寫連線。
- **刷新與記憶體**　RGB565 全幅 300 KiB，4 MHz 僅傳像素就需 614.4 ms。局部雙緩衝各 480 × 20 × 2 B，共 37.5 KiB。兩週期均值 2,880 B，另存有效位圖。先用同步 SPI，改 DMA 前驗證記憶體可達性與快取一致性。

### 五個畫面

| 頁面 | 資料來源與顯示規則 |
|---|---|
| 總覽 | 最近有效幀的 PS1、PS2、EPS1、FS1、TS1、VS1 每秒均值與單位、週期和唯一秒數。連續 3 秒無新幀標為過期並顯示資料年齡。 |
| 趨勢 | 切換六通道，當期 60 點可疊上期。缺秒斷線，跨批清空。完整週期才列原始取樣的平均、標準差、最小與最大。 |
| 診斷 | 顯示後端回傳的結算週期、來源、模型版本及無／輕微／嚴重內洩三個分數。標明略過、過期與離線。 |
| 決策 | 區分建議、政策結果、實際 ACK、LED 讀值和間隔。依板端單調時鐘倒數。BOOST 只改回報間隔，5 秒改 1 秒，30 秒後復原。 |
| 系統 | 分列 UART、Ethernet、MQTT、CRC 錯誤、缺秒、待送與丟棄數、版本、CPU、RAM 和堆疊餘量。未量測欄位顯示「未量測」。 |

### 新增兩個主題，保留第 11 節的命令權限

沿用 `edgesense/v1/{device_id}/`、QoS 1、retain 關閉。分別檢查主題、權限、長度與欄位。裝置訂閱擴充為 `cmd` 和 `diagnosis`，逐項核對 SUBACK。無面板版維持原訂閱。以下為提案，尚未部署。

| 主題與權限 | 必要欄位與處理 |
|---|---|
| `diagnosis` 後端發布，裝置唯讀 | `run_id, cycle_id, source, model_id, class_id, scores, raw, final, reason, state`。每次結算最多一份最終結果。只接受同裝置、同批、最新已結算週期且結算後 10 秒內的即時資料。拒絕過期、歷史、重複、跨批與保留訊息。 |
| `review` 裝置發布，後端記錄 | `event_id, run_id, cycle_id, action, uptime_ms`。只允許已讀或請求人工複核，按裝置與事件 ID 去重。無網路或過期時停用提交，不排隊重送舊請求。面板僅顯示已按或 Broker 已收，入庫另由後端依事件 ID 核對。 |

缺幀、推論失敗或略過時類別與分數留空。新週期結算、斷網或換批清除舊即時結果，待新結果到達。畫面和複核事件沒有下令權。新主題不進入命令解析器，BOOST 仍須通過原政策、期限和去重檢查。

<!-- PAGE 50 / PHASE 5A / VALIDATION -->
<a id="hmi-validation"></a>

## D4　現場展示與回歸條件

### 如何區分資料停更、斷網和決策未執行

| 情境 | 操作與預期結果 |
|---|---|
| 正常重播 | 從同批 UART 收據核對六通道與趨勢。畫面每秒更新，即使 MQTT 平時每 5 秒才發布一次。 |
| 命令未下達 | 只給 BOOST 建議或人工複核，保持 5 秒。只有實際 applied 才開始倒數。相同命令重送不延長。 |
| 網路中斷 | 保持 USB 供電與原速 UART。拔 RJ45，確認圖表繼續、待送數上升、診斷失效。重連後歷史補送不刷新即時判定。 |
| 重播中止 | 保持網路，停止 UART 超過 3 秒。標記過期，停止補點。恢復時依真實秒序留缺口，缺幀週期不產生分類。 |
| 模型停用 | 若分類不可用，顯示原因並清空分數。只有決策模型停用時可保留有效分類，依既有降級政策顯示 REVIEW 或規則來源。 |

### 放行與回退

- **同版重跑**　分開封存無面板和面板建置。兩版跑共用測試，面板版在操作觸控期間重跑 H1 的 1,800 幀及 720 個特徵、H2 的十輪命令與 H3 的三輪拔線。每輪均記錄板端時間、畫面與對應事件。
- **效能界線**　確認無 UART 溢位、無重啟、無額外命令。記錄 Flash、各 RAM 區、堆疊峰值、CPU 負載、實際 SPI 時脈、刷新耗時及觸控延遲。優先縮小刷新區，保留每秒更新和通訊計時。
- **回退演練**　斷電拆除模組，刷回封存的無面板版，重播兩個完整週期。核對 UART、特徵和原有 MQTT 行為。未實測的項目留白，無面板版本的數字不作為面板驗收依據。

### 兩分鐘展示與後續擴充

| 片段 | 觀眾看到的證據 |
|---|---|
| 0–30 秒 | 從重播中的週期切換總覽、趨勢，指出來源、批次與最新有效秒數。 |
| 30–75 秒 | 顯示分類、判定與命令來源。將 LED、倒數和實際間隔放在一起，確認只復原一次。 |
| 75–120 秒 | 另段標明故障批次，展示拔線後持續更新、重連及複核。片段剪接保留時間戳，註明人工測試命令。 |

**Phase 9 交接**　A3 只用固定對照資料驗證畫面。待 T2–T4 完成，以裝置、批次、週期配對 H753ZI 的 INT8 與 Pi 的分類，分列模型、類別、推論時間及分歧。沿用 T4 兩批 60 對和 T5 十二輪故障，測錯配、缺值與回退。TinyML 不可發令。面板與模型合併建置須重測 T3 資源及時序，24 小時聲明須另跑該版 F2。

<!-- PAGE 51 / PHASE 5A / BILL OF MATERIALS -->
<a id="hmi-bom"></a>

## D5　Phase 5A 觸控面板購買清單

**HMI-01 前備妥。** 以 [NUCLEO-H753ZI 上側 ST Zio 母座](https://www.st.com/resource/en/user_manual/um2407-stm32h7-nucleo144-boards-mb1364-stmicroelectronics.pdf#page=38)和已焊 2.54 mm 單排公針的 MSP4021 為準。已有相符配件或可借用的工具即可勾選。只選一種尺寸，備案不重複採購。

### 面板與配線

| 備妥 | 品項與用量 | 下單規格與參考賣場 | 參考金額 |
|---|---|---|---:|
| □ | 觸控螢幕<br>1 片 | [洋天科技 032324465 · MSP4021](https://oceansky-technology.com/commerce/product_info.php?cPath=138_1793&products_id=24465)　4 吋，480 × 320，ST7796S、XPT2046、四線 SPI、3.3 V 邏輯。確認 J2 已焊 14 針公排。 | NT$504 |
| □ | 公母杜邦線<br>實用 13 條 | [今華 2420000087760](https://jin-hua.com.tw/page/product/show.aspx?lang=TW&num=40391)　2.54 mm，10 cm，40 條裝 1 包。9 條直連，4 條從麵包板接至模組。 | NT$35 |
| □ | 公公杜邦線<br>實用 2 條 | [今華 2420000065416](https://jin-hua.com.tw/page/product/show.aspx?lang=TW&num=28980)　2.54 mm，10 cm，20 條裝 1 包。從 D11、D13 各接 1 條到麵包板。 | NT$20 |
| □ | 免焊麵包板<br>1 片 | [今華 2080000004886](https://jin-hua.com.tw/page/product/show.aspx?lang=TW&num=11953)　170 孔即可。需兩組彼此絕緣、每組至少三孔互通的接點。已有合適分接器可沿用。 | NT$30 |

**線數核對**　直連 J2 的 1、2、3、4、5、8、11、13、14 腳。第一組分接 D11 → 6、12，第二組分接 D13 → 7、10。J2 第 9 腳及獨立 SD 排針留空。斷電量導通，兩組不可相通。依[接線圖](#hmi-wiring)核對供電。

### 驗收工具與可沿用品

| 備妥 | 品項與用量 | 借用或採購條件 |
|---|---|---|
| □ | 萬用表<br>1 台 | 能測導通與直流電壓。斷電檢查分接、J1 與短路，上電後核對電壓。 |
| □ | USB 電流表<br>1 台或等效儀器 | 依主機選 USB-A 或 USB-C，須直通資料並保留 ST-LINK VCP。驗收峰值需足夠取樣率，一般慢速電表只記穩態。 |

沿用開發板、CN1 資料線和 RJ45 網路線。首版不使用面板的 microSD 卡槽。已焊排針的版本無須另購烙鐵。觸控筆可選，若兩個片選在復位期間浮接，再依實測各加一顆上拉電阻。

### 預算與下單確認

- **首選**　MSP4021 觸控版 1 片含稅 NT$504，加線材與麵包板 NT$85，商品合計約 **NT$589**。已有配線及分接器時只需面板。
- **備案**　[Siqma SQ8237 · MSP3218](https://store.siqma.com/msp3218-tft-touch.html) 為 3.2 吋，1 片 US$12.20。按 US$1 兌 NT$32 試算，加配線約 **NT$475**。換版須重核供電與腳序、改用 ILI9341 及 320 × 240，並重做觸控校正。
- **計價範圍**　2026-12-20 查價，匯率只供估算。工具、運費、進口稅費及匯差另計，與附錄 B 首批 NT$2,000 分開。結帳前核對配送地、到貨日、起購量與實付總額。

> **給賣家的確認訊息**　請提供實際出貨板背照，確認是 4 吋 MSP4021 觸控版，含 ST7796S、XPT2046、已焊 14 針公排、U1 穩壓器、J1 斷開，VCC 可接 5 V，LED 可用 3.3 V 控制。若 J1 短接，禁止依本圖接 5 V。
