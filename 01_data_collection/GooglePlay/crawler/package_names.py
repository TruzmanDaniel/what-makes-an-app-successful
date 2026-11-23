"""Play package-name candidates for an App Store bundleId (shared by match_apple.py, spider.py and build_tables.py).

Most matched apps use the bundleId unchanged. The rewrites below are the patterns seen in matched pairs whose
ids differ (e.g. com.ss.iphone.tt.creator -> com.ss.android.tt.creator), ordered by how often they hit.
"""
import re

PACKAGE = re.compile(r"[A-Za-z][\w]*(\.[A-Za-z0-9_]+)+")
IOS_WORD = r"(?:iphone|ios|ipad)"

REWRITES = [
    ("lowercase", str.lower),
    ("ios_to_android", lambda b: re.sub(rf"(?i)\b{IOS_WORD}\b", "android", b)),
    ("drop_ios_segment", lambda b: re.sub(rf"(?i)\.(?:{IOS_WORD}|iosapp)(?=\.|$)", "", b)),
    # not a lower-case "ios" ending: studios, radios, portfolios
    ("drop_ios_suffix", lambda b: re.sub(r"(?<=[A-Za-z0-9])(?:[Ff]or)?(?:[iI][pP]hone|[iI][pP]ad|iOS|IOS|Ios)$", "", b)),
    ("hyphen_removed", lambda b: b.replace("-", "")),
    ("hyphen_to_underscore", lambda b: b.replace("-", "_")),
]


def valid_package(name):
    """Play package names: letters, digits, '_' and '.', at least two segments."""
    return isinstance(name, str) and PACKAGE.fullmatch(name) is not None


def package_candidates(bundle_id):
    """Ordered, distinct, valid package names to try for a bundleId: itself first, then each rewrite
    (and its lower-case form, since Android packages are usually lower-case)."""
    if not isinstance(bundle_id, str):
        return []
    candidates = [bundle_id]
    for _, rewrite in REWRITES:
        new = rewrite(bundle_id)
        candidates += [new, new.lower()]
    seen, ordered = set(), []
    for c in candidates:
        if c not in seen and valid_package(c):
            seen.add(c)
            ordered.append(c)
    return ordered


def candidate_method(bundle_id, package):
    """How a found package relates to the bundleId: bundle_id, bundle_id_lowercase, bundle_id_rewrite or None."""
    if package == bundle_id:
        return "bundle_id"
    if isinstance(bundle_id, str) and package == bundle_id.lower():
        return "bundle_id_lowercase"
    return "bundle_id_rewrite" if package in package_candidates(bundle_id) else None
