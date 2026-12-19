# PDF report of an analysis

The report is built by `reports/pdf_report.py` (reportlab) and downloaded with the **Export PDF** button:
on the Overview it covers every alert, on the Alerts page only the alerts that match the active filters
(rule, priority, period). It is generated when the button is clicked, from the data of that moment.

| Section | Content |
|---|---|
| Cover | Platform name, analysis number, date, who ran it, data period, transactions examined, active filters, number of alerts in the report, who generated it and when |
| Summary | Key figures (transactions, volume, alerts, high priority, accounts involved and amount under alert), donut of alerts by rule, bar of alerts by priority |
| Alerts at a glance | One line per alert, most urgent first: id, priority, rule, first sentence of the explanation |
| One page per alert | Rule and priority, time window, first and last detection; the suspicious path drawn dot by dot (R3 chain ORIGIN → MULE → FINAL with amounts, transaction ids and devices, or for R1 / R2 every account linked to the shared device or common beneficiary); why the alert was raised; entities involved; table of the transactions |
| Appendix | The three rules with the thresholds used by the analysis, how priorities are set, and a reminder that an alert is a suspicion, not a proof |

The file name is `excellia_report_<run>_<date>_<time>.pdf`.
