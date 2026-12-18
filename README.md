# Sales Intelligence Agents

Agivant Solutions | Technical assignment

Sales teams can find past work by describing a customer meeting, even when
nobody remembers the filename. Every result explains the match, cites the
source and shows related material the employee can access.

> I’m meeting the CIO of a European car maker about predictive maintenance.
> What can I show?

For this meeting, a salesperson could start with a pitch deck, check a customer
outcome in a case study and follow a link to reusable code. A manager reviews
each source and decides who can find it before it appears in search.

The starter pack contains 46 synthetic assets across 21 presentations, 22 PDFs
and 3 code repositories. It also includes 25 labelled search questions.

[Quick start](#quick-start) · [Demo](#demo-walkthrough) · [Folder ingestion](#ingest-a-folder) · [Query evaluation](#run-the-query-list)

## How it works

1. Prepare. The [Ingestion Copilot](agent_1_ingestion/) reads the source and
   suggests a title, audience and business context. LangGraph pauses for review.
2. Review. A manager checks the evidence in [Streamlit](ui/), corrects the draft
   and sets permissions. Approval adds the file to the [SQLite catalog](database/).
3. Discover. The [Discovery Copilot](agent_2_discovery/) checks permissions,
   combines keyword and semantic search, then reranks the results. If nothing
   suitable is available, it records the missing request.

## Reviewer guide

- [Problem diagnosis](docs/problem_framing.md) explains the original search failures.
- [Architecture diagram](docs/architecture.md) traces ingestion, approval and search.
- [Solution design](docs/solution_design.md) covers both agents and their implementation.
- [Evaluation report](docs/evaluation_report.md) presents results and limitations.
- [Operations](docs/operations.md) covers scaling and cost assumptions.
- [Five-minute demo script](docs/demo.md) walks through the four assignment flows.

## Quick start

Already configured? Open a terminal in the folder containing `main.py`, activate your Python
environment and start both agents together.

```powershell
python main.py
```

Open the URL printed in the terminal, usually http://127.0.0.1:8501. Keep the terminal open.
Press Ctrl+C to stop.

### First-time setup on Windows

Use PowerShell, 64-bit Python 3.12, the extracted starter pack and a [Groq API
key](https://console.groq.com/keys). Run the commands below from the repository root. SQLite
initializes automatically. The local models run on CPU. No separate database service, Ollama
installation or GPU is required.

Groq receives selected source excerpts, file and folder context, and search questions. Use
only data permitted for external processing. Keep `.env`, local databases and logs private.
Revoke any exposed key. The role selector simulates identities for a trusted local demo.

#### 1. Create an isolated environment

```powershell
python -m venv "$env:LOCALAPPDATA\SIA\venv"
$py = "$env:LOCALAPPDATA\SIA\venv\Scripts\python.exe"
& $py -m pip install -r requirements.txt
if (!(Test-Path .env)) { Copy-Item .env.example .env }
```

In a new PowerShell session, repeat the `$py = ...` line to select this interpreter. If
dependencies are already installed in an active Conda environment, use `$py = "python"`
instead.

#### 2. Point the app to your starter pack

Edit `.env` next to `main.py`. Replace the example key and path with your own values. If the
ZIP contains two nested folders with the same name, choose the one containing corpus,
reference and gold.

```dotenv
GROQ_API_KEY=replace_with_your_private_key
GROQ_MODEL=openai/gpt-oss-120b
SIA_PACK_DIR=C:/Data/Agivant/SIA_Starter_Pack
```

```text
SIA_Starter_Pack/
├── corpus/
│   ├── drives/       PDFs and PowerPoint presentations
│   └── repos/        One folder per code project
├── reference/        Demo employees and sharing rules
└── gold/             Answer key and labelled queries for evaluation
```

Leaving `SIA_PACK_DIR` blank uses `../Technical Assignment - Sales Intelligence
Agents/SIA_Starter_Pack/SIA_Starter_Pack`. Environment variables override `.env`. Restart
after changing settings.

#### 3. Download models, check the data and launch

```powershell
& $py -m shared.setup_models --cross
& $py -c "from config import PACK, groq_api_key; from agent_1_ingestion.crawler import paths; groq_api_key(); print('Source count', len(paths())); print('Query list found', (PACK / 'gold' / 'queries.json').is_file())"
& $py main.py
```

The first command downloads the embedding and reranking models from Hugging Face. With the
original pack, expect Source count 46 and Query list found True. The check verifies that a
key is configured without printing it. The first live draft tests API access.

## Demo walkthrough

A fresh catalog starts empty. The source picker shows available files. Search shows only
published files the selected employee can access.

### A · Review a sales presentation

As Content Manager, open 1. Choose a file and select `Connected Vehicle Telematics - Pitch
Deck v3.pptx`. Click Prepare draft. In 2. Check and publish, compare the suggested audience
and industry with the slides and speaker notes. Correct any mistakes, confirm sharing rights
and click Approve and publish. Leave the draft pending if access is uncertain.

### B · Connect the reusable code

Prepare `telematics-pdm-accelerator`. Check the README and compare the suggested connection
with slide 7 of the presentation. Confirm the reference if supported and publish the
repository. You can also save or remove connections under Manager tools → View file catalog.

### C · Find material as a salesperson

Open Demo roles, select a salesperson and use 3. Find material. Ask the opening question
about a European car maker. Check the result order, cited passages and related files. To
demonstrate a wider mix of formats, review and publish the associated case study first.

#### Check who can see a confidential file

| Classification | Who can find the file                                               |
| -------------- | ------------------------------------------------------------------- |
| Public         | All demo users. Use only for material cleared for external sharing. |
| Internal       | Members of the employee group                                       |
| Confidential   | Content administrators and explicitly selected groups               |

For an authorized synthetic demo, review the Meridian KYC case study and verify the
restriction in the source. Choose Confidential and allow only `deal-team-ER-2210`. Repeat
the same KYC search as Daniel Koh and Mei Tanaka. Both work in APAC. Only Daniel belongs to
that deal team. Check that Mei sees no restricted title, passage, path or related link.

### D · Try a request outside the catalog

Ask “Do we have a case study about predicting volcanic eruptions?” When no suitable
accessible material exists, the app records a missing request. Any partial matches appear
separately. The outcome depends on the published catalog.

## Ingest a folder

In the app, enable Process several files under Choose a file. Select a path relative to
`corpus` or an engagement number.

In PowerShell, stop the app before a batch to avoid simultaneous edits. The following
command runs Agent 1 as the starter pack’s Content Manager (`U06`). It reads the three local
repository folders without executing their code.

```powershell
@'
from database.db_manager import initialize
from agent_1_ingestion.workflow import ingest

initialize()
rows = ingest("U06", "repos")
for row in rows:
    print(row)
raise SystemExit(int(any("error" in row for row in rows)))
'@ | & $py -
```

Replace `repos` with `drives/AMER/Global CoE/Capability Decks` to process a presentation
folder.

#### `pending`

Restart with `& $py main.py`. Open Check and publish to review each draft.

#### `unchanged`

The saved revision was reused. No further action is needed.

#### `error`

Read the printed reason, correct the issue and rerun the command. A failed item produces a nonzero exit code.

Changed sources require fresh review. Forced replacement can withdraw a publication. A full
scan can also withdraw missing sources. Confirm the pack path before running a full scan.

## Run the query list

Publish relevant assets first. The evaluator runs the starter pack’s questions under their
assigned identities and compares the results with the answer key. Choose one command below.
Each run replaces the saved report for this catalog.

Check file descriptions locally · No Groq requests.

```powershell
& $py -m evaluation.report --ingestion-only
```

Try the first labelled question · Normally one Groq request.

```powershell
& $py -m evaluation.report --limit 1
```

Compare all six search methods on 25 questions · Normally 25 Groq requests. The methods
share each question’s interpretation.

```powershell
& $py -m evaluation.report --methods keyword vector hybrid cross full diverse
```

Open Manager tools → View evaluation to read the saved report. Click Run evaluation to
refresh it after catalog changes. Check [Groq
limits](https://console.groq.com/docs/rate-limits) before batch runs. Retries and draft
corrections can use extra quota.

#### Did the AI describe the file correctly?

Compare the original draft with the expected words. Extra or missing words can prevent an exact match.

#### Did search find the right files?

Recall@5 measures how many expected files appeared in the first five. nDCG@5 rewards placing the most relevant files first. Unpublished files can lower both scores.

Available recall@5 counts only expected files that are published and accessible to the test user. Questions with no eligible files are excluded from this second average. Open "Where did search miss files?" after a new search evaluation to see which stage excluded results for each question. A file may be unavailable because it is unpublished or restricted. Keep the original access rules in place.

#### Were connections useful?

Precision measures the share of saved links that were expected. Recall measures how many expected links were saved across the whole assignment.

#### Were access rules respected?

Check violations, unverified results and the number of completed questions together.

### Offline retrieval benchmark

The [recorded experiment](docs/evaluation_report.md) used raw text from all 46 assets. Of 25
questions, 24 had positive labels for ranking. This experiment excludes live Groq
interpretation, human review, permissions and the final rejection rules.

| Method                              | nDCG@5 | Recall@5 |
| ----------------------------------- | -----: | -------: |
| Keyword search                      | 0.7586 |   0.7548 |
| Vector search                       | 0.7466 |   0.7234 |
| Reciprocal rank fusion              | 0.7851 |   0.7446 |
| Fusion with cross-encoder reranking | 0.7891 |   0.8064 |

## Tests and troubleshooting

With the starter pack and models available, run the automated suite with `SIA_LIVE` unset.
The second command reproduces the separate offline benchmark.

```powershell
& $py -m pytest -q
& $py -m evaluation.corpus_diagnostic
```

### Optional live checks · uses Groq quota

```powershell
$env:SIA_LIVE = "1"
try { & $py -m pytest tests/test_integration.py -q } finally { Remove-Item Env:SIA_LIVE }
& $py -m evaluation.benchmark --source repos/claims-triage-agent --query "Insurance claims automation"
```

The benchmark writes evidence and timings to `groq-benchmark.jsonl` under `SIA_HOME`. Keep
it private.

### Storage and optional configuration

Windows defaults to `%LOCALAPPDATA%\SIA` for weights, SQLite state, checkpoints, logs and
the evaluation report. Reopening the app preserves the catalog.

| Setting           | Purpose                                                          |
| ----------------- | ---------------------------------------------------------------- |
| `SIA_HOME`        | Local directory for models, logs and saved data                  |
| `SIA_DB`          | Path to the SQLite catalog                                       |
| `GROQ_MODEL`      | Default `openai/gpt-oss-120b`. Alternative `openai/gpt-oss-20b`. |
| `SIA_TOP`         | Maximum search results (default 5)                               |
| `SIA_GROQ_RPM`    | Requests per minute per process (0 disables local pacing)        |
| `SIA_MIN_SCORE`   | Vector threshold (0.35). Positive full reranker scores can pass. |
| `SIA_CROSS_FLOOR` | Experimental reranker cutoff (default -8)                        |
| `SIA_REPOS`       | URL prefix shown for local repositories                          |

### Common issues

#### Missing module such as `onnxruntime`

Install requirements and launch with the same interpreter.

#### No source files

Verify the inner starter pack path and repeat the setup check.

#### Missing model weights

Run `& $py -m shared.setup_models --cross` using the same storage directory.

#### Groq denies access or rate-limits a request

Verify key and model permissions. Wait for quota to reset before resuming a limited batch.

#### Empty search

Check approval status, employee permissions and whether the catalog covers the question.

[Back to top](#sales-intelligence-agents) · [Implementation history](docs/progress.md)
