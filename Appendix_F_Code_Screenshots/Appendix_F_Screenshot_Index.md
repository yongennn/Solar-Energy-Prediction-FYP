# Appendix F: Representative Sample Code Implementation

Exactly 17 representative figures selected from the previous 62-image collection using the requested allocation. Existing standalone screenshots are reused; fragmented excerpts are consolidated only where needed to show complete core calculations. All code is exact source from the active renamed notebooks and dashboard scripts; no notebook or project code was executed.

Notebook cells and source lines are numbered from 1, including markdown cells in notebook indices. Multiple excerpts in a figure are separated by source labels, with no replacement implementation added. Long source lines wrap visually without removing characters. Paths below are project-relative; personal absolute paths and credentials are excluded.

Historical V3 data preparation and validation experiments are distinguished from the current deployment. The deployed solar ensemble is 75% Random Forest / 25% Extra Trees; annual anchoring research is distinct from the fixed deployed six-month 80% anchor. Billing screenshots retain existing indicative and provisional ATAP/ToU assumptions and do not certify official utility settlement.

## Figure F01 — Duplicate Handling and Half-Hourly to Hourly Aggregation

- **Screenshot:** `F01_Household_Duplicate_Handling_and_Hourly_Aggregation.png`
- **Implementation:** Household preprocessing
- **Source and location:**
  - `01_Household_Data_Preprocessing_and_QA.ipynb` — notebook cell 15, lines 1–18.
- **Academic caption:** Figure F01: Duplicate Handling and Half-Hourly to Hourly Aggregation.
- **Description:** Duplicate interval readings are checked for conflicting values before identical records are consolidated. DuckDB groups the deduplicated readings into hourly electricity consumption by household and category.
- **Preparation:** Existing screenshot reused; only the figure heading was updated.

## Figure F02 — Household Data Quality and Eligibility Assessment

- **Screenshot:** `F02_Household_Data_Quality_and_Eligibility.png`
- **Implementation:** Household preprocessing
- **Source and location:**
  - `01_Household_Data_Preprocessing_and_QA.ipynb` — notebook cell 30, lines 20–29.
- **Academic caption:** Figure F02: Household Data Quality and Eligibility Assessment.
- **Description:** The quality predicate requires complete actual general-consumption readings and any expected controlled-load component. Eligible demand is calculated from those observed components, while ineligible records retain a null demand value.
- **Preparation:** Existing screenshot reused; only the figure heading was updated.

## Figure F03 — Historical Solar and Weather API Configuration

- **Screenshot:** `F03_Solar_Weather_API_Configuration.png`
- **Implementation:** Solar data and features
- **Source and location:**
  - `03_Solar_Full_History_Data_Preparation_V3.ipynb` — notebook cell 6, lines 86–104.
- **Academic caption:** Figure F03: Historical Solar and Weather API Configuration.
- **Description:** The PVGIS and Open-Meteo request parameters define the historical solar reference, meteorological variables and UTC time range. This excerpt documents the historical V3 preparation experiment rather than substituting new deployment assumptions.
- **Preparation:** Existing screenshot reused; only the figure heading was updated.

## Figure F04 — Meteorological and Temporal Feature Assembly

- **Screenshot:** `F04_Solar_Meteorological_Feature_Engineering.png`
- **Implementation:** Solar data and features
- **Source and location:**
  - `03_Solar_Full_History_Data_Preparation_V3.ipynb` — notebook cell 12, lines 1–12.
- **Academic caption:** Figure F04: Meteorological and Temporal Feature Assembly.
- **Description:** The feature constructor selects the experimental weather configuration and appends geographical and cyclical temporal variables. A fixed feature order is returned for consistent model input.
- **Preparation:** Existing screenshot reused; only the figure heading was updated.

## Figure F05 — History-Adaptive Household Features and Candidate Models

- **Screenshot:** `F05_History_Adaptive_Features_and_Models.png`
- **Implementation:** Household forecasting
- **Source and location:**
  - `09_Household_Next12_Month_Forecast.ipynb` — notebook cell 9, lines 1–13.
- **Academic caption:** Figure F05: History-Adaptive Household Features and Candidate Models.
- **Description:** Lagged consumption features adapt to the number of historical months supplied. The research comparison declares Ridge, Random Forest, Extra Trees and histogram-based gradient boosting configurations.
- **Preparation:** Existing screenshot reused; only the figure heading was updated.

## Figure F06 — Recursive Twelve-Month Household Demand Forecasting

- **Screenshot:** `F06_Recursive_Twelve_Month_Household_Forecast.png`
- **Implementation:** Household forecasting
- **Source and location:**
  - `09_Household_Next12_Month_Forecast.ipynb` — notebook cell 9, lines 15–40.
- **Academic caption:** Figure F06: Recursive Twelve-Month Household Demand Forecasting.
- **Description:** The forecast advances month by month using known inputs and previously predicted consumption. The lag state is updated without using true future observations, and numerical checks verify finite non-negative outputs.
- **Preparation:** Exact source excerpts consolidated to capture the essential implementation in one readable figure.

## Figure F07 — Annual Demand Reference and Validation-Based Anchoring Optimisation

- **Screenshot:** `F07_Annual_Reference_and_Anchoring_Optimisation.png`
- **Implementation:** Annual anchoring
- **Source and location:**
  - `10_Household_Annual_Anchoring_Analysis.ipynb` — notebook cell 5, lines 13–24.
  - `10_Household_Annual_Anchoring_Analysis.ipynb` — notebook cell 9, lines 1–15.
- **Academic caption:** Figure F07: Annual Demand Reference and Validation-Based Anchoring Optimisation.
- **Description:** The history-mean annual reference rescales the Extra Trees monthly forecast vector. Anchoring strengths are compared using normalised monthly and annual validation errors, with the best strength selected independently of test outcomes.
- **Preparation:** Exact source excerpts consolidated to capture the essential implementation in one readable figure.

## Figure F08 — Temporal–Geographical Validation and Combined Error Scoring

- **Screenshot:** `F08_Solar_Validation_Folds_and_Combined_Score.png`
- **Implementation:** Solar ensemble
- **Source and location:**
  - `16_Solar_ExtraTrees_Tuning_and_Ensemble.ipynb` — notebook cell 9, lines 1–10.
  - `16_Solar_ExtraTrees_Tuning_and_Ensemble.ipynb` — notebook cell 7, lines 47–52.
- **Academic caption:** Figure F08: Temporal–Geographical Validation and Combined Error Scoring.
- **Description:** Validation holds out a location and year while training on earlier observations from other seen locations. A combined score ranks hourly, monthly and annual errors relative to the Random Forest reference.
- **Preparation:** Exact source excerpts consolidated to capture the essential implementation in one readable figure.

## Figure F09 — Random Forest–Extra Trees Weight Selection and Final Component Fitting

- **Screenshot:** `F09_RF_ExtraTrees_Weight_Search_and_Final_Fitting.png`
- **Implementation:** Solar ensemble
- **Source and location:**
  - `16_Solar_ExtraTrees_Tuning_and_Ensemble.ipynb` — notebook cell 11, lines 19–29.
  - `16_Solar_ExtraTrees_Tuning_and_Ensemble.ipynb` — notebook cell 15, lines 10–24.
  - `16_Solar_ExtraTrees_Tuning_and_Ensemble.ipynb` — notebook cell 17, lines 6–9.
- **Academic caption:** Figure F09: Random Forest–Extra Trees Weight Selection and Final Component Fitting.
- **Description:** Candidate Extra Trees and Random Forest mixtures are compared on validation predictions. Selected component configurations are fitted or reloaded, then combined using the frozen blend weight; the deployed manifest records 75 per cent Random Forest and 25 per cent Extra Trees.
- **Preparation:** Exact source excerpts consolidated to capture the essential implementation in one readable figure.

## Figure F10 — Final Household Model Export and Deployment Metadata

- **Screenshot:** `F10_Final_Household_Model_Export.png`
- **Implementation:** Model export
- **Source and location:**
  - `23_Final_Model_Export_and_Verification.ipynb` — notebook cell 11, lines 25–41.
- **Academic caption:** Figure F10: Final Household Model Export and Deployment Metadata.
- **Description:** The original export loop fits the selected household configurations and saves each model with Joblib under a provenance-specific filename. Model class, feature order and parameters are verified before relative deployment paths and annual-anchor metadata are recorded.
- **Preparation:** Existing screenshot reused; only the figure heading was updated.

## Figure F11 — Historical Solar Analogue and Household Timeline Alignment

- **Screenshot:** `F11_Historical_Solar_Analogue_Alignment.png`
- **Implementation:** Integrated energy
- **Source and location:**
  - `26_Integrated_Energy_Analysis.ipynb` — notebook cell 7, lines 1–6.
- **Academic caption:** Figure F11: Historical Solar Analogue and Household Timeline Alignment.
- **Description:** Historical solar generation is mapped onto the household forecast timeline. Assertions verify matching timestamps, non-negative mapped generation and equal record counts before hourly assessment.
- **Preparation:** Existing screenshot reused; only the figure heading was updated.

## Figure F12 — Hourly Residential Energy Balance and Conservation Checks

- **Screenshot:** `F12_Hourly_Energy_Balance_and_Conservation.png`
- **Implementation:** Integrated energy
- **Source and location:**
  - `energy_analysis_pipeline.py` — Python lines 165–187.
- **Academic caption:** Figure F12: Hourly Residential Energy Balance and Conservation Checks.
- **Description:** Aligned hourly demand and solar generation determine direct solar use, grid imports and surplus. Numerical assertions verify that both demand and solar totals are conserved in every hour.
- **Preparation:** Exact source excerpts consolidated to capture the essential implementation in one readable figure.

## Figure F13 — Domestic General and Time-of-Use Electricity Cost Calculation

- **Screenshot:** `F13_Domestic_General_and_ToU_Costs.png`
- **Implementation:** Electricity and export
- **Source and location:**
  - `Hinata_Solar_Streamlit_V2/backend/billing.py` — Python lines 42–55.
  - `energy_analysis_pipeline.py` — Python lines 232–237.
- **Academic caption:** Figure F13: Domestic General and Time-of-Use Electricity Cost Calculation.
- **Description:** The active import-billing function retains the shared Domestic General arithmetic and replaces the energy component for Time-of-Use. The second excerpt shows the delegated General charge components and efficiency rebate; additional levies remain outside the existing indicative calculation.
- **Preparation:** Exact source excerpts consolidated to capture the essential implementation in one readable figure.

## Figure F14 — Solar ATAP Maximum Allowable Quantity and Export Credit

- **Screenshot:** `F14_Solar_ATAP_MAQ_and_Export_Credits.png`
- **Implementation:** Electricity and export
- **Source and location:**
  - `Hinata_Solar_Streamlit_V2/backend/billing.py` — Python lines 103–117.
- **Academic caption:** Figure F14: Solar ATAP Maximum Allowable Quantity and Export Credit.
- **Description:** Monthly eligible exports are limited by solar surplus, grid imports and the capacity-based maximum allowable quantity. Energy-band valuation and an import-energy-charge cap determine indicative credit under the existing provisional settlement assumptions.
- **Preparation:** Existing screenshot reused; only the figure heading was updated.

## Figure F15 — Solar Investment Net Savings, Payback and Lifetime Benefit

- **Screenshot:** `F15_Investment_Net_Savings_and_Payback.png`
- **Implementation:** Solar investment
- **Source and location:**
  - `Hinata_Solar_Streamlit_V2/backend/billing.py` — Python lines 152–181.
- **Academic caption:** Figure F15: Solar Investment Net Savings, Payback and Lifetime Benefit.
- **Description:** Annual savings deduct maintenance and accumulate over the selected system life, with export credits restricted to the ATAP eligibility window. Simple payback is interpolated when cumulative savings recover installation cost, and lifetime net benefit deducts the initial investment.
- **Preparation:** Exact source excerpts consolidated to capture the essential implementation in one readable figure.

## Figure F16 — Photovoltaic Capacity and Household Demand Sensitivity Analysis

- **Screenshot:** `F16_Residential_Capacity_and_Demand_Scenarios.png`
- **Implementation:** Scenario comparison
- **Source and location:**
  - `Hinata_Solar_Streamlit_V2/backend/engine.py` — Python lines 274–288.
- **Academic caption:** Figure F16: Photovoltaic Capacity and Household Demand Sensitivity Analysis.
- **Description:** Capacity scenarios recalculate the shared hourly energy and financial assessment at different system sizes. Household demand sensitivity cases apply explicit scaling factors and recalculate results; these cases are not additional machine-learning forecasts.
- **Preparation:** Exact source excerpts consolidated to capture the essential implementation in one readable figure.

## Figure F17 — Residential Configuration and Assessment Engine Integration

- **Screenshot:** `F17_Dashboard_Settings_and_Assessment_Integration.png`
- **Implementation:** Dashboard integration
- **Source and location:**
  - `Hinata_Solar_Streamlit_V2/app.py` — Python lines 630–649.
- **Academic caption:** Figure F17: Residential Configuration and Assessment Engine Integration.
- **Description:** Residential inputs are assembled into assessment settings and passed to the existing engine. Completed hourly, monthly and summary outputs are checked before the settings, results and source revision are stored in Streamlit session state.
- **Preparation:** Exact source excerpts consolidated to capture the essential implementation in one readable figure.

## Allocation and verification

| Implementation | Figures | Count |
|---|---|---:|
| Household preprocessing | F01, F02 | 2 |
| Solar data and features | F03, F04 | 2 |
| Household forecasting | F05, F06 | 2 |
| Annual anchoring | F07 | 1 |
| Solar ensemble | F08, F09 | 2 |
| Model export | F10 | 1 |
| Integrated energy | F11, F12 | 2 |
| Electricity and export | F13, F14 | 2 |
| Solar investment | F15 | 1 |
| Scenario comparison | F16 | 1 |
| Dashboard integration | F17 | 1 |

- Final folder contents: exactly 17 PNG images and this Markdown index; 45 surplus generated figures removed from the original collection.
- 8 standalone source images were reused with updated figure headings; 9 fragmented core excerpts were consolidated from exact active source. No new implementation code was introduced.
- Code uses 48 px Consolas at 2400 px image width, approximately 9.4 pt when placed at 16.5 cm width on A4. Keep each figure at full text width and place taller figures on their own page.
- All retained sources were checked against the previous index hashes before selection. Existing source/configuration hashes also match before and after this revision; no notebooks, scripts, models, datasets or saved outputs were edited or executed.
- No additional folder, backup folder or auxiliary file was created. Historical notebook identifiers inside existing manifest code remain provenance strings.
