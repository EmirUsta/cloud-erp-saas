from __future__ import annotations

import os
from functools import lru_cache
from pathlib import Path

import pytest
from lxml import etree
from lxml import isoschematron as iso

from app.domain.invoice import Fatura
from app.domain.ubl_tr import build_invoice_xml
from tests.domain.test_ubl_xsd import CASES

SVRL = "http://purl.oclc.org/dsdl/svrl"
XSL = "http://www.w3.org/1999/XSL/Transform"
XS = "http://www.w3.org/2001/XMLSchema"


@lru_cache(maxsize=1)
def _compiled(profile_type: str) -> str:
    base = os.environ.get("GIB_SCHEMATRON_DIR")
    if not base:
        pytest.skip("GIB_SCHEMATRON_DIR not set")
    main = Path(base) / "UBL-TR_Main_Schematron.xml"
    if not main.is_file():
        pytest.skip(f"{main} not found")
    pytest.importorskip("saxonche")
    tree = etree.parse(str(main))
    for let in tree.iter("{http://purl.oclc.org/dsdl/schematron}let"):
        if let.get("name") == "type":
            let.set("value", f"'{profile_type}'")
    expanded = iso.iso_abstract_expand(iso.iso_dsdl_include(tree))
    sheet = iso.iso_svrl_for_xslt1(expanded)
    root = sheet.getroot()
    root.set("version", "2.0")
    new_root = etree.Element(root.tag, nsmap={**root.nsmap, "xs": XS}, attrib=dict(root.attrib))
    new_root[:] = list(root)
    return etree.tostring(new_root, encoding="unicode")


def schematron_failures(xml: bytes, profile_type: str = "efatura") -> list[str]:
    stylesheet = _compiled(profile_type)
    from saxonche import PySaxonProcessor

    with PySaxonProcessor(license=False) as proc:
        executable = proc.new_xslt30_processor().compile_stylesheet(stylesheet_text=stylesheet)
        out = executable.transform_to_string(xdm_node=proc.parse_xml(xml_text=xml.decode("utf-8")))
    report = etree.fromstring(out.encode("utf-8"))
    return [" ".join("".join(f.itertext()).split()) for f in report.iter(f"{{{SVRL}}}failed-assert")]


@pytest.mark.parametrize("name", sorted(CASES))
def test_xml_passes_gib_schematron(name: str) -> None:
    fatura: Fatura = CASES[name]()
    profile_type = "earchive" if name == "earsiv" else "efatura"
    assert schematron_failures(build_invoice_xml(fatura), profile_type) == []


def test_schematron_catches_old_withholding_code() -> None:
    xml = build_invoice_xml(CASES["full"]())
    doc = etree.fromstring(xml)
    ns = {"cac": "urn:oasis:names:specification:ubl:schema:xsd:CommonAggregateComponents-2", "cbc": "urn:oasis:names:specification:ubl:schema:xsd:CommonBasicComponents-2"}
    for el in doc.xpath("//cac:WithholdingTaxTotal//cbc:TaxTypeCode", namespaces=ns):
        el.text = "9015"
    failures = schematron_failures(etree.tostring(doc))
    assert any("TaxTypeCode" in f for f in failures)


def test_schematron_catches_missing_person_for_tckn() -> None:
    doc = etree.fromstring(build_invoice_xml(CASES["tckn_buyer"]()))
    ns = {"cac": "urn:oasis:names:specification:ubl:schema:xsd:CommonAggregateComponents-2"}
    for el in doc.xpath("//cac:AccountingCustomerParty//cac:Person", namespaces=ns):
        el.getparent().remove(el)
    assert any("cac:Person" in f for f in schematron_failures(etree.tostring(doc)))
