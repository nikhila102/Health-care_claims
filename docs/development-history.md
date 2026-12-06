# Archived development notes

This preserves the README as it stood before the December 6, 2026 documentation reorganization. Dated validation statements describe their original snapshots. For current setup and capabilities, see [the project README](../README.md).

---

# Healthcare claims evidence workflow

This portfolio project pairs an offline claims evidence demo with a separate medical-cost regression experiment. The claims demo retrieves fictional policy passages and routes questions to evidence review or human review. It uses lexical retrieval and rule-based routing. The regression experiment evaluates a linear model against a baseline on synthetic held-out data.

## Quick start

Run from the repository root with Python 3.10 or newer. These commands require no extra packages.

```bash
python -m src.claims_workflow "appeal denial" --scope demo-policy
python -m src.claims_workflow "appeal denial" --scope external
python -m unittest discover -s tests -p test_claims_workflow.py -v
```

The first command returns `evidence_review` with an exact quote from `demo-appeal` as candidate evidence. The second returns `human_review` with an empty citation list. The caller supplies policy scope. Questions with unverified scope or insufficient evidence also go to human review.

## Route using application policy metadata

The policy-context entry point maps a fictional policy ID to the workflow scope. Run from the repository root with Python 3.10 or newer. It uses only the standard library.

```bash
python -m src.policy_context "appeal denial" --policy-id demo-policy-v1
python -m src.policy_context "appeal denial"
python -m src.policy_context "appeal denial" --policy-id another-policy
python -m unittest discover -s tests -p test_policy_context.py -v
```

| Policy metadata | Route for the example query | Reason |
| --- | --- | --- |
| Exact ID `demo-policy-v1` | `evidence_review` | `candidate_evidence` |
| Omitted | `human_review` | `scope_unverified` |
| Any other nonempty ID | `human_review` | `external_policy` |

In a future application, obtain the policy ID from a verified server-side record associated with the request. The CLI accepts it directly to demonstrate routing. Authentication and policy ownership verification remain application integration work.

The mapping uses an exact ID match, including case and whitespace. Blank values and nontext metadata raise a validation error. Known-policy requests still depend on retrieval relevance, and weak matches go to human review.

All four policy-context tests and the three example commands above passed locally on November 27, 2026. The full repository suite was outside this validation.

## Batch review walkthrough

Create `questions.json` in your checkout with these fictional requests.

```json
[
  {"id": "appeal", "query": "appeal denial", "policy_id": "demo-policy-v1"},
  {"id": "unverified", "query": "appeal denial"},
  {"id": "external", "query": "appeal denial", "policy_id": "another-policy"}
]
```

From the repository root, run with Python 3.10 or newer using the standard library.

```bash
python -m src.batch_review < questions.json
python -m unittest discover -s tests -p test_batch_review.py -v
```

PowerShell users can pass the file with `Get-Content -Raw questions.json | python -m src.batch_review`.

| Request ID | Route | Reason |
| --- | --- | --- |
| appeal | evidence_review | candidate_evidence |
| unverified | human_review | scope_unverified |
| external | human_review | external_policy |

The JSON output preserves input order and request IDs. Candidate evidence includes the exact fictional source quote. The other two requests have empty citation lists. Applications must verify policy metadata before calling this interface.

The CLI emits its report after all records succeed. Invalid JSON, duplicate IDs, missing questions, or malformed metadata return exit code 2 with an error on stderr. A late invalid record yields an empty stdout, allowing a caller to avoid consuming a partial report. The command performs routing in memory.

All four batch tests and the sample CLI output were verified locally on November 30, 2026. Full-suite validation was outside this documentation check.

## Evaluate routing and citation relevance

```bash
python -m src.evaluate_workflow
python -m src.evaluate_intent
```

| Diagnostic | Observed result on authored synthetic cases |
| --- | --- |
| Scope routing | All 12 external or unknown cases went to human review without citations. Two of three unsupported demo-policy questions still returned citations. |
| Experimental intent check | Unsupported questions with citations fell from 2/3 to 0/3, while supported questions with a relevant citation fell from 4/4 to 3/4. |

The intent check runs only in the evaluation script. These small diagnostics expose how word overlap can mislead retrieval. The demo provides candidate evidence for review using fictional policies.

## Setup and checks

Use Python 3.11 or newer in a virtual environment (dependency compatibility varies by platform):

```bash
python -m venv .venv
# Linux/macOS:
source .venv/bin/activate
# Windows PowerShell: .venv\Scripts\Activate.ps1
python -m pip install -r requirements.txt
python -m unittest discover -s tests -v
```

The test uses generated synthetic values, fits a regression with a negative intercept, and checks that the notebook helper matches the estimator's prediction. It guards against subtracting the intercept. The helper now delegates to `predict()` with named features.

## Notebook status

`src/medical-cost-personal-datasets.ipynb` retains its existing analysis. Its input path (`../input/insurance1/insurance.csv`) is environment-specific and must be configured before execution. The provenance and license of the existing CSV and notebook have not been established in this repository; verify them before reuse or redistribution. Existing material is preserved without asserting authorship or changing its license.

Saved outputs were cleared after the prediction fix. The full notebook has not been rerun; no validated predictive-performance claim is made. Its fit and score use the same data, so that score is not held-out generalization performance.

## Next milestone

Establish data provenance for the existing CSV before using it for held-out evaluation. The separate synthetic evaluation below already demonstrates a train/test split and baseline comparison. Use synthetic data for integration tests. This educational project is not suitable for clinical, coverage, or pricing decisions.

## Runnable synthetic evaluation

```bash
python src/evaluate_synthetic.py > synthetic-evaluation.json
python -m unittest discover -s tests -v
```

This separate demonstration generates 500 synthetic rows with a seeded, invented linear relationship and noise. It trains on 400 rows, evaluates on 100 disjoint held-out rows, and compares linear regression with a training-mean baseline using MAE and RMSE. The JSON includes the seed, split indices, and Python/library versions for auditing. The test checks repeatability, split isolation, and baseline improvement on this deliberately simple synthetic problem.

This script does not read the existing CSV or execute the notebook. Synthetic results demonstrate the evaluation workflow only; they do not establish real-world healthcare accuracy. Exact dependency versions are recorded in each output. `requirements.txt` pins the tested dependency snapshot, including transitive dependencies; it is not a hash-locked or platform-independent environment. A clean installation of these pins has not yet been verified.

## Validation status

Both unittest checks passed together in the available development environment on November 1, 2026. This checks the notebook prediction helper and the synthetic evaluation, not execution of the full notebook. The dependency pins reflect that environment; clean-environment installation and cross-platform compatibility remain to be checked. No external datasets, credentials, or paid services are required for these tests.

## Experiment CLI

Run a repeatable experiment with a chosen seed and save its report:

```bash
python src/evaluate_synthetic.py --seed 7 --output experiment-seed7.json
```

`--seed` defaults to 42 and must be nonnegative. Without `--output`, JSON is printed to stdout. Output files are created exclusively: an existing file raises an error and is preserved. Choose another filename for each experiment. The destination directory must already exist. Different seeds change both synthetic data and the split; comparing seeds measures this toy simulation's sensitivity, not real-world model reliability.

Three CLI tests passed locally on November 2, 2026: JSON/seed handling, negative-seed rejection, and protection of an existing output file. The full test suite and a clean dependency installation were not rerun in that check.

## Offline retrieval foundation

```bash
python src/retrieve_demo.py "appeal denial"
python -m unittest discover -s tests -p test_retrieval.py -v
```

The retrieval demo uses only Python's standard library and three explicitly invented policy passages embedded in the source. It ranks term-frequency vectors by cosine similarity and returns source IDs, text, and scores; zero-overlap queries return an empty list. Stable source IDs provide a foundation for future answer citations. These are fictional examples, not insurance guidance or employer documents.

This is a lexical retrieval baseline, not a complete RAG system: it has no LLM, embeddings, clinical knowledge, or coverage decision logic. Positive word overlap alone does not establish relevance. Four tests and a CLI smoke check passed locally on November 3, 2026; the three known-query examples are smoke fixtures, not an independent retrieval benchmark. The existing regression suite and clean dependency installation were not rerun for this addition. Next: add a separate retrieval evaluation set and measure ranking/abstention before integrating generation.

## Retrieval evaluation

From the repository root run `python -m src.evaluate_retrieval`. Run metric checks with `python -m unittest discover -s tests -p test_retrieval_metrics.py -v`.

Six authored synthetic queries cover direct matches, a paraphrase, and unsupported questions. Relevant source IDs are explicit in `src/evaluate_retrieval.py`. Recall@2 and MRR@2 are averaged over four answerable queries; abstention rate is averaged over two unanswerable queries. Per-query retrieved and relevant IDs are included for inspection. This tiny developer-authored set is not an independent benchmark.

On November 4, 2026, the unchanged lexical retriever scored recall@2 = 0.75, MRR@2 = 0.75, and unanswerable abstention = 0.5 on this set. It missed the submission-tracking paraphrase and returned irrelevant passages for a dental-coverage question because of shared words. Three metric tests passed using hand-calculated ranking and abstention expectations. The full existing suite was not rerun. These results identify limitations rather than establishing healthcare readiness. 

Compare the original lexical baseline with an optional filter for common words and policy boilerplate by running `python -m src.evaluate_retrieval --compare`. Try the filter interactively with `python src/retrieve_demo.py --ignore-common "Does the policy cover dental implants?"`.

On the same six synthetic queries, the filter raised unsupported-question abstention from 1/2 to 2/2. Recall@2 and MRR@2 stayed at 0.75. The submission-tracking paraphrase still missed. The filter was developed using these cases, so the comparison is diagnostic. Eight retrieval and metric tests passed locally on November 5, 2026.

### Fresh synthetic challenge queries

Run `python -m src.evaluate_retrieval --compare --split challenge` from the repository root. The challenge split adds six answerable and four unsupported queries written after the filter was fixed. It includes paraphrases and unsupported requests with words shared by relevant policy passages.

| Mode | Recall@2 | MRR@2 | Unsupported questions correctly declined |
| --- | ---: | ---: | ---: |
| Baseline | 4/6 | 4/6 | 0/4 |
| Common-term filter | 3/6 | 3/6 | 1/4 |

The filter reduced some irrelevant matches but also lost one relevant match on these examples. Treat this small authored set as a diagnostic. Both split commands were checked for repeatable JSON, expected case counts, disjoint query text, and valid source labels.

### Configurable ranking cutoff

Use `python -m src.evaluate_retrieval --compare --split challenge --k 1` to evaluate only the first retrieved passage. The default cutoff remains 2. The evaluation API rejects non-integer, boolean, zero, and negative cutoffs before calling retrieval. The CLI requires a positive integer.

On November 7, 2026, all 15 repository unittest checks passed together in the available environment, including hand-calculated rank-sensitive metric checks and the notebook prediction regression check. The challenge comparison CLI also ran successfully with `--k 1`. Clean dependency installation and execution of the full notebook remain pending.

## Clean environment verification

Run `python scripts/verify_clean.py` from a checkout with Python and venv support. The script creates a temporary isolated environment, installs `requirements.txt`, runs `pip check`, executes all unittest checks, then runs the retrieval challenge comparison and synthetic regression demo. Failed commands stop verification and return a nonzero exit status. The temporary environment is cleaned up afterward. Package installation requires network access or a populated pip cache.

This complete command passed on November 8, 2026 with Python 3.12 on Linux, including all 15 tests and both evaluation entry points. Earlier notes about pending clean installation describe historical checks. Other Python versions and operating systems remain unverified, and full notebook execution remains pending.

## Structured evidence response

Run `python -m src.evidence_response "appeal denial"` from the repository root. The JSON includes a schema version, synthetic-data flag, original query, status, and citations containing source IDs, exact quotes, and retrieval scores. `--k` controls the maximum citations. Empty retrieval returns `no_evidence` with an empty citation list. Invalid queries and cutoffs produce a command-line usage error.

This interface selects evidence using the common-term filter. Lexical matches still require relevance review, especially for unsupported requests sharing policy words. `evidence_found` indicates retrieval overlap only. The response quotes fictional passages directly and provides an integration boundary for future generation and validation.

Three focused tests passed on November 9, 2026, covering exact citation provenance, empty-result behavior, JSON CLI output, and invalid CLI cutoff handling. The existing full suite and clean-install workflow were not rerun for this addition.

## Evidence response audit

Run `python -m src.evaluate_responses` from the repository root. This command evaluates the actual structured response function on all ten authored challenge queries. It reuses retrieval ranking metrics and includes every response for inspection. Exact-source-quote rate counts citations whose source ID and full quote match the fictional corpus.

On November 10, 2026, the run produced six citations with exact-source-quote rate 1.0, recall@2 and MRR@2 of 0.5 across six answerable questions, and correct abstention on one of four unsupported questions. Exact quoting measures provenance. Relevance is measured separately against the authored source labels. The results expose the limits of lexical evidence selection on this tiny synthetic corpus.

The module CLI completed locally. Checks confirmed repeatable results, ten responses, exact source quotes, and consistency between empty citations and response status. The full unittest suite and clean-install workflow were not rerun for this audit. Next: improve relevance handling before building answer generation on these responses.

### Minimum evidence score

Use `python -m src.evidence_response "appeal denial" --min-score 0.4` to discard citations below a lexical similarity cutoff. The default is zero, and the cutoff is inclusive. A response returns `no_evidence` if no citation meets it. Scores measure word overlap and are uncalibrated.

Compare `python -m src.evaluate_responses --min-score 0` with `python -m src.evaluate_responses --min-score 0.4`. On the ten synthetic challenge queries, correct abstentions increased from 1/4 to 3/4, recall@2 stayed at 3/6, and total citations fell from six to four. This is an exploratory comparison on a small authored set. Two focused tests and both audit CLI runs passed locally.

### Paired intent evaluation

Run `python -m src.evaluate_responses --split intent-pairs --min-score 0.4` and repeat with `--min-score 0` for comparison. The six synthetic questions form three pairs. Each pair shares key terms while changing whether the fictional corpus supports the request.

With the cutoff fixed at 0.4 before writing these cases, relevant evidence appeared for all three supported questions at both settings. Correct abstention increased from zero to one of three unsupported questions. Two unsupported questions still returned citations despite the cutoff. This small authored split illustrates a limitation of relying on word overlap to distinguish intent.


## Complete verification snapshot

On December 2, 2026, `python scripts/verify_clean.py` completed successfully with Python 3.12.16 on Linux against commit `260e3f4d7450e77bd87b66525f08721f5022c01f`. It created a temporary virtual environment, installed the pinned requirements, and passed `pip check`.

All 38 discovered unittest tests passed together. The script also completed the retrieval challenge comparison, synthetic regression evaluation, workflow audit, both intent splits, and both normalization splits. Rerun the same command from the repository root to verify a later checkout.

This verifies installation, execution, and the implemented test assertions on that platform. The authored synthetic evaluations still expose relevance errors. Full notebook execution and other Python versions or operating systems remain unverified.
