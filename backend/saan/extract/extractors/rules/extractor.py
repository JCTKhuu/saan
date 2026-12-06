import re
from dataclasses import dataclass
from datetime import date, timedelta

from saan.extract.base import ExtractedField, ExtractionResult
from saan.extract.normalise import (
    DATE_PATTERN,
    MONEY_PATTERN,
    find_money_pence,
    parse_date,
    parse_money_pence,
)

_FLAGS = re.IGNORECASE | re.MULTILINE
_SEP = r"\s*+[:\-–]?\s*+"


@dataclass(frozen=True)
class _Hit:
    value: str
    confidence: float
    page: int
    snippet: str


def _re(pattern: str) -> re.Pattern[str]:
    return re.compile(pattern, _FLAGS)


def _line_of(text: str, pos: int) -> str:
    start = text.rfind("\n", 0, pos) + 1
    end = text.find("\n", pos)
    return text[start : end if end != -1 else len(text)].strip()[:160]


def _sanitise(text: str) -> str:
    """Cap length and collapse whitespace runs (ReDoS defence in depth)."""
    text = text[:MAX_PAGE_CHARS]
    text = re.sub(r"[ \t\r\f\v]{3,}", "  ", text)
    return re.sub(r"\n{3,}", "\n\n", text)


def _clamp(x: float) -> float:
    return max(0.0, min(1.0, round(x, 2)))


# --- Policy number ---------------------------------------------------------
_POLICY_NO = [
    (_re(rf"\bpolicy\s*+(?:number|no\.?|num|ref(?:erence)?(?:\s*+(?:number|no\.?))?){_SEP}"), 0.9),
    (_re(rf"\b(?:certificate|membership)\s*+(?:number|no\.?){_SEP}"), 0.75),
    (_re(rf"\b(?:our\s++)?ref(?:erence)?(?:\s*+(?:number|no\.?))?{_SEP}"), 0.6),
]
_POLICY_TOKEN = re.compile(r"[A-Za-z0-9][A-Za-z0-9/\-]{3,24}")

# --- Provider --------------------------------------------------------------
_PROVIDER_LABEL = _re(
    r"\b(?:insurer|underwritten\s++by|insurance\s++company|insured\s++by|provided\s++by"
    rf"|insurance\s++provider){_SEP}"
)
_PROVIDER_FALLBACK = re.compile(
    r"(?<![A-Za-z&'])([A-Z][A-Za-z&']++(?:[ \t]++[A-Z][A-Za-z&']++){0,3}[ \t]++"
    r"(?:Insurance|Assurance|Underwriting)(?:\s++(?:Company|Services|Group))?"
    r"(?:\s++(?:Ltd|Limited|plc|PLC))?)"
)
_PROVIDER_FOOTER = re.compile(
    r"(?<![A-Za-z&'])((?:[A-Z][A-Za-z&']++[ \t]++){1,4}?"
    r"(?:Assurance|Insurance|Life|General\s++Insurance)(?:\s++Company)?)"
    r"\s++(?i:(?:Ltd|Limited|plc|Company\s++Limited)\b\.?(?:,\s*+|\s++)"
    r"(?:is\s++)?(?:authorised\s++by|registered\s++in\s++England))"
)
_PROVIDER_HEADER = re.compile(r"^[ \t]*Your[ \t]++((?:[A-Z][A-Za-z&']++[ \t]*+){1,5})", re.M)
_PRODUCT_WORDS = {
    "personal", "protection", "life", "home", "car", "motor", "pet", "travel", "insurance",
    "assurance", "policy", "plan", "cover", "contents", "buildings", "gadget", "schedule",
    "certificate", "document", "documents", "mobile", "phone", "critical", "illness", "income",
}  # fmt: skip
_STOP_WORDS = {
    "your", "our", "the", "this", "that", "these", "those", "a", "an", "we", "us", "you", "it",
    "its", "their", "my", "his", "her", "them", "any", "all", "policy", "insurer", "insurance",
    "assurance", "company", "provider", "underwriter", "cover", "if", "and", "or", "of", "by",
}  # fmt: skip
_CORP_SUFFIX = re.compile(r"\s++(?:Ltd|Limited|plc|PLC)\.?$")
_KNOWN_PROVIDERS = [
    "Aviva",
    "Direct Line",
    "Admiral",
    "LV=",
    "Churchill",
    "Hastings",
    "Zurich",
    "AXA",
    "Allianz",
    "Legal & General",
    "Saga",
    "Esure",
    "Bupa",
    "Petplan",
    "Ageas",
]

# --- Dates -----------------------------------------------------------------
_PERIOD = _re(
    r"\b(?:period\s++of\s++(?:insurance|cover)|(?:policy|cover|insurance)\s++period|period)"
    rf"{_SEP}(?:from\s++)?({DATE_PATTERN})\s*+(?:to|until|till|-|–)\s*+({DATE_PATTERN})"
)
_START_LABEL = _re(
    r"\b(?:(?:start|effective|inception|commencement|cover\s++start)\s++date|date\s++of\s++commencement"
    rf"|cover\s++(?:starts|begins|from)|start\s++of\s++cover){_SEP}({DATE_PATTERN})"
)
_RENEWAL_LABEL = _re(rf"\b(?:renewal\s++date|renewal|renews(?:\s++on)?){_SEP}({DATE_PATTERN})")
_END_LABEL = _re(
    r"\b(?:end\s++date|expiry\s++date|expires(?:\s++on)?|policy\s++ends|cover\s++(?:ends|expires))"
    rf"{_SEP}({DATE_PATTERN})"
)
_TERM = _re(rf"\b(?:policy\s++)?term\b{_SEP}(\d{{1,3}})\s*+(years?|yrs?|months?)\b")

# --- Money -----------------------------------------------------------------
_ANNUAL = _re(
    r"\b(?:total\s++)?(?:annual|yearly)\s++(?:premium|cost|price)[^\n£]{0,40}"
    rf"({MONEY_PATTERN})"
    r"|\bpremium\s++(?:per\s++(?:annum|year)|for\s++the\s++year|payable\s++annually)[^\n£]{0,30}"
    rf"({MONEY_PATTERN})"
)
_TOTAL_PREMIUM = _re(
    rf"\btotal\s++(?:amount\s++)?(?:premium|payable|to\s++pay)[^\n£]{{0,40}}({MONEY_PATTERN})"
)
_INSTALMENTS = _re(
    r"\b(\d{1,2})\s++(?:monthly\s++)?(?:instal?ments?|payments?|direct\s++debits?)\s++of\s*+"
    rf"({MONEY_PATTERN})"
)
_MONTHLY = _re(
    r"\bmonthly\s++(?:premium|instal?ment|payment|cost|price)[^\n£]{0,30}"
    rf"({MONEY_PATTERN})"
    rf"|({MONEY_PATTERN})\s*+(?:per\s++month|a\s++month|/\s*+month|monthly)"
)
_PURE_MONEY = _re(rf"^[ \t]*({MONEY_PATTERN})[ \t]*$")
_PREMIUM_LINE = _re(r"\bpremium\b(?!\s++type)")
_SKIP_WORDS = _re(r"\b(?:discounts?|savings?|saved|cashback|offers?|benefits?|sum\s++assured)\b")
_FREQ_WORD = _re(r"\b(monthly|annual|annually|yearly|per\s++month|per\s++annum)\b")
_OPEN_END = _re(r"(?:\b(?:for|of|is)|:)\s*+$")
_LIFE_NAME = _re(
    r"\b((?:level|decreasing|increasing|whole\s++of)\s++(?:term\s++)?life\s++cover"
    r"|(?:term\s++)?life\s++(?:cover|insurance))\b"
)
_CIC_NAME = _re(r"\b(critical\s++illness(?:\s++cover)?)\b")
_COMBINED = _re(
    r"\b((?:(?:level|decreasing|increasing)\s++)?life(?:\s++cover)?)\s++(?:and|&|with|plus|\+)\s++"
    r"critical\s++illness(?:\s++cover)?\b"
)
_MAIN_COVER = _re(r"\bmain\s++cover(?:\s++provided)?[ \t]*+:?[ \t]*+\n?[ \t]*+([^\n]{1,80})")
_IP_NAME = _re(r"\b(income\s++protection)\b")
_MONTHLY_BENEFIT = _re(r"\bmonthly\s++benefit\b")
_DEFERRED = _re(r"\bdeferred\s++period\b")
_DURATION = _re(r"(?<!\d)(\d{1,3})[ \-]?(week|month|day)s?\b")
_SUM_ASSURED = _re(r"\bsum\s++assured\b")
_GENERIC_PREMIUM = _re(rf"\bpremium[^\n£]{{0,30}}({MONEY_PATTERN})[^\n]*")
_FREQ_LABEL = _re(
    rf"\bpay(?:ment)?\s*+(?:frequency|method|plan|type|option){_SEP}(monthly|annual(?:ly)?|yearly|in\s++full)"
)
_EXCESS = _re(rf"\b(?:([A-Za-z]++)\s++)?excess(?:es)?\b[^\n£]{{0,40}}({MONEY_PATTERN})")

# --- Insured item ----------------------------------------------------------
_ITEM_LABELS = [
    (_re(rf"\b(?:vehicle(?:\s++(?:insured|details|description))?|insured\s++vehicle){_SEP}"), 0.85),
    (
        _re(
            r"\b(?:property\s++address|insured\s++(?:property|address)"
            rf"|address\s++of\s++(?:the\s++)?(?:insured\s++)?property|risk\s++address){_SEP}"
        ),
        0.85,
    ),
    (_re(rf"\b(?:pet(?:'s)?\s++name|name\s++of\s++pet|insured\s++pet){_SEP}"), 0.85),
    (
        _re(
            rf"\b(?:insured\s++(?:device|item)|device\b|handset\b|make\s*+(?:and|&)\s*+model){_SEP}"
        ),
        0.75,
    ),
]

# --- Type ------------------------------------------------------------------
_TYPE_KEYWORDS: dict[str, list[tuple[re.Pattern[str], int]]] = {
    "car": [
        (_re(r"\bmotor\b|\bcar\s++insurance\b|\bprivate\s++car\b"), 3),
        (_re(r"\bvehicle\b|\bregistration\b|\bcar\b|\bno\s++claims?\s++(?:discount|bonus)\b"), 1),
    ],
    "home": [
        (_re(r"\bbuildings?\b|\bhome\s++insurance\b|\bhousehold\b"), 3),
        (_re(r"\bproperty\s++address\b|\bhome\b"), 1),
    ],
    "contents": [(_re(r"\bcontents\b"), 3)],
    "pet": [
        (_re(r"\bpet\s++insurance\b|\bpet\b"), 3),
        (_re(r"\bdog\b|\bcat\b|\bvet(?:erinary)?\b|\bbreed\b"), 1),
    ],
    "travel": [
        (_re(r"\btravel\b"), 3),
        (_re(r"\btrip\b|\bholiday\b|\bdestination\b"), 1),
    ],
    "life": [
        (_re(r"\blife\s++(?:insurance|cover|assurance)\b"), 3),
        (_re(r"\bsum\s++assured\b|\bbeneficiar(?:y|ies)\b|\bpersonal\s++protection\b"), 1),
    ],
    "critical_illness": [
        (_re(r"\bcritical\s++illness\b|\bcic\b|\bserious\s++illness\s++cover\b"), 3),
        (_re(r"\bspecified\s++illness\b"), 3),
    ],
    "income_protection": [
        (_re(r"\bincome\s++protection\b|\bip\s++cover\b|\breplacement\s++income\b"), 3),
        (_re(r"\bmonthly\s++benefit\b|\bdeferred\s++period\b|\bbenefit\s++period\b"), 1),
    ],
    "gadget": [
        (_re(r"\bgadgets?\b|\bmobile\s++phone\b|\bsmart\s*+phone\b"), 3),
        (_re(r"\bhandset\b|\blaptop\b|\btablet\b|\bimei\b"), 1),
    ],
}
_TITLE_CHARS = 400
MAX_PAGE_CHARS = 50_000


class RulesExtractor:
    name = "rules"
    version = "1"

    def extract(self, text: str) -> ExtractionResult:
        return self.extract_pages([text])

    def extract_pages(self, pages: list[str]) -> ExtractionResult:
        pages = [_sanitise(p) for p in pages]
        fields: list[ExtractedField] = []

        def add(name: str, hit: _Hit | None, confidence: float | None = None) -> None:
            if hit is not None:
                fields.append(
                    ExtractedField(
                        name=name,
                        value=hit.value,
                        confidence=_clamp(hit.confidence if confidence is None else confidence),
                        page=hit.page,
                        snippet=hit.snippet,
                    )
                )

        type_hit = self._type(pages)
        typ = type_hit.value if type_hit else None
        fixed = typ in ("life", "critical_illness", "income_protection")
        add("type", type_hit)
        add("provider", self._provider(pages))
        add("policy_number", self._policy_number(pages))
        add("insured_item", self._insured_item(pages, typ))

        premium, frequency = self._premium(pages)
        add("premium_pence", premium)
        add("frequency", frequency)

        start, renewal, end, term = self._dates(pages, fixed)
        add("start_date", start)
        add("renewal_date", renewal)
        add("end_date", end)
        add("policy_term_years", term)
        add("excess_pence", self._excess(pages))

        return ExtractionResult(self.name, self.version, fields)

    # -- helpers ------------------------------------------------------------
    @staticmethod
    def _label_value(text: str, m: re.Match[str]) -> str:
        """Text after a label match: rest of the line, else the next non-empty line."""
        end = text.find("\n", m.end())
        rest = text[m.end() : end if end != -1 else len(text)].strip()
        if rest or end == -1:
            return rest
        for line in text[end + 1 :].splitlines():
            if line.strip():
                return line.strip()
            break
        return ""

    def _policy_number(self, pages: list[str]) -> _Hit | None:
        best: _Hit | None = None
        for pno, text in enumerate(pages, 1):
            for pattern, strength in _POLICY_NO:
                for m in pattern.finditer(text):
                    value = self._label_value(text, m)
                    token = _POLICY_TOKEN.match(value)
                    if not token or not any(c.isdigit() for c in token[0]):
                        continue
                    conf = strength if token[0].upper() == token[0] else strength - 0.1
                    hit = _Hit(token[0].upper(), conf, pno, _line_of(text, m.start()))
                    if best is None or hit.confidence > best.confidence:
                        best = hit
                    break
        return best

    @staticmethod
    def _valid_provider(value: str) -> bool:
        toks = re.findall(r"[A-Za-z0-9&'=]+", value)
        return bool(
            toks
            and toks[0].lower() not in _STOP_WORDS
            and value[0].isupper()
            and value != value.lower()
        )

    @staticmethod
    def _strip_stop_prefix(value: str) -> str:
        toks = value.split()
        while toks and toks[0].lower() in _STOP_WORDS:
            toks.pop(0)
        return " ".join(toks)

    def _provider(self, pages: list[str]) -> _Hit | None:
        cands: list[_Hit] = []
        for pno, text in enumerate(pages, 1):
            for m in _PROVIDER_LABEL.finditer(text):
                value = self._label_value(text, m)
                value = re.split(
                    r"\s{2,}|\s[|;]\s|\(|,|\s++(?:policy|reg\w*+)\b", value, maxsplit=1, flags=re.I
                )[0]
                value = value.strip(" .:")
                if 2 <= len(value) <= 80 and self._valid_provider(value):
                    cands.append(_Hit(value, 0.9, pno, _line_of(text, m.start())))
                    break
            fm = _PROVIDER_FOOTER.search(text)
            if fm:
                value = self._strip_stop_prefix(fm[1])
                if self._valid_provider(value) and len(value.split()) >= 2:
                    cands.append(_Hit(value, 0.9, pno, _line_of(text, fm.start())))
        brand = ""
        hm = _PROVIDER_HEADER.search(pages[0][:600]) if pages else None
        if hm:
            toks: list[str] = []
            for tok in hm[1].split():
                if tok.lower() in _PRODUCT_WORDS or tok.lower() in _STOP_WORDS:
                    break
                toks.append(tok)
            brand = " ".join(toks)
            if brand and self._valid_provider(brand):
                cands.append(_Hit(brand, 0.5, 1, _line_of(pages[0], hm.start())))
            else:
                brand = ""
        for pno, text in enumerate(pages, 1):
            lower = text.lower()
            for name in _KNOWN_PROVIDERS:
                idx = lower.find(name.lower())
                if idx != -1 and re.search(rf"\b{re.escape(name)}", text[idx:], re.I):
                    cands.append(_Hit(name, 0.6, pno, _line_of(text, idx)))
                    break
            m2 = _PROVIDER_FALLBACK.search(text)
            if m2:
                value = self._strip_stop_prefix(m2[1])
                if self._valid_provider(value) and len(value.split()) >= 2:
                    cands.append(
                        _Hit(_CORP_SUFFIX.sub("", value), 0.4, pno, _line_of(text, m2.start()))
                    )
        if not cands:
            return None
        best = max(cands, key=lambda h: h.confidence)  # first wins ties
        conf = best.confidence
        if brand and best.confidence >= 0.6 and best.value.lower().startswith(brand.lower()):
            conf = min(0.97, conf + 0.05)  # header and body agree
        return _Hit(best.value, conf, best.page, best.snippet)

    @staticmethod
    def _fmt_pence(p: int) -> str:
        return f"£{p // 100:,}" + (f".{p % 100:02d}" if p % 100 else "")

    @staticmethod
    def _money_near(lines: list[str], i: int, prefer_next: bool) -> int | None:
        """Amount on line i, else on a money-only neighbouring line."""
        same = find_money_pence(lines[i])
        if same:
            return same[0]
        order = (i + 1, i - 1) if prefer_next else (i - 1, i + 1)
        for j in order:
            if 0 <= j < len(lines):
                m = _PURE_MONEY.match(lines[j])
                if m:
                    return find_money_pence(m[1])[0]
        return None

    def _sum_assured(self, pages: list[str]) -> tuple[int, int, str] | None:
        for pno, text in enumerate(pages, 1):
            lines = [ln.strip() for ln in text.split("\n")]
            for i, line in enumerate(lines):
                if _SUM_ASSURED.search(line):
                    pence = self._money_near(lines, i, bool(_OPEN_END.search(line)))
                    if pence is not None:
                        return pence, pno, line[:160]
        return None

    @staticmethod
    def _first_match(
        pages: list[str], pattern: re.Pattern[str]
    ) -> tuple[re.Match[str], int, str] | None:
        for pno, text in enumerate(pages, 1):
            m = pattern.search(text)
            if m:
                return m, pno, _line_of(text, m.start())
        return None

    def _income_protection_item(self, pages: list[str]) -> _Hit | None:
        benefit: int | None = None
        deferred: str | None = None
        page, snippet = 1, ""
        for pno, text in enumerate(pages, 1):
            lines = [ln.strip() for ln in text.split("\n")]
            for i, line in enumerate(lines):
                if benefit is None and _MONTHLY_BENEFIT.search(line):
                    benefit = self._money_near(lines, i, bool(_OPEN_END.search(line)))
                    if benefit is not None:
                        page, snippet = pno, line[:160]
                if deferred is None and _DEFERRED.search(line):
                    for j in (i, i + 1, i - 1):
                        if 0 <= j < len(lines) and (d := _DURATION.search(lines[j])):
                            deferred = f"{d[1]}-{d[2].lower()} deferred period"
                            break
        named = self._first_match(pages, _IP_NAME)
        if named and not snippet:
            page, snippet = named[1], named[2]
        parts = ["Income Protection"]
        if benefit is not None:
            parts.append(f"{self._fmt_pence(benefit)}/month benefit")
        if deferred:
            parts.append(deferred)
        if len(parts) == 1 and not named:
            return None
        return _Hit(", ".join(parts), 0.85 if benefit is not None else 0.7, page, snippet)

    def _cover_item(self, pages: list[str], typ: str) -> _Hit | None:
        """Cover names plus sum assured for life / critical illness schedules."""
        suffix = " sum assured"
        name: str | None = None
        page, snippet = 1, ""
        comb = self._first_match(pages, _COMBINED)
        life = self._first_match(pages, _LIFE_NAME)
        cic = self._first_match(pages, _CIC_NAME)
        if comb:
            lead = re.sub(r"\s*+cover$", "", " ".join(comb[0][1].split()), flags=re.I).title()
            name, page, snippet, suffix = f"{lead} & Critical Illness Cover", comb[1], comb[2], ""
        elif typ == "life" and life and cic:
            lead = re.sub(r"\s*+cover$", "", " ".join(life[0][1].split()), flags=re.I).title()
            name, page, snippet, suffix = f"{lead} & Critical Illness Cover", life[1], life[2], ""
        elif typ == "critical_illness" and cic:
            name, page, snippet = " ".join(cic[0][1].split()).title(), cic[1], cic[2]
            if not name.lower().endswith("cover"):
                name += " Cover"
        elif life:
            name, page, snippet = " ".join(life[0][1].split()).title(), life[1], life[2]
        sa = self._sum_assured(pages)
        if name and sa:
            return _Hit(f"{name}, {self._fmt_pence(sa[0])}{suffix}", 0.85, page, snippet)
        if name:
            return _Hit(name, 0.7, page, snippet)
        if sa:
            return _Hit(f"{self._fmt_pence(sa[0])} sum assured", 0.6, sa[1], sa[2])
        return None

    def _insured_item(self, pages: list[str], typ: str | None = None) -> _Hit | None:
        if typ == "income_protection":
            if (ip := self._income_protection_item(pages)) is not None:
                return ip
        elif typ in ("life", "critical_illness") and (cover := self._cover_item(pages, typ)):
            return cover
        best: _Hit | None = None
        for pno, text in enumerate(pages, 1):
            for pattern, strength in _ITEM_LABELS:
                for m in pattern.finditer(text):
                    value = self._label_value(text, m)
                    value = re.split(r"\s{3,}", value)[0].strip()[:120]
                    if len(value) < 2:
                        continue
                    hit = _Hit(value, strength, pno, _line_of(text, m.start()))
                    if best is None or hit.confidence > best.confidence:
                        best = hit
                    break
        return best

    def _type(self, pages: list[str]) -> _Hit | None:
        if not pages:
            return None
        full = "\n".join(pages)
        title = pages[0][:_TITLE_CHARS]
        scores: dict[str, int] = {}
        strong: set[str] = set()
        for typ, kws in _TYPE_KEYWORDS.items():
            score = 0
            for pattern, weight in kws:
                n = len(pattern.findall(full))
                score += weight * n + 2 * weight * len(pattern.findall(title))
                if weight >= 3 and n:
                    strong.add(typ)
            if score:
                scores[typ] = score
        if not scores:
            return None
        # "Buildings and contents" is a home policy.
        if "home" in scores and "contents" in scores:
            scores["home"] += scores.pop("contents")
            strong.add("home")
        if _COMBINED.search(full):  # "Life and Critical Illness Cover" names both
            scores["life"] = scores.get("life", 0) + 3
            strong.update(("life", "critical_illness"))
        ranked = sorted(scores.items(), key=lambda kv: -kv[1])
        top_type, top = ranked[0]
        if "life" in strong and "critical_illness" in strong:
            top_type = self._main_cover(full)
            top = scores[top_type]
        total = sum(scores.values())
        conf = 0.45 + 0.5 * (top / total) * min(1.0, top / 6)
        if top_type not in strong:
            conf = min(conf, 0.6)  # only weak keywords seen
        idx = 0
        for pattern, _ in _TYPE_KEYWORDS[top_type]:
            m = pattern.search(full)
            if m:
                idx = m.start()
                break
        pno = self._page_of(pages, idx)
        return _Hit(top_type, conf, pno, _line_of(full, idx))

    @staticmethod
    def _main_cover(full: str) -> str:
        """Life vs critical illness when both are named: the main/first cover wins."""
        m = _MAIN_COVER.search(full)
        if m:
            has_life = _LIFE_NAME.search(m[1]) or _COMBINED.search(m[1])
            has_cic = _CIC_NAME.search(m[1])
            if has_life or (not has_cic and _LIFE_NAME.search(full)):
                return "life"
            if has_cic:
                return "critical_illness"
        life, cic = _LIFE_NAME.search(full), _CIC_NAME.search(full)
        if cic and (not life or cic.start() < life.start()) and not _COMBINED.search(full):
            return "critical_illness"
        return "life"

    @staticmethod
    def _page_of(pages: list[str], idx: int) -> int:
        offset = 0
        for pno, text in enumerate(pages, 1):
            offset += len(text) + 1
            if idx < offset:
                return pno
        return len(pages)

    def _first(
        self, pages: list[str], pattern: re.Pattern[str]
    ) -> tuple[int, str, re.Match[str]] | None:
        for pno, text in enumerate(pages, 1):
            m = pattern.search(text)
            if m:
                return pno, text, m
        return None

    @staticmethod
    def _premium_lines(pages: list[str]) -> list[tuple[int, str, bool, float, int, str]]:
        """Premium labels with the amount on an adjacent money-only line (either side)."""
        out: list[tuple[int, str, bool, float, int, str]] = []
        for pno, text in enumerate(pages, 1):
            lines = [ln.strip() for ln in text.split("\n")]
            for i, line in enumerate(lines):
                if "£" in line or not _PREMIUM_LINE.search(line) or _SKIP_WORDS.search(line):
                    continue
                fm = _FREQ_WORD.search(line)
                if not fm:
                    continue
                pence = RulesExtractor._money_near(lines, i, bool(_OPEN_END.search(line)))
                if pence is None:
                    continue
                freq = "monthly" if fm[1].lower() in ("monthly", "per month") else "annual"
                total = bool(re.search(r"\btotal\b", line, re.I))
                out.append((pence, freq, total, 0.85 if total else 0.7, pno, line[:160]))
        return out

    def _premium(self, pages: list[str]) -> tuple[_Hit | None, _Hit | None]:
        annual: _Hit | None = None
        monthly: _Hit | None = None
        monthly_count = 0

        for pno, text in enumerate(pages, 1):
            if annual is None:
                for pattern, conf in ((_ANNUAL, 0.9), (_TOTAL_PREMIUM, 0.7)):
                    m = pattern.search(text)
                    if m and not _SKIP_WORDS.search(_line_of(text, m.start())):
                        pence = parse_money_pence(m[0][m[0].index("£") :])
                        if pence is not None:
                            annual = _Hit(str(pence), conf, pno, _line_of(text, m.start()))
                            break
            if monthly is None:
                m = _INSTALMENTS.search(text)
                if m:
                    pence = parse_money_pence(m[2])
                    if pence is not None:
                        monthly_count = int(m[1])
                        conf = 0.9 if monthly_count in (10, 11, 12) else 0.7
                        monthly = _Hit(str(pence), conf, pno, _line_of(text, m.start()))
                else:
                    m = _MONTHLY.search(text)
                    if m and not _SKIP_WORDS.search(_line_of(text, m.start())):
                        pence = parse_money_pence(m[1] or m[2])
                        if pence is not None:
                            monthly = _Hit(str(pence), 0.8, pno, _line_of(text, m.start()))

        monthly_total = monthly is not None and "total" in monthly.snippet.lower()
        annual_total = annual is not None and "total" in annual.snippet.lower()
        for pence, freq, total, conf, pno, snip in self._premium_lines(pages):
            cand = _Hit(str(pence), conf, pno, snip)
            if freq == "monthly" and (monthly is None or (total and not monthly_total)):
                monthly, monthly_total = cand, total
            elif freq == "annual" and (annual is None or (total and not annual_total)):
                annual, annual_total = cand, total

        premium: _Hit | None
        freq_label: str | None = None
        freq_conf = 0.9
        if monthly is not None:
            premium = monthly
            freq_label = "monthly"
            if annual is not None:
                ratio = (int(monthly.value) * (monthly_count or 12)) / max(int(annual.value), 1)
                if 0.97 <= ratio <= 1.3:  # allow for interest on instalments
                    premium = _Hit(
                        monthly.value,
                        min(0.97, monthly.confidence + 0.05),
                        monthly.page,
                        monthly.snippet,
                    )
                elif ratio < 0.9 or ratio > 1.5:
                    premium = _Hit(
                        monthly.value, monthly.confidence * 0.6, monthly.page, monthly.snippet
                    )
                    freq_conf = 0.6
        elif annual is not None:
            premium = annual
            freq_label = "annual"
        else:
            premium = None
            hit = self._first(pages, _GENERIC_PREMIUM)
            if hit:
                pno, text, m = hit
                pence = parse_money_pence(m[1])
                if pence is not None and not _SKIP_WORDS.search(_line_of(text, m.start())):
                    premium = _Hit(str(pence), 0.5, pno, _line_of(text, m.start()))
                    tail = m[0].lower()
                    if re.search(r"per\s++month|monthly", tail):
                        freq_label, freq_conf = "monthly", 0.6
                    elif re.search(r"per\s++(?:annum|year)|annual|yearly", tail):
                        freq_label, freq_conf = "annual", 0.6

        frequency: _Hit | None = None
        if freq_label:
            src = premium or annual or monthly
            assert src is not None
            frequency = _Hit(freq_label, freq_conf, src.page, src.snippet)
        else:
            hit = self._first(pages, _FREQ_LABEL)
            if hit:
                pno, text, m = hit
                label = "monthly" if m[1].lower().startswith("month") else "annual"
                frequency = _Hit(label, 0.7, pno, _line_of(text, m.start()))
        return premium, frequency

    def _dates(
        self, pages: list[str], fixed: bool
    ) -> tuple[_Hit | None, _Hit | None, _Hit | None, _Hit | None]:
        """Returns start, renewal, end, policy term (years)."""
        start = renewal = end_label = term = None
        p_start = p_end = None
        p_end_raw: _Hit | None = None
        term_months: int | None = None

        for pno, text in enumerate(pages, 1):
            if p_start is None:
                for m in _PERIOD.finditer(text):
                    d1, d2 = parse_date(m[1]), parse_date(m[2])
                    if d1 and d2:
                        snip = _line_of(text, m.start())
                        p_start = _Hit(d1.isoformat(), 0.85, pno, snip)
                        # Period ends at expiry; policies renew the next day.
                        p_end = _Hit((d2 + timedelta(days=1)).isoformat(), 0.7, pno, snip)
                        p_end_raw = _Hit(d2.isoformat(), 0.75, pno, snip)
                        break
            if start is None:
                for m in _START_LABEL.finditer(text):
                    d = parse_date(m[1])
                    if d:
                        start = _Hit(d.isoformat(), 0.9, pno, _line_of(text, m.start()))
                        break
            if renewal is None:
                for m in _RENEWAL_LABEL.finditer(text):
                    d = parse_date(m[1])
                    if d:
                        renewal = _Hit(d.isoformat(), 0.9, pno, _line_of(text, m.start()))
                        break
            if end_label is None:
                for m in _END_LABEL.finditer(text):
                    d = parse_date(m[1])
                    if d:
                        end_label = _Hit(d.isoformat(), 0.9, pno, _line_of(text, m.start()))
                        break
            if term is None:
                tm = _TERM.search(text)
                if tm:
                    n = int(tm[1])
                    term_months = n * 12 if tm[2].lower().startswith("y") else n
                    if term_months % 12 == 0:
                        term = _Hit(str(term_months // 12), 0.9, pno, _line_of(text, tm.start()))

        start = start or p_start
        end = end_label or p_end_raw
        if term_months is None and start and end:
            term_months = round(
                (date.fromisoformat(end.value) - date.fromisoformat(start.value)).days / 30.44
            )
        fixed_term = fixed or (term_months is not None and term_months > 13)

        if renewal is None and not fixed_term:
            if end_label is not None:  # "Expiry date" etc. on an annual policy
                renewal = _Hit(end_label.value, 0.8, end_label.page, end_label.snippet)
            else:
                renewal = p_end

        if (
            start is not None
            and end is not None
            and date.fromisoformat(end.value) <= date.fromisoformat(start.value)
        ):
            end = _Hit(end.value, end.confidence * 0.4, end.page, end.snippet)
        if start is None or renewal is None:
            return start, renewal, end, term

        s, r = date.fromisoformat(start.value), date.fromisoformat(renewal.value)
        gap = (r - s).days
        if r <= s:
            factor = 0.4
        elif 350 <= gap <= 380:
            factor = 1.0
            start = _Hit(start.value, min(0.97, start.confidence + 0.05), start.page, start.snippet)
            renewal = _Hit(
                renewal.value, min(0.97, renewal.confidence + 0.1), renewal.page, renewal.snippet
            )
        else:
            factor = 0.85  # valid but not a standard annual term
        if factor != 1.0:
            start = _Hit(start.value, start.confidence * factor, start.page, start.snippet)
            renewal = _Hit(
                renewal.value, renewal.confidence * factor, renewal.page, renewal.snippet
            )
        return start, renewal, end, term

    def _excess(self, pages: list[str]) -> _Hit | None:
        found: dict[str, tuple[int, int, str]] = {}
        generic: list[tuple[int, int, str]] = []
        for pno, text in enumerate(pages, 1):
            for m in _EXCESS.finditer(text):
                pence = parse_money_pence(m[2])
                if pence is None:
                    continue
                qual = (m[1] or "").lower()
                entry = (pno, pence, _line_of(text, m.start()))
                if qual in ("compulsory", "voluntary", "total"):
                    found.setdefault(qual, entry)
                else:
                    generic.append(entry)

        def hit(entry: tuple[int, int, str], conf: float, value: int | None = None) -> _Hit:
            return _Hit(str(entry[1] if value is None else value), conf, entry[0], entry[2])

        if "total" in found:
            return hit(found["total"], 0.9)
        if "compulsory" in found and "voluntary" in found:
            c, v = found["compulsory"], found["voluntary"]
            return hit(c, 0.85, c[1] + v[1])
        if "compulsory" in found:
            return hit(found["compulsory"], 0.7)
        if generic:
            values = {g[1] for g in generic}
            return hit(generic[0], 0.8 if len(values) == 1 else 0.5)
        if "voluntary" in found:
            return hit(found["voluntary"], 0.45)
        return None
