# Answer quality: 20 questions per run

`scripts/quality.py` asks 10 scored questions (one correct answer each) and 10 open questions at temperature 0. `scripts/compare.py` then compares every answer with the first BF16 run (R0).

## Scores

| Run | Automatic score | After reading the answers | Notes |
|---|---:|---:|---|
| R0 H100 BF16 | 9/10 | 8/10 | "17 × 23" answered 381 (it's 391). The Tokyo question passed the regex but the answer contradicts itself ("Tokyo is not the capital of Japan. The capital of Japan is T…") |
| R0b H100 BF16 repeat | 9/10 | 8/10 | All 20 answers word-for-word identical to R0 |
| R1 H100 FP8 weights | 9/10 | 8/10 | Same two weak answers as R0 |
| R2 H100 FP8 + FP8 KV | 9/10 | 8/10 | Same; leap-year answer "366" instead of "366 days" (still correct) |
| R3 L40S BF16 | 9/10 | 8/10 | Same as R0 |
| R4 L40S FP8 weights | 9/10 | 8/10 | Same as R0 |
| R5 L40S FP8 + FP8 KV | 9/10 | 8/10 | Same; "366" instead of "366 days", as in R2 |

## Open answers compared with R0

`=` means the text is identical. `61%w18` means 61% of the words match and the first changed word is word 18.

| Answer | R0b | R1 | R2 | R3 | R4 | R5 |
|---|---|---|---|---|---|---|
| Kubernetes Service | = | 61%w18 | 59%w15 | = | 49%w18 | = |
| Decline email | = | 54%w19 | 57%w19 | = | 44%w19 | 69%w56 |
| GPU benefits | = | 49%w6 | 39%w20 | 74%w51 | 58%w44 | 71%w51 |
| Process vs thread | = | 91%w140 | 43%w19 | 94%w155 | 41%w13 | 37%w13 |
| Energy tips | = | 44%w16 | 53%w12 | = | 54%w8 | 53%w16 |
| French translation | = | = | = | = | = | = |
| Python prime function | = | 99%w166 | 99%w166 | = | 99%w166 | 99%w166 |
| API for a manager | = | 35%w14 | 37%w14 | = | 22%w21 | 34%w14 |
| Slow website | = | 30%w22 | 31%w22 | = | 55%w22 | 95%w91 |
| Plain-text passwords | = | 52%w50 | 45%w38 | 98%w160 | 47%w50 | 72%w38 |
| **Identical** | **10/10** | **1/10** | **1/10** | **7/10** | **1/10** | **2/10** |

Examples of the first change (R0 → run):
- R1, Kubernetes Service: "…a set of pods within a Kubernetes cluster, regardless" → "…a set of pods, allowing for service discovery and"
- R2, decline email: "I am writing in response to your" → "I appreciate the invitation to meet and"
- R4, API for a manager: "…to communicate with each other" → "…to talk to each other and share"
- R5, energy tips: "…LED bulbs, which consume less energy" → "…LED bulbs or compact fluorescent lamps (CFLs)"

## What it shows

- The same GPU and precision gives the same answers every time (R0 = R0b).
- BF16 on a different GPU changed 3 of 10 open answers, all late in the answer. A different chip adds numbers in a slightly different order, so the rounding shifts.
- FP8 changed 8–9 of 10 open answers, usually early. Every first change seen was a rewording with the same meaning. FP8 tends to flip the same "close call" words on both GPUs.
- A low match percentage does not mean a worse answer: once one word changes, the rest of the answer takes a different path.

**Limit:** 10 scored questions catch a big drop in quality, not a small one. The honest conclusion is "no visible quality loss on this test". Before production, evaluate on your own use case with many more questions.
