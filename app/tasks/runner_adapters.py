"""
PLUGGABLE ADAPTERS
------------------
This module SHOULD contain only safe orchestration code that calls external, authorized
scanners or simulation harnesses (ZAP, or a local testbed). This file must NOT implement
active exploitation logic in the code distributed publicly if you will run it against
third-party networks.

Design:
- Implement adapter for OWASP ZAP (via its API) or other scanner **only** for use in your lab.
- Provide a mock runner for unit tests and CI that returns synthetic results.
"""

from typing import List
from sqlalchemy.orm import Session

def run_scan_on_target(scan_id: int, db: Session) -> List[dict]:
    """
    This function *must* be implemented by you for authorized testing only.
    Return list[{
        "vuln_type": str,
        "endpoint": str,
        "confidence": int,
        "evidence": dict,
        "raw": dict
    }]
    For now, return an empty list or a mocked example.
    """
    # MOCKED SAFE EXAMPLE: return a synthetic result for demo purposes only.
    return [
        {
            "vuln_type": "info_subdomain_discovered",
            "endpoint": "http://example.test/",
            "confidence": 80,
            "evidence": {"note": "passive DNS record matched test-host"},
            "raw": {}
        }
    ]
