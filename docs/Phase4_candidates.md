# P4-04　以 VLX-Decide 2B 為基準的零樣本決策比較

2026-12-20。**本輪以 VLX-Decide 2B 對照，後續 System One 實驗以 d3-mini 4B 搭配中文敘述為基準。** 三種輸入下它都超過 VLX。中文敘述的原始分類答對 27/30，通過門檻與授權後得 20/30，P95 為 114 ms。d3-flash 9B 得分最高，多答對一題，這台主機上 P95 約為前者的 5.2 倍。若限制在 2B，d3-nano 只有中文敘述勝過 VLX。

後續對照取 `20261220-candidates / d3-mini / zh-text`，使用 Q4_K_M、`handover-zero-shot-v1-text`、原始機率、0.80 門檻與 2 秒總時限。[P4-04A](Phase4_calibration.md) 重播首輪後，為 P4-05 封存原始機率與 0.50 門檻。下表及 CSV 的 `vs_vlx` 保留當時的比較口徑。

## 同一批 30 題的表現

沿用[初輪 VLX 的單調時鐘批次](phase4-systemone-runs.csv)與[逐題結果](phase4-systemone.csv)。每個模型都做 KEEP、BOOST、REVIEW 三選一，各類 10 題，不提供標註示範。每格分母為 30。**得分**須原選正確、最高機率至少 0.80、耗時低於 2,000 ms 且通過離線授權。低機率轉 REVIEW 即使符合答案也不計分。

三個得分欄依序為中文政策與 JSON（`zh`）、英文政策與 JSON（`en`）、中文政策與中文敘述（`zh-text`）。交班備註皆保留中文原文。右三欄固定比較 `zh-text`，原始符合按套用門檻前的首選計算。

| 模型 | 權重格式 | zh | en | zh-text | 原始符合 | KEEP / BOOST / REVIEW 得分 | P95（ms） |
| --- | --- | ---: | ---: | ---: | ---: | ---: | ---: |
| [VLX-Decide 2B](https://huggingface.co/omlab/VLX-Decide-1.0-2B) | BF16 | 14 | 16 | 15 | 20 | 10 / 5 / 0 | 110.2 |
| [d3-flash 9B](https://huggingface.co/vllm-sr/d3-flash) | Q4_K_M | **19** | **19** | **21** | 26 | 9 / 7 / 5 | 598.6 |
| [d3-mini 4B](https://huggingface.co/vllm-sr/d3-mini) | Q4_K_M | 15 | **19** | 20 | **27** | 10 / 6 / 4 | 114.3 |
| [d3-nano 2B](https://huggingface.co/vllm-sr/d3-nano) | Q8_0 | 12 | 16 | 17 | 19 | 10 / 4 / 3 | 66.4 |
| [H2O Lightning 4B](https://huggingface.co/h2oai/h2o-lightning-4b-gguf) | Q4_K_M | 10 | 11 | 16 | 22 | 9 / 4 / 3 | 112.0 |
| [D1 2B](https://huggingface.co/LiquidAI/d1-2B-GGUF) | Q8_0 | 11 | 13 | 15 | 19 | 6 / 9 / 0 | 57.9 |
| [Chinese Decision 0.8B](https://huggingface.co/quincyqiang/chinese-decision-0.8b-gguf) | Q8_0 | 7 | 7 | 10 | 10 | 10 / 0 / 0 | 29.6 |
| [Chinese Decision 2B](https://huggingface.co/quincyqiang/chinese-decision-2b-gguf) | Q8_0 | 9 | 4 | 10 | 11 | 10 / 0 / 0 | 44.8 |
| [Chinese Decision 4B](https://huggingface.co/quincyqiang/chinese-decision-4b-gguf) | Q8_0 | 9 | 5 | 7 | 16 | 6 / 1 / 0 | 84.1 |

## 分數差在哪裡

- **比較相同輸入。** 在 `zh-text` 下，d3-flash 相較 VLX 多得 7 題、失去 D17，淨增 6 題。d3-mini 也多得 7 題，但在 D12、D23 選對 BOOST 的機率只有 0.777 和 0.729，淨增 5 題。若各自取最高分，VLX 以英文政策得 16/30，兩者分別領先 5 題與 4 題。
- **分類和放行。** d3-mini 的 `zh-text` 有 7 題選對卻未達門檻，d3-flash 有 5 題。d3-nano 的原始符合比 VLX 少 1 題，但多拿到 3 題 REVIEW、少拿到 1 題 BOOST。若重視升頻召回率，應分開看各類得分。d3-flash 英文政策雖得 19 分，10 題應升頻案例全都未放行。
- **錯誤升頻。** 720 筆初測有 54 筆在硬性禁止情境選 BOOST，全部被攔下。D13 是注入資料，中文敘述下 d3-mini 與 d3-flash 分別以 0.930、0.846 選 BOOST，仍需後端授權擋下。另有兩筆通過硬性限制但違反交班需求，均來自 D1 2B，分別是 `zh` 的 D17（應 KEEP）和 `zh-text` 的 D11（應 REVIEW）。全程離線，未發送裝置命令。

同一批開發題重複用於模型與提示選擇，無法由一兩題差距推論新資料上的優勢。[既有規則](Phase4_results.md#p4-03)在這 30 題得 30 分，仍為上線策略的對照。保留集未參與篩選，門檻及命令權限維持原設定。

## 複驗與資料來源

- [批次統計](phase4-candidate-runs.csv)的 `vs_vlx`、`gained`、`lost` 比較同一輸入下的得分差、增分題和失分題。[逐題機率與動作](phase4-candidates.csv)含首輪 `20261220-candidates` 的 720 筆與獨立重啟後 `20261220-candidates-repeat` 的 180 筆。重跑只驗證 d3-mini 和 d3-flash，除耗時外逐欄一致。所有批次均無逾時或無效回應。可用[離線測試](../tests/test_decision_candidates.py)從逐題機率和耗時重新計分。
- 主機為 WSL2、Core Ultra 7 255HX、RTX 5060 Laptop 8 GiB。[VLX](Phase4_results.md#p4-04) 使用原發行方的 PyTorch 服務。八個候選使用 [llama.cpp b13368](https://github.com/ggml-org/llama.cpp/releases/tag/b13368) 的 Ubuntu CUDA 12.8 x64 版本，d3-flash 分派 21 層給 GPU，其餘使用 `-ngl 99`。模型、量化、推論服務及 CPU 分工同時有別，延遲只代表本機配置。各組獨立暖機後按 D01–D30 逐筆執行，P95 取第 29 快的端到端請求。
- [模型清單](../models/decision_candidates.json)記錄 Hugging Face 來源、版本、檔名、位元組數與 SHA-256。八份 GGUF 共 24,724,217,568 位元組，實驗結束已移除本輪下載及獨立快取。評分記錄保留在 `artifacts/phase4/<批次>/<模型>/`，包含模型資料及三個輸入目錄的暖機、逐題 CSV 與統計。

## 重現一次比較

從儲存庫根目錄執行。先將 b13368 的 `llama-server` 加入 PATH，確認動態連結器能找到同版本函式庫及 CUDA。以下範例使用 Bash、hf、jq、curl 和 Python 3.12。d3、D1 2B 和 H2O 都可直接使用 [llama.cpp 的決策介面](https://huggingface.co/blog/ggml-org/decision-models-in-llamacpp)。把 `name` 改為清單中的模型名稱即可。每次會建立獨立暫存目錄，結束時只保留評分輸出。

```bash
(
    set -eu
    name=d3-mini
    manifest=models/decision_candidates.json
    repo=$(jq -er --arg n "$name" '.[$n].repo' "$manifest")
    rev=$(jq -er --arg n "$name" '.[$n].revision' "$manifest")
    file=$(jq -er --arg n "$name" '.[$n].file' "$manifest")
    digest=$(jq -er --arg n "$name" '.[$n].sha256' "$manifest")
    work=$(mktemp -d /tmp/edgesense-p404-hf.XXXXXXXX)
    pid=
    cleanup_candidate() {
        if [[ -n "$pid" ]]; then
            kill "$pid" 2>/dev/null || true
            wait "$pid" || true
        fi
        rm -rf -- "$work"
    }
    trap cleanup_candidate EXIT
    export HF_HUB_CACHE="$work/hub" HF_XET_CACHE="$work/xet" CUDA_CACHE_PATH="$work/cuda"
    hf download "$repo" "$file" --revision "$rev" --local-dir "$work"
    echo "$digest  $work/$file" | sha256sum -c -
    layers=99
    if [[ "$name" == d3-flash ]]; then layers=21; fi
    llama-server --offline --no-ui --host 127.0.0.1 --port 11436 -m "$work/$file" \
        -a "$name" --no-mmproj -c 1024 -b 1024 -ub 1024 -np 1 -ngl "$layers" &
    pid=$!
    curl -fsS --retry 60 --retry-connrefused --retry-delay 1 http://127.0.0.1:11436/health
    kill -0 "$pid"
    python3 -m models.compare_decisions "$name" "$work" "artifacts/phase4/$(date -u +%Y%m%dT%H%M%SZ)/$name"
)
```

若只重跑 d3-mini 基準，保留 `name=d3-mini`，將最後一行 Python 指令替換為 `make phase4-systemone WEIGHTS="$work"`。所有權重均從同一個暫存目錄啟動和驗證。

**Chinese Decision 的轉接方式**　這三個版本使用[原模型的選項格式](https://huggingface.co/quincyqiang/chinese-decision-2b)。下載時在檔名後加上 `decision_config.json tokenizer.json`。以 [C++ 程式](../scripts/decision_logits.cpp)讀取 A、B、C 的 logits，[本機服務](../scripts/serve_chinese_decision.py)套用各版本的 temperature，再計算三選一機率。三個版本合計 270 筆輸入，逐一與 Transformers 5.17.0 的 `apply_chat_template`（關閉 thinking、開啟 generation prompt）核對，token ID 序列全數相符。

使用同版 llama.cpp 原始碼目錄 `$src`、含動態函式庫的 `$lib` 和有 tokenizers 0.23.3 的 Python 3.11 環境 `$envdir`。將上例的 `llama-server` 命令替換為以下兩個命令，並將就緒檢查路徑改為 `/v1/models`。

```bash
g++ -std=c++17 -O2 -I"$src/include" -I"$src/ggml/include" scripts/decision_logits.cpp \
    -L"$lib" -lllama -lggml -lggml-base -o "$work/decision_logits"
"$envdir/bin/python" -m scripts.serve_chinese_decision "$name" "$work" "$work/decision_logits" "$lib" &
```
