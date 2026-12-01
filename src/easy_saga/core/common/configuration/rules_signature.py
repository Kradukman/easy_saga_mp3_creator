"""A short text for the rules a saved result was computed with: empty for those of the app when results began to be
saved, so nothing saved then is computed again; another text for any other rules."""

import hashlib

# The digests of the rules the results saved before the configuration files were computed with: facts, never to change.
_FIRST_RULES = {
    "linking": "ccdb773bb1e64dc5656be9b939becc2451014dd4",
    "saturation": "29e7bb6392b1a99456ca482e89dc6ba7792a373b",
}


def sign_rules(result_name: str, rules: tuple) -> str:
    """`rules`: everything in the configuration that decides this result."""
    digest = hashlib.sha1(repr(rules).encode("utf-8")).hexdigest()
    return "" if digest == _FIRST_RULES[result_name] else digest
