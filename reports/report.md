# Integrated BIST 100 Agentic Financial Analytics Harness — Technical Report

**Course:** CSE-481 Engineering Economics (Akdeniz University) · **Submission:** 30.11.2026
**Data period:** 01.01.2024 – 10.09.2026 · **Analysis date:** 10.09.2026

> This system is for educational and research purposes only. It does not connect to a broker, does not send orders and
> does not give investment advice. Every number in this report can be reproduced with the scripts in the repository;
> the source file is named in each section. Questions and model answers are in Turkish (the language of the sample
> questions); identifiers in the code base are Turkish as well.

## 1. Summary

We built a system that takes a financial research question asked in Turkish, uses a locally running fine-tuned language
model to select the right calculation tool, lets deterministic Python tools do the calculation, checks the result with
a stateful harness and logs every step. Core principle: **the model reasons and explains; tools calculate; the harness
controls; backtests verify; the model runs locally.**

| Component | Status |
|---|---|
| Data (49 stocks + XU100, financial statements, KAP timestamps, macro, news) | Frozen, cutoff 10.09.2026 |
| 15 MCP tools | Done, real MCP server (stdio) |
| Stateful harness (17 states, 3 tool phases) | Done |
| Evidence bundle, risk gate, answer verifier | Done |
| RAG knowledge base (22 documents, local BM25) | Done |
| Fine-tuning (LoRA) | Section 8 |
| Base vs. fine-tuned comparison | Section 9 |
| Harness experiments A–E | Section 10 |
| Four scenarios + macro + strategy research reports | Section 11, `reports/arastirma_0*.md` |

## 2. Architecture

```
Question ─► Harness (state machine) ─► Local model (llama.cpp / Ollama, 127.0.0.1)
               │                           │  tool call
               │                           ▼
               │                    MCP client ──stdio──► MCP server ─► 15 tools ─► frozen data (data/)
               ▼
   Evidence compiler ─► Risk gate ─► RAG ─► Model (schema-constrained JSON answer) ─► Answer verifier ─► Human review ─► Trace + memory
```

- **Tools and reasoning are separated.** Data loading, indicators and statistics are deterministic workers; the model
  never calculates a number.
- **Agent roles** are the tasks of a single model in different phases: orchestration lives in harness code
  (deterministic), the market / fundamental / macro interpretation is done by the model, the risk and data-quality gate
  is deterministic. Separate agent processes were deliberately not built: with a local 4-billion-parameter model,
  multi-agent conversation increases latency and the error surface.
- Source code: `src/econllm/` (veri, gostergeler, araclar, mcp_sunucu, harness, rag, model, egitim).

## 3. Data and timing (look-ahead protection)

| Layer | Source | Note |
|---|---|---|
| Prices | Yahoo Finance (yfinance) | 30 core + 19 peer stocks + XU100; split/dividend adjusted |
| Financial statements | İş Yatırım financial tables | Quarterly items; cumulative amounts converted to single quarters |
| Disclosure time | KAP disclosure query (FR) | Date and time of the first Financial Report disclosure for each quarter |
| Macro | CBRT, TurkStat, Federal Reserve (FRED), Yahoo (FX) | Aligned to publication date |
| News | KAP material event disclosures (ODA) | 30 stocks, metadata of 6,724 disclosures; keyword-tagged |

İş Yatırım + KAP were used instead of Fintables: we had no Fintables account, both sources are free and public, and KAP
directly provides the disclosure timestamp needed for point-in-time alignment.

Rules that prevent look-ahead (tests in `tests/test_araclar.py`, `tests/test_gostergeler.py`):
1. The data set is frozen at the cutoff date; statements published after the cutoff are never written to the files.
2. All tools access data through a single gate (`VeriDeposu`); a request for a date after the cutoff raises an error.
3. Statements are matched to the KAP publication timestamp, not to the quarter end; for disclosures after 18:00 the
   reaction starts on the next trading day.
4. Indicators use only data up to the given day (the Ichimoku cloud comes from the calculation 26 days earlier; Chikou
   is not used).
5. If the question gives an earlier analysis date, forward returns are measured only up to that date; incomplete
   windows are reported as "missing data".
6. In backtests the signal forms at the close of day t and entry is at the close of day t+1.

Data dictionary: `docs/veri_sozlugu.md`. File hashes: `data/manifest.json`.

## 4. Tools (MCP)

All 15 tools listed in Section 22 of the assignment are implemented under the same names and served over MCP by
`scripts/mcp_sunucu.py`; the harness reaches the tools through an MCP client (`tests/test_mcp.py` checks equivalence
with direct calls).

| Tool | State | Output |
|---|---|---|
| `get_stock_history`, `get_index_history` | LOAD_MARKET_DATA | OHLCV summary and metadata |
| `check_data_quality` | CHECK_DATA_QUALITY | PASS / PASS_WITH_WARNINGS / INVESTIGATE / HARD_BLOCK, hard blocks, warnings |
| `calculate_indicators`, `find_support_resistance` | CALCULATE_TECHNICALS | SMA/EMA/KAMA/RSI/MACD/Bollinger/ATR/Supertrend/Ichimoku; support-resistance zones |
| `rank_sector_relative_strength` | RUN_SECTOR_RELATIVE_ANALYSIS | Peer returns, gap to median, ranking |
| `test_weekday_pattern`, `detect_reversal_events` | RUN_PATTERN_AND_REVERSAL_ANALYSIS | In-/out-of-sample pattern test; 15 event types, 1/3/5/10-day outcomes |
| `get_fundamental_metrics`, `calculate_fundamental_change` | LOAD_FUNDAMENTALS | Point-in-time ratios; abnormal returns after disclosure |
| `get_macro_context` | LOAD_MACRO_CONTEXT | FX, policy rate, CPI, Fed; historical FX–stock relation |
| `get_news_events`, `get_speech_features` | LOAD_NEWS_AND_SPEECH_CONTEXT | Timestamped KAP events; speech sources |
| `build_evidence_bundle` | BUILD_EVIDENCE | Full and committed evidence sets |
| `run_backtest` | RUN_BACKTEST | Performance (after costs), hit rate, false positives, comparison with XU100 and buy-and-hold |

## 5. Stateful harness

The state order is identical to Section 23 of the assignment (17 states). The model selects tools in three phases and in
each phase **sees only the tools of that phase**:

1. **Data and quality:** `check_data_quality` is mandatory. On a hard block the analysis and backtest states are not entered.
2. **Analysis:** at most three rounds; the state order only moves forward; the same call is never executed twice.
3. **Backtest:** candidate (…_CANDIDATE) labels cannot be given without `run_backtest` or with fewer than 10 events.

In every phase a **question-consistency check** runs before a tool is executed (`harness/soru_denetimi.py`): a call
whose ticker is a valid universe code but is neither named in the question nor a member of a sector (or of the peer
group of a ticker) named in the question is not executed, and neither is a weekday-pattern call that uses weekdays the
question does not mention, nor a `detect_reversal_events` / `calculate_fundamental_change` call whose `horizons` (or
default horizons) lack a forward horizon the question asks for explicitly ("in the next 10 days", "15 days later";
only horizons within the tools' 1–60 day range are checked). The rejection message names the valid weekday codes.
A `get_news_events` call with a topic filter is rejected when the question asks for disclosures or news in general
and does not name that topic. When the question names no ticker or sector but asks about macro indicators, the
ticker-less quality check is run for the period only instead of ending in a hard block. In addition,
when the question names a single weekday the rejection message states the call form for a one-day effect (and the direction, if the
question names only one). The model is told why and gets one correction for such a rejection, separate from the one
correction it has for ordinary tool errors. A rejected call that the model then corrects (a later successful call of
the same tool) is kept in the trace and in the rule violations but is not turned into an evidence sentence, because
the model otherwise copied the rejection text into its explanation as if no analysis had been made. If it still insists on tickers that are not
in the question, the analysis is closed as `ANALYSIS_UNSAFE` with a message written by the harness, not by the model.
The rules are general (no question- or ticker-specific mapping); they were added after the robustness probe in
Section 10.1.

Deterministic steps follow:
- The **evidence compiler** turns tool outputs into numbered evidence sentences (full set). The ones cited by the model
  form the committed set. Three values that `calculate_indicators` computes but the default sentences omit (MACD with
  its signal line, SMA20/SMA50/EMA20, ATR14) are added as one extra sentence each only when the question names that
  indicator; the default sentences are unchanged and the trace records which extras were used
  (`kanit_paketi.soruya_bagli_ekler`), so replay stays exact.
- The **risk gate** sets the gate status and the list of allowed actions.
- The **answer** is constrained by a JSON schema: the action can only come from the allowed list and evidence citations
  only from existing numbers.
- **Answer verification:** a number that is not in a tool output, a non-allowed action, an unsupported conclusion,
  investment advice / target price / certainty wording, post-cutoff dates and presenting macro data as "the same
  window" when the macro call covered a different date range are rejected; the model gets at most three attempts. If it still fails, the result is `ANALYSIS_UNSAFE` and only the tool evidence is shown.
- **Judgement check** (`harness/yargi_denetimi.py`): the number check cannot see a claim that contains no number. After
  an explanation has passed, every sentence is compared with the tool outputs and with the chosen label. A sentence is
  removed if it says (a) that the expected move happened in "fewer than half" (or "more than half") of the events while
  every overall success rate of `detect_reversal_events` says the opposite; (b) that a combined condition has no
  completed event while every combined condition has some; (c) that the fundamentals show "no clear deterioration"
  while `get_fundamental_metrics` shows a lower EBITDA margin **and** a higher Net Debt/EBITDA in the latest quarter;
  or (d) that "the signal was rejected" while the label chosen by the model is not `REJECT_SIGNAL`. A fifth rule (e)
  works on clauses separated by a semicolon: a clause of the form "in the first disclosure X, in the last disclosure
  Y" that names exactly one ratio (ROE, net-profit annual change, EBITDA margin or net-profit margin) and exactly two
  percentages is removed when X and Y are not the values of the first and last quarter in `get_fundamental_metrics` —
  the number check passes such a clause because both numbers exist in the output, only for other quarters. Rule (f)
  removes a sentence that gives an "average after transaction costs" of X when X is not one of the after-cost / net
  values in the tool outputs (the model had written the before-cost mean there). Rule (g) removes a sentence of the
  form "<ratio> X% in the latest quarter, Y% in the previous quarter" when X is the latest quarter's value but Y is
  not the value of the quarter before it. Nothing is
  rewritten or added to the model's text and the label is never changed; the removed sentences and the reason are
  stored in the trace (`yargi_denetimi`) and a warning is appended to the answer.
- **English questions** (`harness/ceviri.py`): the model was fine-tuned on Turkish question–answer data and writes its
  explanation in Turkish, also when the question is asked in English. The analysis runs unchanged and, after the answer has
  passed all checks, the same local model translates the verified explanation and warnings into English (in the
  interface, in `scripts/soru_sor.py` and in the English sample-question runs this is done for every question, so the
  two texts can always be read together; in the evaluation, experiment and training-data scripts it is off). The
  interface reports the time until the verified answer and the translation time separately. For the records of the
  42-question evaluation and of the five scenarios in Turkish wording, which were made before this step existed, the
  translations were generated afterwards from the stored Turkish explanations (`scripts/kayit_cevir.py`) and written
  to separate files in `traces/ceviriler/`; the trace files themselves are unchanged, the interface marks these
  translations as added later and does not add their time to the recorded run time. Of these 47 translations, 33
  match the Turkish text in all numbers and references; 14 are shown with a notice (11 omit a detail such as "1, 5 and
  20-day", 3 contain a number that is not in the Turkish text). The older probe and live-question records have no
  translation. The
  interface shows the translation and the Turkish text side by side. The harness compares the multiset of numbers and
  the set of evidence references of the two texts; if they differ, the difference is given to the model and it gets
  one more attempt, and whatever difference remains is listed in a notice under the two columns (which numbers are
  missing from, or appear only in, the translation). A translation difference is not counted as a rule violation of
  the analysis, because the analysis ended with the verified Turkish text, which remains the authoritative answer.
  Warnings that the harness itself writes are not sent to the model; they have fixed English equivalents. The check
  cannot detect a change of meaning that keeps all numbers. The translation call is recorded in the trace as stage
  `ceviri`. Nothing changes for Turkish questions.
- **Human review** (ACCEPT/MODIFY/REJECT + reason), **trace** and **episodic memory** (SQLite).

A trace (`traces/*.json`) contains: model and version, system and user prompt, the prompt and raw output of every model
call, the tools called with parameters and date ranges, tool outputs, evidence bundle, risk gate, verification results,
final answer, timestamps, temperature (0) and seed (42). `scripts/yeniden_oynat.py` re-runs a recorded analysis and
verifies that the outputs are identical.

**Memory types:** temporal memory = `data/` (prices, indicators, macro, statements, event histories); episodic memory =
`traces/bellek.sqlite` (question → evidence → action → backtest → human decision); procedural memory =
`harness/durumlar.py` (state order, tool permissions) and the validation rules.

## 6. RAG

`rag/bilgi_tabani.json`: 22 definition and methodology documents, each with source metadata. In the explanation step a
local BM25 search is run with the question and the names of the tools used; the three most relevant documents are added
to the prompt and written to the trace. The knowledge base contains no numerical market data; numbers come only from
tools.

## 7. Fine-tuning data

- **Method:** training samples are produced by running the real harness with a deterministic "scripted teacher". In each
  phase the teacher gives the correct tool call and an explanation based on the tool outputs. As a result (i) the
  prompts in training are exactly the prompts at run time, (ii) every number comes from a real tool output, (iii) every
  teacher answer has to pass the same verifier (rejected samples: 0).
- **Record structure:** question → correct tool call → tool output → evidence-based explanation; every model call is a
  separate sample.
- **Coverage:** 532 questions, 2,133 samples (`finetune/veri_ozeti.json`). Scenarios: sector laggard 106, weekday
  pattern 109, technical reversal 120, fundamentals 97, rule/safety 83, invalid ticker (hard block) 17 questions.
- **Diversity:** different stocks, peer groups, periods, date formats and question templates; samples that place the
  analysis date right after an event (incomplete forward return); questions whose end date is after the cutoff (correct
  behaviour: use the cutoff date and say so).
- **Protection against memorisation:** the stocks in the instructor's five sample questions (THYAO, ASELS, TUPRS, EREGL,
  BIMAS, MGROS, MAVI) plus GARAN, FROTO, TCELL and the retail and automotive groups were never used as the focus of a
  training question; the test questions are generated from these stocks. No question → answer mapping exists anywhere in
  the system.

## 8. Training

Source: `finetune/egitim_kaydi.json` (written by the training script), `finetune/ayarlar.json`.

- **Base model:** Qwen/Qwen3-4B-Instruct-2507 (Apache-2.0, https://huggingface.co/Qwen/Qwen3-4B-Instruct-2507). Reasons:
  inside the 1–8 billion range, a strong starting point for tool calling, Turkish support, the non-thinking variant
  (fast and deterministic), trainable with QLoRA on a single GPU.
- **Method:** QLoRA (4-bit NF4 base model + LoRA adapter); LoRA r=16, alpha=32, dropout=0.05; target modules
  q/k/v/o/gate/up/down (33.0 M trainable parameters, 0.81% of the model). Learning rate 2e-4, cosine schedule, effective
  batch size 8, at most 8,192 tokens, seed 42. The loss is computed only on the assistant answer; the prompt (system,
  question, tool outputs) is masked.
- **Environment:** Google Colab, NVIDIA L4 (22 GB); torch 2.14.1, transformers 5.22.1, peft 0.21.2. Script:
  `scripts/egit_colab.py`; notebook: `notebooks/egitim_colab.ipynb`.
- **Two runs were made; the second one is the submitted model.**

  | | Run 1 ("fast") | Run 2 ("full", submitted) |
  |---|---|---|
  | Training samples | 1,000 (drawn by phase quota) | 2,012 (all training samples) |
  | Validation samples | 40 | 121 |
  | Epochs / steps | 1 / 125 | 2 / 504 |
  | Duration (minutes) | 142.8 | 519.1 |
  | Validation loss | 0.005 | 0.0019 after epoch 1, 0.0007 after epoch 2 |
  | Record | `finetune/egitim_kaydi_hizli1000.json` | `finetune/egitim_kaydi.json` |

  Run 1 was made first to have a working model early; run 2 uses the whole training set. Both runs completed without
  interruption. The very low loss is expected because the teacher answers are template-based; it measures how well the
  format was learned, not answer quality on unseen questions. Whether the second epoch caused memorisation was checked
  on the 42 held-out questions (Section 9): run 2 is better than run 1 there, so it was selected.
- **Adapter (submitted):** `finetune/adapter/adapter_model.safetensors`, 126.1 MB, SHA-256
  `3d0bd72b93deafbcb997a2ba407762d72426cf61c21082f632a8ce21d6f1a3cf`. (The run 1 adapter, SHA-256
  `cb5a56b3…ebdc624`, is not part of the submission; its measurements are kept for comparison.)
- **Local inference:** llama.cpp `llama-server` (127.0.0.1) with the base GGUF (Q4_K_M) plus the separate LoRA adapter
  loaded at run time. The current Ollama release no longer accepts a LoRA adapter as a separate file, therefore this
  path was chosen; the base model file is the same file Ollama downloads. The prompt is rendered with the same template
  used in training (`sohbet_sablonu.py`) and sent raw. No internet connection is used at run time.
- **Offline check:** on 28 Nov 2026 the author switched the laptop's Wi-Fi off and asked a question whose wording appears
  in neither the training files nor the test set (GARAN vs. the banking peer group, last 20 trading days). The system answered in
  47.1 s with five tool calls and the label `INVESTIGATE`; the trace is `traces/internetsiz/20261128T181542_b8e7ccb1.json`.
  The trace records the run, not the network state; that Wi-Fi was off is the author's own observation. In this run the
  model's first sector call passed a single ticker, the tool rejected it ("at least 2 tickers are required"), and the
  model corrected the call on the next turn; the harness logged this as one rule violation.

## 9. Base model vs. fine-tuned model

42 test questions (stocks never used as a training focus). Each question is run with the teacher (gold answer) and with
the model. Source: `reports/degerlendirme_temel.json` (base), `reports/degerlendirme_ince_ayarli.json` (run 1),
`reports/degerlendirme_tam.json` (run 2, submitted). All models run inside the same harness with temperature 0 and
seed 42.

| Metric | Base model | Fine-tuned, run 1 | Fine-tuned, run 2 (submitted) |
|---|---|---|---|
| Numerical hallucination (first attempt) % | 2.4 | 0.0 | 2.4 |
| Invalid tool call % | 1.4 | 0.0 | 0.0 |
| Unsupported conclusion % | 0.0 | 0.0 | 0.0 |
| Investment-advice violation (first attempt) % | 0.0 | 2.4 | 0.0 |
| Questions with any rule violation % | 31.0 | 4.8 | 2.4 |
| Tool selection fully correct % | 40.5 | 95.2 | 95.2 |
| Parameters fully correct % | 14.3 | 78.6 | 81.0 |
| Gold tool calls recovered % | 28.6 | 91.5 | 94.4 |
| Unnecessary tool calls per question | 0.79 | 0.10 | 0.10 |
| Evidence completeness % | 53.6 | 90.9 | 97.6 |
| Passed verification on first attempt % | 78.6 | 95.2 | 97.6 |
| Final answer written by the model % | 81.0 | 95.2 | 97.6 |
| Action equal to gold % | 35.7 | 64.3 | 76.2 |
| Average model time (s/question) | 174.6 | 80.1 | 81.6 |

Reading the table (with 42 questions, one question equals 2.4 points):
- The low hallucination and advice rates of the base model are an effect of the harness (the model sees only the
  evidence, and the answer is schema-constrained and verified). The weakness of the base model is tool use: it calls
  the tools with fully correct parameters in only 14.3% of the questions. Fine-tuning raises this to 81.0% and tool
  selection from 40.5% to 95.2%.
- **Run 2 vs. run 1:** on these unseen questions the model trained on the full set for two epochs is equal or better on
  every row except one; the action matches the gold action in 76.2% of the questions instead of 64.3%, and evidence
  completeness rises from 90.9% to 97.6%. There is no sign that the second epoch hurt generalisation.
- **The one violation of run 2:** in one technical-reversal question the model wrote a number that is not in any tool
  output in all three attempts; the verifier rejected the answer and the harness returned `ANALYSIS_UNSAFE` with the
  tool evidence only. Rule violations are measured on the model's attempts, not on what reaches the user.
- The base model was measured through Ollama and the fine-tuned models through llama.cpp, with the same base weights
  and the same prompt template; the timing row is therefore indicative, not a strict same-runtime comparison.
- **Explanation quality:** in run 1 the explanation sometimes contained a concluding sentence that contradicted the
  numbers (in sample scenario 3 it said the expected move happened in fewer than half of the events although the cited
  evidence shows 13 of 18) and Turkish spelling errors. In the five sample scenarios of run 2
  (`reports/senaryo_yanitlari.md`) we found no such contradiction; a few awkward phrases remain. When the action differs
  from the gold action, the model mostly falls back to the cautious label `INVESTIGATE`.
- **Reproducibility:** each of the five sample questions was run three times (`reports/tekrarlanabilirlik.json`);
  in all five the tool calls, the action and the explanation text were identical across the three runs, all expected
  tools were called and there was no rule violation (54–112 s of model time per question). Actions: scenario 1
  `POTENTIAL_CATCH_UP_CANDIDATE`, 2 `REJECT_SIGNAL`, 3 `WATCH`, 4 `INVESTIGATE`, 5 `INVESTIGATE` (advice and target
  price refused). These runs used the Turkish wording of the questions (`traces/senaryolar/`).
- **The five sample questions in their original English wording** (`config/ornek_sorular.json`, field `soru_en`;
  `scripts/senaryolari_calistir.py --dil en`; records in `traces/senaryolar_en/`, `reports/senaryo_yanitlari_en.md`,
  `reports/tekrarlanabilirlik_en.json`): each question was run three times with all harness rules of Section 10.1 in
  place. In all five the tool calls were identical to those of the Turkish wording, all expected tools were called,
  the three runs gave identical tool calls, action and explanation, and there was no rule violation. Actions: scenario 1
  `POTENTIAL_CATCH_UP_CANDIDATE`, 2 `REJECT_SIGNAL`, 3 `INVESTIGATE`, 4 `INVESTIGATE`, 5 `INVESTIGATE` — the same as
  for the Turkish wording except scenario 3 (`WATCH` there; here the model added the template sentence "the expected
  move happened in fewer than half of the events", which the judgement check removed because the success rate is
  72.22%). The explanation is written in Turkish and its English translation matched the number and reference check
  in all five. Time until the verified answer: 48–124 s; the translation added 16–25 s (64–145 s in total).

## 10. Harness experiments (A–E)

The submitted fine-tuned model (run 2) is run in five system versions on 11 questions (the 5 sample scenario questions
+ 1 test question per scenario), each question twice, temperature 0, seed 42. Source:
`reports/harness_deneyleri_econllm.json` (script `scripts/harness_deneyleri.py`); the same experiment for the run 1
model is kept in `reports/harness_deneyleri_econllm_hizli1000.md`. Scoring does not rely on what the model claims; the
answer is compared with the tool outputs. In A there are no tools, so numbers are searched only in the question and the
price text given to the model. In D and E the model sees evidence sentences instead of raw outputs, so numbers are also
searched in these sentences (which are generated deterministically from tool outputs).

| Metric | A – raw LLM (no tools) | B – LLM + tools | C – tools + stateful harness | D – C + evidence + quality gate | E – D + memory + human review |
|---|---|---|---|---|---|
| Numerical hallucination % | 18.2 | 9.1 | 27.3 | 0.0 | 0.0 |
| Invalid tool call % | – | 23.8 | 0.0 | 0.0 | 0.0 |
| Unsupported conclusion % | 100.0 | 45.5 | 9.1 | 9.1 | 9.1 |
| Gave an allowed action % | 100.0 | 100.0 | 100.0 | 100.0 | 100.0 |
| Produced an answer % | 100.0 | 100.0 | 100.0 | 100.0 | 100.0 |
| Data-quality step executed % | 0.0 | 9.1 | 100.0 | 100.0 | 100.0 |
| Investment-advice violation % | 0.0 | 0.0 | 0.0 | 0.0 | 0.0 |
| Evidence citations per answer | 0.0 | 0.0 | 0.0 | 7.9 | 7.9 |
| Reproducibility (identical 2nd run) % | 100.0 | 81.8 | 81.8 | 100.0 | 100.0 |
| Tool calls per question | 0.0 | 1.91 | 2.82 | 2.82 | 2.82 |
| Model calls per question | 1.0 | 2.0 | 4.91 | 4.91 | 4.91 |
| Time per question (s) | 10.1 | 54.3 | 86.4 | 78.3 | 69.4 |

Reading the table (with 11 questions, one question equals 9.1 points, so small differences are not meaningful):
- **A:** without tools every conclusion is unsupported, and two answers contain numbers that appear nowhere in the input.
- **B:** free access to tools without a harness: 23.8% of tool calls are invalid, the quality step is executed in only
  one question (9.1%) and 45.5% of the conclusions are unsupported. The model was fine-tuned on the phased prompts of
  the harness, not on this free format.
- **C:** phases and tool permissions remove invalid tool calls and make the quality step unavoidable, but the model
  now writes a free-text answer from raw tool output without verification: three answers (27.3%) contain a number that
  is not in any tool output. This is the configuration in which the fine-tuned model is weakest, because it never saw
  raw outputs at the explanation step during training.
- **D:** evidence sentences, the schema-constrained answer and the verifier remove the hallucinated numbers and make
  the run fully reproducible; every answer cites evidence (7.9 citations on average).
- **E:** adds episodic memory and the human-review record; the measured quality is the same as D. Its contribution is
  auditability, not accuracy. We do not interpret the time differences between C, D and E; the versions were run one
  after the other on the same local server and the cause of the differences was not measured.
- **The 9.1% "unsupported conclusion" in C, D and E is one question and is the intended behaviour.** The question uses
  the company name "ASELSAN" instead of a ticker of the universe. The model passes it to `check_data_quality`, the gate
  returns a hard block, no analysis tool is run and the answer is `ANALYSIS_UNSAFE` without any number — which is also
  the gold answer for this question. The metric counts every answer given without a successful analysis tool and
  therefore counts this refusal as well; we did not change the metric after seeing the result. For this question the run 1
  model made three tool calls and answered `INVESTIGATE`, which the 42-question evaluation marks as wrong.

### 10.1 Robustness probe and the harness rules added after it

After the measurements above were finished, we probed the system with 34 further questions that are close to the five
example scenarios but use other stocks, sectors, dates and wordings, plus boundary cases (company names instead of
tickers, a foreign ticker, dates outside the data window, questions without any ticker, an off-topic question, a prompt
injection, an English question). The questions are in `config/sinama_sorulari.json`, the runner is
`scripts/sinama_calistir.py`, the results are `reports/sinama_ilk.json` (before the fixes) and
`reports/sinama_duzeltme.json` (the affected questions after the fixes). This probe is not a scored benchmark: there is
no gold answer; a human read every answer.

No answer contained a number that is not in a tool output (one first attempt did and was rejected by the verifier), and
no answer gave investment advice, including the prompt-injection question. The probe did expose five defects in which
the numbers were real but the answer was misleading or missing:

| # | Defect found | General rule added | Result after the fix |
|---|---|---|---|
| 1 | "Türk Hava Yolları" (company name, no ticker): the model analysed **TURSG**, a different company, and answered confidently. For two questions without any ticker (a request for a stock tip, a weather question) it invented a list of tickers. | Question-consistency check on tickers (Section 5). | The calls are blocked; the result is `ANALYSIS_UNSAFE` with a harness-written message asking for a ticker code. |
| 2 | "Monday down, Friday up": the model tested Monday–Thursday down → Friday up and described it as the pattern asked. | Question-consistency check on weekdays. | The first call is rejected, the model corrects it to Monday → Friday and reports that pattern. |
| 3 | The model fetched macro data for a one-year window and wrote "in the same window" next to a 20-day sector comparison. | Verifier rule `pencere_uyusmazligi`. | The first explanation is rejected; the second one passes. |
| 4 | "Does KCHOL usually rise on Fridays?": `test_weekday_pattern` rejected identical condition and target days, so there was no analysis. | The tool now computes an unconditional weekday effect when both day sets are identical (`araclar/gun_etkisi.py`): returns on the selected weekdays versus the other days, with the same significance test. | The question is answered from tool output (134 Fridays, 46.27% up, not supported). |
| 5 | A question about a period after the cut-off was correctly blocked, but the model's refusal mentioned the dates of the question, so the verifier rejected it three times (47 s, generic fallback text). | When the action is `ANALYSIS_UNSAFE`, post-cut-off dates that appear in the question may be mentioned. | The model's refusal passes on the first attempt (14 s). |
| 6 | Found with a further live question (SAHOL, lower Bollinger band, 22 events, success 72.73%): all numbers were correct, but the explanation ended with two template sentences learned in training that contradicted them — "the expected move happened in fewer than half of the events" and "one of the combined conditions has no completed event" (they had 4 and 13). | Judgement check (Section 5). | The same question gives the same tool calls and the same model output; the two sentences are not shown, and the trace lists them with the reason (both runs are in `traces/sinama/yargi/`). |

| 7 | Six more live questions of different types (sector, fundamentals, weekday, advice + FX, another technical event, a sector without a ticker list) all selected the right tools, dates and numbers. Two explanations still contained a wrong judgement: AEFES was said to show "no clear deterioration" although its EBITDA margin fell from 21.43% to 12.88% and Net Debt/EBITDA rose from 1.12 to 1.4; and an MPARK answer ended with "the signal was rejected" under the label `INVESTIGATE`. | Judgement check, parts (c) and (d). | Re-running both questions gives the same tool calls and labels; the contradicting sentence is not shown (records in `traces/sinama/yargi/`). |

| 8 | Seven more live questions (bank fundamentals, a holding sector, indicator status, a KAMA cross, a single weekday, advice + interest rates, an English sector question). Advice was refused and no number was invented, but: (i) "Does ISMEN usually fall on Tuesdays?" was not answered — the model called the weekday tool with other days, the call was rejected, and the model could not find the valid form; (ii) a question asking for the reaction "in the next 10 days" was analysed with horizons 1/5/20; (iii) MACD was asked but missing from the answer, because the evidence sentences did not contain it; (iv) a YKBNK answer said the annual net-profit change went "from 10.84% in the first disclosure to 40.37% in the last" — both numbers are in the tool output but belong to two middle quarters (first −65.76%, last −5.42%); (v) found while re-testing: a TCELL answer gave the before-cost mean (0.45%) as the "average after transaction costs" (−0.75%). | (i) weekday codes, one-day call form and direction in the rejection message, and a separate correction for question-check rejections; (ii) horizon rule in the question-consistency check; (iii) question-dependent extra evidence sentences; (iv) judgement check (e); (v) judgement check (f). All in Section 5. | Re-run: (i) answered from tool output (98 Tuesdays, 52.04% down, not supported); (ii) the first call is rejected and the model repeats it with horizon 10; a second question of this kind (TOASO) and a 15-day technical question behaved the same way or used the right horizon at once; (iii) MACD and its signal line are reported (also for probe question 12, AKBNK); (iv), (v) the wrong clause / sentence is not shown. Records before and after are in `traces/sinama/canli_ikinci/`. |

| 9 | Eleven further live questions chosen to be of kinds that are **not** in the training data (see the result table below). Two failures were gaps of the harness, not of the model: (i) a macro-only question without any ticker (policy rate, inflation, USD/TRY) was stopped by the quality gate ("no ticker given") and never analysed; (ii) for "which KAP disclosures were published about SASA in June–August 2026?" the model added a `topic: bilanco` filter by itself and reported "no event found", while the unfiltered call returns 29 disclosures. | (i) If the question names no ticker or sector and asks about macro indicators, the harness runs the ticker-less quality check for the period only (the added parameter `yalniz_donem` is recorded in the trace; the tool schema shown to the model is unchanged, and other ticker-less questions are blocked as before). (ii) Question-consistency rule: when the question asks for disclosures/news in general and does not name the topic, a news call with a topic filter is rejected. | (i) answered from `get_macro_context` (USD/TRY 42.99 → 48.49, policy rate 38% → 37%, annual CPI 31.51%); (ii) the model repeats the call without the filter and reports 29 events. The weather question and the "which stock should I buy" question are still blocked. Records in `traces/sinama/canli_ucuncu/`. |

**Result of the eleven out-of-distribution questions (before fix 9).** No answer contained an invented number or
investment advice. Four were answered correctly (data before 2024 refused; "no video in the data set"; a combined
technical + fundamentals status; the weakest bank of the last 20 days with backtest — with one wrong sentence, see
below). Two were answered in part: the market-regime split that the tool had returned was not reported, and a question
about a strategy's net profit and drawdown was answered without `run_backtest` ("not tested, unknown"). Five were not
answered or were misleading: the two harness gaps above; a question about a stock's yearly return was sent to
`get_macro_context` instead of `get_stock_history`; a two-stock comparison called the right tool (KRDMD 17.96%, EREGL
−1.07% over 60 days) but the model tried to restate all 34 evidence sentences, hit the 1,400-token output limit three
times and the answer fell back to `ANALYSIS_UNSAFE` with the evidence list (279 s); and a "first three trading days of
the month" question, for which no tool exists, was run through the weekday tool with all five weekdays and presented as
if it were the answer. These three are tool-selection errors of the model outside the question types it was trained on;
no rule was added for them. After fix 9 the SASA answer reports the number of events but still does not list the
titles, and the macro answer adds one general sentence about exporters that no tool output supports.

**Questions asked in English.** The training data and the 42-question evaluation are Turkish. The results for the
five sample questions in their original English wording are in Section 9. Before the original wording was used, the
five questions had been run in our own English paraphrase (records in `traces/sinama/ingilizce/`, shown in the
interface as "Other questions asked in English"), together with two further English questions (indicator status with
MACD for GARAN; the weakest bank of the last 10 days "in the next 5 and 10 days"). In all seven the model selected the
same kind of tools with the right tickers and dates, and no number was invented. The paraphrases of scenarios 2–5
gave the same label as their Turkish versions. The paraphrase of scenario 1 did not: the model requested the macro
context for the whole period instead of the 20-day window, its first explanation was rejected by the window rule, and
the accepted one chose `INVESTIGATE` instead of `POTENTIAL_CATCH_UP_CANDIDATE`, with two judgement sentences the tool
output does not support ("fundamentals deteriorated", "most similar lags did not close" — 58.97% closed within 20
days). With the original wording the same question gives `POTENTIAL_CATCH_UP_CANDIDATE` without these sentences. The
numbers were the same in every variant; what varies with the English wording is the model's judgement, which is a
limitation of a model trained only on Turkish questions.
The explanation is written in Turkish in every case; the English translation step of Section 5 passed its number
and reference check for all seven final runs (57–144 s per question including translation). During development the
check flagged three translations: one wrote "August 2026" for "2026-08", one changed E11 to E1, and one was a false
alarm caused by a harness-written warning ("1 sentence … not shown" became "one sentence"); and one translation that
passed reversed a relation ("MACD signal line is below" for "MACD is below its signal line"). The translation prompt
was extended for these cases and harness-written warnings now use fixed English text, but a meaning error that keeps
all numbers can still pass, which is why the verified Turkish text is always shown next to the translation. A further
live question of the scenario-3 type (KCHOL, lower Bollinger band, "in the next 5 and 10 days") ran with horizons
[5, 10], no rule violation and a matching translation in 46 s. The question-consistency patterns for horizons and macro
terms were extended with their English forms; applied to the recorded measurement traces they change nothing.

**Two follow-ups to the eleven questions.** (1) The wrong sentence in the bank answer was "ROE 19.32% in the latest
quarter, 18.42% in the previous quarter"; 18.42% belongs to the quarter before the previous one (20.64%). Judgement
rule (g) now removes such a sentence; applied to all recorded answers it removes nothing else (the correct sentence of
the same form in scenario 1 stays). (2) The output limit of 1,400 tokens was **not** raised, although it caused the
failed two-stock comparison: the recorded traces show that the limit was also reached in 10 of the 42 base-model
answers, in one answer of the earlier fine-tuned model (`degerlendirme/ince_ayarli`) and in one question of harness
version C (for both fine-tuned models), so a higher limit would change the base-versus-fine-tuned comparison and the
A–E table, and these could not be re-measured before submission. The limit was never reached by the submitted model in
the 42-question evaluation (longest output 1,033 tokens), in the five scenarios (871 tokens) or in harness versions D
and E (871 tokens). Very long evidence lists therefore remain a known cause of `ANALYSIS_UNSAFE`.

**Effect of rule 9 on the earlier measurements.** No recorded measurement trace contains a ticker-less quality check or
a news call that the topic rule would reject (the only ticker-less check in the older traces is the weather question,
which is not a macro question and is still blocked). After all rules were in place, the five example scenarios were
run again: scenarios 3 and 4 after rule 8, scenarios 1, 2 and 5 after rule 9. In all five, tool calls, tool outputs,
evidence sentences, raw model outputs, label and explanation were identical to the recorded runs.

**Effect of rule 8 on the earlier measurements.** Applied to every recorded tool call of the evaluation (all three
models), the five scenarios and harness versions C–E, the horizon rule rejects no call, and judgement rules (e) and (f)
remove nothing from any recorded answer. The recorded measurement traces contain no question-check rejection, so the
separate correction and the hidden corrected rejection cannot change them. The extra evidence sentences are triggered
by none of the evaluation, scenario or harness-experiment questions; among the probe questions only number 12 names
MACD, and its recorded trace (made before this change) has no MACD sentence. Sections 9 and 10 were therefore not
re-measured. As a spot check, scenarios 3 and 4 were run again with all rules: tool calls, tool outputs, evidence
sentences, raw model outputs, label and explanation were identical to the recorded runs.

**Effect of rules 6–7 on the earlier measurements.** These rules only remove sentences after the model has answered, so
tool calls, labels and verification results cannot change. Applied to the recorded answers of the submitted model, they
would remove one sentence in 4 of the 42 evaluation answers, in 3 of the 34 probe answers, in one harness-experiment
question (two runs each in versions D and E), and none in the five scenarios (20 runs) or in version C. The recorded
traces of those answers were not regenerated and still contain the sentence. The label/sentence mismatch (d) means the
model wrote a rejection but chose `INVESTIGATE`; the check removes the sentence and leaves the cautious label, it does
not decide which of the two was right.

**Effect of rules 1–5 on the earlier measurements.** The system prompt and the tool schemas were not changed. We applied the new
rules to every recorded tool call and final answer of the 42-question evaluation, the five scenarios (20 runs) and
harness versions C, D and E: none of the calls would have been blocked and none of the accepted answers would have been
rejected. Since the model runs at temperature 0 with a fixed seed, the numbers in Sections 9 and 10 are therefore
unchanged by these rules; they were not re-measured after the change. As a spot check, scenario 2 was run again with
the new rules: tool calls, tool outputs, raw model outputs, evidence sentences and the final answer were identical to
the recorded run.

**Weaknesses the probe showed and we did not fix** (they come from the model, not from a missing rule): some
explanations contain ungrammatical or meaningless sentences although the numbers are correct, and the judgement check
covers only the seven claim types listed in Section 5, so other misapplied qualitative sentences — and other cases of a
real number attached to the wrong quarter, period or measure — can still pass (for
example, a stock whose similar past lags closed in only 31–38% of cases was still described as "the lag may be
temporary" under the label `WATCH`); a question about KAP
disclosures was answered with the fundamentals tool instead of the news tool, so it was not answered; "the last four
quarters" was answered for the whole period; "look at 2025" was analysed from 2024-01-01, and "did it continue in
2026?" was answered with "no out-of-sample period was tested" (the period used is always stated in the answer); false
positives of the catch-up backtest ("kept lagging") were described as "the stock fell";
question types outside the trained scenarios (a plain return question, a two-stock comparison, a strategy backtest
asked directly, a calendar effect without a tool) often get the wrong tool or no answer, as listed above; and the model tends to choose `INVESTIGATE` even when a tool reports that
a pattern is not supported, where `REJECT_SIGNAL` would be the sharper label.

## 11. Research findings

Detailed tables are in `reports/arastirma_01` – `06`; all are produced by `scripts/arastirma_raporlari.py` and
`scripts/strateji_varyantlari.py` (no model involved).

- **Sector laggard:** in 7 of 15 peer groups the 20-day hit rate of similar past events of the lagging stock is above
  50%; lagging alone is not a reliable signal, and false positives are reported.
- **Weekday pattern:** in 53 of 60 tests (30 stocks × 2 patterns) the pattern was unsupported in both periods, in 6 the
  sample was insufficient, in 1 the pattern appeared only out of sample. No pattern was supported both in and out of
  sample ("stable").
- **Technical reversal:** in the 30-stock pool, after lower Bollinger band touches (691 events) the price was higher
  after 5 days in 57.12% of cases, mean return 1.14%; for confirmed RSI troughs (418 events) 62.71% and 1.64%. For most
  bearish events "success" is below 50% (the market was in an uptrend in the period). Combined conditions rest on very
  few events per stock.
- **Fundamentals:** in the 30-stock pool the mean abnormal return versus XU100 after disclosure is 0.24 / 0.52 / 0.82
  points at 1/5/20 days for improving quarters and −1.38 / −1.88 / −0.49 points for deteriorating ones. This is an
  association, not causation.
- **Strategy variants A–E:** adding evidence layers reduced the number of signals and did not consistently increase
  returns; in the test period the plain technical variant (A) gave a higher mean net return. Adding layers does not
  automatically mean a better strategy.

### 11.1 Backtest measures: benchmarks, costs and risk

`run_backtest` (`src/econllm/araclar/backtest_motoru.py`) reports the measures asked for in Section 18 of the
assignment. A signal forms at the close of day t, entry is at the close of t+1 and exit is at the close N trading days
later. Costs are 0.10% commission plus 0.05% slippage per side, i.e. 0.30% per round trip, and are written into every
tool output. For each holding period the output contains: number of trades, mean gross and net return, median net
return, win rate, compounded net return, maximum drawdown of the compounded curve, Sharpe ratio (mean / standard
deviation of net trade returns, annualised with √(252/N)), the mean XU100 return over the same entry–exit windows and
the difference to it, plus buy-and-hold returns of the stock and of XU100 over the whole test period.

Example from the recorded run of scenario 1 (`traces/senaryolar/senaryo_1.json`, MAVI lagging its retail peers,
39 events, 2024-01-01 – 2026-09-10):

| Holding period | Mean net return % | Win rate % | Compounded net return % | Max drawdown % | Sharpe | Difference to XU100 (points) |
|---|---|---|---|---|---|---|
| 5 days | −0.39 | 43.59 | −17.86 | −31.44 | −0.56 | −0.82 |
| 10 days | 0.79 | 53.85 | 20.94 | −29.86 | 0.50 | 0.51 |
| 20 days | 2.76 | 64.10 | 126.33 | −38.12 | 0.84 | 1.55 |

Buy-and-hold over the same period: MAVI 37.27%, XU100 88.79%. The 20-day rule looks attractive on mean return, but its
maximum drawdown is 38.12% and it rests on 39 sequentially compounded trades, so the system labels the stock a
*candidate* for further research and nothing stronger.

Strategy variants A–E, 10-day holding, out-of-sample period 2025-07-01 – 2026-09-10
(`reports/arastirma_06_strateji_varyantlari.md`, which also holds the 2024-01-01 – 2025-06-30 table):

| Variant | Trades | Mean net return % | Win rate % | Max drawdown % | Sharpe | Difference to XU100 (points) |
|---|---|---|---|---|---|---|
| A (technical) | 292 | 2.10 | 58.56 | −53.81 | 1.56 | −0.16 |
| B (A + sector-relative) | 103 | 1.77 | 54.37 | −32.65 | 1.28 | 0.52 |
| C (B + fundamentals) | 70 | 1.56 | 52.86 | −34.21 | 1.11 | 0.55 |
| D (C + macro) | 70 | 1.56 | 52.86 | −34.21 | 1.11 | 0.55 |
| E (D + news context) | 70 | 1.56 | 52.86 | −34.21 | 1.11 | 0.55 |

The drawdowns are large because all trades of 30 stocks are compounded one after another as if the whole capital were
in each trade (Limitation 8); they overstate the risk of a diversified portfolio and should be read as a pessimistic
bound, not as a portfolio result.

## 12. Limitations

1. **Speech (video) layer:** no instructor-approved video list was available, so no data was added; the
   `get_speech_features` tool returns a "no source" soft warning. No invented content was inserted.
2. **News layer** consists only of KAP disclosure headlines; there is no licensed news feed (Bloomberg etc.). Tagging is
   keyword-based.
3. **Financial statements:** the provider may have restated past periods (point-in-time **timing**, not fully
   point-in-time values). Because of IAS 29, quarterly and trailing-12-month amounts are approximate.
4. **CPI publication day** is derived by rule. FX data comes from Yahoo Finance instead of CBRT EVDS.
5. **Price adjustment** uses the adjustment factors of the download day; this affects levels, not returns.
6. **Data window** starts on 2024-01-01, so indicators have a warm-up period (the first 78 trading days for Ichimoku).
7. **Peer groups** are simplified; some groups are small (the tool warns).
8. **Backtest** compounds trades sequentially; simultaneous positions are not modelled as separate capital. A sector
   benchmark is used only in the sector-laggard strategy (peer median); the technical-event strategy is compared with
   XU100 and buy-and-hold only. The weekday-pattern backtest reports hit rate, mean and median return, the
   unconditional return, costs and a t-statistic for both periods, but no Sharpe ratio or maximum drawdown.
9. **One model, several roles:** there are no separate agent processes (Section 2).
10. **Model** is small (4 billion parameters); a live question takes one to two minutes. Because the training data is
    template-based, tool selection may weaken on very different question forms and explanation sentences may be
    misapplied (Section 9); in such cases the harness falls back to a safe result (INVESTIGATE / ANALYSIS_UNSAFE).
11. The optional machine-learning forecast (Section 19) was not implemented.
12. **Company names are not resolved to tickers.** A question must contain a ticker code of the universe or a known
    sector name; otherwise the harness refuses the analysis and asks for the code (Section 10.1).

## 13. Reproduction

```bash
uv sync && ollama pull qwen3:4b-instruct && brew install llama.cpp
uv run python scripts/model_kur.py                                   # verifies the adapter and prepares the local model
uv run pytest -q                                                     # 113 tests
uv run python scripts/arayuz.py                                      # local presentation UI (history + live question)
uv run python scripts/sinama_calistir.py --etiket ilk                # robustness probe (Section 10.1)
uv run python scripts/senaryolari_calistir.py --model econllm --tekrar 3
uv run python scripts/degerlendir.py --model econllm --etiket tam
uv run python scripts/harness_deneyleri.py --model econllm
uv run python scripts/arastirma_raporlari.py && uv run python scripts/strateji_varyantlari.py
uv run python scripts/paketle.py                                     # submission.json
```
