# EXP-002: embedding model comparison

Date: 2026-10-15. Machine: Apple M5, CPU only. Runtime: FastEmbed 0.9.0 (ONNX). Script: `compare.py`.
Test set: `tests/memory_eval_set.py`, 200 synthetic memories and 50 questions, each with one known right memory. Each question is worded differently from its target, and each target has three distractors on the same theme.

## Results

| Model | Dim | Size | Licence (per FastEmbed) | Right answer first | In top 3 | In top 10 | MRR | Embed 200 texts | Per query |
|---|---|---|---|---|---|---|---|---|---|
| nomic-embed-text-v1.5 (quantized) | 768 | 130 MB | Apache-2.0 | 0.48 | 0.70 | 0.88 | 0.62 | 1.1 s | 5.5 ms |
| bge-base-en-v1.5 | 768 | 210 MB | MIT | 0.34 | 0.54 | 0.78 | 0.48 | 2.6 s | 10.0 ms |
| all-MiniLM-L6-v2 | 384 | 90 MB | Apache-2.0 | 0.34 | 0.52 | 0.76 | 0.48 | 0.2 s | 1.5 ms |
| bge-small-en-v1.5 | 384 | 67 MB | MIT | 0.36 | 0.54 | 0.74 | 0.48 | 0.6 s | 3.3 ms |
| snowflake-arctic-embed-s | 384 | 130 MB | Apache-2.0 | 0.26 | 0.44 | 0.60 | 0.38 | 0.3 s | 3.3 ms |
| potion-retrieval-32M | 512 | 130 MB | MIT | 0.06 | 0.18 | 0.34 | 0.15 | 0.01 s | 0.1 ms |

Total downloaded: about 0.75 GB (cached in `data/models`, git-ignored). Nomic's licence was also confirmed as apache-2.0 on its Hugging Face model card.

## Choice

nomic-embed-text-v1.5 (quantized): best on every accuracy measure, mid-sized, and fast enough (5.5 ms per query). Recorded as D-061.

## Limits

- The test set is small and hard, and some questions have more than one reasonable answer among the distractors (for example "what is Shashi afraid of?"). Use the numbers to compare models, not as an absolute quality score.
- Several misses came from jargon (a question about the "vector index" did not match a memory saying "TurboVec"). Real memories will contain such terms.
- Not tested for size reasons: Qwen3-Embedding-0.6B (1.1 GB), mxbai-embed-large (0.64 GB), snowflake-arctic-embed-m (0.43 GB), gte-base (0.44 GB). If search quality turns out to be the weak point, these are the first to try.
- English only (D-060).
