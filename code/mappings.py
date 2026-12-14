"""Readable rules that turn messy raw labels into short, consistent groups.

1. Phase: the dashboard uses 60 different phase labels ("Design", "(Completed)",
   "(On-hold)", "(Pending)", ...). PHASE_GROUPS maps each label to one phase, and
   STAGE_OF_PHASE says whether that phase is active, finished, on hold, etc.
2. Project type: the Ten-Year Plan category is sometimes too generic to tell what
   is being built ("ROUTINE RECONSTRUCTION"), so we first look for keywords in the
   category and, if none match, fall back to the sponsor agency (whose asset it is).

write_mapping_tables() saves every raw value and the group it was given to
code/mappings/*.csv, so each choice can be reviewed (and defended) line by line.
"""
import re

import pandas as pd

import config as cfg

MAPPINGS_DIR = cfg.PROJECT_ROOT / "code" / "mappings"

# --------------------------------------------------------------------- phases
PHASE_GROUPS = {
    "Pre-Design": ["Pre-Design", "(Pre-Design)", "(Initiation)", "(Scope Development)"],
    "Design": ["Design", "(Design)"],
    "Construction Procurement": ["Construction Procurement", "Construction procurement",
                                 "(Pre-construction phase)"],
    "Construction": ["Construction", "CONSTRUCTION", "(Construction)"],
    "Design-Build": ["(Design Built)", "(Design Build)"],   # design and construction under one contract
    "Close-out": ["Close-out", "(Closeout)"],
    "Completed": ["(Completed)", "Closed"],
    "On Hold": ["(On-Hold)", "(On-hold)", "(On Hold)", "On Hold"],
    "Cancelled / Inactive": ["(Cancelled)", "(cancelled)", "(CANCELLED)", "Cancelled", "(Inactive)",
                             "(Terminated)", "(Defaulted)", "(Withdrawn)", "(Funding Withdrawn)",
                             "(Defunded)", "(Rescinded)"],
}
# Labels not listed above, such as "(Pending)", "(Lump Sum)" or "(Holding Code)", are
# funding or status codes from the financial system, not construction phases.
OTHER_PHASE = "Not a construction phase"
STAGE_OF_PHASE = {
    "Pre-Design": "active", "Design": "active", "Construction Procurement": "active",
    "Construction": "active", "Design-Build": "active", "Close-out": "closing",
    "Completed": "finished", "On Hold": "on hold", "Cancelled / Inactive": "cancelled",
    OTHER_PHASE: "other",
}
PHASE_OF_LABEL = {label: phase for phase, labels in PHASE_GROUPS.items() for label in labels}


def phase_of(raw_label):
    """Clean phase for one raw label (None if the label is missing)."""
    if not isinstance(raw_label, str):
        return None
    return PHASE_OF_LABEL.get(raw_label, OTHER_PHASE)


def stage_of(phase):
    return STAGE_OF_PHASE.get(phase) if isinstance(phase, str) else None


# -------------------------------------------------------------- project types
# Checked in this order; the first pattern found in the (upper-cased) category wins.
# The order matters, e.g. "BRIDGE VEHICLES" is equipment, and "Parking Meters" is
# transportation, not parks.
TYPE_KEYWORDS = [
    ("Schools", r"SCHOOL"),
    ("Equipment & IT", r"VEHICLE|EQUIPMENT|DATA PROCESSING|COMMUNICATIONS|ELECTRONICS|"
                       r"INFORMATION SYSTEMS|ELECTIONS"),
    ("Bridges", r"BRIDGE"),
    ("Water & sewer", r"WATER (SUPPLY|QUALITY|FOR THE FUTURE|METER)|SEWER|TRUNK AND DISTRIBUTION|"
                      r"TUNNEL|PLANT UPGRADING|PLANT COMPONENT|BLUEBELT|GREEN INFRASTRUCTURE PROGRAM|"
                      r"FILTRATION|FILTER PROJECT|DAM SAFETY|SLUDGE|NUTRIENT|CONSENT DECREE|"
                      r"UTILITY RELOCATION|CHRONICALLY FAILING|AUGMENTATION OF EXISTING SYSTEMS|"
                      r"ACCOMMODATE NEW DEVELOPMENT|REGULATORY MANDATES|PROGRAMMATIC REPLACEMENT|"
                      r"IMPROVEMENTS UPSTATE"),
    ("Streets & sidewalks", r"STREET|HIGHWAY|SIDEWALK|PEDESTRIAN RAMP|TRAFFIC|SIGNAL|LAMPPOST|"
                            r"LUMINAIRE|PAVEMENT|RETAINING WALL|ELECTRICAL DISTRIBUTION"),
    ("Transportation facilities & ferries", r"FERRY|PARKING|^FACILITY RECONSTRUCTION$"),
    ("Parks & recreation", r"PARK|PLAYGROUND|RECREATION|BEACH|BOARDWALK|TREE PLANTING|POOL|"
                           r"WATERFRONT INFRASTRUCTURE|ZOO"),
    ("Public safety & justice", r"POLICE|COURT|JAIL"),
    ("Health & hospitals", r"HOSPITAL|CLINIC|MEDICAL|OCME|LABORATOR|ANIMAL CARE"),
    ("Social services & housing", r"SHELTER|SOCIAL SERVICE|CHILD WELFARE|AGING|HOUSING"),
    ("Libraries & culture", r"LIBRARY|BRANCHES|CULTURAL"),
    ("Public buildings & energy", r"OFFICE SPACE|LEASED SPACE|CITY-OWNED|ENERGY|SUSTAINABILITY|"
                                  r"DISTRIBUTED GENERATION|WATERFRONT PROPERTIES|"
                                  r"BUILDING CONSTRUCTION, RECONSTRUCTION OR RETROFIT"),
    ("Sanitation", r"SOLID WASTE|SANITATION"),
    ("Economic development", r"DEVELOPMENT|REVITALIZATION|INDUSTRIAL|MARKET"),
]
# Used when the category is empty or too generic to match a keyword.
TYPE_BY_AGENCY = {
    "DPR": "Parks & recreation", "Parks": "Parks & recreation",
    "DOT": "Streets & sidewalks",
    "DEP": "Water & sewer",
    "NYPD": "Public safety & justice", "FDNY": "Public safety & justice",
    "DOC": "Public safety & justice", "LAW": "Public safety & justice",
    "DCAS": "Public buildings & energy", "MOCS": "Public buildings & energy",
    "BOE": "Public buildings & energy", "City Council": "Public buildings & energy",
    "DCP": "Public buildings & energy", "MOR": "Public buildings & energy",
    "DSNY": "Sanitation",
    "EDC": "Economic development", "SBS": "Economic development",
    "DHS": "Social services & housing", "HRA": "Social services & housing",
    "ACS": "Social services & housing", "DFTA": "Social services & housing",
    "HPD": "Social services & housing", "NYCHA": "Social services & housing",
    "DCLA": "Libraries & culture", "NYPL": "Libraries & culture", "BPL": "Libraries & culture",
    "QPL": "Libraries & culture", "QBPL": "Libraries & culture", "NYRL": "Libraries & culture",
    "CUNY": "Higher education",
    "DOHMH": "Health & hospitals", "DOH": "Health & hospitals",
    "HHC": "Health & hospitals", "H+H": "Health & hospitals",
    "DOE": "Schools", "SCA": "Schools",
    "OTI": "Equipment & IT",
}
OTHER_TYPE = "Other / unclassified"


def agency_for_type(sponsor, managing):
    """Whose asset is it? The sponsor agency (the first one if several are listed),
    otherwise the managing agency."""
    if isinstance(sponsor, str) and sponsor.strip():
        return re.split(r"\s*,\s*", sponsor.strip())[0]
    return managing if isinstance(managing, str) else ""


def project_type_of(category, agency):
    """Return (project_type, rule_used) for one Ten-Year Plan category and agency."""
    name = category.upper() if isinstance(category, str) else ""
    for type_name, pattern in TYPE_KEYWORDS:
        if name and re.search(pattern, name):
            return type_name, "category keyword"
    if agency in TYPE_BY_AGENCY:
        return TYPE_BY_AGENCY[agency], f"agency {agency}"
    if agency.startswith("DA "):                       # district attorney offices
        return "Public safety & justice", f"agency {agency}"
    return OTHER_TYPE, "no rule matched"


def assign_project_types(budget_schedule):
    """Add project_type and type_rule to every row of the dashboard budget/schedule table."""
    agency = [agency_for_type(s, m) for s, m in
              zip(budget_schedule["sponsor_agency"], budget_schedule["managing_agency"])]
    pairs = [project_type_of(c, a) for c, a in zip(budget_schedule["ten_year_plan_category"], agency)]
    return pd.DataFrame(pairs, columns=["project_type", "type_rule"], index=budget_schedule.index), agency


# --------------------------------------------------------------- delay reasons
# The dashboard and the legacy OMB data use the same 12 standard reason codes
# (one of them spelled two ways). Short labels for tables and charts:
REASON_LABELS = {
    "PROJECT DELAYED DUE TO CHANGES IN SCOPE/DESIGN": "Scope / design changes",
    "PROJECT DELAYED DUE TO BUDGETARY CONSTRAINTS": "Budgetary constraints",
    "PROJECT DELAYED PENDING APPROVAL OF NECESSARY PERMITS": "Waiting for permits",
    "PROJECT DELAYED DUE TO UNFORESEEN SITE/FIELD CONDITION": "Unforeseen site conditions",
    "PROJECT DELAYED PENDING RESOLUTION OF LEGAL ISSUES": "Legal issues",
    "PROJECT DELAYED DUE TO UNAVAILABILITY OF PRODUCT": "Product unavailable",
    "PROJECT DELAYED DUE TO SCHEDULING OF UTILITY WORK": "Utility work scheduling",
    "PROJECT DELAYED RESULTING FROM CONTRACTOR DEFAULT": "Contractor default",
    "PROJECT DELAYED PENDING RELEASE OF NEW TECHNOLOGY": "Waiting for new technology",
    "PROJECT DELAYED DUE TO UNFORESEEN HAZARDOUS CONDITION": "Hazardous conditions",
    "PROJECT DELAYED DUE TO UNFORESEEN HAZARDOUS CONDITIONS": "Hazardous conditions",
    "PROJECT DELAYED PENDING NON-CITY GRANT APPROVAL": "Non-city grant approval",
    "PROJECT DELAYED PENDING APPROVAL OF STATE REQ CONTRACT": "State contract approval",
}
NO_REASON = "No reason given"


def reason_label(raw):
    """Short label for one raw delay reason (missing -> "No reason given")."""
    if not isinstance(raw, str) or not raw.strip():
        return NO_REASON
    return REASON_LABELS.get(raw.strip().upper(), raw.strip().capitalize())


def write_mapping_tables(budget_schedule, schedule_history):
    """Save every raw label and the group it was given, for review."""
    MAPPINGS_DIR.mkdir(exist_ok=True)
    labels = pd.concat([budget_schedule["current_phase"], schedule_history["current_phase"]]).dropna()
    phases = labels.value_counts().rename_axis("raw_phase").reset_index(name="rows")
    phases["phase"] = phases["raw_phase"].map(phase_of)
    phases["stage"] = phases["phase"].map(stage_of)
    phases.sort_values(["phase", "rows"], ascending=[True, False]).to_csv(
        MAPPINGS_DIR / "phase_map.csv", index=False)

    types, agency = assign_project_types(budget_schedule)
    combos = pd.DataFrame({"ten_year_plan_category": budget_schedule["ten_year_plan_category"].fillna(""),
                           "agency_for_type": agency, "project_type": types["project_type"],
                           "type_rule": types["type_rule"]})
    combos = (combos.groupby(["ten_year_plan_category", "agency_for_type", "project_type", "type_rule"])
              .size().reset_index(name="rows").sort_values(["project_type", "rows"], ascending=[True, False]))
    combos.to_csv(MAPPINGS_DIR / "project_type_map.csv", index=False)
    return phases, combos
