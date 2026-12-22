# Decisions of brava-poc

| ID | Date | Decision | Who decided |
|----|------|----------|-------------|
| brava-poc-1 | 2026-12-22 | Every Google asset (Gemini key, Drive, Sheets, Looker Studio, BigQuery) lives in the owner's personal Gmail account, not in a work account. | Owner |
| brava-poc-2 | 2026-12-22 | Money at risk is the order amount of every real claim. Next to it, critical risk counts only the claims of urgency Alta. Praise, queries and empty comments add no risk. | Owner |
| brava-poc-3 | 2026-12-22 | A negative amount becomes positive. A missing amount stays empty and is never estimated. Both rows still count as claims and are flagged, and the dashboard states how many have no amount. | Owner |
| brava-poc-4 | 2026-12-22 | Urgency is Alta when the customer cannot sell or pay, lost goods, holds product unfit for consumption, or asks for an immediate solution. Media is a real claim without that impact. Baja is a query, praise, or a minor problem already solved. | Owner |
| brava-poc-5 | 2026-12-22 | Product analysis uses the column `producto`. A row whose comment names another product is flagged and reported as a quality problem. | Owner |
| brava-poc-6 | 2026-12-22 | The final dataset lives in BigQuery without billing. Looker Studio reads it there, and the spreadsheet receives a copy. Connected Sheets is left out because it needs billing enabled. Sandbox tables expire after 60 days. | Owner |
| brava-poc-7 | 2026-12-22 | The processing deliverable is a Git repository with a tested module and one notebook that opens in Colab, not a Colab notebook alone nor a repository of scripts alone. Its visibility is brava-poc-10. | Owner |
| brava-poc-8 | 2026-12-22 | A comment that fits two categories takes the one of its root cause, what failed first, not of the remedy. An incomplete delivery billed in full, and boxes broken when unloaded, are Logística/Entrega. | Owner |
| brava-poc-9 | 2026-12-22 | The spec of brava-poc is accepted, with the definitions it listed as proposed. | Owner |
| brava-poc-10 | 2026-12-22 | The GitHub repository of the delivery is public, with the challenge CSV and `docs/trysm` in it, so the notebook opens in Colab without an account. Creating it and pushing still need the owner's yes. | Owner |
