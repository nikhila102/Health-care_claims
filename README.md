# Healthcare claims evidence workflow

An offline portfolio project for inspecting evidence retrieval, policy-aware routing, and reproducible evaluation. It pairs a fictional claims-question workflow with a separate synthetic medical-cost regression experiment.

The claims workflow uses lexical cosine similarity and explicit routing rules. It returns exact source quotes for review and sends unverified policy scope or insufficient evidence to human review. It is an educational prototype; it has no LLM, embeddings, autonomous agents, authentication, or coverage-decision capability.

## Run the claims demo

Use Python 3.10+ from the repository root. The claims demo and its focused tests use only the standard library; no API key, paid service, or external dataset is required.

```bash
python -m src.claims_workflow "appeal denial" --scope demo-policy
python -m src.claims_workflow "appeal denial" --scope external
python -m unittest discover -s tests -p test_claims_workflow.py -v
```

The first command returns `evidence_review` and a quote from fictional source `demo-appeal`. The second returns `human_review` and no citations. Evidence is a candidate for review, not a determination of coverage or correctness.

## How the workflow fits together

| Module | Responsibility |
| --- | --- |
| [retrieve_demo.py](src/retrieve_demo.py) | Rank three invented policy passages by term-frequency cosine similarity; abstain on zero overlap. |
| [evidence_response.py](src/evidence_response.py) | Filter common terms, apply a score cutoff, and return source IDs, exact quotes, and retrieval scores. |
| [claims_workflow.py](src/claims_workflow.py) | Apply caller-supplied scope and a configurable evidence cutoff (default 0.4); return a route and reason. |
| [policy_context.py](src/policy_context.py) | Map a fictional application policy ID to scope. |
| [batch_review.py](src/batch_review.py) | Validate and route a JSON batch in order, with optional workload counts. |
| [api.py](src/api.py) | Expose the policy-context demo over local HTTP with a bounded JSON request contract. |

The workflow does not infer policy ownership from question text. In an application, policy IDs must come from verified server-side records. The CLI accepts them directly for demonstration and does not authenticate users.

```bash
python -m src.policy_context "appeal denial" --policy-id demo-policy-v1
python -m src.policy_context "appeal denial"
python -m src.policy_context "appeal denial" --policy-id another-policy
```

| Policy metadata | Route for this query | Reason |
| --- | --- | --- |
| Exact ID `demo-policy-v1` | `evidence_review` | `candidate_evidence` |
| Omitted | `human_review` | `scope_unverified` |
| Other nonempty ID | `human_review` | `external_policy` |

Policy ID matching is case- and whitespace-sensitive. Blank or nontext IDs are rejected. A known demo-policy ID can still produce `human_review` with reason `no_evidence`.

## Call the local HTTP demo

Start the standard-library development server from the repository root with Python 3.10+:

```bash
python -m src.api --port 8000
```

It binds to `127.0.0.1` only. In another terminal, save the following fictional request as `review-request.json`:

```json
{"query": "appeal denial", "policy_id": "demo-policy-v1"}
```

Then call the endpoint (PowerShell users can use `curl.exe`):

```bash
curl http://127.0.0.1:8000/health
curl -H "Content-Type: application/json" --data-binary @review-request.json http://127.0.0.1:8000/review
python -m unittest discover -s tests -p test_api.py -v
```

The review response matches `route_with_policy`: this example returns `evidence_review`, reason `candidate_evidence`, and an exact fictional source quote. Omit `policy_id` to receive `human_review` with `scope_unverified`; another nonempty policy ID produces `external_policy`. Stop the server with Ctrl+C.

| Request or condition | HTTP response |
| --- | --- |
| `GET /health` | 200; status and synthetic-data flag |
| `POST /review` with valid `query` and optional `policy_id` | 200; existing workflow response |
| Malformed UTF-8/JSON, duplicate fields, or nonstandard JSON numbers | 400 |
| Missing Content-Length / body larger than 16 KiB | 411 / 413 |
| Content-Type other than application/json | 415 |
| Invalid field values, nonobject JSON, or unexpected fields | 422 |
| Unknown path / wrong method | 404 / 405 |

The body is UTF-8 JSON, with a required Content-Length and a 16 KiB limit. `query` must be nonempty text; `policy_id` may be omitted, null, or nonempty text. Fields such as `scope` and `min_score` are rejected. Review responses use the existing 0.4 cutoff and include `Cache-Control: no-store`. The handler does not persist requests or call external services.

This is a local integration demonstration using Python's development server. It has no authentication, TLS, authorization, or verified policy ownership; a supplied demo-policy ID is only a test input. Before any deployment, replace client-supplied policy ownership with verified server-side metadata and use a production application stack. Use fictional questions only. The HTTP interface does not improve the evidence-relevance limitations measured below.

On December 9, 2026, seven API tests and four existing policy-context tests passed locally. Checks included a real loopback HTTP POST, matching workflow output, missing-policy routing, request validation, and status codes. The server's `--help` command was also run. Full repository tests, clean dependency installation, and notebook execution were outside this focused validation.

## Reproduce a batch review

Save this as `questions.json` in your checkout. Use fictional questions only.

```json
[
  {"id": "appeal", "query": "appeal denial", "policy_id": "demo-policy-v1"},
  {"id": "unverified", "query": "appeal denial"},
  {"id": "external", "query": "appeal denial", "policy_id": "another-policy"}
]
```

```bash
python -m src.batch_review --summary < questions.json
python -m unittest discover -s tests -p test_batch_review.py -v
```

PowerShell: `Get-Content -Raw questions.json | python -m src.batch_review --summary`.

The output contains `synthetic_only: true`, ordered `results`, and this `summary` object:

```json
{
  "total_requests": 3,
  "by_route": {"evidence_review": 1, "human_review": 2},
  "by_reason": {
    "candidate_evidence": 1,
    "external_policy": 1,
    "scope_unverified": 1
  },
  "total_citations": 1
}
```

Counts describe this batch's routing workload. They are not accuracy metrics. `total_citations` counts citation occurrences across responses, not unique source IDs. Only the appeal request has a citation in this example. Omitting `--summary` preserves the same per-request results without aggregate counts.

The batch runs in memory and emits JSON only after every record succeeds. Invalid JSON, duplicate IDs, missing questions, or malformed metadata return exit code 2, an error on stderr, and empty stdout. Even a late invalid record produces no partial report. An empty list is valid and produces zero counts.

## Evaluate relevance and failure cases

These commands use authored synthetic questions and the standard library:

```bash
python -m src.evaluate_retrieval --compare --split challenge --k 2
python -m src.evaluate_responses --split intent-pairs --min-score 0.4
python -m src.evaluate_workflow
python -m src.evaluate_intent --split paraphrases
python -m src.evaluate_normalization --split fresh
```

| Evaluation | What to inspect |
| --- | --- |
| Retrieval | Recall@k and MRR@k on answerable questions; abstention on unsupported questions; per-query source IDs. |
| Structured responses | Exact-source quote provenance separately from relevance. |
| Workflow | Scope isolation and unsupported questions that still receive citations. |
| Intent and normalization experiments | Relevant-evidence gains alongside unsupported-question errors. |

Historical diagnostic results illustrate the current limitations:

- On ten retrieval challenge queries, the common-term filter retrieved a relevant source for 3/6 answerable questions and declined 1/4 unsupported questions.
- With a 0.4 cutoff, the structured-response audit declined 3/4 unsupported challenge questions and retained relevant evidence for 3/6 answerable questions.
- On six paired-intent questions at the 0.4 cutoff, two of three unsupported questions still received citations.

These small, developer-authored sets are diagnostics, not independent benchmarks. Similarity scores are uncalibrated. Exact quoting establishes provenance, not semantic support. The intent filter runs only in evaluation; optional vocabulary normalization is available in retrieval experiments and is not enabled in the claims workflow. See [technical notes and dated results](docs/development-history.md) for original commands, comparisons, and test records.

### Separate workflow contrast audit

Run `python -m src.evaluate_workflow --split contrast` and verify audit accounting with `python -m unittest discover -s tests -p test_workflow_evaluation.py -v`. The default split remains `intent-pairs`.

The contrast split adds 12 fictional questions authored after the current routing and retrieval rules were fixed: six supported direct/paraphrased requests and six unsupported requests about deadlines, outcomes, or actions. Each question runs under demo-policy, external, and unknown scope, producing 36 rows. Labels apply only to the three fictional passages. The workflow was not tuned against these questions.

Observed on December 7, 2026:

| Diagnostic | Result |
| --- | --- |
| Supported demo-policy questions with a relevant citation | 4/6 |
| Supported demo-policy questions with an irrelevant citation | 0/6 |
| Unsupported demo-policy questions receiving citations | 6/6 |
| External and unknown requests receiving citations | 0/24 |

The two supported-citation counts can overlap: a response may contain both relevant and irrelevant evidence. Unsupported counts are reported separately by scope so successful scope isolation does not hide relevance errors. Per-question expected and cited source IDs are included in JSON. These results show substantial unsupported-evidence errors, not improved retrieval accuracy or healthcare readiness.

Five new audit tests and seven existing workflow tests passed locally on Python 3.12. The CLI output was repeatable. This focused check did not rerun the full repository suite, clean dependency installation, or notebook.

### Compare evidence cutoffs

The workflow API and CLI accept `min_score` / `--min-score`, defaulting to 0.4. The audit uses the same parameter and records it in each JSON report. Cutoffs must be finite numbers in [0, 1]; matching the cutoff is sufficient to retain a citation. Invalid values fail before retrieval, including for external or unknown scope.

```bash
python -m src.claims_workflow "appeal denial" --scope demo-policy --min-score 0.6
python -m src.evaluate_workflow --split contrast --min-score 0.4
python -m src.evaluate_workflow --split contrast --min-score 0.6
python -m src.evaluate_workflow --split contrast --min-score 0.8
```

On December 8, 2026, the unchanged contrast questions produced:

| Cutoff | Supported questions with relevant evidence | Unsupported questions with citations |
| --- | --- | --- |
| 0.4 | 4/6 | 6/6 |
| 0.6 | 1/6 | 3/6 |
| 0.8 | 0/6 | 0/6 |

All 24 external/unknown requests remained citation-free at each cutoff. A higher cutoff can discard valid evidence along with unsupported matches; abstaining on everything does not solve relevance. These are exploratory comparisons on authored synthetic cases, not threshold calibration or independent validation. The default remains 0.4. Policy-context and batch entry points continue using that default.

For this change, 34 focused tests passed locally, covering workflow routing, evaluation accounting, evidence responses, cutoff validation, policy metadata, and batch integration. The documented CLI comparisons were executed and matched the API reports. The full repository suite, clean dependency installation, and notebook were not rerun.

### Save a reproducible audit bundle

Run from the repository root with Python 3.10+ and no additional packages:

```bash
python -m src.export_audit --output audit-run --min-scores 0.4 0.6 0.8
python -m unittest discover -s tests -p test_export_audit.py -v
```

This evaluates both `intent-pairs` and `contrast` at each requested cutoff. The default cutoffs are 0.4, 0.6, and 0.8. The command creates six JSON reports and `manifest.json` in a new directory. Each report retains per-question labels, cited source IDs, routes, reasons, and aggregate counts.

The manifest records the cutoffs, Python version/implementation, operating system, SHA-256 hashes of the seven evaluation-source files, and a SHA-256 hash for each report. Source hashes describe the files on disk; the bundle does not copy source code, record a Git commit, or provide signed provenance. Preserve the matching checkout with the reports.

Existing destinations are rejected before evaluation. The parent directory must already exist, and cutoffs must be distinct, finite numbers in [0, 1]. All evaluations and JSON serialization finish before the output directory is created; the completion manifest is written last. A disk-write failure may leave an incomplete directory. Treat a missing or unreadable manifest as incomplete and retry with a new destination.

On December 10, 2026, five exporter tests passed locally. They checked report/source hashes, byte-identical repeated exports in the same environment, invalid settings, evaluation/source-change failure behavior, custom CLI cutoffs, and overwrite protection. The documented default export also ran successfully and all six report hashes were independently checked. Full-suite, clean-install, and notebook validation were not rerun.

These are saved synthetic diagnostics, not evidence of improved relevance or a substitute for independent evaluation. Exported reports are local run artifacts; they are not automatically committed or published.

## Experimental learned support filter

This separate ML experiment uses word TF-IDF unigrams/bigrams and logistic regression to predict whether a question is supported by the three fictional passages. It trains on 24 explicitly labeled, invented questions (12 supported, 12 unsupported) embedded in [support_filter.py](src/support_filter.py). It uses the existing scikit-learn dependency; it does not download a pretrained model or call a service.

After installing `requirements.txt` in the virtual environment described below:

```bash
python -m src.support_filter
python -m unittest discover -s tests -p test_support_filter.py -v
```

Preprocessing is fitted only on training questions. Exact training/evaluation text overlap is rejected after case and whitespace normalization. The two existing diagnostic splits are excluded from fitting. Model settings and the standard classifier decision rule were fixed before this run; there is no threshold search. These authored diagnostics were already known during development and are not an independent benchmark. Excluding exact duplicates does not establish semantic independence.

On December 11, 2026, Python 3.12.16/scikit-learn 1.8.0 produced:

| Split | Relevant supported hits: baseline → filtered | Unsupported questions with citations: baseline → filtered |
| --- | --- | --- |
| Intent pairs (3 supported, 3 unsupported) | 3 → 2 | 2 → 2 |
| Contrast (6 supported, 6 unsupported) | 4 → 2 | 6 → 2 |

The classifier reduces some unsupported citations while losing valid evidence, and it fails to improve unsupported citations on the intent pairs. It is a question-only lexical classifier with a tiny training set, not a semantic entailment model. Training labels apply only to the fixed fictional corpus and would need review if that corpus changes.

The experiment only suppresses existing citations; it cannot add evidence or bypass scope routing. It does not modify the active workflow, API, batch interface, or standard audit exporter. JSON output includes every question's expected and retained source IDs, classifier decision, model settings, training-data SHA-256, and Python/scikit-learn versions.

Five focused tests passed, covering training-only vocabulary, data separation, citation preservation, scope isolation, repeatability, and metric behavior under all-accept/all-reject classifiers. Two CLI runs produced identical reports in this environment. The full repository suite, clean installation, and notebook were not rerun. More independently reviewed examples and evaluation are needed before considering integration.

### Evaluate separately labeled synthetic questions

The frozen experiment can evaluate a separate UTF-8 JSON file without adding its questions to training. Save this developer-authored format example as `evaluation.json`:

```json
{
  "synthetic_only": true,
  "cases": [
    {
      "query": "Describe the needed appeal attachments",
      "relevant_source_ids": ["demo-appeal"]
    },
    {
      "query": "What is the claim payment date?",
      "relevant_source_ids": []
    }
  ]
}
```

```bash
python -m src.support_filter --evaluation-file evaluation.json
python -m unittest discover -s tests -p test_evaluation_data.py -v
```

With this option, the report contains only the `external` split, the same fixed 24 training cases, and `evaluation_file_sha256` identifying the original file bytes. Without the option, the existing built-in diagnostic splits still run.

The file must be at most 1 MiB, declare `synthetic_only: true`, and contain a nonempty `cases` list. Each row has exactly `query` and `relevant_source_ids`. Queries must be nonempty text; labels must be distinct IDs from `demo-appeal`, `demo-status`, and `demo-receipt`. An empty label list means none of the fictional passages supports answering the question. Duplicate fields, malformed JSON, unknown fields/IDs, and duplicate queries are rejected. Case and all whitespace are normalized for exact-text duplicate and training-overlap checks. Invalid files fail before model fitting and the CLI emits no JSON report.

The synthetic flag is the author's declaration, not patient-data detection. Use fictional questions only, and have a reviewer assign labels against the fictional corpus before running the model. This two-question format example is a smoke fixture, not independent evaluation. File loading and exact-text separation do not establish label quality or semantic independence.

On December 12, 2026, all ten focused model/input tests passed locally, including CLI/API report equality, byte-hash verification, malformed-file handling, and training leakage checks. The no-argument CLI and the example-file CLI also ran; repeated example-file reports matched. Full repository tests, clean installation, and notebook execution were not rerun.

## Separate synthetic regression experiment

Use Python 3.11+ and a virtual environment for the regression dependencies and full test suite:

```bash
python -m venv .venv
# Linux/macOS:
source .venv/bin/activate
# Windows PowerShell: .venv\Scripts\Activate.ps1
python -m pip install -r requirements.txt
python -m unittest discover -s tests -v
python src/evaluate_synthetic.py --seed 7 --output experiment-seed7.json
```

The experiment generates 500 synthetic rows with an invented linear relationship and noise. It fits linear regression on 400 rows and evaluates on 100 disjoint held-out rows against a training-mean baseline using MAE and RMSE. Reports include the seed, split indices, and Python/library versions. Different seeds change both data and split; results describe this toy simulation.

The seed defaults to 42 and must be nonnegative. Omit `--output` to print JSON. Output files are created exclusively, preserving existing files; the destination directory must exist.

## Verification status

For an isolated dependency installation, `pip check`, all tests, and ten evaluation/export entry points:

```bash
python scripts/verify_clean.py
```

The script creates and removes a temporary virtual environment, stops on failed commands, and needs package-network access or a populated pip cache. Requirements pin a tested snapshot; they are not hash-locked or platform-independent.

To retain evidence from a run, choose a new directory whose parent already exists:

```bash
python scripts/verify_clean.py --report-dir verification-run
```

The directory contains combined stdout/stderr logs for each step, `verification.json`, and the exported workflow `audit-bundle/`. The manifest records each command, return code, log SHA-256, Python/platform information, and fingerprints of Python sources/tests, requirements, and the existing notebook. It records `running`, `failed`, or `passed`; a failed command stops subsequent commands, and interrupted runs must not be interpreted as passed. Existing report directories are rejected. Without this option, commands continue printing to the terminal and temporary audit artifacts are removed with the environment.

The checker now runs the contrast audit, the experimental learned support-filter CLI, and the audit exporter in addition to its earlier evaluation commands. Successful execution verifies the implemented assertions and command behavior; it does not mean the diagnostic relevance errors have been solved.

On December 13, 2026, `python scripts/verify_clean.py --report-dir verification-dec13` completed on Python 3.12.16/Linux with the checker changes described here. The isolated installation and `pip check` passed, all **81 tests** passed, and all ten evaluation/export commands completed. All 13 step return codes and log hashes were checked afterward. Full notebook execution and other platforms remain unverified. Run artifacts are local outputs and are not automatically published.


On December 2, 2026, this command passed on Python 3.12.16/Linux against commit `260e3f4d7450e77bd87b66525f08721f5022c01f`, including 38 tests and seven evaluation runs. This is a historical snapshot, not a claim about every later commit.

For this documentation update on December 6, 2026, all seven batch tests passed locally. The three-request example above was executed with and without `--summary`; results matched, and the displayed counts were verified. The full suite, clean installation, and full notebook were not rerun for this update. Other operating systems and Python versions remain unverified.

## Existing notebook and data provenance

[src/medical-cost-personal-datasets.ipynb](src/medical-cost-personal-datasets.ipynb) retains the original analysis with saved outputs cleared. Its input path, `../input/insurance1/insurance.csv`, requires environment-specific configuration. The full notebook has not been rerun. Its original score used the fitting data and is not held-out performance.

The provenance and license of the existing CSV and notebook have not been established here. Verify them before reuse or redistribution. Existing material and attribution are preserved; no new authorship or license is asserted. The synthetic evaluation does not read the CSV or execute the notebook.

## Next engineering milestone

Measure whether a revised evidence-selection approach reduces unsupported citations while preserving supported paraphrases, using a separately authored evaluation split. Resolve data provenance before expanding the corpus. Add generation or agentic actions only after evidence relevance and policy boundaries have measurable checks.

This project is not suitable for clinical, coverage, or pricing decisions. Keep integration examples synthetic and exclude patient data and private employer material.
