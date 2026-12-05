# Synthetic Hold'em policy dataset

## Data card

- **Dataset:** `synthetic-holdem-heuristic-v1`, schema 1.
- **Source and labels:** seeded trajectories generated locally with the
  repository's balanced `HeuristicAgent`; labels are its legal action kinds.
  No user sessions, internet data, third-party data, or external teacher model
  are used.
- **License:** synthetic project-generated data. No third-party data license
  is inherited or asserted; this repository does not currently declare a
  dataset-specific redistribution license.
- **Intended use:** demonstrate data validation, leakage-resistant splits,
  supervised policy training, and AI test techniques. Imitating the teacher
  does not establish poker strength.
- **Limitations:** labels inherit the teacher's heuristics and stochastic
  choices; synthetic action trajectories do not represent human play or the
  full poker state distribution. The test split is reserved for final
  evaluation and must not be used for training or model selection.

Each decision stores only features derived from the acting player's hole cards,
revealed board, public action history, legal actions, and public betting state.
It stores no raw deal, opponent hole cards, unrevealed board cards, or action
history. `group_id` groups every decision from a generated hand; all hands from
one seed remain in one split. Train, validation, and test seed lists must be
pairwise disjoint.

The opponent-style feature is a coarse bucket derived from observed public
actions, not the synthetic opponent's hidden policy identity. Position is a
button-relative seat offset; the street and hand-strength bucket are explicit
features. Labels are checked against the stored legal-action mask.

## Reproducible generation

The checked-in dataset uses 32 training seeds, 8 validation seeds, and 8
independent test seeds, with 8 hands per seed. The generator separates deal
and per-player action RNG streams and rotates the button by hand.

```powershell
.\.venv\Scripts\python.exe -m poker.ai_testing.dataset `
  --train-seeds 60000 60001 60002 60003 60004 60005 60006 60007 60008 60009 60010 60011 60012 60013 60014 60015 60016 60017 60018 60019 60020 60021 60022 60023 60024 60025 60026 60027 60028 60029 60030 60031 `
  --validation-seeds 61000 61001 61002 61003 61004 61005 61006 61007 `
  --test-seeds 62000 62001 62002 62003 62004 62005 62006 62007 `
  --hands-per-seed 8 `
  --output data\ai_testing\heuristic_v1.json
```

The command writes `heuristic_v1_quality.json` next to the dataset. The report
includes row/group counts and action, street, position, and opponent-style
distributions. Schema, ranges, legal labels, duplicate decision IDs, hidden
field exclusion, and split isolation are validated before writing.
