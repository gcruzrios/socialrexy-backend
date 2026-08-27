import difflib
from dataclasses import dataclass, field

# Unverifiable superlatives / regulated-industry language (§10b). Flags for
# review rather than blocking silently -- the goal is visibility, not
# censorship. Spanish-first since BeMANTIS operates from Costa Rica.
CLAIMS_FILTER_TERMS = [
    "cura",
    "cura garantizada",
    "garantizado",
    "garantizada",
    "el mejor de costa rica",
    "el número uno",
    "100% efectivo",
    "sin riesgo",
    "milagroso",
]

NEAR_DUPLICATE_THRESHOLD = 0.90


@dataclass
class SafetyCheckResult:
    flags: list[str] = field(default_factory=list)

    @property
    def has_flags(self) -> bool:
        return len(self.flags) > 0


def run_claims_filter(text: str) -> list[str]:
    lowered = text.lower()
    return [term for term in CLAIMS_FILTER_TERMS if term in lowered]


def check_prohibited_vocabulary(text: str, prohibited_terms: list[str]) -> list[str]:
    lowered = text.lower()
    return [term for term in prohibited_terms if term.lower() in lowered]


def check_near_duplicate(candidate_text: str, recent_texts: list[str]) -> str | None:
    """
    MVP-1 uses sequence-similarity matching rather than the embedding
    similarity described in §10b (no AI provider is wired to compute
    embeddings yet). This is intentionally swappable: a future
    EmbeddingProvider can replace this function's body without changing its
    signature or call sites.
    """
    for existing in recent_texts:
        ratio = difflib.SequenceMatcher(None, candidate_text, existing).ratio()
        if ratio >= NEAR_DUPLICATE_THRESHOLD:
            return existing
    return None


def run_safety_checks(
    *,
    caption: str,
    hook: str | None,
    prohibited_vocabulary: list[str],
    recent_captions: list[str],
) -> SafetyCheckResult:
    combined_text = " ".join(filter(None, [hook, caption]))
    result = SafetyCheckResult()

    for term in run_claims_filter(combined_text):
        result.flags.append(f"claims_filter:{term}")

    for term in check_prohibited_vocabulary(combined_text, prohibited_vocabulary):
        result.flags.append(f"prohibited_vocabulary:{term}")

    duplicate_of = check_near_duplicate(caption, recent_captions)
    if duplicate_of is not None:
        result.flags.append("near_duplicate")

    return result
