"""Name normalization and matching utilities."""

import re

# Suffixes to strip during normalization
SUFFIXES = {
    "JR", "SR", "II", "III", "IV", "V",
    "JR.", "SR.", "ESQ", "ESQ.", "MD", "M.D.",
    "PHD", "PH.D.", "DDS", "D.D.S.",
}

# Common nickname mappings (abbreviated for MVP; expand as needed)
NICKNAMES: dict[str, str] = {
    "BOB": "ROBERT", "ROB": "ROBERT", "BOBBY": "ROBERT",
    "BILL": "WILLIAM", "WILL": "WILLIAM", "BILLY": "WILLIAM", "WILLY": "WILLIAM",
    "JIM": "JAMES", "JIMMY": "JAMES", "JAMIE": "JAMES",
    "MIKE": "MICHAEL", "MIKEY": "MICHAEL",
    "TOM": "THOMAS", "TOMMY": "THOMAS",
    "DICK": "RICHARD", "RICK": "RICHARD", "RICKY": "RICHARD", "RICH": "RICHARD",
    "JACK": "JOHN", "JOHNNY": "JOHN", "JON": "JOHN",
    "CHUCK": "CHARLES", "CHARLIE": "CHARLES", "CHAS": "CHARLES",
    "DAN": "DANIEL", "DANNY": "DANIEL",
    "DAVE": "DAVID", "DAVY": "DAVID",
    "ED": "EDWARD", "EDDIE": "EDWARD", "TED": "EDWARD", "TEDDY": "EDWARD",
    "FRANK": "FRANCIS", "FRANKIE": "FRANCIS",
    "FRED": "FREDERICK", "FREDDY": "FREDERICK",
    "HARRY": "HAROLD", "HAL": "HAROLD",
    "HANK": "HENRY",
    "JERRY": "GERALD", "GERRY": "GERALD",
    "JOE": "JOSEPH", "JOEY": "JOSEPH",
    "LARRY": "LAWRENCE", "LARS": "LAWRENCE",
    "MATT": "MATTHEW",
    "NICK": "NICHOLAS",
    "PAT": "PATRICK", "PADDY": "PATRICK",
    "PETE": "PETER",
    "RAY": "RAYMOND",
    "RON": "RONALD", "RONNY": "RONALD",
    "SAM": "SAMUEL", "SAMMY": "SAMUEL",
    "STEVE": "STEVEN", "STEVIE": "STEVEN",
    "TONY": "ANTHONY",
    "WALT": "WALTER",
    "AL": "ALBERT",
    "ART": "ARTHUR",
    "BEN": "BENJAMIN", "BENNY": "BENJAMIN",
    "BETH": "ELIZABETH", "LIZ": "ELIZABETH", "LIZZY": "ELIZABETH",
    "BETTY": "ELIZABETH", "BETSY": "ELIZABETH",
    "CATHY": "CATHERINE", "KATHY": "CATHERINE", "KATE": "CATHERINE",
    "CHRIS": "CHRISTOPHER",
    "DEBBIE": "DEBORAH", "DEB": "DEBORAH",
    "JENNY": "JENNIFER", "JEN": "JENNIFER",
    "JUDY": "JUDITH",
    "MAGGIE": "MARGARET", "MEG": "MARGARET", "PEGGY": "MARGARET",
    "MARY": "MARY",
    "NANCY": "ANN",
    "PAM": "PAMELA",
    "PATTY": "PATRICIA", "PAT": "PATRICIA",
    "SALLY": "SARAH",
    "SUE": "SUSAN", "SUSIE": "SUSAN",
    "VICKY": "VICTORIA", "VICKI": "VICTORIA",
    "WENDY": "GWENDOLYN",
}


def normalize_name(raw: str) -> str:
    """Normalize a name for matching.

    Handles:
    - Uppercase conversion
    - Strip suffixes (Jr, Sr, III, etc.)
    - Convert "LAST, FIRST MIDDLE" to "FIRST MIDDLE LAST"
    - Remove punctuation and extra whitespace
    - Strip single-character middle initials
    """
    if not raw:
        return ""

    name = raw.upper().strip()

    # Remove punctuation except commas (used for last-first detection)
    name = re.sub(r"[^\w\s,]", "", name)

    # Handle "LAST, FIRST MIDDLE" format
    if "," in name:
        parts = name.split(",", 1)
        last = parts[0].strip()
        rest = parts[1].strip()
        name = f"{rest} {last}"

    # Split into tokens
    tokens = name.split()

    # Remove suffixes
    tokens = [t for t in tokens if t not in SUFFIXES]

    # Remove single-character tokens (middle initials)
    tokens = [t for t in tokens if len(t) > 1]

    return " ".join(tokens)


def expand_nicknames(normalized: str) -> list[str]:
    """Return list of name variants with common nickname expansions.

    Given "BOB SMITH", returns ["BOB SMITH", "ROBERT SMITH"].
    """
    tokens = normalized.split()
    if not tokens:
        return [normalized]

    variants = {normalized}

    # Try expanding the first token (first name)
    first = tokens[0]
    canonical = NICKNAMES.get(first)
    if canonical and canonical != first:
        variant_tokens = [canonical] + tokens[1:]
        variants.add(" ".join(variant_tokens))

    # Also try reverse: if first name IS the canonical, find nicknames that map to it
    reverse_nicks = [nick for nick, canon in NICKNAMES.items() if canon == first]
    for nick in reverse_nicks:
        variant_tokens = [nick] + tokens[1:]
        variants.add(" ".join(variant_tokens))

    return list(variants)
