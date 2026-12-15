# Residential Solar Energy Prediction and Decision Support Dashboard

Hinata Solar is a Streamlit Final Year Project for residential solar planning in Malaysia. This submission preserves the working application and frozen trained models, alongside its data preparation, model comparison, tuning and validation notebooks.

## Download the complete project

Install [Git LFS](https://git-lfs.com/) before cloning. A normal source ZIP or a clone without LFS model downloads is not sufficient to run predictions.

```sh
git lfs install
git clone -c core.longpaths=true -c core.autocrlf=false https://github.com/yongennn/Solar-Energy-Prediction-FYP.git
cd Solar-Energy-Prediction-FYP
git lfs pull
git lfs fsck
```

The clone options preserve file line endings and support long Windows paths without changing global Git settings. A short destination path is also recommended on Windows.

Keep this repository structure intact. The dashboard depends on the four pipeline modules at the repository root and the relative paths in `outputs/`.

## Run the dashboard

The submission environment uses Python 3.12. Creating a virtual environment is recommended.

```sh
python -m venv .venv
# Windows PowerShell: .\.venv\Scripts\Activate.ps1
# macOS/Linux: source .venv/bin/activate
python -m pip install -r requirements-dashboard-lock.txt
python -B -m streamlit run Hinata_Solar_Streamlit_V2/app.py --server.address 127.0.0.1 --server.port 8505
```

The existing `Hinata_Solar_Streamlit_V2/requirements.txt` remains unchanged. `requirements-dashboard-lock.txt` records the direct dashboard packages installed in the submission environment; it is not a complete transitive dependency lock.

The dashboard supports planning and existing-owner journeys, 1/6/12 months of historical household consumption in kWh, Domestic General/ToU, SELCO/Solar ATAP, energy scenarios, investment screening, Model Evidence and CSV exports. Installation quotations and maintenance costs remain separate RM inputs.

## Frozen prediction models

- Solar: 75% Random Forest + 25% Extra Trees, selected by `outputs/final_model_bundle/solar_model_manifest.json`. Both solar model binaries are in `outputs/solar_et_tuning_v2/`.
- Household: HistGradientBoosting for one input month, Extra Trees for six and twelve months; the six-month branch applies the existing 80% annual anchor. Three-month input is unsupported.
- Five deployed `.joblib` files are tracked through LFS. Models must be downloaded, not replaced with older candidates or retrained just to launch the app.

## Data, research and reproducibility

Read `CURRENT_RESEARCH_WORKFLOW.md` and `NOTEBOOK_RENAME_MAP.csv` for the 27 ordered notebooks and historical name mapping. Data loading/preprocessing starts in notebooks 01â€“03. Existing notebook outputs, prepared datasets, QA results, research comparison metrics and figures are retained.

For the research package set used on the submission machine:

```sh
python -m pip install -r requirements-research.txt
```

Notebook branches are not all mandatory prerequisites. This dependency list records the installed direct research packages; fresh-environment execution of every historical experiment is not guaranteed. Review notebook controls before running them: training/export cells can overwrite their intended research outputs. Do not rerun all notebooks against the frozen working project merely to start the dashboard.

Original Ausgrid CSV data and its attribution documents are under `Ausgrid_solar_home_data/`. The aligned historical solar and corrected household research datasets remain under their original `outputs/` paths. The public Ausgrid data contains customer identifiers and postcodes; retain the original source notice and dataset attribution.

Kuala Lumpur has a saved 2023 historical weather feature archive and provenance. Other supported cities may retrieve historical weather through Open-Meteo. The optional short-term forecast requires internet access and current API availability. Annual planning uses historical weather, not a forecast of a future year's weather.

## Validation

```sh
python -B -m unittest discover -s Hinata_Solar_Streamlit_V2/tests -p "test_*.py" -v
```

The billing, backend and project-path tests are included. Model manifests, source-alignment checks and saved export verification files are under `outputs/final_model_bundle/`. Saved notebook results are historical evidence, not a claim that every notebook was rerun during submission packaging.

## Submission selection

`.gitignore` excludes generated Python/weather caches, per-household checkpoints, tuning caches, raw API response caches, processing databases, data staging chunks, review ZIPs and non-deployed model binaries. These files remain untouched in the original local project. Their associated research notebooks, prepared datasets, saved metrics, QA summaries and relevant figures are retained. Reproducing omitted experiment binaries or intermediate caches can require the corresponding research notebook and additional processing; the deployed models need no retraining.

## Interpretation and permissions

See `Hinata_Solar_Streamlit_V2/TARIFF_AND_ATAP_RULES.md` and the dashboard's Model Evidence page for assumptions, provisional tariff/export settlement details and limitations. Predictions and financial screening are estimates, not official TNB bills or guaranteed investment returns.

This repository is private for academic submission. No blanket licence is granted over third-party datasets or artwork. Preserve existing attribution notices and confirm permissions before wider redistribution.

## Data and asset attribution

See [Third-party notices and data sources](THIRD_PARTY_NOTICES.md), [Artwork provenance](ASSET_PROVENANCE.md), and [Public-readiness evidence](PUBLIC_READINESS.md).

- **Household data:** Ausgrid Solar home electricity data. The archive README reports [CC BY 3.0 Australia](https://creativecommons.org/licenses/by/3.0/au/); confirmation of the original grant and its file scope remains pending. Keep the original source notices.
- **Weather data:** [Open-Meteo](https://open-meteo.com/), [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/), including the documented ERA5 historical source from ECMWF/Copernicus C3S. Hosted free API access has separate non-commercial-use conditions.
- **Simulated solar references:** [PVGIS, European Commission Joint Research Centre](https://joint-research-centre.ec.europa.eu/photovoltaic-geographical-information-system-pvgis/general-information/usage-conditions-data-protection_en). Project-generated features, predictions and figures modify or derive from the documented input sources; they are not provider-endorsed measurements.
- **Fonts:** Lora and Nunito Sans via Google Fonts; official SIL Open Font License notices are linked in the third-party notice.
- **Artwork:** a general prior ChatGPT source statement is recorded; confirmation for each of the six painting files and any external/reference inputs is pending. No universal artwork permission is implied.

Tariff, Solar ATAP, holiday and literature references are separately identified in the source register. Factual calculations do not establish permission to reproduce a publisher's protected text, figures, branding or documents. No blanket code/model/data licence is selected by these credits.

**Public-release status: pending evidence and owner approval.** The repository must remain private until the outstanding items in `PUBLIC_READINESS.md` are resolved and publication is explicitly approved. This documentation update does not change dashboard code, data, models, calculations or visual behaviour.
