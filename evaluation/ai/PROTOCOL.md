# AI check, stage 1: can a small free model rank trials better?

Written on 26 December 2026, before any model was scored. Changes made after that date are listed at the end.

**Question.** If a small open ranking model reads each trial's title and abstract, do more of the trials that an update went on to cite
appear in the top 20?

**Models** (all free to download, and run on an ordinary computer): MS MARCO MiniLM L-6 and L-12 (general web search), mxbai-rerank-xsmall
(general), and MedCPT cross-encoder (trained on PubMed searches). The first three are tested in the compressed form a web page would load.

**What the model sees.** One trial at a time (title and abstract, cut at 512 tokens in total), against one of two descriptions of the older
review version: its title alone, or its title, objective and selection criteria. Nothing from the newer version is shown.

**How it is used.** The current ranking picks the top 100 trials for each update. A second logistic regression then reorders those 100 using
the seven existing features plus the model's score. Trials below 100 keep their order.

**Data split.** The same as the existing time check. Tuning: updates up to 2020, leaving out any review that also has a later update.
Test: updates from 2021.

**Choosing.** Each of the eight combinations is measured on the tuning set only, with 5-fold cross-validation by review. The one with the
most cited trials in the top 20 is chosen. Only that one is run on the test set, once.

**Pass mark.** On the test set, compared with the current ranking trained on the same tuning data:
1. at least 3 percentage points more of the added trials in the top 20, and
2. a 95% interval for the gain that stays above zero (paired bootstrap, resampling reviews, 2,000 samples).

**Also reported, whatever happens:** top 10 and top 50, the gain in updates from 2024 on (published after these models were trained), the
result of using the model's score alone, and speed.

---

# Result (26 December 2026): did not pass

MedCPT shown the review's title was the best of the eight combinations on the tuning set (`tuning_result.txt`) and was run once on the test
set (`stage1_result.json`): 208 updates with 3,148 added trials.

| Added trials in the | Now | With MedCPT | MedCPT's score alone |
|---|---|---|---|
| top 10 | 22.6% | 25.1% | 20.4% |
| **top 20** | **34.5%** | **36.8%** | 32.8% |
| top 50 | 51.9% | 56.2% | 53.9% |

The gain in the top 20 is 2.3 points (95% interval 0.9 to 3.6). It is unlikely to be chance, but it is below the 3 points set in advance, so
the page does not use the model. On updates from 2024 on, the gain was 2.5 points (1.0 to 4.3), so it does not seem to come from the model
having seen the updates in training. On four processor cores the compressed model (110 MB) scored about 6 trials a second.

No changes were made to the rules after they were written.
