# Phase 2 無板特徵驗收紀錄

2026-12-16 執行 `make phase2`，**P2-01、P2-02 及 S2 通過**。本批亦重跑 S1、S3。尚缺 NUCLEO-F439ZI，P1-10 及後續實板驗收保留待驗。

本機證據位於 `artifacts/phase2/20261216T093221262505255Z/`，不隨 Git 同步。開發映像為 `edgesense-dev:9559dcb453f2ef56`，Zephyr v4.5.0，QEMU 10.0.2。`mps2/an385` 與 `nucleo_f439zi` 均乾淨建置成功，共用韌體來源版本 `abac85b3de68bb62`。pytest 通過 36 項，QEMU Ztest 通過 7 項。重跑方式見 [README](../README.md#phase-2-無板特徵驗收)。

## P2-01　Python 參考值

六通道及 profile 各有 2,205 列，異常清單為空。固定選第 1–30 列，方便沿用連續週期做 P2-03。測資批次 2 共 1,800 幀，前 120 幀與 [Phase 1](Phase1_results.md) 的 `replay.bin` 逐位元組相同。資料來源、授權及轉換見 [README](../README.md#資料與服務邊界)。

Python 將原始列轉成與 UART v1 相同的 float32，再以 NumPy float64 對整列計算。依 PS1、PS2、EPS1、FS1、TS1、VS1 排列，每通道依序取平均、母體標準差（除以 N）、最小及最大值。另以六通道常數 1 至 6 驗證，Python 與 QEMU 的標準差均為 0，其餘三值均等於各通道常數。

| 證據 | 內容 |
| --- | --- |
| `uci.json`、`audit.json`、`labels.csv`、`slices.csv` | UCI 來源、雜湊、全列對齊與 Phase 1 的雙週期切片檢核 |
| `features_schema.json`、`features_reference.csv` | 週期清單、欄位定義、常數結果、30 列各 24 個參考值 |
| `features.bin`、`fixtures.sha256`、`features.sha256` | QEMU 重播輸入、測資與 Python 程式及參考值版本 |

## P2-02　韌體逐筆統計

共用 C 程式在檢核及去重後逐筆更新 Welford 平均與平方離差和，追蹤極值，保留每秒六通道平均。收齊 60 個不同秒序就回報一次，輸出 24 個 float32，共 96 B。QEMU 以十六進位保留原始位元，主機還原數值後逐項檢查。

**720/720 項通過**，每項的上限為 `0.0001 × max(1, abs(參考值))`。最大絕對誤差如下。

| 原始週期 | 欄位 | Python | QEMU | 絕對誤差 | 該項上限 |
| --- | --- | ---: | ---: | ---: | ---: |
| 18 | `EPS1_mean` | 2455.5882498779297 | 2455.588134765625 | 0.000115112305 | 0.245558825 |

漏掉第 1 週期第 24 秒後只收到 59 個唯一秒序，沒有有效特徵。第 2 週期從第 0 秒恢復，收齊 60 幀，24 項結果與正常重播逐位元組相同。秒序越界與 CRC 錯誤也只輸出第 2 週期。完全重送一幀及三種分段方式皆輸出兩個週期，數值與正常重播一致。

逐項數值見 `features_diff.csv`，最大誤差與各情境輸出的週期見 `features_summary.json`。原始輸出及故障分母見 `console.log`、`segments.csv`、`recovery.csv`。本次 QEMU 在模擬環境中加速重播，尚未量測實板原速收件、處理耗時、記憶體及佇列狀態。
