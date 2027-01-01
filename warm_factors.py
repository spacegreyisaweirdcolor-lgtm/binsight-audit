"""EPA WARM v16 national-average screening factors for explicitly coded materials.

Units: metric tonnes CO2e per US short ton of input material. Values are rounded as
published in Management Practices, December 2023, Exhibits 2-2, 4-1 and 6-18.
Not a site-specific emissions inventory or a prediction of collection performance.
"""
SOURCE_URL = "https://www.epa.gov/system/files/documents/2024-01/warm_management_practices_v16_dec.pdf"
SOURCE = "EPA WARM v16 (December 2023), Management Practices, Exhibits 2-2, 4-1, 6-18"
SHORT_TON_KG = 907.18474
# Only the supported, deliberately narrow cafeteria waste categories.
# Never infer a specific resin, metal, or paper grade from an AI material family.
FACTORS = {
    "Aluminum cans": {"Trash": .02, "Recycling": -9.13},
    "Steel cans": {"Trash": .02, "Recycling": -1.83},
    "Glass": {"Trash": .02, "Recycling": -.28},
    "HDPE (#2)": {"Trash": .02, "Recycling": -.76},
    "PET (#1)": {"Trash": .02, "Recycling": -1.04},
    "PP (#5)": {"Trash": .02, "Recycling": -.79},
    "Corrugated cardboard": {"Trash": .18, "Recycling": -3.14},
    "Office paper": {"Trash": 1.13, "Recycling": -2.86},
    "Food waste": {"Trash": .50, "Compost": -.15},
}
UNKNOWN = "Not coded / unknown"


def savings_per_kg(material, target):
    """Conditional kg CO2e per kg diverted from landfill to an eligible route.
    None means no supported factor. 'Trash' means landfill in this scenario only.
    """
    factors = FACTORS.get(material)
    if not factors or target not in {"Recycling", "Compost"} or target not in factors:
        return None
    return (factors["Trash"] - factors[target]) * 1000 / SHORT_TON_KG
