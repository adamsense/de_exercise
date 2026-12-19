"""The document corpus: a few public FAA and airport documents, kept small on purpose.

To add one: append a Doc, run `python -m backend.rag.index`, then `make snapshot`.
"""

from dataclasses import dataclass


@dataclass(frozen=True)
class Doc:
    id: str
    title: str
    publisher: str
    published: str
    url: str
    airports: str  # IATA codes the document covers, space separated; "*" for many airports


FAA = "https://www.faa.gov/sites/faa.gov/files/airports"
DOCS = [
    Doc("faa_capacity_profiles_2014", "Airport Capacity Profiles (30 core airports)", "FAA", "2014",
        f"{FAA}/planning_capacity/profiles/Airport-Capacity-Profiles-2014.pdf", "*"),
    Doc("faa_sfo_capacity_2019", "SFO Airport Capacity Profile", "FAA", "2019",
        f"{FAA}/planning_capacity/profiles/SFO-Airport-Capacity-Profile-2019.pdf", "SFO"),
    Doc("faa_lax_capacity_2014", "LAX Airport Capacity Profile", "FAA", "2014",
        f"{FAA}/planning_capacity/profiles/LAX-Airport-Capacity-Profile-2014.pdf", "LAX"),
    Doc("faa_fact3_2015", "FACT3: Airport Capacity Needs in the National Airspace System", "FAA", "2015",
        f"{FAA}/resources/publications/reports/FACT3-Airport-Capacity-Needs-in-the-NAS.pdf", "*"),
    Doc("bos_terminal_e_rod_2016", "Logan Airport Terminal E Modernization: Record of Decision", "FAA", "2016",
        f"{FAA}/environmental/environmental_documents/bos/rod_boston_terminal_e_2016.pdf", "BOS"),
    Doc("pwm_master_plan_summary", "Portland International Jetport Sustainable Master Plan: Summary",
        "Portland International Jetport", "2018",
        "https://portlandjetport.org/sites/default/files/files/PWM%20Summary%20Brochure_R.pdf", "PWM"),
    Doc("sna_settlement_2014", "John Wayne Airport Settlement Agreement Amendment", "SCAG / County of Orange",
        "2014", "https://ahsc.scag.ca.gov/sites/default/files/2024-05/atac082814_johnwayneairportsettlement.pdf",
        "SNA"),
    Doc("anc_forecast_summary", "Alaska International Airport System: ANC Forecast Executive Summary",
        "Alaska DOT&PF", "2012", "https://dot.alaska.gov/aias/assets/forecasts/AIAS_ANC_Forecast_Executive_Summary.pdf",
        "ANC"),
]
