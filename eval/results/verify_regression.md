# Citation verification: before / after (2026-12-24)

Question set: `eval/datasets/verify_regression.jsonl` (32 questions, 16 EN and 16 VI). It includes the maternity
question and the questions behind the failed traces. Answers: one first draft per question (no fallback),
gpt-5.4-mini, corpus.real.json (87 documents), bge-m3 retrieval with bge-reranker-v2-m3, as_of 2026-12-22. Generation
cost $0.18. The same answers are verified by the old verifier (HEAD before this change) and the new one, with each
reranker:

- `lexical`: LexicalReranker, the setting the local docker stack runs (`RERANKER=lexical`). The dashboard
  numbers (35.5% / 30.3%) come from this setting.
- `st`: BAAI/bge-reranker-v2-m3 running in-process, the same model as production (`RERANKER=tei`).

Hand labels for every failed sentence: `eval/datasets/verify_regression_labels.json`. "False alarm" means the
sentence is supported by the cited clause, or is not a legal claim at all. 5 sentences are real errors (4 legal
claims with no [n], 1 derived number that the source does not state).

Mutations: each sentence that passes and is labelled correct is mutated (number +7 or x2, employee and employer
swapped, or the [n] pointed at another retrieved source) and checked again. "Miss" means the mutated sentence still
passes. Wrong-source misses overstate the real rate: the substitute source often repeats the same rule (Decree
145/2020 Art. 89 repeats Labour Code Art. 35.2; Law 113/2025 Art. 14 repeats the 07-month rule).

| Verifier | Reranker | Answers with >=1 failure | Would trigger fallback | Failed sentences | False alarms | Real errors caught | Miss: number | Miss: subject | Miss: wrong source |
|---|---|---|---|---|---|---|---|---|---|
| old | lexical | 25.0% | 18.8% | 18 | 14 | 4/5 | 33/35 | 34/34 | 71/79 |
| old | st | 25.0% | 21.9% | 15 | 11 | 4/5 | 37/38 | 30/31 | 39/82 |
| new | lexical | 12.5% | 9.4% | 4 | 0 | 4/5 | 7/40 | 31/36 | 63/91 |
| new | st | 15.6% | 9.4% | 5 | 0 | 5/5 | 7/40 | 18/36 | 39/91 |

With `lexical` and English answers, the new verifier does not compute a support score (52 sentences are reported as
`support_unchecked`). The quote, number, article and missing-[n] checks still run.

Reproduce:

    python -m eval.verify_regression generate --corpus data/corpus.real.json --out eval/results/verify_regression_answers.json
    python -m eval.verify_regression measure eval/results/verify_regression_answers.json --reranker st --mutations \
        [--verifier <old verify_citations.py>]

The answers file is gitignored (`eval/results/*.json`). Regenerating it gives different LLM wording, so new failed
sentences must be labelled again (the command lists them under `unlabeled`).
