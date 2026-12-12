"""E-Rechnung gegen die offiziellen Regeln pruefen (EN 16931 + XRechnung).

"""
import json
import subprocess
import sys
from dataclasses import dataclass, field
from pathlib import Path

PROJECT_DIR = Path(__file__).resolve().parent.parent.parent
RULES_DIR = PROJECT_DIR / "app" / "validation"
EN16931_RULES = RULES_DIR / "EN16931-CII-validation.xslt"
XRECHNUNG_RULES = RULES_DIR / "XRechnung-CII-validation.xsl"
BLOCKING = {"fatal", "error"}
TIMEOUT_SECONDS = 120


@dataclass
class Finding:
    rule: str        # Bsp :  "BR-CO-15"
    severity: str    # fatal | error | warning
    message: str


@dataclass
class ValidationResult:
    findings: list[Finding] = field(default_factory=list)

    @property
    def errors(self) -> list[Finding]:
        return [f for f in self.findings if f.severity in BLOCKING]

    @property
    def warnings(self) -> list[Finding]:
        return [f for f in self.findings if f.severity not in BLOCKING]

    @property
    def valid(self) -> bool:
        return not self.errors

    def summary(self) -> str:
        return f"{len(self.errors)} Fehler, {len(self.warnings)} Warnungen"


def validate_cii(xml: bytes, xrechnung: bool) -> ValidationResult:
    """Prueft immer gegen EN 16931; bei XRechnung zusaetzlich gegen die deutschen Regeln (BR-DE-..)."""
    rules = [str(EN16931_RULES)] + ([str(XRECHNUNG_RULES)] if xrechnung else [])
    done = subprocess.run(
        [sys.executable, "-m", "app.services.saxon_worker", *rules],
        input=xml, capture_output=True, cwd=PROJECT_DIR, timeout=TIMEOUT_SECONDS,
    )
    if done.returncode != 0 or not done.stdout:
        detail = done.stderr.decode("utf-8", errors="replace").strip()[-500:]
        raise RuntimeError(f"Pruefung fehlgeschlagen (Code {done.returncode}): {detail}")
    return ValidationResult([Finding(**f) for f in json.loads(done.stdout)])
