"""Hilfsprogramm: fuehrt die Pruefregeln mit Saxon aus - in einem EIGENEN Python-Prozess.

"""
import json
import os
import sys

from lxml import etree
from saxonche import PySaxonProcessor

SVRL = {"svrl": "http://purl.oclc.org/dsdl/svrl"}


def main() -> None:
    xml = sys.stdin.buffer.read().decode("utf-8")
    findings = []
    proc = PySaxonProcessor(license=False)
    xslt = proc.new_xslt30_processor()
    node = proc.parse_xml(xml_text=xml)
    for rules in sys.argv[1:]:
        report = xslt.compile_stylesheet(stylesheet_file=rules).transform_to_string(xdm_node=node)
        root = etree.fromstring(report.encode("utf-8"))
        for fa in root.iterfind(".//svrl:failed-assert", SVRL):
            findings.append({
                "rule": fa.get("id") or "?",
                "severity": fa.get("flag") or "error",
                "message": " ".join((fa.findtext("svrl:text", namespaces=SVRL) or "").split()),
            })
    sys.stdout.write(json.dumps(findings))     # ensure_ascii -> nur ASCII, unabhaengig von der Windows-Codepage
    sys.stdout.flush()


if __name__ == "__main__":
    try:
        main()
        code = 0
    except Exception as e:                     # Fehler fuer den aufrufenden Prozess sichtbar machen
        sys.stderr.write(f"{type(e).__name__}: {e}")
        sys.stderr.flush()
        code = 1
    os._exit(code)                             # sofort beenden, ohne Saxon aufzuraeumen
