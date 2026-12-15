# Residential Solar Energy Prediction and Decision Support Dashboard

Hinata Solar is a Streamlit-based Final Year Project (FYP) developed for residential solar energy planning in Malaysia. The project integrates machine learning-based solar energy and household electricity consumption predictions with an interactive decision support dashboard.

The repository contains the working application, trained prediction models, data preparation workflows, model comparison, tuning and validation notebooks.

## Download the Complete Project

Install [Git LFS](https://git-lfs.com/) before cloning. A normal source ZIP or a clone without LFS model downloads is not sufficient to run predictions.

```sh
git lfs install
git clone -c core.longpaths=true -c core.autocrlf=false https://github.com/yongennn/Solar-Energy-Prediction-FYP.git
cd Solar-Energy-Prediction-FYP
git lfs pull
git lfs fsck
```

The clone options preserve file line endings and support long Windows paths without changing global Git settings. A short destination path is also recommended on Windows.

Keep the repository structure intact. The dashboard depends on the four pipeline modules at the repository root and the relative paths in `outputs/`.

## Run the Dashboard

The project uses Python 3.12. Creating a virtual environment is recommended.

```sh
python -m venv .venv
# Windows PowerShell: .\.venv\Scripts\Activate.ps1
# macOS/Linux: source .venv/bin/activate
python -m pip install -r requirements-dashboard-lock.txt
python -B -m streamlit run Hinata_Solar_Streamlit_V2/app.py --server.address 127.0.0.1 --server.port 8505
```

The existing `Hinata_Solar_Streamlit_V2/requirements.txt` remains unchanged. The `requirements-dashboard-lock.txt` file records the direct dashboard packages installed in the project environment.

## Dashboard Features

- Residential solar planning and existing solar system assessment.
- Household electricity consumption prediction using 1, 6 or 12 months of historical consumption data.
- Solar energy generation prediction.
- Domestic General and Time-of-Use (ToU) tariff assessment.
- SELCO and Solar ATAP scenario analysis.
- Energy scenario comparison and investment screening.
- Installation quotation and maintenance cost inputs.
- Model evidence and performance information.
- CSV export functionality.

## Frozen Prediction Models

### Solar Energy Prediction

- Ensemble model consisting of 75% Random Forest and 25% Extra Trees.
- Model configuration: `outputs/final_model_bundle/solar_model_manifest.json`.
- Trained model binaries: `outputs/solar_et_tuning_v2/`.

### Household Electricity Consumption Prediction

- One-month input: HistGradientBoosting.
- Six-month input: Extra Trees with an 80% annual anchor.
- Twelve-month input: Extra Trees.
- Three-month input is not supported.

The five deployed `.joblib` model files are tracked through Git LFS. The trained models must be downloaded and do not require retraining to launch the dashboard.

## Data, Research and Reproducibility

The project includes 27 ordered research notebooks covering data preparation, model development, model comparison, hyperparameter tuning and validation.

Refer to:

- `CURRENT_RESEARCH_WORKFLOW.md`
- `NOTEBOOK_RENAME_MAP.csv`

Data loading and preprocessing begin in notebooks 01–03. Existing notebook outputs, prepared datasets, quality assurance results, research comparison metrics and figures are retained.

To install the research dependencies:

```sh
python -m pip install -r requirements-research.txt
```

Not all notebook branches are mandatory prerequisites for running the dashboard. The dependency list records the installed direct research packages, and fresh-environment execution of every historical experiment is not guaranteed.

Review notebook controls before execution, as training and export cells may overwrite existing research outputs.

The original Ausgrid CSV data and source notices are located in `Ausgrid_solar_home_data/`. Prepared solar and household research datasets are retained under their respective `outputs/` directories.

Kuala Lumpur has a saved 2023 historical weather feature archive. Other supported cities may retrieve historical weather through Open-Meteo. Optional short-term weather forecasts require internet access and API availability.

Annual solar planning is based on historical weather conditions rather than forecasts of a future year's weather.

## Validation

The project includes billing, backend and project-path tests.

```sh
python -B -m unittest discover -s Hinata_Solar_Streamlit_V2/tests -p "test_*.py" -v
```

Model manifests, source-alignment checks and saved export verification files are available in `outputs/final_model_bundle/`.

Saved notebook results represent historical research evidence.

## Repository Scope

Generated caches, temporary processing files, intermediate checkpoints and non-deployed model binaries are excluded through `.gitignore`.

Relevant research notebooks, prepared datasets, saved evaluation metrics, quality assurance summaries and figures are retained.

The deployed prediction models do not require retraining to operate the dashboard.

## Interpretation and Limitations

Refer to `Hinata_Solar_Streamlit_V2/TARIFF_AND_ATAP_RULES.md` and the dashboard's Model Evidence page for modelling assumptions, tariff calculations, export settlement details and system limitations.

Energy predictions and financial screening results are estimates and should not be interpreted as official TNB electricity bills or guaranteed investment returns.

## Data Sources

- **Household Electricity Consumption:** [Ausgrid Solar Home Electricity Data](https://github.com/pierre-haessig/ausgrid-solar-data)
- **Historical and Forecast Weather Data:** [Open-Meteo](https://open-meteo.com/)
- **Solar Energy and Photovoltaic Data:** [PVGIS – European Commission Joint Research Centre](https://re.jrc.ec.europa.eu/pvg_tools/en/)

Detailed data descriptions, research methodology and references are available in the Final Year Project (FYP) report.

## Third-Party Notices

Original data source notices and third-party licence and attribution information are retained in their respective repository files.

See [THIRD_PARTY_NOTICES.md](THIRD_PARTY_NOTICES.md) for further information. No blanket licence is granted over third-party materials.
