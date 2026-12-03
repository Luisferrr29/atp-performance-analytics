"""Display names for the source's sporting nationality codes."""

from functools import lru_cache

import pycountry

# ATP records may use sporting codes that differ from ISO 3166-1.
SPORTING_CODES = {
    "ALG": "DZA", "ANG": "AGO", "BAH": "BHS", "BAN": "BGD", "BAR": "BRB",
    "BHU": "BTN", "BOT": "BWA", "BRN": "BHR", "BUL": "BGR", "BUR": "BFA",
    "CAM": "KHM", "CAY": "CYM", "CHA": "TCD", "CHI": "CHL", "CRO": "HRV",
    "DEN": "DNK", "ESA": "SLV", "FIJ": "FJI", "GAM": "GMB", "GER": "DEU",
    "GRE": "GRC", "GUA": "GTM", "HAI": "HTI", "INA": "IDN", "IRI": "IRN",
    "ISV": "VIR", "KOS": "XKX", "KUW": "KWT", "LAT": "LVA", "LBA": "LBY",
    "MAD": "MDG", "MAS": "MYS", "MAW": "MWI", "MGL": "MNG", "MRI": "MUS",
    "MYA": "MMR", "NCA": "NIC", "NED": "NLD", "NEP": "NPL", "NGR": "NGA",
    "OMA": "OMN", "PAR": "PRY", "PHI": "PHL", "PLE": "PSE", "POR": "PRT",
    "PUR": "PRI", "RSA": "ZAF", "SAM": "WSM", "SIN": "SGP", "SLO": "SVN",
    "SRI": "LKA", "SUD": "SDN", "SUI": "CHE", "TAN": "TZA", "TGA": "TON",
    "TOG": "TGO", "TPE": "TWN", "UAE": "ARE", "URU": "URY", "VIE": "VNM",
    "VIN": "VCT", "ZAM": "ZMB", "ZIM": "ZWE",
}
DISPLAY_NAMES = {
    "GBR": "Great Britain", "IRN": "Iran", "KOR": "South Korea", "MDA": "Moldova",
    "RUS": "Russia", "TWN": "Chinese Taipei", "TUR": "Türkiye", "USA": "United States",
    "VEN": "Venezuela", "VNM": "Vietnam", "XKX": "Kosovo",
}


@lru_cache
def country_name(code):
    """Resolve a display name without changing the underlying group key."""
    code = code.strip().upper()
    canonical = SPORTING_CODES.get(code, code)
    country = pycountry.countries.get(alpha_2=canonical, default=None) if len(canonical) == 2 else None
    canonical = country.alpha_3 if country else canonical
    if canonical in DISPLAY_NAMES:
        return DISPLAY_NAMES[canonical]
    country = pycountry.countries.get(alpha_3=canonical, default=None)
    return getattr(country, "common_name", country.name) if country else code


def country_label(code):
    name = country_name(code)
    return f"{name} ({code})" if name != code else code
