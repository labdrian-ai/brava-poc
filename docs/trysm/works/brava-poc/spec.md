# brava-poc

Status: Accepted on 2026-12-22 (brava-poc-9). Type of change: new project.

## What and why

Brava's Commercial Director cannot see what customers complain about, where, or how much order money is at risk. The PoC turns a CSV export (2026-09 to 2026-11) into a clean, classified dataset, an executive dashboard, a spreadsheet the Commercial team can query alone, and a production architecture for 1 million records a day.

The dashboard answers three questions: where the main focus of claims is; which zones, channels and products hold the most economic risk; which operational action comes first.

The brief asks for the focus "actualmente", so the first answer separates the three-month total from the latest month. A keyword reading of the raw data, before Gemini, shows why: the four texts about bad Honey go from 5 claims in September and 3 in October to 68 in November, about ARS 43 M, in every zone, while logistics leads the three-month total.

Deliverables: Git repository with a notebook, final dataset, Looker Studio dashboard, Google Sheets file, architecture diagram. Text the client reads is in Spanish; code and its documentation are in English.

## Definitions

Decided: risk (brava-poc-2), amounts (brava-poc-3), urgency (brava-poc-4), product (brava-poc-5), accounts (brava-poc-1), storage (brava-poc-6), repository with notebook (brava-poc-7).

Accepted with this spec (brava-poc-9):

- **Duplicates**: the 18 repeated rows are identical in every column; keep one per `id_reclamo`. The same ID with different content stops the run with an error.
- **Dates**: `YYYY-MM-DD`, `DD/MM/YYYY` and `DD-MM-YY`, stored as a date. Day comes first: 36 of the 53 slash dates have a first number above 12 and none has a second one above 12. A date in another format stops the run.
- **Zone**: normalised to AMBA Oeste, AMBA Norte, AMBA Sur, CABA, Interior. The 14 empty ones come from the customer's other rows, since every customer has a single zone; they are flagged.
- **Channel**: normalised to On-Premise (Bares/Resto), Distribuidor, Supermercado / Retail.
- **Categories**: the five of the brief: Logística/Entrega, Calidad de Producto, Facturación, Quiebre de Stock, Consulta/Sin Reclamo. A real claim is any row outside the last one. A text that fits two takes the one of its root cause (brava-poc-8).
- **Focus** is shown by number of claims and by amount, since the two can rank differently.
- **Sentiment**: Negativo expresses harm or displeasure; Neutro states or asks something without either; Positivo is praise.
- **Corrections to Gemini**: when the owner disagrees with a label, the prompt is corrected and all 29 texts run again. What still differs goes in a separate overrides file and its rows say `manual`; the saved response is never edited by hand.
- **Comments without content** (empty, `N/A`, `Sin comentarios.`): not sent to Gemini; a rule sets Consulta/Sin Reclamo, Neutro, Baja, and a column says whether the rule, Gemini or a manual override classified the row.
- **Gemini**: the 29 distinct texts go in one structured-output request, to a single model whose name is stored in the dataset, then join back to the rows. Only the comment text is sent, because Google uses free-tier content to improve its products. A missing or repeated item, or a value outside the allowed list, is retried and then stops the run; nothing is filled in silently. The response is saved in the repository, so the notebook runs again without a key.

## Technology

| Need | Choice | Checked |
|------|--------|---------|
| Processing | Python with pandas: a small tested module, and one notebook that explains it and opens in Colab. Its first cell fetches the repository at a fixed version, since Colab opens the notebook file alone | Versions pinned when built |
| Classification | `gemini-3.8-flash`, or `gemini-3.6-flash` while the first is overloaded; both stable and free of charge on the free tier; key in `GEMINI_API_KEY` | [models](https://aistudio.google.com/docs/models), [pricing](https://aistudio.google.com/docs/pricing), 2026-12-22. Text limits are not published there. On 2026-12-22 the key worked with 3.6; 3.8 answered 503 or timed out |
| Storage | BigQuery sandbox: no card, 10 GiB, tables expire after 60 days, no DML or streaming; CSV loaded from the console | [sandbox](https://docs.cloud.google.com/bigquery/docs/sandbox), [load quickstart](https://docs.cloud.google.com/bigquery/docs/quickstarts/load-data-console), which covers the sandbox, 2026-12-22. `bq load` without billing is not checked |
| Dashboard | Looker Studio (renamed Data Studio in April 2026), built in the browser, with owner's credentials so viewers need no access to BigQuery | [rename](https://cloud.google.com/blog/products/data-analytics/looker-studio-is-data-studio), [credentials](https://docs.cloud.google.com/data-studio/data-credentials-article), 2026-12-22 |
| Spreadsheet | Google Sheets through its connector, filtered with slicers, which a read-only visitor can use | Connected to the personal account; [slicers](https://support.google.com/docs/answer/9245556), 2026-12-22. Use while signed out is not checked |

Skills: `dataviz` for the dashboard, `anthropic-skills:google-workspace` for the spreadsheet. None to install.

Design: the brand of the brief, Ámbar Dorado `#D97706`, Negro Malta `#1C1917`, Crema Espuma `#F5F5F4`, Gris Pizarra `#57534E`, and the logo in the brief's PDF.

## Out of scope

- Deploying the production architecture: it is a diagram.
- Connected Sheets, and any resource that needs billing.
- Estimating missing amounts or correcting the product of a row.

## Units

| ID | Unit | Result | Check | Status |
|----|------|--------|-------|--------|
| 1 | Clean | Clean dataset with quality flags, and a short table of each problem and its criterion | Tests pass; 400 rows, no empty zone, 5 zones, 3 channels, 10 empty amounts, amounts add up to ARS 306,375,958.81 | Pending |
| 2 | Classify | Category, sentiment and urgency on every row | Tests pass without network; the owner reviews the 29 classified texts and approves the resulting critical risk; 373 real claims holding ARS 296,557,873.39, or each difference explained | Pending |
| 3 | Publish data | Final CSV, and the BigQuery table | Row count and total amount match between CSV and BigQuery | Pending |
| 4 | Notebook | Notebook with the exploration, the criteria and the results | Runs from start to end in a real Colab session, opened from the link to be delivered, without a key. Needs the public repository pushed first (brava-poc-10) | Pending |
| 5 | Spreadsheet | Data copy, pivot table by zone and category (count and amount), formula indicator, trend by month, chart, slicers | Totals match the CSV; in a private window, a read-only visitor changes a slicer and the figures change | Pending |
| 6 | Dashboard | One-page Looker Studio report with interactive filters, the monthly change by category, the recommended action, and high-resolution captures | Totals match the CSV; the link opens in a private window; the captures are readable | Pending |
| 7 | Architecture | One slide, exported to PDF: ingestion, batch and streaming enrichment, orchestration, cost control, security and privacy, for 1 million records a day | Covers each component the brief lists; service claims checked in current documentation | Pending |

The recommended action of unit 6 is written from the classified data, and the owner approves it.

## Handover

One email with five items: the repository link and the link that opens its notebook in Colab, the final dataset (file or link), the Looker Studio link or captures, the Google Sheets link, and the architecture diagram as PDF. Before it is sent, every link is opened in a private window, signed out, to prove that the evaluators can see it. The email always carries the captures and says when the BigQuery tables expire; the CSV reloads them.

Delivery: the repository is public (brava-poc-10). Creating it, pushing, and sending the email each wait for the owner's yes.
