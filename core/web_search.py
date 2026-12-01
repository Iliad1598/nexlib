# -*- coding: utf-8 -*-
# =============================================================================
#  nexlib — core/web_search.py
#  Online context providers for security questions: keyword search over the
#  NVD CVE database and a locally cached MITRE ATT&CK (STIX) lookup.
#
#  Author : Majid Mousavian Nezhadsadeghi
#  Project: nexlib (local RAG library assistant)
# =============================================================================
"""Online CVE / MITRE ATT&CK context retrieval."""

from __future__ import annotations

import logging
import re

import requests

logger = logging.getLogger(__name__)

#: Shared HTTP session with a proper User-Agent for public APIs.
_SESSION = requests.Session()
_SESSION.headers.update({"User-Agent": "nexlib/1.0 (+local library assistant)"})

_NVD_URL = "https://services.nvd.nist.gov/rest/json/cves/2.0"
_MITRE_URL = (
    "https://raw.githubusercontent.com/mitre/cti/master/"
    "enterprise-attack/enterprise-attack.json"
)

#: Common filler words stripped before keyword search.
_STOPWORDS = frozenset({
    "what", "how", "the", "and", "for", "with", "are", "was", "were",
    "does", "did", "from", "that", "this", "about", "into", "list",
    "show", "tell", "give", "when", "which", "who", "why", "explain",
})

#: In-memory cache so the large MITRE database is downloaded only once.
_mitre_cache: dict | None = None


def _keywords(query: str, limit: int = 3) -> str:
    """Extract the first ``limit`` meaningful keywords from ``query``."""
    words = [
        w for w in re.split(r"\W+", query, flags=re.UNICODE)
        if len(w) > 2 and w.lower() not in _STOPWORDS
    ]
    return " ".join(words[:limit])


def search_cve(query: str) -> str:
    """Search the NVD database for CVEs matching the query keywords."""
    keyword = _keywords(query)
    if not keyword:
        return ""

    try:
        response = _SESSION.get(
            _NVD_URL,
            params={"keywordSearch": keyword, "resultsPerPage": 3},
            timeout=15,
        )
        response.raise_for_status()
        vulnerabilities = response.json().get("vulnerabilities", [])
    except (requests.RequestException, ValueError) as exc:
        logger.warning("CVE search failed: %s", exc)
        return ""

    if not vulnerabilities:
        return ""

    lines = ["--- Online CVE Search Results ---"]
    for item in vulnerabilities:
        cve = item.get("cve", {})
        cve_id = cve.get("id", "unknown")
        descriptions = cve.get("descriptions") or [{}]
        description = descriptions[0].get("value", "")
        lines.append(f"[{cve_id}]: {description[:300]}...")
    return "\n".join(lines)


def _load_mitre() -> dict:
    """Download (once) and cache the MITRE ATT&CK STIX database."""
    global _mitre_cache
    if _mitre_cache is None:
        print("[INFO] Downloading MITRE ATT&CK database (first time only)...", flush=True)
        response = _SESSION.get(_MITRE_URL, timeout=120)
        response.raise_for_status()
        _mitre_cache = response.json()
    return _mitre_cache


def search_mitre(query: str) -> str:
    """Search the cached MITRE ATT&CK database for matching techniques."""
    try:
        objects = _load_mitre().get("objects", [])
    except (requests.RequestException, ValueError) as exc:
        logger.warning("MITRE search failed: %s", exc)
        return ""

    # Only words longer than two characters take part in matching; this
    # keeps generic words from flooding the results.
    words = [w.lower() for w in query.split() if len(w) > 2]
    if not words:
        return ""

    results: list[str] = []
    for obj in objects:
        if obj.get("type") != "attack-pattern":
            continue
        name = obj.get("name", "")
        description = obj.get("description", "")
        haystack = f"{name} {description}".lower()
        if any(word in haystack for word in words):
            references = obj.get("external_references", [])
            tech_id = next(
                (ref.get("external_id", "") for ref in references
                 if ref.get("source_name") == "mitre-attack"),
                "",
            )
            results.append(f"[{tech_id}] {name}: {description[:250]}...")
            if len(results) >= 2:
                break

    if not results:
        return ""
    return "\n--- Online MITRE ATT&CK Search Results ---\n" + "\n".join(results)


def get_online_context(query: str) -> str:
    """Collect online context from both providers (CVE + MITRE)."""
    return search_cve(query) + search_mitre(query)
