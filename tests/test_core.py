import json
import tempfile
import unittest
from pathlib import Path

from aduana import compose, pipeline
from aduana.config import CONFIG_PATH, Settings
from aduana.facts import hts_codes, numeric_tokens, validate_translation
from aduana.relevance import matches, topics_for
from aduana.sources import dof, federal_register, hts
from aduana.store import Store

RAW = json.loads(CONFIG_PATH.read_text(encoding="utf-8"))


def settings(tmp: Path, mode: str = "hold-failures") -> Settings:
    return Settings(raw=RAW, site_url="https://aduana.example", publish_mode=mode, dry_run=True,
                    data_dir=tmp / "data", site_dir=tmp / "site", secrets={})


FR_DOC = {
    "document_number": "2026-16001",
    "title": "Notice of Action: Section 301 Tariffs on Products of Mexico Not Entered Under USMCA (Heading 9903.05.94)",
    "type": "Notice",
    "publication_date": "2026-11-24",
    "effective_on": "2026-12-01",
    "comments_close_on": None,
    "html_url": "https://www.federalregister.gov/d/2026-16001",
    "agencies": [{"slug": "trade-representative-office-of-united-states"}],
    "abstract": "USTR modifies headings 9903.05.20 through 9903.05.84 for goods of Mexico.",
}


class FactsTests(unittest.TestCase):
    def test_hts_codes(self):
        self.assertEqual(hts_codes("headings 9903.05.20 and 9903.05.94; see 8703.23"), ["9903.05.20", "9903.05.94", "8703.23"])
        self.assertEqual(hts_codes("document 2026-16001 of 2026"), [])

    def test_numeric_grouping_equivalence(self):
        self.assertEqual(numeric_tokens("1,463 lines"), numeric_tokens("1.463 fracciones"))

    def test_validator_accepts_faithful_translation(self):
        src = "Section 301 Tariffs on Products of Mexico (Heading 9903.05.94)"
        ok, reason = validate_translation(src, "Aranceles de la Sección 301 a productos de México (partida 9903.05.94)")
        self.assertTrue(ok, reason)

    def test_validator_rejects_changed_number(self):
        src = "Section 301 Tariffs on Products of Mexico (Heading 9903.05.94)"
        ok, reason = validate_translation(src, "Aranceles de la Sección 301 a productos de México (partida 9903.05.84)")
        self.assertFalse(ok)
        self.assertIn("numbers", reason)

    def test_validator_rejects_added_number(self):
        ok, _ = validate_translation("Tariffs on Products of Mexico", "Aranceles del 10% a productos de México")
        self.assertFalse(ok)

    def test_validator_rejects_untranslated_and_multiline(self):
        self.assertFalse(validate_translation("Tariffs on Mexico", "Tariffs on Mexico")[0])
        self.assertFalse(validate_translation("Tariffs on Mexico", "Aranceles a México\nNota: traducido")[0])


class RelevanceTests(unittest.TestCase):
    def test_prefix_matching(self):
        self.assertTrue(matches("Agente aduanal en Nuevo Laredo", ["aduana"]))
        self.assertFalse(matches("Embajada en Panamá", ["anam"]))
        self.assertTrue(matches("Agencia Nacional de Aduanas (ANAM)", ["anam"]))

    def test_topics(self):
        topics = topics_for(FR_DOC["title"], RAW)
        for t in ("usmca", "section-301", "chapter-99", "mexico"):
            self.assertIn(t, topics)


class FederalRegisterTests(unittest.TestCase):
    def test_relevant_doc(self):
        item = federal_register.to_item(FR_DOC, RAW)
        self.assertEqual(item["id"], "fr:2026-16001")
        self.assertEqual(item["facts"]["effective_on"], "2026-12-01")
        self.assertIn("9903.05.94", item["facts"]["hts_codes"])
        self.assertEqual(item["doc_type_es"], "Aviso")

    def test_ita_requires_mexico(self):
        doc = dict(FR_DOC, title="Antidumping Duty Order: Steel Nails From Vietnam", abstract="",
                   agencies=[{"slug": "international-trade-administration"}])
        self.assertIsNone(federal_register.to_item(doc, RAW))

    def test_ustr_action_on_other_country_excluded(self):
        doc = dict(FR_DOC, title="Request for Comments Concerning Proposed Modification of Section 301 Action on Brazil's "
                   "Acts, Policies, and Practices; Unfair, Preferential Tariffs", abstract="Tariffs on products of Brazil.")
        self.assertIsNone(federal_register.to_item(doc, RAW))

    def test_usitc_case_on_other_country_excluded(self):
        doc = dict(FR_DOC, title="Gas Powered Pressure Washers From Thailand, Institution of Antidumping and Countervailing Duty Investigations",
                   abstract="Investigations under the Tariff Act of 1930; products are provided for in the Harmonized Tariff Schedule of the United States.",
                   agencies=[{"slug": "international-trade-commission"}])
        self.assertIsNone(federal_register.to_item(doc, RAW))

    def test_cbp_import_rule_on_other_country_excluded(self):
        doc = dict(FR_DOC, title="Extension of Import Restrictions Imposed on Archaeological and Ethnological Material of Bolivia",
                   abstract="This document amends CBP regulations to reflect the extension of import restrictions on material from Bolivia.",
                   agencies=[{"slug": "u-s-customs-and-border-protection"}])
        self.assertIsNone(federal_register.to_item(doc, RAW))

    def test_cbp_general_import_rule_kept(self):
        doc = dict(FR_DOC, title="Heightened Import Disclosures for Supply Chain Visibility; Extension of Comment Period",
                   abstract="CBP is extending the comment period for the proposed rule on import data disclosures by importers of record.",
                   agencies=[{"slug": "u-s-customs-and-border-protection"}])
        self.assertIsNotNone(federal_register.to_item(doc, RAW))

    def test_country_words_need_whole_word(self):
        from aduana.relevance import matches_words
        self.assertEqual(matches_words("A malicious entry filed in the United States", ["mali", "united kingdom"]), [])
        self.assertEqual(matches_words("Material of Bolivia", ["bolivia"]), ["bolivia"])

    def test_cbp_mexico_rule_kept(self):
        doc = dict(FR_DOC, title="Land Border Crossing Requirements for Commercial Trucks from Mexico", abstract="",
                   agencies=[{"slug": "u-s-customs-and-border-protection"}])
        self.assertIsNotNone(federal_register.to_item(doc, RAW))

    def test_procurement_excluded(self):
        doc = dict(FR_DOC, title="Government Procurement Thresholds Under USMCA")
        self.assertIsNone(federal_register.to_item(doc, RAW))


class DofTests(unittest.TestCase):
    PAYLOAD = {
        "NotasMatutinas": [
            {"codNota": 1, "titulo": "Convenio de coordinación en materia de población.", "fecha": "25-11-2026",
             "codOrgaDos": "SECRETARIA DE GOBERNACION"},
            {"codNota": 5805300, "fecha": "25-11-2026", "codOrgaDos": "SECRETARIA DE ECONOMIA", "pagina": 10,
             "titulo": "Decreto por el que se modifica la Tarifa de la Ley de los Impuestos Generales de Importación y de Exportación."},
            {"codNota": 3, "fecha": "25-11-2026"},
        ],
        "NotasVespertinas": [
            {"codNota": 5805400, "fecha": "25-11-2026", "codOrgaDos": "SECRETARIA DE HACIENDA Y CREDITO PUBLICO",
             "titulo": "Resolución que modifica las Reglas Generales de Comercio Exterior para 2026."},
        ],
    }

    def test_filters_and_links(self):
        items = dof.to_items(self.PAYLOAD, RAW)
        self.assertEqual([i["id"] for i in items], ["dof:5805300", "dof:5805400"])
        self.assertEqual(items[0]["url"], "https://www.dof.gob.mx/nota_detalle.php?codigo=5805300&fecha=25/11/2026")
        self.assertEqual(items[0]["published"], "2026-11-25")
        self.assertEqual(items[0]["agency_es"], "Secretaría de Economía (SE)")
        self.assertEqual(items[1]["doc_type_es"], "Edición vespertina")


class HtsTests(unittest.TestCase):
    CFG = RAW["sources"]["hts"]
    ROW = {"htsno": "9903.05.55", "description": "Articles the product of Mexico", "general": "The duty provided + 10%",
           "special": "The duty provided + 10%", "other": "The duty provided", "footnotes": ""}

    def test_change_detected_verbatim(self):
        new = {"9903.05.55": dict(self.ROW, general="The duty provided + 25%")}
        items, suspicious = hts.diff({"9903.05.55": self.ROW}, new, "2026-11-27", self.CFG)
        self.assertFalse(suspicious)
        self.assertEqual(len(items), 1)
        self.assertEqual(items[0]["facts"]["changes"], [{"field": "general", "old": "The duty provided + 10%", "new": "The duty provided + 25%"}])

    def test_mass_removal_is_suspicious(self):
        old = {f"9903.05.{n}": dict(self.ROW, htsno=f"9903.05.{n}") for n in range(20, 30)}
        new = {"9903.05.20": old["9903.05.20"]}
        _, suspicious = hts.diff(old, new, "2026-11-27", self.CFG)
        self.assertTrue(suspicious)

    def test_removal_forces_review(self):
        old = {"9903.05.55": self.ROW, "9903.05.56": dict(self.ROW, htsno="9903.05.56"),
               "9903.05.57": dict(self.ROW, htsno="9903.05.57")}
        new = {k: v for k, v in old.items() if k != "9903.05.57"}
        items, _ = hts.diff(old, new, "2026-11-27", self.CFG)
        self.assertTrue(items[0]["force_review"])


class ComposeTests(unittest.TestCase):
    def setUp(self):
        self.item = federal_register.to_item(FR_DOC, RAW)
        self.item["title_es"] = "Aviso de acción: aranceles de la Sección 301 a productos de México no ingresados bajo el T-MEC (partida 9903.05.94)"

    def test_bluesky_limit_and_facet(self):
        link = "https://aduana.example/i/fr-2026-16001.html"
        text, facet = compose.bluesky_text(self.item, link)
        self.assertLessEqual(len(text), 300)
        start, end = facet["index"]["byteStart"], facet["index"]["byteEnd"]
        self.assertEqual(text.encode("utf-8")[start:end].decode("utf-8"), link)

    def test_platform_limits(self):
        self.assertLessEqual(len(compose.social_text(self.item, RAW["brand"], "https://x.example", 500, with_tags=False)), 500)
        self.assertLessEqual(len(compose.telegram_html(self.item, RAW["brand"], "https://x.example", 1024)), 1024)

    def test_facts_are_verbatim(self):
        text = compose.social_text(self.item, RAW["brand"], "https://x.example", 2200)
        self.assertIn("Dec 1, 2026 / 1 dic 2026", text)
        self.assertIn("9903.05.94", text)
        self.assertIn("USTR", text)

    def test_fallback_label_when_untranslated(self):
        self.item["title_es"] = None
        self.assertIn("(título original en inglés)", compose.title_with_note(self.item, "es"))

    def test_untranslated_title_shown_once(self):
        self.assertEqual(len(compose.title_lines(self.item)), 2)
        self.item["title_es"] = None
        lines = compose.title_lines(self.item)
        self.assertEqual(len(lines), 1)
        self.assertIn("solo en inglés", lines[0][1])
        text = compose.social_text(self.item, RAW["brand"], "https://x.example", 500, with_tags=False)
        self.assertEqual(text.count("Heading 9903.05.94"), 1)


class RetranslateTests(unittest.TestCase):
    def test_review_items_get_retranslated_when_a_key_exists(self):
        from unittest import mock
        with tempfile.TemporaryDirectory() as tmp:
            s = settings(Path(tmp))
            s.raw = dict(RAW, sources={k: dict(v, enabled=False) for k, v in RAW["sources"].items()})
            s.secrets = {"GROQ_API_KEY": "test"}
            store = Store(s.data_dir)
            item = federal_register.to_item(FR_DOC, RAW)
            item.update(status="review", review_reason="translation missing", posted={})
            store.add(item)
            good = "Aviso de acción: aranceles de la Sección 301 a productos de México no ingresados bajo el T-MEC (partida 9903.05.94)"
            with mock.patch("aduana.pipeline.translate", return_value=(good, {"provider": "groq", "validated": True})):
                pipeline.ingest(s, store, log=lambda *_: None)
            self.assertEqual(store.get("fr:2026-16001")["status"], "ready")
            self.assertEqual(store.get("fr:2026-16001")["title_es"], good)


class DuplicateAndGlossaryTests(unittest.TestCase):
    def test_same_day_duplicate_title_is_skipped(self):
        from unittest import mock
        with tempfile.TemporaryDirectory() as tmp:
            s = settings(Path(tmp))
            s.raw = dict(RAW, sources={k: dict(v, enabled=(k == "dof")) for k, v in RAW["sources"].items()})
            store = Store(s.data_dir)
            payload = {"NotasMatutinas": [dict(DofTests.PAYLOAD["NotasMatutinas"][1])],
                       "NotasVespertinas": [dict(DofTests.PAYLOAD["NotasMatutinas"][1], codNota=5805999)]}
            with mock.patch("aduana.sources.dof.fetch_day", return_value=payload):
                pipeline.ingest(s, store, log=lambda *_: None)
            self.assertNotEqual(store.get("dof:5805300")["status"], "skipped")
            self.assertEqual(store.get("dof:5805999")["status"], "skipped")
            self.assertIn("dof:5805300", store.get("dof:5805999")["review_reason"])

    def test_retranslate_clears_target_title(self):
        with tempfile.TemporaryDirectory() as tmp:
            store = Store(Path(tmp))
            store.add({"id": "dof:1", "lang_original": "es", "title_en": "x", "status": "ready"})
            self.assertEqual(pipeline.retranslate(store, ["dof:1"]), ["dof:1"])
            self.assertIsNone(store.get("dof:1")["title_en"])
            self.assertEqual(store.get("dof:1")["status"], "review")

    def test_prompt_carries_glossary(self):
        from aduana.translate import _system_prompt
        self.assertIn('"país de procedencia" -> "country of shipment"', _system_prompt("es", "en"))
        self.assertIn('"USMCA" -> "T-MEC"', _system_prompt("en", "es"))


class CliTests(unittest.TestCase):
    def test_every_module_compiles_and_cli_parses(self):
        import io, contextlib
        from pathlib import Path
        root = Path(__file__).resolve().parent.parent / "aduana"
        for path in root.rglob("*.py"):  # syntax check in memory (no .pyc writes)
            compile(path.read_text(encoding="utf-8"), str(path), "exec")
        import aduana.__main__ as cli
        with contextlib.redirect_stdout(io.StringIO()), self.assertRaises(SystemExit):
            cli.main(["--help"])


class PipelineStatusTests(unittest.TestCase):
    def test_modes(self):
        item = {"id": "x"}
        self.assertEqual(pipeline._status(item, True, "hold-failures")[0], "ready")
        self.assertEqual(pipeline._status(item, False, "hold-failures")[0], "review")
        self.assertEqual(pipeline._status(item, False, "auto")[0], "ready")
        self.assertEqual(pipeline._status(item, True, "review")[0], "review")
        self.assertEqual(pipeline._status({"force_review": True}, True, "auto")[0], "review")

    def test_store_roundtrip_and_approve(self):
        with tempfile.TemporaryDirectory() as tmp:
            store = Store(Path(tmp))
            store.add({"id": "a", "status": "review", "published": "2026-11-26"})
            store.add({"id": "b", "status": "review", "published": "2026-11-25"})
            self.assertEqual(pipeline.approve(store, ["a"]), ["a"])
            store.save()
            again = Store(Path(tmp))
            self.assertEqual(again.get("a")["status"], "ready")
            self.assertEqual(again.get("b")["status"], "review")


if __name__ == "__main__":
    unittest.main()
