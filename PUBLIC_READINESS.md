# Public-readiness evidence and outstanding information

Review date: 16 December 2026. **Decision: keep the GitHub repository private.** Public visibility requires the owner's later explicit approval after reviewing the unresolved items below.

This is a source/permission evidence register. A pending item means the available evidence does not establish its redistribution scope; it is not a finding that the owner infringed rights. Attribution documents cannot manufacture a missing permission.

## Current findings

| Material | Evidence state | Remaining action |
|---|---|---|
| Open-Meteo data | Official provider identifies CC BY 4.0; attribution and transformation notices are now recorded | Keep these notices with the data and separate exports. Free hosted API access remains non-commercial and rate-limited. |
| ERA5 underlying historical data | Saved production manifest explicitly selects ERA5; official CDS catalogue identifies a CC-BY licence | Retain ECMWF/C3S credit, dataset DOI and applicable source notices. Do not mislabel unpinned legacy/best-match responses as exclusively ERA5. |
| PVGIS simulated references | Official JRC usage conditions checked; source/modification credit recorded | Carry suitable PVGIS/JRC acknowledgement with independently shared results or a public dashboard demonstration; no provider endorsement. |
| Lora / Nunito Sans | Official font-directory OFL 1.1 notices checked; font binaries are not bundled | If self-hosting/redistributing fonts later, include their original complete licence/copyright notices. |
| Ausgrid annual/monthly data | Bundled archive README reports CC BY 3.0 Australia, but original current publisher grant could not be independently verified | Supply original licence evidence and confirm its scope for each file group. |
| Ausgrid PDF, spreadsheet and archive README | Original notices retained; a broad ancillary-document redistribution grant was not established | Confirm whether these are covered by the dataset grant or obtain the applicable separate permission. |
| Six paintings | General prior ChatGPT statement; current file-level confirmation pending | Complete every row in `ASSET_PROVENANCE.md`, including any external reference inputs. |
| Sun icon, design/template inputs and other reused material | Project-local implementation found; independent authorship/provenance not established from file contents | Confirm original/generated work or list source/licence for anything incorporated. |
| Tariff / ATAP / holiday reference sources | Factual inputs are coded locally; original reference pages have mixed/restrictive or unverified reproduction terms | Confirm whether any expressive material was copied. A factual implementation is distinct from republication of provider pages, PDFs, branding or layouts. |
| Scott et al. literature baseline | Article source and CC BY 4.0 published-version status verified; notebooks identify an adapted method using FYP data | Confirm any copied paper figures/code/text beyond the documented method citation; no original paper dataset is bundled. |

## Specifically needed from the owner

### 1. Ausgrid download and licence evidence

Supply the actual download/archive URL and approximate acquisition date, plus an original publisher/catalogue licence notice, archived publisher screenshot/record, or written permission covering public redistribution. The desired evidence must identify the relevant material, not just name Creative Commons generally:

- Annual CSVs: `Solar home 2010-2011.csv`, `Solar home 2011-2012.csv`, `Solar home 2012-2013.csv`.
- Monthly CSVs: `SolarMonthlyData_2657Custs.csv` and `NonSolarMonthlyData_4064Custs.csv`.
- Ancillary files: `Ausgrid solar home electricity data notes (Aug 2014).pdf`, `Solar Monthly Data Notes.xlsx`, and the archive README where its reproduction permission differs.

The archive README identifies Pierre Haessig's May 2026 copy. His separate analysis-code licence explicitly does not license Ausgrid's dataset. The old publisher URL returned 404 and the public data.gov.au metadata endpoint returned 503 during this review. If licence evidence cannot be recovered, keep the material private while deciding a distribution approach; no files have been removed or changed as a workaround.

### 2. File-specific artwork declarations

For each of the six named paintings in [ASSET_PROVENANCE.md](ASSET_PROVENANCE.md), confirm generation/source, creator/owner, external reference-image inputs, edits and permission for public repository distribution. Provide a source and licence/permission for every external input that requires one. A brief declaration is sufficient for an original ChatGPT-generated file with no external image input; a date/output record is useful supporting evidence.

### 3. Other incorporated assets or excerpts

State whether any external photos, icons/logos, HTML/CSS templates, paper figures, source-code snippets or reference-document screenshots were actually incorporated. For each, provide the original URL, creator, applicable licence/version or permission, modifications and required credit. If none, explicitly confirm that. Merely using a reference for visual inspiration is not the same factual claim as copying its protected material.

For TNB, ST, SEDA, MOF, Sabah and JAKIM material, identify any copied text/tables/graphics beyond the locally implemented facts. No full tariff, ATAP or holiday PDF is tracked in the reviewed repository. No permission request is made here for the mere existence of a numerical rate/date in original calculations; copies of expressive source material need their own established basis. TNB's posted terms also contain a linking-consent clause; supply any applicable existing permission, or clarify its application to the intended public use. Relevant restrictive terms and unresolved scope are documented in [THIRD_PARTY_NOTICES.md](THIRD_PARTY_NOTICES.md).

### 4. Your own code's intended reuse terms (decision, not a missing dataset permission)

No project-wide `LICENSE` is selected. Say whether you intend to keep your original code under reserved rights for submission or later offer an open-source licence. Public hosting alone does not create a general reuse licence, and choosing an open-source licence is not required merely to document credits. Third-party data/fonts/art retain their own terms either way. No licence has been applied to your code or models without your choice.

## What this documentation completes

The repository now has a source register, provider/licence links, appropriate draft data/transformation credits, font credits, literature-source distinctions, a six-file artwork register and a precise missing-evidence list. The credits distinguish simulated PVGIS references, historical reanalysis, live forecasts, public household research records and project-derived outputs.

No source code, dataset, trained model, notebook, calculation, navigation, download, artwork file or research pipeline was modified. Display/export attribution has not been inserted into application code under this documentation-only scope; keep the notices with separately distributed outputs and review public deployment presentation when relevant.

Do not infer public clearance from a successful clean-clone test. Once the outstanding evidence is supplied, update this register and review the actual distribution package. Keep the repository private until that review is complete and the owner explicitly approves publication. Documentation-only updates to a private repository are not a change of visibility.
