# Nigeria listed primary-care facility coverage

**Decision:** Which states merit reviewing register completeness and estimated access before allocating resources?

[GRID3 v2 public layer](https://services3.arcgis.com/BU6Aadhn6tbBEdyk/ArcGIS/rest/services/GRID3_NGA_health_facilities_v2_0/FeatureServer/0) × [NBS Demographic Bulletin 2023](https://microdata.nigerianstat.gov.ng/index.php/catalog/182/download/1392/Demographic%20Bulletin%202023.pdf), Annex 3 NPC projections. 44,915 primary records in 36 states plus FCT imply 20.3 **listed records** per 100,000 projected inhabitants. GRID3 contains 2024 registry inputs but is non-exhaustive and unvalidated; this is not a live DHIS2 analysis, operational status check, staffing indicator, facility map or estimate of true coverage. Geographic detail is intentionally state-level. The query counts aggregate records server-side and does not request geometry or names.

Run `python run.py --test` for an offline rebuild. For live source replay use `python run.py --refresh --test`, requiring Poppler's pdftotext. The denominator reconciles across states to nationally projected population, and rate arithmetic is checked. Open index.html to filter; see observations.csv and provenance.json.
