# AAPS Intervention Simulator

This is the first tab in WasteWise Optimize. It is a read-only demonstration of the
existing regret-aware adaptive decision engine. No API key is required for this tab.

## Demo walkthrough

1. Open **AAPS Simulator**. The default scenario is Huron High School, an assumed
   $600 combined budget, central eligibility, $10 information-pilot cost,
   4 percentage points of signal error and 90% credible joint scenario coverage.
2. Review the reported March 22, 2023 composition (60.2% food compostable,
   8.9% recyclable, 30.9% landfill).
3. The solver proposes an information pilot for an integrated sorting and compost
   package. Its modeled worst conditional expected regret is about 5.41 index units,
   compared with 9.75 for the immediate robust plan.
4. Switch the simulated pilot result between low/middle and high. The former selects
   a rinse/empty station plus staffed compost ($590 including the assumed pilot);
   the latter selects the integrated package ($470 including the assumed pilot).
   Invalid signals pause deployment.
5. Reduce the budget to $100 or switch recovery scope to compare decisions. Try
   Pioneer and Skyline to explore different historical composition profiles.
6. Read the evidence and assumptions panel before interpreting results.

## Interpretation and provenance

The only historical input is the aggregate composition from the three
project-supplied AAPS waste audit chart summaries (March 20, 22 and 24, 2023).
Original masses, measurement basis, current service availability and actual
missorting fractions are unknown. All costs, effects, route permissions, eligible
fractions and pilot error are hypothetical. Pioneer shares are normalized for
display rounding. The unit is a composition index, not kilograms. No impact,
field validation, actual quotes or verified recovery routes are claimed.

The demo never writes to the scanner audit log, exports synthetic field records,
or invokes the AI service. It uses the unchanged exact immediate portfolio
comparison and one-pilot Bayesian adaptive decision algorithm. The immediate
robust decision is always an available fallback, so in-model regret dominance is
a property of the design. Correlated effectiveness stress testing reversed the
advantage seen under independent effects; no universal superiority is asserted.

## Local development

    python -m pip install -r requirements.txt
    python -m streamlit run app.py
    python -m unittest discover

Deploy separately in Streamlit Community Cloud using this GitHub branch and
`app.py` as the main file. Existing live app settings do not need to be modified.
The scanner may still require its existing server-side Gemini key; the demo does not.
