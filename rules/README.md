# rules/

Explainable detection rules (sprint 3):

| Code | Rule | Principle |
|------|------|-----------|
| R1 | Shared device | A device used by several distinct accounts. |
| R2 | Common beneficiary | Several accounts sending money to the same beneficiary within a time window. |
| R3 | Transfer chain | A succession of transfers between accounts within a time window. |

Each rule will expose its data sources, exact criterion, query, expected output, and a positive and a negative test.
