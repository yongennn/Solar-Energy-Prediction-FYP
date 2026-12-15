# Residential tariff and Solar ATAP implementation

Checked 27 November 2026. This module extends the existing final backend; none
of the prediction models, features or scientific pipelines are changed.

## Verified policy

[ST RP4 tariff schedule](https://myenergystats.st.gov.my/documents/d/guest/tariff-tnb-pdf-1?download=tariff.pdf)
provides General energy rates 27.03/37.03 sen per kWh and ToU peak
28.52/38.52, off-peak 24.43/34.43. The monthly 1,500-kWh import band selects the
rate for all units. Capacity is 4.55, network 12.85 sen per imported kWh.
The existing General EEI and dated retail-protection calculation is reused.

[TNB tariff reference](https://www.mytnb.com.my/tariff) and
[TNB's ToU explanation](https://www.tnb.com.my/sustainability/esg-stories-time-of-use-smart-energy-management)
specify weekday peak 14:00–22:00, weekends and fifteen named holidays off-peak.
Only those named days are in the versioned calendar; state-specific holidays
are not automatically added. Dates come from the
[2026 government calendar](https://sabah.gov.my/public-holidays),
[2027 government gazette](https://www.sabah.gov.my/gazette/docs/003229.pdf) and
[JAKIM 2027 dates](https://www.e-solat.gov.my/portalassets/files/Tarikh%20Penting%20Islam2027.pdf).
Islamic dates remain subject to proclamation. Treatment of replacement and
additional holidays by TNB is unverified, so ToU figures are provisional.
Missing calendar years withhold financial results, rather than assuming no holidays.

[ST/SEDA ATAP guidelines](https://www.seda.gov.my/reportal/wp-content/uploads/2025/12/GUIDELINES-FOR-SOLAR-ACCELERATED.pdf),
definitions and sections 3.6, 4, 13–14: domestic credit uses the energy charge,
not SMP. Eligible monthly exports cannot exceed actual modeled surplus, grid
imports or MAQ (declared kWac × five hours × billing days). No cash or rollover;
unused energy is forfeited. Credits do not offset AFA. Non-energy import charges
remain. The ten-year term is enforced in settlement and investment projections.

[TNB ATAP contract v1.1](https://www.seda.gov.my/reportal/wp-content/uploads/2026/04/Solar-ATAP-Contract_Complete-v1.1.pdf)
separately declares kWac and kWp and defines calendar-month settlement.
The dashboard requires an explicit approval/metering assumption and commencement
month. It does not grant eligibility. Capacity scenarios preserve the entered
AC/DC ratio; actual connection limits still require TNB review.

## Financial scope and unresolved details

- AFA, SST and KWTBB remain excluded, as in the working final General calculator.
  They are not treated as verified zero charges. Results are base-charge estimates,
  not full utility invoices; future monthly adjustments are not invented.
- ATAP's exact EEI adjustment is not specified by a verified worked utility formula.
  Both ATAP comparison bills are therefore **before EEI**, with no invented incentive.
  They must not be compared as final invoices against SELCO's after-EEI bills.
- ATAP with ToU uses export-hour rates, proportional allocation when the monthly
  kWh limit binds, and caps value at import energy charges. This is an explicitly
  **provisional planning allocation**, not a verified utility allocation rule.
- All modeled surplus is assumed delivered through approved export metering;
  curtailment, battery flows and export losses are not modeled. Physical surplus
  remains separate from eligible credited kWh. SELCO has no credit.
- Full calendar months are used, including the selected commissioning month;
  partial first-month invoices are not reproduced. Lifetime projections repeat
  first-year self-use savings, freeze current rates and stop credits at term end;
  they exclude financing, degradation and replacement expenditure.

Financial source revisions invalidate cached assessments when code or policy changes.
