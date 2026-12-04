"""C23 - the collection software (ACS) version is the expected one.

The version is read from the Daily's 'ACS Version ...' footer line, the day's
settings file, and any status message that states it. The expected version is
`expected_acs_version` in config.yaml.
"""

from __future__ import annotations

import re

from qcdata.core.checks.base import Check, register
from qcdata.core.model import Severity

_VERSION_RE = re.compile(r"\bACS\b.*?\bversion\b[^0-9]*(\d+(?:\.\d+){2,3})", re.IGNORECASE)


@register
class C23AcsVersion(Check):
    id, title = "C23", "ACS version is the expected one"

    def run(self, ctx):
        d = ctx.day
        want = ctx.cfg.expected_acs_version
        seen: dict[str, str] = {}
        if d.daily and d.daily.meta.get("acs_version"):
            seen["the Daily"] = d.daily.meta["acs_version"].strip().rstrip(",")
        if d.settings and d.settings.acs_version:
            seen["the settings file"] = d.settings.acs_version.strip()
        for m in d.status:
            hit = _VERSION_RE.search(m.message)
            if hit:
                seen["the status messages"] = hit.group(1)
                break
        if not seen:
            return [self.note(ctx, None, "",
                f"The ACS version for {d.day} wasn't found (expected {want}).",
                "No 'ACS Version' line in the Daily, settings file or status messages.")]
        wrong = {src: v for src, v in seen.items() if v != want}
        if wrong:
            got = "; ".join(f"{v} in {src}" for src, v in sorted(wrong.items()))
            return [self.crew(ctx, Severity.WARN, None, "",
                f"The collection software is ACS version {got}, not the expected {want}.",
                f"ACS versions seen: {seen}; expected {want}.",
                "Tell the office the ACS version changed. If the new version is right, the office updates "
                "the expected version in QCDATA's settings.", seen=seen, expected=want)]
        return [self.note(ctx, None, "", f"ACS version {want}, as expected.", f"ACS versions seen: {seen}.")]
