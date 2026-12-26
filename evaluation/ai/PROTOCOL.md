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
