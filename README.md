# Ontology text-to-SQL bench: NVIDIA Auto Ontology vs ValuePulse

[![Both ontology graphs and the same question side by side in real time, then the results](docs/demo.gif)](https://github.com/ygudeta/ontology-sql-bench/releases/download/v1.0/auto-ontology-vs-valuepulse-minidev.mp4)

**▶ Videos:** [full (2:08)](https://github.com/ygudeta/ontology-sql-bench/releases/download/v1.0/auto-ontology-vs-valuepulse-minidev.mp4) · [narrated, with subtitles (2:42)](https://github.com/ygudeta/ontology-sql-bench/releases/download/v1.0/auto-ontology-vs-valuepulse-minidev-narrated.mp4) · [1-minute cut](https://github.com/ygudeta/ontology-sql-bench/releases/download/v1.0/auto-ontology-vs-valuepulse-minidev-short.mp4): both tools' ontology graphs, the same question asked in each at the same moment, then the numbers.

Two open-source tools, [NVIDIA Auto Ontology](https://github.com/NVIDIA/auto-ontology) and [ValuePulse](https://github.com/ygudeta/valuepulse.ai), that build an ontology over a database and answer questions with SQL, run on the same BIRD
questions, the same Postgres copies of the databases and the same model on both sides (Claude Haiku 5.5, gpt-6-luna and Claude Sonnet 5.5). Every question ID, the SQL
each tool wrote, its score, its time and its token count are in `results/`.

## Results: BIRD Mini-Dev (original release), 469 questions, three models

Each model ran once on both tools; within a run, every model call in both tools used that model.

| Model | Auto Ontology | ValuePulse | ValuePulse − Auto Ontology, points (95% CI) | Only ValuePulse right · only Auto Ontology right |
|---|---|---|---|---|
| Claude Haiku 5.5 | 57.6% | **63.3%** | +5.8 (+2.1 to +9.6) | 54 · 27 |
| gpt-6-luna | 58.8% | **66.5%** | +7.7 (+4.3 to +11.1) | 54 · 18 |
| Claude Sonnet 5.5 | **62.5%** | 60.6% | -1.9 (-4.7 to +0.9) | 17 · 26 |

- **The two small models (Claude Haiku 5.5, gpt-6-luna): ValuePulse is ahead**, by more than the run-to-run noise.
- **Claude Sonnet 5.5: a tie.** The difference is within noise, and Auto Ontology does better on challenging questions.
- **Bigger models help Auto Ontology more:** +4.9 points from Haiku to Sonnet, against −2.7 for ValuePulse.

### By difficulty, speed and cost

| Model | Tool | Exact match | Simple (140) | Moderate (233) | Challenging (96) | Median time | Cost for 469 questions |
|---|---|---|---|---|---|---|---|
| Claude Haiku 5.5 | NVIDIA Auto Ontology | 57.6% | 67.1% | 54.9% | 50.0% | 5.3 s | $1.30 |
|  | ValuePulse | **63.3%** | 70.7% | 61.4% | 57.3% | 7.3 s | $0.84 SQL + answer · $1.09 with chart, title, icon |
| gpt-6-luna | NVIDIA Auto Ontology | 58.8% | 68.6% | 56.2% | 51.0% | 4.3 s | $0.21 |
|  | ValuePulse | **66.5%** | 80.0% | 62.2% | 57.3% | 5.2 s | $1.07 SQL + answer · $1.17 with chart, title, icon |
| Claude Sonnet 5.5 | NVIDIA Auto Ontology | **62.5%** | 81.4% | 54.9% | 53.1% | 4.0 s | $16.29 |
|  | ValuePulse | 60.6% | 77.1% | 56.7% | 45.8% | 4.3 s | $8.54 SQL + answer · $11.61 with chart, title, icon |

- **Times** are medians per question to the full answer. ValuePulse shows its table and SQL first, then fills in the summary and chart.
- **Cost** is the model calls made while answering; ontology building isn't included.
  - Auto Ontology sends far fewer tokens to gpt-6-luna than to the Claude models.
  - ValuePulse's schema and rules are served from the prompt cache on the Claude models.

### How the score is computed

- **The question set.** Mini-Dev is BIRD's 500-question evaluation set. This is the original release (Hugging Face `birdsql/bird_mini_dev`, `archive/bird_mini_dev_2025-07-04`). The 31 `california_schools` questions are left out: there is no ValuePulse product for that database yet.
- **Scoring.** BIRD's official execution accuracy: the predicted SQL's rows, as a set, must equal the reference SQL's rows. Reference rows come from BIRD's SQLite databases; predictions run on identical Postgres copies.
- **Paired comparison.** Both tools answered the same questions, so the difference is computed per question, with a 5,000-sample bootstrap for the 95% confidence interval.
- **Files.** Per-question results are in `results/minidev/`: `valuepulse_<model>.jsonl` and `auto_ontology_<model>.jsonl`, with `haiku`, `luna` or `sonnet` as the model. Summaries are in `summary_<model>.json`. `valuepulse_haiku_before_speed.jsonl` and `valuepulse_haiku_no_judge.jsonl` are earlier ValuePulse versions on Haiku.

## Other question sets (all Claude Haiku 5.5 unless noted)

| Set | Questions | Auto Ontology | ValuePulse | ValuePulse engine |
|---|---|---|---|---|
| BIRD dev, 400 questions (2 runs each, averaged) | 400 | 56.8% | 61.0% | first version |
| BIRD dev, 200 never-used questions | 200 | 58.5% | 70.0% | two candidates + checks |
| BIRD Mini-Dev, 2026 revised edition | 451 | 75.6% | 77.2% | + looks at the data |
| Moderate + challenging, **Claude Sonnet 5.5** | 158 | 62.7% | 57.6% | first version |
| Moderate + challenging, gpt-6.1-terra | 158 | 57.0% | 50.0% | first version |

ValuePulse's engine changed during the study, so each row names the version it was measured with. The Mini-Dev results above are the final version.

## What changed in ValuePulse's engine

Developed and measured on Claude Haiku 5.5 along the way, in order:

1. **A bug fix.** The schema sent to the model stopped at 60 columns, and the catalog listed columns in reverse-alphabetical order, so wide tables (BIRD's `cards` has 74) lost every column from a to e.
2. **Two different first candidates** (one literal, one that reasons about grain first). A third, deciding query is written only when they disagree. Fresh-200: 68.0% → 70.0%, with 19% lower cost. Writing the decider with Sonnet instead of Haiku didn't help (69.5%) and cost 60% more.
3. **Look at the data before writing.**
   - Every column gets a few real values, plus its profile (format, range, % empty) and notes measured on the data.
   - The question's words are looked up in the text columns, so the model sees `'Stealth'` as stored rather than `'stealth'`.
   - Code checks send back specific fixes: NULLs in a sort key, text dates compared in the wrong format, and empty or all-zero results along with the real spellings.
   - AI-written notes may describe the data but may not add filters; only rules certified by the data owners may.
   - On the 127 Mini-Dev questions that overlap the 400-question set: first version 61.4% → 67.7%.
4. **Prompt caching** of the schema and rules. The SQL engine's cost on Mini-Dev dropped from about $5 to $0.85; 87% of its input tokens came from the cache.
5. **Two more candidates and a judge when the first two disagree.** This made no measurable difference: 61.8% vs 62.9% without it, on the same 469 questions (single runs).
6. **Answers sooner.** The engine starts while the question is routed, the table and SQL are shown first, the summary and chart are written in parallel (no chart for results without a measure), and the thread is saved in the background. Median time to the full answer on Mini-Dev: 11.9 s → 7.3 s, at 63.3% vs 61.8% before (single runs).

The ideas in 3 come from the published BIRD leaders: AskData (profiling, literal checks), Agentar-Scale-SQL (n-gram value matching) and DeepEye-SQL (checks with targeted fixes).

## Setup

- **Auto Ontology**: [https://github.com/NVIDIA/auto-ontology](https://github.com/NVIDIA/auto-ontology) at commit [`9423010`](https://github.com/NVIDIA/auto-ontology/commit/9423010d103e55effff6603d09630af3b8ec5df2), run locally with Docker Compose.
  - All of its model calls go through a small OpenAI-compatible gateway (`harness/gateway.py`), which forwards them and logs token usage.
    - Claude models are reached through Anthropic's OpenAI-compatible endpoint.
    - gpt-6-luna goes to OpenAI with reasoning set to `none`.
  - Embeddings and reranking use local `bge-base-en-v1.5` / `bge-reranker-base`, not NVIDIA's hosted Nemotron models.
  - `SEMANTIC_COMPILATION_ENABLED=false`.
- **ValuePulse**: [https://github.com/ygudeta/valuepulse.ai](https://github.com/ygudeta/valuepulse.ai) (Apache-2.0), run locally. The engine measured here is on `main` (merged in [#5](https://github.com/ygudeta/valuepulse.ai/pull/5), [#6](https://github.com/ygudeta/valuepulse.ai/pull/6) and [#7](https://github.com/ygudeta/valuepulse.ai/pull/7)).
  - Each database is a "360" data product; ValuePulse builds its ontology automatically.
  - In each run, every AI component is routed to that run's model.
    - Claude models go through Anthropic's SDK, with effort set to `medium`.
    - gpt-6-luna goes through the same gateway, with reasoning set to `none`.
  - Token usage is read from its own AI usage records. Cache reads and writes are priced separately.
- **Prices** (per million tokens):

  | Model | Input | Output | Cache write | Cache read |
  |---|---|---|---|---|
  | Claude Haiku 5.5 | $0.10 | $0.50 | $0.125 | $0.01 |
  | gpt-6-luna | $0.10 | $0.50 | — | $0.01 (cached input) |
  | Claude Sonnet 5.5 | $2.00 | $10.00 | $2.50 | $0.20 |

- **Both tools** get the question plus BIRD's evidence hint. Each tool built its ontology before the runs.
- **The video's live scenes** (the ontology graphs and the side-by-side question) use Claude Haiku 5.5.

## Reproduce

1. Get BIRD: the dev set and databases from https://bird-bench.github.io/, and Mini-Dev from https://huggingface.co/datasets/birdsql/bird_mini_dev. `splits/` lists the question IDs of every set used here.
2. Load the BIRD SQLite databases into Postgres (one database per BIRD database), and point both tools at them.
3. Build the answer keys: `harness/make_minidev.py` (set `MINIDEV_JSON` and `BIRD_DB_DIR`).
4. Run each tool: `SPLIT=… GOLD=… python harness/run_bird.py ao|vp out.jsonl [ids]`.
5. Summarize each model with `MODEL=haiku|luna|sonnet VP_FILE=… AO_FILE=… T0=… T1=… python harness/final_model.py`. Older sets use `harness/compare_fresh.py`, `pool.py` and `hard.py`.

## Caveats

- The author builds ValuePulse. Everything needed to check the numbers is in this repository.
- One run per model on Mini-Dev; repeat runs elsewhere in this study moved 2–5 points.
- For gpt-6-luna and Claude Sonnet 5.5, both tools ran at the same time (same API load). The two Haiku runs were at different times, so compare their speeds with care.
- ValuePulse's engine was improved on other BIRD dev questions, 127 of which overlap Mini-Dev.

## Licenses

- Harness code: Apache-2.0.
- BIRD questions and databases are not redistributed here: get them from BIRD (Mini-Dev on Hugging Face is CC BY-SA 4.0).
- Auto Ontology ([https://github.com/NVIDIA/auto-ontology](https://github.com/NVIDIA/auto-ontology)): © NVIDIA, Apache-2.0.
- ValuePulse ([https://github.com/ygudeta/valuepulse.ai](https://github.com/ygudeta/valuepulse.ai)): Apache-2.0.
