
### Results on the 208 prompts (cross-fit)

| Selector | Recall | Precision | F1 | False hints | Recall two-skill | Recall real | Haiku calls, percent | Notes |
|---|---|---|---|---|---|---|---|---|
| Haiku judge on each prompt (lean) | 99.1 | 90.2 | 94.5 | 13.8 | 100.0 | 92.9 | 100 |  |
| Local: search only | 78.9 | 90.7 | 84.4 | 5.5 | 70.0 | 42.9 | 0 | threshold 0.40, 0.30 |
| Local: ce-minilm-l6 alone | 61.4 | 52.1 | 56.3 | 21.1 | 56.7 | 57.1 | 0 | threshold 0.10, 0.15 |
| Local: jina-turbo alone | 42.1 | 75.8 | 54.1 | 10.1 | 20.0 | 28.6 | 0 | threshold 0.20, 0.20 |
| Local: mxbai-base-q alone | 36.0 | 43.6 | 39.4 | 26.6 | 16.7 | 28.6 | 0 | threshold 0.20, 0.10 |
| Local: gte-modernbert alone | 55.3 | 74.2 | 63.3 | 12.8 | 30.0 | 35.7 | 0 | threshold 0.20, 0.20 |
| Local: zs-modernbert alone | 7.0 | 22.2 | 10.7 | 19.3 | 10.0 | 7.1 | 0 | threshold 0.10, 0.10 |
| Local: zs-deberta-base alone | 16.7 | 22.3 | 19.1 | 28.4 | 16.7 | 7.1 | 0 | threshold 0.10, 0.10 |
| Local: zs-deberta-large alone | 23.7 | 32.3 | 27.3 | 33.9 | 26.7 | 7.1 | 0 | threshold 0.30, 0.10 |
| Local: search + ce-minilm-l6 | 86.8 | 73.2 | 79.4 | 22.0 | 80.0 | 64.3 | 0 | threshold 0.25, 0.20 |
| Local: search + jina-turbo | 76.3 | 88.3 | 81.9 | 7.3 | 70.0 | 42.9 | 0 | threshold 0.40, 0.30 |
| Local: search + mxbai-base-q | 79.8 | 80.7 | 80.2 | 14.7 | 73.3 | 42.9 | 0 | threshold 0.30, 0.30 |
| Local: search + gte-modernbert | 83.3 | 82.5 | 82.9 | 13.8 | 80.0 | 42.9 | 0 | threshold 0.30, 0.35 |
| Local: search + zs-modernbert | 79.8 | 83.1 | 81.4 | 13.8 | 73.3 | 42.9 | 0 | threshold 0.30, 0.35 |
| Local: search + zs-deberta-base | 79.8 | 87.4 | 83.4 | 6.4 | 66.7 | 42.9 | 0 | threshold 0.35, 0.30 |
| Local: search + zs-deberta-large | 83.3 | 82.9 | 83.1 | 11.9 | 73.3 | 42.9 | 0 | threshold 0.30, 0.25 |
| Local: search + the 2 small rerankers | 87.7 | 72.5 | 79.4 | 22.9 | 83.3 | 64.3 | 0 | threshold 0.25, 0.20 |
| Local: search + all local models | 78.1 | 84.7 | 81.2 | 10.1 | 70.0 | 28.6 | 0 | threshold 0.40, 0.30 |

### Cascades on the 208 prompts (cross-fit)

| Selector | Recall | Precision | F1 | False hints | Recall two-skill | Recall real | Haiku calls, percent | Notes |
|---|---|---|---|---|---|---|---|---|
| search only: Haiku call only if a skill has 0.02 or more | 99.1 | 90.2 | 94.5 | 13.8 | 100.0 | 92.9 | 96 |  |
| search only: Haiku call only if a skill has 0.05 or more | 97.4 | 90.8 | 94.0 | 12.8 | 100.0 | 78.6 | 86 |  |
| search only: Haiku call only if a skill has 0.1 or more | 97.4 | 92.1 | 94.7 | 10.1 | 100.0 | 78.6 | 74 |  |
| search only: Haiku call only if a skill has 0.2 or more | 97.4 | 95.1 | 96.2 | 5.5 | 100.0 | 78.6 | 60 |  |
| search only: Haiku call only if a skill has 0.3 or more | 92.1 | 96.5 | 94.2 | 3.7 | 100.0 | 64.3 | 50 |  |
| search only: no call if all skills are sure (over 0.9) or unlikely (under 0.05) | 97.4 | 90.8 | 94.0 | 12.8 | 100.0 | 78.6 | 86 |  |
| search only: no call if all skills are sure (over 0.9) or unlikely (under 0.1) | 97.4 | 92.1 | 94.7 | 10.1 | 100.0 | 78.6 | 74 |  |
| search only: no call if all skills are sure (over 0.8) or unlikely (under 0.1) | 97.4 | 92.1 | 94.7 | 10.1 | 100.0 | 78.6 | 72 |  |
| search only: no call if all skills are sure (over 0.8) or unlikely (under 0.2) | 97.4 | 95.1 | 96.2 | 5.5 | 100.0 | 78.6 | 57 |  |
| search only: no call if all skills are sure (over 0.95) or unlikely (under 0.05) | 97.4 | 90.8 | 94.0 | 12.8 | 100.0 | 78.6 | 86 |  |
| search + ce-minilm-l6: Haiku call only if a skill has 0.02 or more | 99.1 | 90.2 | 94.5 | 13.8 | 100.0 | 92.9 | 95 |  |
| search + ce-minilm-l6: Haiku call only if a skill has 0.05 or more | 97.4 | 91.5 | 94.3 | 11.9 | 100.0 | 78.6 | 81 |  |
| search + ce-minilm-l6: Haiku call only if a skill has 0.1 or more | 97.4 | 92.9 | 95.1 | 9.2 | 100.0 | 78.6 | 69 |  |
| search + ce-minilm-l6: Haiku call only if a skill has 0.2 or more | 94.7 | 95.8 | 95.2 | 4.6 | 100.0 | 78.6 | 58 |  |
| search + ce-minilm-l6: Haiku call only if a skill has 0.3 or more | 86.0 | 96.2 | 90.8 | 2.8 | 100.0 | 64.3 | 48 |  |
| search + ce-minilm-l6: no call if all skills are sure (over 0.9) or unlikely (under 0.05) | 97.4 | 91.5 | 94.3 | 11.9 | 100.0 | 78.6 | 78 |  |
| search + ce-minilm-l6: no call if all skills are sure (over 0.9) or unlikely (under 0.1) | 97.4 | 92.9 | 95.1 | 9.2 | 100.0 | 78.6 | 65 |  |
| search + ce-minilm-l6: no call if all skills are sure (over 0.8) or unlikely (under 0.1) | 97.4 | 92.1 | 94.7 | 9.2 | 100.0 | 78.6 | 60 |  |
| search + ce-minilm-l6: no call if all skills are sure (over 0.8) or unlikely (under 0.2) | 94.7 | 95.0 | 94.8 | 4.6 | 100.0 | 78.6 | 47 |  |
| search + ce-minilm-l6: no call if all skills are sure (over 0.95) or unlikely (under 0.05) | 97.4 | 91.5 | 94.3 | 11.9 | 100.0 | 78.6 | 80 |  |
| search + jina-turbo: Haiku call only if a skill has 0.02 or more | 99.1 | 90.2 | 94.5 | 13.8 | 100.0 | 92.9 | 95 |  |
| search + jina-turbo: Haiku call only if a skill has 0.05 or more | 98.2 | 90.2 | 94.0 | 13.8 | 100.0 | 85.7 | 87 |  |
| search + jina-turbo: Haiku call only if a skill has 0.1 or more | 97.4 | 92.9 | 95.1 | 9.2 | 100.0 | 78.6 | 73 |  |
| search + jina-turbo: Haiku call only if a skill has 0.2 or more | 97.4 | 93.5 | 95.4 | 7.3 | 100.0 | 78.6 | 62 |  |
| search + jina-turbo: Haiku call only if a skill has 0.3 or more | 90.4 | 95.6 | 92.9 | 4.6 | 100.0 | 64.3 | 50 |  |
| search + jina-turbo: no call if all skills are sure (over 0.9) or unlikely (under 0.05) | 98.2 | 90.2 | 94.0 | 13.8 | 100.0 | 85.7 | 84 |  |
| search + jina-turbo: no call if all skills are sure (over 0.9) or unlikely (under 0.1) | 97.4 | 92.9 | 95.1 | 9.2 | 100.0 | 78.6 | 70 |  |
| search + jina-turbo: no call if all skills are sure (over 0.8) or unlikely (under 0.1) | 97.4 | 92.9 | 95.1 | 9.2 | 100.0 | 78.6 | 67 |  |
| search + jina-turbo: no call if all skills are sure (over 0.8) or unlikely (under 0.2) | 97.4 | 93.5 | 95.4 | 7.3 | 100.0 | 78.6 | 54 |  |
| search + jina-turbo: no call if all skills are sure (over 0.95) or unlikely (under 0.05) | 98.2 | 90.2 | 94.0 | 13.8 | 100.0 | 85.7 | 86 |  |
| search + mxbai-base-q: Haiku call only if a skill has 0.02 or more | 99.1 | 90.2 | 94.5 | 13.8 | 100.0 | 92.9 | 96 |  |
| search + mxbai-base-q: Haiku call only if a skill has 0.05 or more | 98.2 | 90.2 | 94.0 | 13.8 | 100.0 | 85.7 | 88 |  |
| search + mxbai-base-q: Haiku call only if a skill has 0.1 or more | 97.4 | 92.1 | 94.7 | 10.1 | 100.0 | 78.6 | 72 |  |
| search + mxbai-base-q: Haiku call only if a skill has 0.2 or more | 94.7 | 96.6 | 95.7 | 3.7 | 100.0 | 78.6 | 58 |  |
| search + mxbai-base-q: Haiku call only if a skill has 0.3 or more | 88.6 | 96.4 | 92.3 | 3.7 | 100.0 | 57.1 | 49 |  |
| search + mxbai-base-q: no call if all skills are sure (over 0.9) or unlikely (under 0.05) | 98.2 | 90.2 | 94.0 | 13.8 | 100.0 | 85.7 | 86 |  |
| search + mxbai-base-q: no call if all skills are sure (over 0.9) or unlikely (under 0.1) | 97.4 | 92.1 | 94.7 | 10.1 | 100.0 | 78.6 | 70 |  |
| search + mxbai-base-q: no call if all skills are sure (over 0.8) or unlikely (under 0.1) | 97.4 | 92.1 | 94.7 | 10.1 | 100.0 | 78.6 | 66 |  |
| search + mxbai-base-q: no call if all skills are sure (over 0.8) or unlikely (under 0.2) | 94.7 | 96.6 | 95.7 | 3.7 | 100.0 | 78.6 | 51 |  |
| search + mxbai-base-q: no call if all skills are sure (over 0.95) or unlikely (under 0.05) | 98.2 | 90.2 | 94.0 | 13.8 | 100.0 | 85.7 | 88 |  |
| search + gte-modernbert: Haiku call only if a skill has 0.02 or more | 99.1 | 90.2 | 94.5 | 13.8 | 100.0 | 92.9 | 94 |  |
| search + gte-modernbert: Haiku call only if a skill has 0.05 or more | 98.2 | 91.5 | 94.7 | 11.0 | 100.0 | 85.7 | 84 |  |
| search + gte-modernbert: Haiku call only if a skill has 0.1 or more | 97.4 | 92.1 | 94.7 | 10.1 | 100.0 | 78.6 | 74 |  |
| search + gte-modernbert: Haiku call only if a skill has 0.2 or more | 96.5 | 95.8 | 96.2 | 4.6 | 100.0 | 78.6 | 59 |  |
| search + gte-modernbert: Haiku call only if a skill has 0.3 or more | 93.0 | 96.5 | 94.7 | 2.8 | 100.0 | 57.1 | 51 |  |
| search + gte-modernbert: no call if all skills are sure (over 0.9) or unlikely (under 0.05) | 98.2 | 91.5 | 94.7 | 11.0 | 100.0 | 85.7 | 81 |  |
| search + gte-modernbert: no call if all skills are sure (over 0.9) or unlikely (under 0.1) | 97.4 | 92.1 | 94.7 | 10.1 | 100.0 | 78.6 | 70 |  |
| search + gte-modernbert: no call if all skills are sure (over 0.8) or unlikely (under 0.1) | 97.4 | 92.1 | 94.7 | 10.1 | 100.0 | 78.6 | 66 |  |
| search + gte-modernbert: no call if all skills are sure (over 0.8) or unlikely (under 0.2) | 96.5 | 95.8 | 96.1 | 4.6 | 100.0 | 78.6 | 49 |  |
| search + gte-modernbert: no call if all skills are sure (over 0.95) or unlikely (under 0.05) | 98.2 | 91.5 | 94.7 | 11.0 | 100.0 | 85.7 | 84 |  |
| search + zs-modernbert: Haiku call only if a skill has 0.02 or more | 99.1 | 90.2 | 94.5 | 13.8 | 100.0 | 92.9 | 96 |  |
| search + zs-modernbert: Haiku call only if a skill has 0.05 or more | 98.2 | 90.8 | 94.4 | 11.9 | 100.0 | 85.7 | 86 |  |
| search + zs-modernbert: Haiku call only if a skill has 0.1 or more | 97.4 | 93.6 | 95.4 | 8.3 | 100.0 | 78.6 | 75 |  |
| search + zs-modernbert: Haiku call only if a skill has 0.2 or more | 97.4 | 95.1 | 96.2 | 5.5 | 100.0 | 78.6 | 62 |  |
| search + zs-modernbert: Haiku call only if a skill has 0.3 or more | 91.2 | 95.6 | 93.4 | 4.6 | 100.0 | 64.3 | 50 |  |
| search + zs-modernbert: no call if all skills are sure (over 0.9) or unlikely (under 0.05) | 98.2 | 90.8 | 94.4 | 11.9 | 100.0 | 85.7 | 86 |  |
| search + zs-modernbert: no call if all skills are sure (over 0.9) or unlikely (under 0.1) | 97.4 | 93.6 | 95.4 | 8.3 | 100.0 | 78.6 | 75 |  |
| search + zs-modernbert: no call if all skills are sure (over 0.8) or unlikely (under 0.1) | 97.4 | 93.6 | 95.4 | 8.3 | 100.0 | 78.6 | 73 |  |
| search + zs-modernbert: no call if all skills are sure (over 0.8) or unlikely (under 0.2) | 97.4 | 95.1 | 96.2 | 5.5 | 100.0 | 78.6 | 59 |  |
| search + zs-modernbert: no call if all skills are sure (over 0.95) or unlikely (under 0.05) | 98.2 | 90.8 | 94.4 | 11.9 | 100.0 | 85.7 | 86 |  |
| search + zs-deberta-base: Haiku call only if a skill has 0.02 or more | 99.1 | 90.2 | 94.5 | 13.8 | 100.0 | 92.9 | 94 |  |
| search + zs-deberta-base: Haiku call only if a skill has 0.05 or more | 97.4 | 90.8 | 94.0 | 12.8 | 100.0 | 78.6 | 83 |  |
| search + zs-deberta-base: Haiku call only if a skill has 0.1 or more | 97.4 | 93.6 | 95.4 | 8.3 | 100.0 | 78.6 | 73 |  |
| search + zs-deberta-base: Haiku call only if a skill has 0.2 or more | 96.5 | 95.9 | 96.2 | 5.5 | 100.0 | 71.4 | 59 |  |
| search + zs-deberta-base: Haiku call only if a skill has 0.3 or more | 93.9 | 96.5 | 95.2 | 2.8 | 93.3 | 64.3 | 50 |  |
| search + zs-deberta-base: no call if all skills are sure (over 0.9) or unlikely (under 0.05) | 97.4 | 90.8 | 94.0 | 12.8 | 100.0 | 78.6 | 82 |  |
| search + zs-deberta-base: no call if all skills are sure (over 0.9) or unlikely (under 0.1) | 97.4 | 93.6 | 95.4 | 8.3 | 100.0 | 78.6 | 72 |  |
| search + zs-deberta-base: no call if all skills are sure (over 0.8) or unlikely (under 0.1) | 97.4 | 93.6 | 95.4 | 8.3 | 100.0 | 78.6 | 70 |  |
| search + zs-deberta-base: no call if all skills are sure (over 0.8) or unlikely (under 0.2) | 96.5 | 95.9 | 96.2 | 5.5 | 100.0 | 71.4 | 54 |  |
| search + zs-deberta-base: no call if all skills are sure (over 0.95) or unlikely (under 0.05) | 97.4 | 90.8 | 94.0 | 12.8 | 100.0 | 78.6 | 82 |  |
| search + zs-deberta-large: Haiku call only if a skill has 0.02 or more | 99.1 | 90.2 | 94.5 | 13.8 | 100.0 | 92.9 | 93 |  |
| search + zs-deberta-large: Haiku call only if a skill has 0.05 or more | 98.2 | 91.5 | 94.8 | 11.9 | 100.0 | 85.7 | 85 |  |
| search + zs-deberta-large: Haiku call only if a skill has 0.1 or more | 97.4 | 93.6 | 95.4 | 8.3 | 100.0 | 78.6 | 72 |  |
| search + zs-deberta-large: Haiku call only if a skill has 0.2 or more | 95.6 | 95.8 | 95.7 | 4.6 | 100.0 | 71.4 | 58 |  |
| search + zs-deberta-large: Haiku call only if a skill has 0.3 or more | 88.6 | 99.1 | 93.5 | 2.8 | 93.3 | 42.9 | 47 |  |
| search + zs-deberta-large: no call if all skills are sure (over 0.9) or unlikely (under 0.05) | 98.2 | 91.5 | 94.8 | 11.9 | 100.0 | 85.7 | 85 |  |
| search + zs-deberta-large: no call if all skills are sure (over 0.9) or unlikely (under 0.1) | 97.4 | 93.6 | 95.4 | 8.3 | 100.0 | 78.6 | 70 |  |
| search + zs-deberta-large: no call if all skills are sure (over 0.8) or unlikely (under 0.1) | 97.4 | 93.6 | 95.4 | 8.3 | 100.0 | 78.6 | 67 |  |
| search + zs-deberta-large: no call if all skills are sure (over 0.8) or unlikely (under 0.2) | 95.6 | 95.8 | 95.7 | 4.6 | 100.0 | 71.4 | 52 |  |
| search + zs-deberta-large: no call if all skills are sure (over 0.95) or unlikely (under 0.05) | 98.2 | 91.5 | 94.8 | 11.9 | 100.0 | 85.7 | 85 |  |
| search + the 2 small rerankers: Haiku call only if a skill has 0.02 or more | 99.1 | 90.2 | 94.5 | 13.8 | 100.0 | 92.9 | 96 |  |
| search + the 2 small rerankers: Haiku call only if a skill has 0.05 or more | 98.2 | 90.2 | 94.0 | 13.8 | 100.0 | 85.7 | 85 |  |
| search + the 2 small rerankers: Haiku call only if a skill has 0.1 or more | 97.4 | 92.9 | 95.1 | 9.2 | 100.0 | 78.6 | 70 |  |
| search + the 2 small rerankers: Haiku call only if a skill has 0.2 or more | 93.9 | 94.9 | 94.4 | 5.5 | 100.0 | 78.6 | 59 |  |
| search + the 2 small rerankers: Haiku call only if a skill has 0.3 or more | 86.0 | 96.2 | 90.8 | 2.8 | 100.0 | 71.4 | 48 |  |
| search + the 2 small rerankers: no call if all skills are sure (over 0.9) or unlikely (under 0.05) | 98.2 | 90.2 | 94.0 | 13.8 | 100.0 | 85.7 | 81 |  |
| search + the 2 small rerankers: no call if all skills are sure (over 0.9) or unlikely (under 0.1) | 97.4 | 92.9 | 95.1 | 9.2 | 100.0 | 78.6 | 64 |  |
| search + the 2 small rerankers: no call if all skills are sure (over 0.8) or unlikely (under 0.1) | 97.4 | 92.1 | 94.7 | 9.2 | 100.0 | 78.6 | 58 |  |
| search + the 2 small rerankers: no call if all skills are sure (over 0.8) or unlikely (under 0.2) | 93.9 | 94.1 | 94.0 | 5.5 | 100.0 | 78.6 | 46 |  |
| search + the 2 small rerankers: no call if all skills are sure (over 0.95) or unlikely (under 0.05) | 98.2 | 90.2 | 94.0 | 13.8 | 100.0 | 85.7 | 83 |  |
| search + all local models: Haiku call only if a skill has 0.02 or more | 99.1 | 90.2 | 94.5 | 13.8 | 100.0 | 92.9 | 94 |  |
| search + all local models: Haiku call only if a skill has 0.05 or more | 98.2 | 92.9 | 95.5 | 9.2 | 100.0 | 85.7 | 82 |  |
| search + all local models: Haiku call only if a skill has 0.1 or more | 97.4 | 95.9 | 96.6 | 4.6 | 100.0 | 78.6 | 69 |  |
| search + all local models: Haiku call only if a skill has 0.2 or more | 96.5 | 96.6 | 96.6 | 3.7 | 100.0 | 71.4 | 57 |  |
| search + all local models: Haiku call only if a skill has 0.3 or more | 90.4 | 98.2 | 94.1 | 3.7 | 100.0 | 57.1 | 50 |  |
| search + all local models: no call if all skills are sure (over 0.9) or unlikely (under 0.05) | 98.2 | 92.9 | 95.5 | 9.2 | 100.0 | 85.7 | 76 |  |
| search + all local models: no call if all skills are sure (over 0.9) or unlikely (under 0.1) | 97.4 | 95.8 | 96.6 | 4.6 | 100.0 | 78.6 | 60 |  |
| search + all local models: no call if all skills are sure (over 0.8) or unlikely (under 0.1) | 97.4 | 94.3 | 95.8 | 5.5 | 100.0 | 78.6 | 56 |  |
| search + all local models: no call if all skills are sure (over 0.8) or unlikely (under 0.2) | 96.5 | 95.0 | 95.7 | 4.6 | 100.0 | 71.4 | 41 |  |
| search + all local models: no call if all skills are sure (over 0.95) or unlikely (under 0.05) | 98.2 | 92.9 | 95.5 | 9.2 | 100.0 | 85.7 | 77 |  |

### Results on the 110 holdout prompts (models fitted on the 208 prompts)

| Selector | Recall | Precision | F1 | False hints | Recall two-skill | Recall real | Haiku calls, percent | Notes |
|---|---|---|---|---|---|---|---|---|
| Haiku judge on each prompt (lean) | 96.9 | 95.5 | 96.2 | 8.9 | 95.0 | 83.3 | 100 |  |
| Local: search only | 87.5 | 89.7 | 88.6 | 12.5 | 100.0 | 33.3 | 0 | threshold 0.35 |
| Local: ce-minilm-l6 alone | 70.3 | 61.7 | 65.7 | 26.8 | 85.0 | 33.3 | 0 | threshold 0.15 |
| Local: jina-turbo alone | 48.4 | 72.7 | 58.1 | 17.9 | 40.0 | 0.0 | 0 | threshold 0.20 |
| Local: mxbai-base-q alone | 40.6 | 59.6 | 48.3 | 23.2 | 35.0 | 0.0 | 0 | threshold 0.20 |
| Local: gte-modernbert alone | 79.7 | 75.3 | 77.5 | 23.2 | 70.0 | 33.3 | 0 | threshold 0.20 |
| Local: zs-modernbert alone | 15.6 | 41.7 | 22.7 | 16.1 | 5.0 | 0.0 | 0 | threshold 0.10 |
| Local: zs-deberta-base alone | 35.9 | 31.4 | 33.5 | 41.1 | 25.0 | 16.7 | 0 | threshold 0.10 |
| Local: zs-deberta-large alone | 37.5 | 29.0 | 32.7 | 46.4 | 45.0 | 0.0 | 0 | threshold 0.10 |
| Local: search + ce-minilm-l6 | 90.6 | 74.4 | 81.7 | 21.4 | 100.0 | 50.0 | 0 | threshold 0.25 |
| Local: search + jina-turbo | 87.5 | 89.6 | 88.5 | 12.5 | 95.0 | 33.3 | 0 | threshold 0.35 |
| Local: search + mxbai-base-q | 84.4 | 88.1 | 86.2 | 14.3 | 95.0 | 33.3 | 0 | threshold 0.35 |
| Local: search + gte-modernbert | 90.6 | 81.0 | 85.5 | 21.4 | 95.0 | 50.0 | 0 | threshold 0.30 |
| Local: search + zs-modernbert | 87.5 | 82.9 | 85.1 | 17.9 | 95.0 | 16.7 | 0 | threshold 0.30 |
| Local: search + zs-deberta-base | 89.1 | 85.3 | 87.2 | 10.7 | 95.0 | 33.3 | 0 | threshold 0.30 |
| Local: search + zs-deberta-large | 87.5 | 83.5 | 85.5 | 10.7 | 90.0 | 16.7 | 0 | threshold 0.30 |
| Local: search + the 2 small rerankers | 92.2 | 77.4 | 84.1 | 21.4 | 100.0 | 50.0 | 0 | threshold 0.25 |
| Local: search + all local models | 87.5 | 75.3 | 80.9 | 19.6 | 85.0 | 50.0 | 0 | threshold 0.30 |

### Cascades on the 110 holdout prompts (models fitted on the 208 prompts)

| Selector | Recall | Precision | F1 | False hints | Recall two-skill | Recall real | Haiku calls, percent | Notes |
|---|---|---|---|---|---|---|---|---|
| search only: Haiku call only if a skill has 0.02 or more | 96.9 | 95.5 | 96.2 | 8.9 | 95.0 | 83.3 | 95 |  |
| search only: Haiku call only if a skill has 0.05 or more | 96.9 | 95.5 | 96.2 | 8.9 | 95.0 | 83.3 | 89 |  |
| search only: Haiku call only if a skill has 0.1 or more | 96.9 | 96.9 | 96.9 | 5.4 | 95.0 | 83.3 | 80 |  |
| search only: Haiku call only if a skill has 0.2 or more | 93.8 | 96.8 | 95.2 | 3.6 | 95.0 | 50.0 | 58 |  |
| search only: Haiku call only if a skill has 0.3 or more | 89.1 | 98.3 | 93.4 | 1.8 | 95.0 | 33.3 | 52 |  |
| search only: no call if all skills are sure (over 0.9) or unlikely (under 0.05) | 96.9 | 95.5 | 96.2 | 8.9 | 95.0 | 83.3 | 89 |  |
| search only: no call if all skills are sure (over 0.9) or unlikely (under 0.1) | 96.9 | 96.9 | 96.9 | 5.4 | 95.0 | 83.3 | 80 |  |
| search only: no call if all skills are sure (over 0.8) or unlikely (under 0.1) | 96.9 | 96.9 | 96.9 | 5.4 | 95.0 | 83.3 | 78 |  |
| search only: no call if all skills are sure (over 0.8) or unlikely (under 0.2) | 93.8 | 96.8 | 95.2 | 3.6 | 95.0 | 50.0 | 55 |  |
| search only: no call if all skills are sure (over 0.95) or unlikely (under 0.05) | 96.9 | 95.5 | 96.2 | 8.9 | 95.0 | 83.3 | 89 |  |
| search + ce-minilm-l6: Haiku call only if a skill has 0.02 or more | 96.9 | 95.5 | 96.2 | 8.9 | 95.0 | 83.3 | 95 |  |
| search + ce-minilm-l6: Haiku call only if a skill has 0.05 or more | 96.9 | 97.0 | 96.9 | 7.1 | 95.0 | 83.3 | 86 |  |
| search + ce-minilm-l6: Haiku call only if a skill has 0.1 or more | 96.9 | 96.9 | 96.9 | 5.4 | 95.0 | 83.3 | 77 |  |
| search + ce-minilm-l6: Haiku call only if a skill has 0.2 or more | 90.6 | 96.7 | 93.5 | 3.6 | 95.0 | 50.0 | 60 |  |
| search + ce-minilm-l6: Haiku call only if a skill has 0.3 or more | 87.5 | 98.2 | 92.6 | 1.8 | 95.0 | 33.3 | 53 |  |
| search + ce-minilm-l6: no call if all skills are sure (over 0.9) or unlikely (under 0.05) | 96.9 | 97.0 | 96.9 | 7.1 | 95.0 | 83.3 | 82 |  |
| search + ce-minilm-l6: no call if all skills are sure (over 0.9) or unlikely (under 0.1) | 96.9 | 96.9 | 96.9 | 5.4 | 95.0 | 83.3 | 71 |  |
| search + ce-minilm-l6: no call if all skills are sure (over 0.8) or unlikely (under 0.1) | 96.9 | 96.9 | 96.9 | 5.4 | 95.0 | 83.3 | 68 |  |
| search + ce-minilm-l6: no call if all skills are sure (over 0.8) or unlikely (under 0.2) | 90.6 | 96.7 | 93.5 | 3.6 | 95.0 | 50.0 | 48 |  |
| search + ce-minilm-l6: no call if all skills are sure (over 0.95) or unlikely (under 0.05) | 96.9 | 97.0 | 96.9 | 7.1 | 95.0 | 83.3 | 84 |  |
| search + jina-turbo: Haiku call only if a skill has 0.02 or more | 96.9 | 95.5 | 96.2 | 8.9 | 95.0 | 83.3 | 97 |  |
| search + jina-turbo: Haiku call only if a skill has 0.05 or more | 96.9 | 95.5 | 96.2 | 8.9 | 95.0 | 83.3 | 93 |  |
| search + jina-turbo: Haiku call only if a skill has 0.1 or more | 96.9 | 97.0 | 96.9 | 7.1 | 95.0 | 83.3 | 84 |  |
| search + jina-turbo: Haiku call only if a skill has 0.2 or more | 93.8 | 96.8 | 95.2 | 3.6 | 95.0 | 50.0 | 60 |  |
| search + jina-turbo: Haiku call only if a skill has 0.3 or more | 89.1 | 100.0 | 94.2 | 0.0 | 95.0 | 33.3 | 52 |  |
| search + jina-turbo: no call if all skills are sure (over 0.9) or unlikely (under 0.05) | 96.9 | 95.5 | 96.2 | 8.9 | 95.0 | 83.3 | 88 |  |
| search + jina-turbo: no call if all skills are sure (over 0.9) or unlikely (under 0.1) | 96.9 | 97.0 | 96.9 | 7.1 | 95.0 | 83.3 | 79 |  |
| search + jina-turbo: no call if all skills are sure (over 0.8) or unlikely (under 0.1) | 96.9 | 97.0 | 96.9 | 7.1 | 95.0 | 83.3 | 74 |  |
| search + jina-turbo: no call if all skills are sure (over 0.8) or unlikely (under 0.2) | 93.8 | 96.8 | 95.2 | 3.6 | 95.0 | 50.0 | 47 |  |
| search + jina-turbo: no call if all skills are sure (over 0.95) or unlikely (under 0.05) | 96.9 | 95.5 | 96.2 | 8.9 | 95.0 | 83.3 | 89 |  |
| search + mxbai-base-q: Haiku call only if a skill has 0.02 or more | 96.9 | 95.5 | 96.2 | 8.9 | 95.0 | 83.3 | 96 |  |
| search + mxbai-base-q: Haiku call only if a skill has 0.05 or more | 96.9 | 95.5 | 96.2 | 8.9 | 95.0 | 83.3 | 92 |  |
| search + mxbai-base-q: Haiku call only if a skill has 0.1 or more | 96.9 | 97.0 | 96.9 | 7.1 | 95.0 | 83.3 | 81 |  |
| search + mxbai-base-q: Haiku call only if a skill has 0.2 or more | 93.8 | 96.8 | 95.2 | 3.6 | 95.0 | 66.7 | 62 |  |
| search + mxbai-base-q: Haiku call only if a skill has 0.3 or more | 85.9 | 100.0 | 92.4 | 0.0 | 95.0 | 33.3 | 49 |  |
| search + mxbai-base-q: no call if all skills are sure (over 0.9) or unlikely (under 0.05) | 96.9 | 95.5 | 96.2 | 8.9 | 95.0 | 83.3 | 89 |  |
| search + mxbai-base-q: no call if all skills are sure (over 0.9) or unlikely (under 0.1) | 96.9 | 97.0 | 96.9 | 7.1 | 95.0 | 83.3 | 76 |  |
| search + mxbai-base-q: no call if all skills are sure (over 0.8) or unlikely (under 0.1) | 96.9 | 97.0 | 96.9 | 7.1 | 95.0 | 83.3 | 73 |  |
| search + mxbai-base-q: no call if all skills are sure (over 0.8) or unlikely (under 0.2) | 93.8 | 96.8 | 95.2 | 3.6 | 95.0 | 66.7 | 52 |  |
| search + mxbai-base-q: no call if all skills are sure (over 0.95) or unlikely (under 0.05) | 96.9 | 95.5 | 96.2 | 8.9 | 95.0 | 83.3 | 91 |  |
| search + gte-modernbert: Haiku call only if a skill has 0.02 or more | 96.9 | 95.5 | 96.2 | 8.9 | 95.0 | 83.3 | 95 |  |
| search + gte-modernbert: Haiku call only if a skill has 0.05 or more | 96.9 | 95.5 | 96.2 | 8.9 | 95.0 | 83.3 | 93 |  |
| search + gte-modernbert: Haiku call only if a skill has 0.1 or more | 96.9 | 97.0 | 96.9 | 7.1 | 95.0 | 83.3 | 79 |  |
| search + gte-modernbert: Haiku call only if a skill has 0.2 or more | 92.2 | 98.3 | 95.2 | 1.8 | 95.0 | 33.3 | 63 |  |
| search + gte-modernbert: Haiku call only if a skill has 0.3 or more | 89.1 | 98.3 | 93.4 | 1.8 | 95.0 | 33.3 | 55 |  |
| search + gte-modernbert: no call if all skills are sure (over 0.9) or unlikely (under 0.05) | 96.9 | 95.5 | 96.2 | 8.9 | 95.0 | 83.3 | 89 |  |
| search + gte-modernbert: no call if all skills are sure (over 0.9) or unlikely (under 0.1) | 96.9 | 97.0 | 96.9 | 7.1 | 95.0 | 83.3 | 74 |  |
| search + gte-modernbert: no call if all skills are sure (over 0.8) or unlikely (under 0.1) | 96.9 | 97.0 | 96.9 | 7.1 | 95.0 | 83.3 | 69 |  |
| search + gte-modernbert: no call if all skills are sure (over 0.8) or unlikely (under 0.2) | 92.2 | 98.3 | 95.2 | 1.8 | 95.0 | 33.3 | 49 |  |
| search + gte-modernbert: no call if all skills are sure (over 0.95) or unlikely (under 0.05) | 96.9 | 95.5 | 96.2 | 8.9 | 95.0 | 83.3 | 91 |  |
| search + zs-modernbert: Haiku call only if a skill has 0.02 or more | 96.9 | 95.5 | 96.2 | 8.9 | 95.0 | 83.3 | 95 |  |
| search + zs-modernbert: Haiku call only if a skill has 0.05 or more | 96.9 | 95.5 | 96.2 | 8.9 | 95.0 | 83.3 | 94 |  |
| search + zs-modernbert: Haiku call only if a skill has 0.1 or more | 96.9 | 97.0 | 96.9 | 7.1 | 95.0 | 83.3 | 83 |  |
| search + zs-modernbert: Haiku call only if a skill has 0.2 or more | 93.8 | 96.8 | 95.2 | 3.6 | 95.0 | 50.0 | 63 |  |
| search + zs-modernbert: Haiku call only if a skill has 0.3 or more | 87.5 | 96.6 | 91.8 | 3.6 | 95.0 | 16.7 | 52 |  |
| search + zs-modernbert: no call if all skills are sure (over 0.9) or unlikely (under 0.05) | 96.9 | 95.5 | 96.2 | 8.9 | 95.0 | 83.3 | 93 |  |
| search + zs-modernbert: no call if all skills are sure (over 0.9) or unlikely (under 0.1) | 96.9 | 97.0 | 96.9 | 7.1 | 95.0 | 83.3 | 82 |  |
| search + zs-modernbert: no call if all skills are sure (over 0.8) or unlikely (under 0.1) | 96.9 | 97.0 | 96.9 | 7.1 | 95.0 | 83.3 | 76 |  |
| search + zs-modernbert: no call if all skills are sure (over 0.8) or unlikely (under 0.2) | 93.8 | 96.8 | 95.2 | 3.6 | 95.0 | 50.0 | 55 |  |
| search + zs-modernbert: no call if all skills are sure (over 0.95) or unlikely (under 0.05) | 96.9 | 95.5 | 96.2 | 8.9 | 95.0 | 83.3 | 94 |  |
| search + zs-deberta-base: Haiku call only if a skill has 0.02 or more | 96.9 | 95.5 | 96.2 | 8.9 | 95.0 | 83.3 | 95 |  |
| search + zs-deberta-base: Haiku call only if a skill has 0.05 or more | 96.9 | 97.0 | 96.9 | 7.1 | 95.0 | 83.3 | 87 |  |
| search + zs-deberta-base: Haiku call only if a skill has 0.1 or more | 96.9 | 97.0 | 96.9 | 7.1 | 95.0 | 83.3 | 77 |  |
| search + zs-deberta-base: Haiku call only if a skill has 0.2 or more | 95.3 | 96.8 | 96.1 | 3.6 | 95.0 | 66.7 | 59 |  |
| search + zs-deberta-base: Haiku call only if a skill has 0.3 or more | 90.6 | 96.7 | 93.5 | 3.6 | 95.0 | 33.3 | 50 |  |
| search + zs-deberta-base: no call if all skills are sure (over 0.9) or unlikely (under 0.05) | 96.9 | 97.0 | 96.9 | 7.1 | 95.0 | 83.3 | 87 |  |
| search + zs-deberta-base: no call if all skills are sure (over 0.9) or unlikely (under 0.1) | 96.9 | 97.0 | 96.9 | 7.1 | 95.0 | 83.3 | 75 |  |
| search + zs-deberta-base: no call if all skills are sure (over 0.8) or unlikely (under 0.1) | 96.9 | 97.0 | 96.9 | 7.1 | 95.0 | 83.3 | 70 |  |
| search + zs-deberta-base: no call if all skills are sure (over 0.8) or unlikely (under 0.2) | 95.3 | 96.8 | 96.1 | 3.6 | 95.0 | 66.7 | 48 |  |
| search + zs-deberta-base: no call if all skills are sure (over 0.95) or unlikely (under 0.05) | 96.9 | 97.0 | 96.9 | 7.1 | 95.0 | 83.3 | 87 |  |
| search + zs-deberta-large: Haiku call only if a skill has 0.02 or more | 96.9 | 95.5 | 96.2 | 8.9 | 95.0 | 83.3 | 95 |  |
| search + zs-deberta-large: Haiku call only if a skill has 0.05 or more | 96.9 | 95.5 | 96.2 | 8.9 | 95.0 | 83.3 | 88 |  |
| search + zs-deberta-large: Haiku call only if a skill has 0.1 or more | 95.3 | 95.5 | 95.4 | 8.9 | 95.0 | 66.7 | 75 |  |
| search + zs-deberta-large: Haiku call only if a skill has 0.2 or more | 92.2 | 96.8 | 94.4 | 5.4 | 95.0 | 50.0 | 61 |  |
| search + zs-deberta-large: Haiku call only if a skill has 0.3 or more | 89.1 | 98.3 | 93.4 | 1.8 | 90.0 | 33.3 | 49 |  |
| search + zs-deberta-large: no call if all skills are sure (over 0.9) or unlikely (under 0.05) | 96.9 | 95.5 | 96.2 | 8.9 | 95.0 | 83.3 | 88 |  |
| search + zs-deberta-large: no call if all skills are sure (over 0.9) or unlikely (under 0.1) | 95.3 | 95.5 | 95.4 | 8.9 | 95.0 | 66.7 | 75 |  |
| search + zs-deberta-large: no call if all skills are sure (over 0.8) or unlikely (under 0.1) | 95.3 | 95.5 | 95.4 | 8.9 | 95.0 | 66.7 | 71 |  |
| search + zs-deberta-large: no call if all skills are sure (over 0.8) or unlikely (under 0.2) | 92.2 | 96.8 | 94.4 | 5.4 | 95.0 | 50.0 | 53 |  |
| search + zs-deberta-large: no call if all skills are sure (over 0.95) or unlikely (under 0.05) | 96.9 | 95.5 | 96.2 | 8.9 | 95.0 | 83.3 | 88 |  |
| search + the 2 small rerankers: Haiku call only if a skill has 0.02 or more | 96.9 | 95.5 | 96.2 | 8.9 | 95.0 | 83.3 | 97 |  |
| search + the 2 small rerankers: Haiku call only if a skill has 0.05 or more | 96.9 | 97.0 | 96.9 | 7.1 | 95.0 | 83.3 | 90 |  |
| search + the 2 small rerankers: Haiku call only if a skill has 0.1 or more | 96.9 | 96.9 | 96.9 | 5.4 | 95.0 | 83.3 | 79 |  |
| search + the 2 small rerankers: Haiku call only if a skill has 0.2 or more | 92.2 | 96.7 | 94.4 | 3.6 | 95.0 | 50.0 | 61 |  |
| search + the 2 small rerankers: Haiku call only if a skill has 0.3 or more | 87.5 | 98.2 | 92.6 | 1.8 | 95.0 | 33.3 | 54 |  |
| search + the 2 small rerankers: no call if all skills are sure (over 0.9) or unlikely (under 0.05) | 96.9 | 97.0 | 96.9 | 7.1 | 95.0 | 83.3 | 84 |  |
| search + the 2 small rerankers: no call if all skills are sure (over 0.9) or unlikely (under 0.1) | 96.9 | 96.9 | 96.9 | 5.4 | 95.0 | 83.3 | 72 |  |
| search + the 2 small rerankers: no call if all skills are sure (over 0.8) or unlikely (under 0.1) | 96.9 | 96.9 | 96.9 | 5.4 | 95.0 | 83.3 | 69 |  |
| search + the 2 small rerankers: no call if all skills are sure (over 0.8) or unlikely (under 0.2) | 92.2 | 96.7 | 94.4 | 3.6 | 95.0 | 50.0 | 47 |  |
| search + the 2 small rerankers: no call if all skills are sure (over 0.95) or unlikely (under 0.05) | 96.9 | 97.0 | 96.9 | 7.1 | 95.0 | 83.3 | 86 |  |
| search + all local models: Haiku call only if a skill has 0.02 or more | 96.9 | 95.5 | 96.2 | 8.9 | 95.0 | 83.3 | 95 |  |
| search + all local models: Haiku call only if a skill has 0.05 or more | 96.9 | 95.5 | 96.2 | 8.9 | 95.0 | 83.3 | 87 |  |
| search + all local models: Haiku call only if a skill has 0.1 or more | 95.3 | 95.4 | 95.3 | 7.1 | 95.0 | 66.7 | 75 |  |
| search + all local models: Haiku call only if a skill has 0.2 or more | 93.8 | 98.4 | 96.0 | 3.6 | 95.0 | 66.7 | 65 |  |
| search + all local models: Haiku call only if a skill has 0.3 or more | 92.2 | 98.3 | 95.2 | 1.8 | 95.0 | 66.7 | 55 |  |
| search + all local models: no call if all skills are sure (over 0.9) or unlikely (under 0.05) | 96.9 | 95.5 | 96.2 | 8.9 | 95.0 | 83.3 | 80 |  |
| search + all local models: no call if all skills are sure (over 0.9) or unlikely (under 0.1) | 95.3 | 95.4 | 95.3 | 7.1 | 95.0 | 66.7 | 64 |  |
| search + all local models: no call if all skills are sure (over 0.8) or unlikely (under 0.1) | 95.3 | 95.4 | 95.3 | 7.1 | 95.0 | 66.7 | 60 |  |
| search + all local models: no call if all skills are sure (over 0.8) or unlikely (under 0.2) | 93.8 | 98.4 | 96.0 | 3.6 | 95.0 | 66.7 | 46 |  |
| search + all local models: no call if all skills are sure (over 0.95) or unlikely (under 0.05) | 96.9 | 95.5 | 96.2 | 8.9 | 95.0 | 83.3 | 80 |  |

### Time for each pair of texts

- ce-minilm-l6: 8.0 ms for each pair, 0.15 s for 19 candidates
- jina-turbo: 12.2 ms for each pair, 0.23 s for 19 candidates
- mxbai-base-q: 83.8 ms for each pair, 1.59 s for 19 candidates
- gte-modernbert: 73.5 ms for each pair, 1.40 s for 19 candidates
- zs-modernbert: 140.0 ms for each pair, 2.66 s for 19 candidates
- zs-deberta-base: 156.6 ms for each pair, 2.97 s for 19 candidates
- zs-deberta-large: 452.7 ms for each pair, 8.60 s for 19 candidates
