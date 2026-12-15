# Hinata Solar — current dashboard

This FYP folder contains the current Streamlit dashboard, four finalized
backend pipelines, five selected trained models, required weather/profile data
and Model Evidence files. Models and application logic were not changed.

## Launch

Open a terminal in `Hinata_Solar_Streamlit_V2` and run:

```powershell
python -m pip install -r requirements.txt
python -B -m streamlit run app.py --server.address 127.0.0.1 --server.port 8505
```

Or run `start_dashboard.ps1`.

Keep the parent FYP folder structure intact: the four root pipeline modules and
`outputs/` are required. Solar model paths point into `outputs/solar_et_tuning_v2/`;
they are not stored in `final_model_bundle/`. Household models support 1, 6 and
12 historical months only. No retraining is needed to run the dashboard.

Configure supports both solar journeys, Domestic General / Domestic ToU and
SELCO / Solar ATAP. See `TARIFF_AND_ATAP_RULES.md` for assumptions and limitations.
Historical electricity inputs are kWh. Investment inputs remain RM.

## Validation

```powershell
python -B -m unittest discover -s tests -p "test_*.py" -v
```

Three current test modules cover billing, backend calculations and project paths.
Two older UI scripts targeted retired widgets and were archived with older code.

## Research notebooks and reproducibility

The FYP root also contains the 27 numbered data-loading, preprocessing, model
comparison, tuning, validation, final export and integration notebooks, with their
source datasets and saved research outputs kept at their existing paths.
Read `../CURRENT_RESEARCH_WORKFLOW.md` for the ordered workflow and the distinction
between deployed models and research comparators.

Unrelated older experiments, duplicate/unfixed notebooks and obsolete dashboard
versions remain in the recovery archives outside FYP. No models were retrained
and no application logic was changed during organization/restoration.


The two original 02 notebooks are combined in `../01_Household_Data_Preprocessing_and_QA.ipynb` (Part A preprocessing, Part B QA). Its path settings locate FYP from the working directory or its parents. `../NOTEBOOK_RENAME_MAP.csv` maps historical notebook names to current names; model and data paths are unchanged. Notebook outputs were preserved; expensive training notebooks were not rerun during organisation.
