import base64
import gzip
import json
import logging
import os
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from bs4 import BeautifulSoup

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "sources"))

import generate_acopos_parameter_list as generator
from generate_acopos_parameter_list import (
    HELP_ROOT_PATHS, HelpClient, NcConstant, Parameter, download_help_tree, localize_parameter_images, parameter_help_paths,
    add_missing_constants, add_missing_parameters, parse_acp10par_header, parse_constants, parse_error_pages,
    parse_ncglobal_header, render_constants, render_errors, render_html, rewrite_help_parameter_links,
    sanitize_and_enrich,
)
from offline_bundle import build_archive, render_offline_reference


@unittest.skipUnless(os.name == "nt" and shutil.which("powershell"), "Windows PowerShell is required")
class LauncherTests(unittest.TestCase):
    def test_shortcut_target_follows_default_and_explicit_output(self):
        project = Path(__file__).resolve().parents[1]
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            shutil.copy2(project / "run_acopos_parameter_list.ps1", root)
            (root / "sources").mkdir()
            (root / "sources" / "generate_acopos_parameter_list.py").write_text(
                "import argparse\nparser = argparse.ArgumentParser()\n"
                "parser.add_argument('-o', '--output')\nparser.parse_args()\n", encoding="utf-8"
            )
            subprocess.run([sys.executable, "-m", "venv", "--without-pip", str(root / ".venv")], check=True)
            cases = [
                ([], "build/acopos_reference.html"),
                (["--output=custom.html"], "custom.html"),
                (["-ocustom.html"], "custom.html"),
            ]
            for arguments, expected in cases:
                with self.subTest(arguments=arguments):
                    result = subprocess.run(
                        ["powershell", "-NoProfile", "-File", str(root / "run_acopos_parameter_list.ps1"), *arguments],
                        capture_output=True, text=True, check=True,
                    )
                    self.assertIn(str(root / Path(expected)), result.stdout)
                    self.assertIn("Shortcut not created", result.stdout)
                    log = (root / "build" / "run_acopos_parameter_list.log").read_text(encoding="utf-8-sig")
                    self.assertIn("WARNING: Shortcut not created", log)

    def test_launcher_logs_startup_errors(self):
        project = Path(__file__).resolve().parents[1]
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            shutil.copy2(project / "run_acopos_parameter_list.ps1", root)
            result = subprocess.run(
                ["powershell", "-NoProfile", "-File", str(root / "run_acopos_parameter_list.ps1")],
                capture_output=True, text=True,
            )
            self.assertNotEqual(result.returncode, 0)
            log = (root / "build" / "run_acopos_parameter_list.log").read_text(encoding="utf-8-sig")
            self.assertIn("ERROR: Python script not found:", log)


class BundleTests(unittest.TestCase):
    def test_undocumented_parameters_link_to_matching_drive_help(self):
        parameters = [
            Parameter(1, "TEST", "Test", "UINT", "not documented", ""),
            Parameter(2, "TEST_LONG", "Long", "UINT", "not documented", ""),
            Parameter(3, "OTHER", "Other", "UINT", "RD", ""),
        ]
        with tempfile.TemporaryDirectory() as temp:
            help_dir = Path(temp)
            drive_dir = help_dir / "ncsoftware" / "acp10_drivefunctions"
            drive_dir.mkdir(parents=True)
            (drive_dir / "first.html").write_text(
                '<h1>Test &amp; details</h1><p>TEST TEST TEST_LONGER OTHER</p>'
                '<script>TEST_LONG</script><p title="TEST_LONG">text</p>', encoding="utf-8"
            )
            (drive_dir / "second.html").write_text("<h1>Another page</h1><p>TEST</p>", encoding="utf-8")
            generator.add_drive_help_links(parameters, help_dir, "DE")
            row = BeautifulSoup(render_html(parameters, "DE", "6"), "lxml").select_one("#param-1")
            links = row.select("a")
            self.assertEqual(len(links), 2)
            self.assertEqual(links[0]["href"], "acopos_help/ncsoftware/acp10_drivefunctions/first.html")
            self.assertIn("Test & details", links[0].get_text())
            self.assertEqual(parameters[0].access, "not documented")
            self.assertNotIn("Antriebshilfe", parameters[1].fields)
            self.assertNotIn("Antriebshilfe", parameters[2].fields)
            generator.add_drive_help_links(parameters, help_dir, "DE")
            self.assertEqual(len(BeautifulSoup(parameters[0].fields["Antriebshilfe"], "lxml").select("a")), 2)

    def test_acp10par_header_additions_use_comment_description_and_read_only_access(self):
        source = """
#define ACP10PAR_EXISTING 10 /* (REAL) Existing parameter */
#define ACP10PAR_NEW 20 /* (UDINT) Status: Ready & running */
#define ACP10PAR_COMPLEX 30 /* (INPUT_A, INPUT_B) Combined input */
"""
        parsed = parse_acp10par_header(source, "EN")
        existing = Parameter(10, "EXISTING", "Existing", "REAL", "RW", "existing.htm")
        parameters = add_missing_parameters([existing], parsed)

        self.assertEqual([(parameter.id, parameter.define) for parameter in parameters],
                         [(10, "EXISTING"), (20, "NEW"), (30, "COMPLEX")])
        added = parameters[1]
        self.assertEqual((added.datatype, added.access, added.title),
                         ("UDINT", "not documented", "Status: Ready & running"))
        self.assertIn("<p>Status: Ready &amp; running</p>", added.description_html)
        self.assertEqual(parameters[2].datatype, "")
        self.assertEqual(parameters[2].description_html, "<p>Combined input</p>")
        row = BeautifulSoup(render_html([added], "EN", "6"), "lxml").select_one("#param-20")
        self.assertEqual(row["data-access"], "not documented")
        self.assertIn("Status: Ready &amp; running", str(row))
        with self.assertLogs(generator.LOG, level="WARNING"):
            self.assertEqual(len(add_missing_parameters(
                [existing], [Parameter(10, "OTHER", "Other", "UINT", "RD", "")]
            )), 1)

    def test_bilingual_generator_fatal_failure_preserves_existing_output(self):
        with tempfile.TemporaryDirectory() as temp:
            output = Path(temp) / "reference.html"
            output.write_text("previous output", encoding="utf-8")
            with patch.object(generator, "generate_language", side_effect=[({}, [], False), RuntimeError("DE failed")]), \
                 patch.object(generator, "IdleDotHandler", return_value=logging.NullHandler()), \
                 patch("sys.argv", ["generator", "--output", str(output)]):
                self.assertEqual(generator.main(), 1)
            self.assertEqual(output.read_text(encoding="utf-8"), "previous output")

    def test_bilingual_generator_reports_incomplete_either_language(self):
        with tempfile.TemporaryDirectory() as temp:
            output = Path(temp) / "reference.html"
            with patch.object(generator, "generate_language", side_effect=[
                ({"test.html": b"same"}, [], False),
                ({"test.html": b"same"}, ["missing"], True),
            ]), patch.object(generator, "IdleDotHandler", return_value=logging.NullHandler()), \
                 patch("sys.argv", ["generator", "--output", str(output)]):
                self.assertEqual(generator.main(), 2)
            soup = BeautifulSoup(output.read_text(encoding="utf-8"), "lxml")
            archive = json.loads(soup.select_one("#archive").string)
            self.assertEqual(archive["files"]["en/test.html"]["hash"], archive["files"]["de/test.html"]["hash"])
            self.assertIn("DE: missing", soup.select_one("#warnings-dialog").get_text())

    def test_constants_are_not_expanded_in_parameter_text_but_values_remain_searchable(self):
        constants = {"ncSWITCH_ON": NcConstant("ncSWITCH_ON", "UINT", "0x0102", 258, "Switch on")}
        content = sanitize_and_enrich("<p>Use ncSWITCH_ON.</p>", constants, {})
        self.assertEqual(BeautifulSoup(content, "lxml").get_text(" ", strip=True), "Use ncSWITCH_ON.")
        self.assertNotIn("nc-const-value", content)
        parameter = Parameter(1, "TEST", "Test", "UINT", "", "test.htm", fields={"Value": content})
        row = BeautifulSoup(render_html([parameter], "EN", "6", constants), "lxml").select_one("#param-1")
        self.assertIn("0x0102", row["data-search"])
        self.assertIn("258", row["data-search"])
        self.assertNotIn("258", row.select_one(".details").get_text())

    def test_error_details_are_inline_sanitized_and_linked(self):
        first = (
            '<h1>-1 [1]: First error</h1><table><tr><td>Severity:</td><td>Error</td></tr>'
            '<tr><td>Alarm:</td><td><a href="alarm.htm">PARAMETER</a></td></tr></table>'
            '<div><h2>Description</h2><p>First <b>detail</b></p></div>'
            '<div><h2>Reaction</h2><p>Stop.</p></div>'
            '<div><h2>Cause and remedy</h2><p>See <a href="2.htm">2</a>. '
            '<a href="../../acp10_drivefunctions/test.html">Drive</a>'
            '<img src="../../../assets/test.png" onerror="evil()">'
            '<a href="javascript:evil()">bad</a><script>evil()</script></p></div>'
        )
        second = '<h1>-2 [2]: Second error</h1><div><h2>Description</h2><p>Second detail</p></div>'
        with tempfile.TemporaryDirectory() as temp:
            help_dir = Path(temp) / "acopos_help"
            error_dir = help_dir / "ncsoftware" / "acp10_errortext" / "html"
            error_dir.mkdir(parents=True)
            (error_dir / "1.htm").write_text(first, encoding="utf-8")
            (error_dir / "2.htm").write_text(second, encoding="utf-8")
            errors = parse_error_pages(help_dir)
            output = Path(temp) / "acopos_errors.html"
            soup = BeautifulSoup(render_errors(errors, "EN", "6", help_dir, output), "lxml")
            details = soup.select_one("#error-0 .details")
            self.assertEqual([heading.get_text() for heading in details.select("h2")],
                             ["Description", "Reaction", "Cause and remedy"])
            self.assertIn("First detail", details.get_text(" ", strip=True))
            self.assertIn("Stop.", details.get_text(" ", strip=True))
            self.assertEqual(details.find("a", string="2")["href"], "#error-1")
            self.assertEqual(details.find("a", string="PARAMETER")["href"],
                             "acopos_help/ncsoftware/acp10_errortext/html/alarm.htm")
            self.assertEqual(details.find("a", string="Drive")["href"],
                             "acopos_help/ncsoftware/acp10_drivefunctions/test.html")
            self.assertEqual(details.img["src"], "acopos_help/assets/test.png")
            self.assertFalse(details.img.has_attr("onerror"))
            self.assertFalse(details.find("a", string="bad").has_attr("href"))
            self.assertIsNone(details.script)
            self.assertNotIn("Open full description", soup.get_text())
            self.assertIn("stop.", soup.select_one("#error-0")["data-description"])

    def test_generator_bundles_direct_help_and_keeps_failed_links_online(self):
        destination = "ncsoftware/acp10sdc/controller.html"
        missing = "ncsoftware/acp10sdc/missing.html"
        overview = ('<table class="nolines_tab"><tr><td>'
                    '<a href="#/en/6/ncsoftware/acp10_parameter/html/test.htm">1 - UINT - TEST: Test</a>'
                    '</td></tr></table>')
        detail = (f'<table><tr><td>Note:</td><td><a href="#/en/6/{destination}">Controller</a>'
                  f'<a href="#/en/6/{missing}">Missing</a></td></tr></table>')

        class Client:
            workers = 1

            def __init__(self, *args):
                pass

            def get(self, path):
                if path == "libraries/ncglobal/dataconst/ncconstants.html":
                    return "<table></table>"
                if path == "ncsoftware/acp10_parameter/acp10_parameter_nach_nummern.htm":
                    return overview
                if path == "ncsoftware/acp10_parameter/html/test.htm":
                    return detail
                if path == missing:
                    raise RuntimeError("unavailable")
                return "<html><body>Help</body></html>"

        with tempfile.TemporaryDirectory() as temp:
            output = Path(temp) / "reference.html"
            with patch.object(generator, "HelpClient", Client), \
                 patch.object(generator, "IdleDotHandler", return_value=logging.NullHandler()), \
                 patch("sys.argv", ["generator", "--output", str(output), "--delay", "0"]):
                self.assertEqual(generator.main(), 0)
            soup = BeautifulSoup(output.read_text(encoding="utf-8"), "lxml")
            archive = json.loads(soup.select_one("#archive").string)
            for language in ("en", "de"):
                self.assertIn(language + "/acopos_help/" + destination, archive["files"])
                self.assertNotIn(language + "/acopos_help/" + missing, archive["files"])
            self.assertEqual(
                archive["files"]["en/acopos_help/" + destination]["hash"],
                archive["files"]["de/acopos_help/" + destination]["hash"],
            )
            entry = archive["files"]["en/acopos_parameters.html"]
            document = gzip.decompress(base64.b64decode(archive["data"][entry["hash"]]))
            links = BeautifulSoup(document, "lxml").select("#param-1 a")
            self.assertEqual(links[0]["href"], "acopos_help/" + destination)
            self.assertEqual(links[1]["href"], "https://help.br-automation.com/#/en/6/" + missing)
            self.assertIn("Help page could not be loaded: " + missing, soup.select_one("#warnings-dialog").get_text())

            previous_directory = Path.cwd()
            try:
                os.chdir(temp)
                with patch.object(generator, "HelpClient", Client), \
                     patch.object(generator, "IdleDotHandler", return_value=logging.NullHandler()), \
                     patch("sys.argv", ["generator", "--delay", "0"]):
                    self.assertEqual(generator.main(), 0)
                self.assertTrue((Path(temp) / "build" / "acopos_reference.html").is_file())
                custom_output = Path(temp) / "custom.html"
                with patch.object(generator, "HelpClient", Client), \
                     patch.object(generator, "IdleDotHandler", return_value=logging.NullHandler()), \
                     patch("sys.argv", ["generator", "-o", str(custom_output), "--delay", "0"]):
                    self.assertEqual(generator.main(), 0)
                self.assertTrue(custom_output.is_file())
                with patch("sys.argv", ["generator", "--lang", "DE"]):
                    self.assertEqual(generator.main(), 1)
            finally:
                os.chdir(previous_directory)

    def test_parameter_help_paths_and_downloaded_link_rewriting(self):
        destination = "ncsoftware/acp10sdc/controller.html"
        missing = "ncsoftware/acp10sdc/missing.html"
        fragment = (
            f'<a href="#/en/6/{destination}#details">Controller</a>'
            f'<a href="#/en/6/{missing}">Missing</a>'
            '<a href="#/en/6/ncsoftware/acp10_parameter/html/cmd.htm">Parameter</a>'
            '<a href="https://example.test/#/en/6/ncsoftware/acp10/external.html">External</a>'
        )
        parameter = Parameter(1, "TEST", "Test", "UINT", "", "test.htm", description_html=fragment)
        paths = parameter_help_paths([parameter], {"cmd.htm": 334})
        self.assertEqual(paths, {destination, missing})
        result = sanitize_and_enrich(fragment, {}, {"cmd.htm": 334}, Path("acopos_help"),
                                     Path("acopos_parameters.html"), {destination})
        links = BeautifulSoup(result, "lxml").select("a")
        self.assertEqual(links[0]["href"], f"acopos_help/{destination}#details")
        self.assertEqual(links[1]["href"], f"https://help.br-automation.com/#/en/6/{missing}")
        self.assertEqual(links[2]["href"], "#param-334")

    def test_acp10_manual_links_stay_online_in_parameters_and_help(self):
        manual = "ncsoftware/acp10/ncaxis_controller.html"
        index = "motion/reference_manual/acp10_index.html"
        local = "ncsoftware/acp10sdc/controller.html"
        for lang in ("en", "de"):
            with self.subTest(lang=lang), tempfile.TemporaryDirectory() as temp:
                fragment = (
                    f'<a href="#/{lang}/6/{manual}#details">Manual</a>'
                    f'<a href="#/{lang}/6/{index}">Index</a>'
                    f'<a href="#/{lang}/6/{local}">Local</a>'
                    f'<a href="#/{lang}/6/ncsoftware/acp10_parameter/html/test.htm">Parameter</a>'
                    f'<a href="https://help.br-automation.com/{lang}/6/{index}">Direct index</a>'
                )
                parameter = Parameter(1, "TEST", "Test", "UINT", "", "test.htm", description_html=fragment)
                self.assertEqual(parameter_help_paths([parameter], {"test.htm": 1}), {local})
                links = BeautifulSoup(
                    sanitize_and_enrich(fragment, {}, {"test.htm": 1}, Path("acopos_help"),
                                        Path("acopos_parameters.html"), {manual, index, local}),
                    "lxml",
                ).select("a")
                self.assertEqual(links[0]["href"], f"https://help.br-automation.com/#/{lang}/6/{manual}#details")
                self.assertEqual(links[1]["href"], f"https://help.br-automation.com/#/{lang}/6/{index}")
                self.assertEqual(links[2]["href"], "acopos_help/" + local)
                self.assertEqual(links[3]["href"], "#param-1")
                self.assertEqual(links[4]["href"], f"https://help.br-automation.com/{lang}/6/{index}")

                class Client:
                    workers = 1

                    def __init__(self):
                        self.paths = []

                    def get(self, path):
                        self.paths.append(path)
                        return fragment if path == HELP_ROOT_PATHS[0] else "<html></html>"

                client = Client()
                root = download_help_tree(client, Path(temp) / "help", [], {manual, index})
                self.assertNotIn(manual, client.paths)
                self.assertNotIn(index, client.paths)
                self.assertIn(local, client.paths)
                help_links = BeautifulSoup((root / HELP_ROOT_PATHS[0]).read_text(encoding="utf-8"), "lxml").select("a")
                self.assertEqual(help_links[0]["href"], f"https://help.br-automation.com/#/{lang}/6/{manual}#details")
                self.assertEqual(help_links[1]["href"], f"https://help.br-automation.com/#/{lang}/6/{index}")
                self.assertTrue(help_links[2]["href"].endswith("acp10sdc/controller.html"))
                self.assertEqual(help_links[4]["href"], f"https://help.br-automation.com/{lang}/6/{index}")

    def test_direct_help_targets_are_embedded_without_recursive_traversal(self):
        first = "ncsoftware/acp10sdc/first.html"
        second = "ncsoftware/acp10sdc/second.html"
        outside = "ncsoftware/acp10sdc/outside.html"
        further = "ncsoftware/acp10sdc/further.html"
        missing = "ncsoftware/acp10sdc/missing.html"

        class Client(HelpClient):
            workers = 1

            def __init__(self):
                self.paths = []

            def get(self, path):
                self.paths.append(path)
                if path == first:
                    return (f'<a href="#/en/6/{second}">Local</a>'
                            f'<a href="#/en/6/{outside}#details">Direct</a>'
                            f'<a href="#/en/6/{missing}">Missing</a>'
                            '<a href="https://example.test/#/en/6/not-ours.html">Other site</a>'
                            '<a href="#/en/6/ncsoftware/acp10_parameter/html/test.htm">Parameter</a>')
                if path == outside:
                    return f'<a href="#/en/6/{further}">Further</a>'
                if path == missing:
                    raise RuntimeError("unavailable")
                return '<html><body></body></html>'

        with tempfile.TemporaryDirectory() as temp:
            client = Client()
            issues = []
            root = download_help_tree(client, Path(temp) / "help", issues, {first, second})
            self.assertIn(outside, client.paths)
            self.assertNotIn(further, client.paths)
            self.assertNotIn("not-ours.html", client.paths)
            self.assertNotIn("ncsoftware/acp10_parameter/html/test.htm", client.paths)
            links = BeautifulSoup((root / first).read_text(encoding="utf-8"), "lxml").select("a")
            self.assertEqual(links[0]["href"], "second.html")
            self.assertEqual(links[1]["href"], "outside.html#details")
            self.assertEqual(links[2]["href"], f"https://help.br-automation.com/#/en/6/{missing}")
            self.assertTrue(any(missing in issue for issue in issues))
            outside_link = BeautifulSoup((root / outside).read_text(encoding="utf-8"), "lxml").select_one("a")
            self.assertEqual(outside_link["href"], f"https://help.br-automation.com/#/en/6/{further}")

    def test_constants_include_both_bases_and_preserve_unrecognized_values(self):
        source = (
            '<table><tr><td>ncHEX</td><td>UINT</td><td>0X0102</td><td>A &amp; B</td></tr>'
            '<tr><td>ncNEG</td><td>DINT</td><td>-1</td><td>Negative</td></tr>'
            '<tr><td>ncDEC</td><td>USINT</td><td>10</td><td>Decimal</td></tr>'
            '<tr><td>ncOTHER</td><td>UINT</td><td>?</td><td>Unknown</td></tr></table>'
        )
        with self.assertLogs("acopos", level="WARNING") as logs:
            constants = parse_constants(source)
        self.assertIn("ncOTHER", logs.output[0])
        soup = BeautifulSoup(render_constants(constants, "EN", "6"), "lxml")
        rows = {row.select_one("td").get_text(): [cell.get_text() for cell in row.select("td")]
                for row in soup.select("tr.constant")}
        self.assertEqual(rows["ncHEX"], ["ncHEX", "UINT", "258", "0X0102", "A & B"])
        self.assertEqual(rows["ncDEC"][2:4], ["10", "0xA"])
        self.assertEqual(rows["ncNEG"][2:4], ["-1", "-0x1"])
        self.assertEqual(rows["ncOTHER"][2:4], ["—", "—"])
        self.assertIn("Source value: ?", rows["ncOTHER"][4])
        self.assertEqual(soup.select_one("tr.constant[data-search*='a & b'] td").get_text(), "ncHEX")

    def test_ncglobal_header_supplements_only_missing_nc_constants(self):
        source = """
#define OTHER_CONSTANT 42U
#define ncHEADER_VALUE 258U
#define ncMAINPROG (-1)
#define ncFUNCTION(x) (x)
"""
        parsed = parse_ncglobal_header(source)
        self.assertEqual(set(parsed), {"ncHEADER_VALUE", "ncMAINPROG"})
        self.assertEqual(parsed["ncHEADER_VALUE"].decimal, 258)
        self.assertEqual(parsed["ncMAINPROG"].decimal, -1)
        self.assertEqual(parsed["ncHEADER_VALUE"].description, "")

        documented = NcConstant("ncHEADER_VALUE", "UINT", "0x0102", 258, "Documented")
        constants = add_missing_constants({"ncHEADER_VALUE": documented}, parsed)
        self.assertEqual(constants["ncHEADER_VALUE"].description, "Documented")
        self.assertEqual(constants["ncMAINPROG"].description, "")
        rows = {
            row.select_one("td").get_text(): [cell.get_text() for cell in row.select("td")]
            for row in BeautifulSoup(render_constants(constants, "EN", "6"), "lxml").select("tr.constant")
        }
        self.assertEqual(rows["ncMAINPROG"], ["ncMAINPROG", "", "-1", "-0x1", ""])

    def test_constants_button_position_and_localization(self):
        for lang, expected in (("EN", "NC constants"), ("DE", "NC-Konstanten")):
            soup = BeautifulSoup(render_offline_reference({}, lang), "lxml")
            buttons = soup.select("nav button[data-page]")
            self.assertEqual([button["data-page"] for button in buttons][1:4], [
                "acopos_errors.html", "nc_constants.html",
                "acopos_help/ncsoftware/acp10_drivefunctions/acopos_index.html",
            ])
            self.assertEqual(buttons[2].get_text(), expected)

    def test_round_trip_and_deduplicate_content_without_losing_mime_types(self):
        source = {"a.html": b"same", "b.txt": b"same", "image.png": b"\x89PNG\x00"}
        archive = build_archive(source)
        self.assertEqual(len(archive["data"]), 2)
        for path, content in source.items():
            entry = archive["files"][path]
            self.assertEqual(gzip.decompress(base64.b64decode(archive["data"][entry["hash"]])), content)
        self.assertEqual(archive["files"]["a.html"]["mime"], "text/html")
        self.assertEqual(archive["files"]["b.txt"]["mime"], "text/plain")

    def test_warnings_are_in_a_dialog_with_a_deduplicated_count(self):
        source = render_offline_reference({}, "EN", ["missing <resource>", "missing <resource>", "other"])
        soup = BeautifulSoup(source, "lxml")
        button = soup.select_one("nav #warnings-button")
        dialog = soup.select_one("dialog#warnings-dialog")
        self.assertEqual(button["aria-label"], "Incomplete content: 2")
        self.assertEqual(dialog.select_one("h2").get_text(), "Incomplete content: 2")
        self.assertEqual([item.get_text() for item in dialog.select("li")], ["missing <resource>", "other"])
        self.assertIn("missing &lt;resource&gt;", source)
        self.assertIsNotNone(button.select_one("svg"))
        self.assertEqual(dialog.select_one("form")["method"], "dialog")

    def test_no_warning_icon_when_content_is_complete(self):
        soup = BeautifulSoup(render_offline_reference({}, "DE"), "lxml")
        self.assertIsNone(soup.select_one("#warnings-button"))
        self.assertIsNone(soup.select_one("#warnings-dialog"))

    def test_warning_dialog_is_localized(self):
        soup = BeautifulSoup(render_offline_reference({}, "DE", ["Fehler"]), "lxml")
        self.assertEqual(soup.select_one("#warnings-button")["aria-label"], "Unvollständige Inhalte: 1")
        self.assertEqual(soup.select_one("#warnings-dialog button").get_text(), "Schließen")

    def test_downloads_nested_css_assets(self):
        class Client:
            workers = 1

            def __init__(self):
                self.paths = []

            def get(self, path):
                self.paths.append(path)
                if path == HELP_ROOT_PATHS[0]:
                    return ('<html><head><link href="/content/style.css"></head><body>'
                            '<a href="../../acp10_errortext/index.htm#anchor">Error</a>'
                            '<a href="#/en/6/ncsoftware/acp10_drivefunctions/detail.html">A</a>'
                            '<a href="#/en/6/ncsoftware/acp10_drivefunctions/detail.html">B</a></body></html>')
                return '<html><body><p id="anchor">Error</p></body></html>'

            def get_asset(self, url):
                values = {
                    "https://help.br-automation.com/content/style.css": b'@import "nested.css";',
                    "https://help.br-automation.com/content/nested.css": b'p { background: url("image.png"); }',
                    "https://help.br-automation.com/content/image.png": b"image",
                }
                return values[url]

        with tempfile.TemporaryDirectory() as temp:
            issues = []
            client = Client()
            root = download_help_tree(client, Path(temp) / "help", issues)
            self.assertEqual((root / "assets" / "content" / "image.png").read_bytes(), b"image")
            page = (root / HELP_ROOT_PATHS[0]).read_text(encoding="utf-8")
            self.assertIn('href="../acp10_errortext/index.htm#anchor"', page)
            self.assertEqual(client.paths.count("ncsoftware/acp10_drivefunctions/detail.html"), 1)
            self.assertEqual(issues, [])

    def test_courier_prime_fonts_are_bundled_from_sources(self):
        font_urls = {
            "CourierPrime-Regular.ttf": (
                "https://bronlinehelpstorage.blob.core.windows.net/content/de/6/"
                "help/fonts/CourierPrime/CourierPrime-Regular.ttf"
            ),
            "CourierPrime-Bold.ttf": (
                "https://bronlinehelpstorage.blob.core.windows.net/content/de/6/"
                "help/fonts/CourierPrime/CourierPrime-Bold.ttf"
            ),
            "CourierPrime-BoldItalic.ttf": (
                "https://bronlinehelpstorage.blob.core.windows.net/content/de/6/"
                "help/fonts/CourierPrime/CourierPrime-BoldItalic.ttf"
            ),
        }

        class Client:
            workers = 1

            def get(self, path):
                return '<html><head><link href="/content/fonts.css"></head><body></body></html>'

            def get_asset(self, url):
                if url != "https://help.br-automation.com/content/fonts.css":
                    raise AssertionError(f"Unexpected remote asset request: {url}")
                declarations = "\n".join(f'src: url("{font_url}");' for font_url in font_urls.values())
                return declarations.encode("utf-8")

        with tempfile.TemporaryDirectory() as temp:
            issues = []
            root = download_help_tree(Client(), Path(temp) / "help", issues)
            css = (root / "assets" / "content" / "fonts.css").read_text(encoding="utf-8")
            source_fonts = Path(generator.__file__).with_name("fonts")

            for filename in font_urls:
                with self.subTest(font=filename):
                    self.assertEqual(
                        (root / "assets" / "fonts" / filename).read_bytes(),
                        (source_fonts / filename).read_bytes(),
                    )
                    self.assertIn(f'/assets/fonts/{filename}', css)
                    self.assertNotIn(font_urls[filename], css)
            self.assertTrue((root / "assets" / "fonts" / "OFL.txt").is_file())
            self.assertEqual(issues, [])

    def test_missing_notice_info_svgs_are_ignored(self):
        notice_svg = (
            "https://bronlinehelpstorage.blob.core.windows.net/content/de/6/help/"
            "images/notice-symbol-info-alert.svg"
        )

        class Client:
            workers = 1

            def get(self, path):
                return (
                    '<html><head><link href="/content/notice.css"></head><body>'
                    f'<img src="{notice_svg}"></body></html>'
                )

            def get_asset(self, url):
                if url != "https://help.br-automation.com/content/notice.css":
                    raise AssertionError(f"Unexpected remote asset request: {url}")
                return f'.notice {{ background-image: url("{notice_svg}"); }}'.encode("utf-8")

        with tempfile.TemporaryDirectory() as temp:
            issues = []
            root = download_help_tree(Client(), Path(temp) / "help", issues)
            css = (root / "assets" / "content" / "notice.css").read_text(encoding="utf-8")
            page = (root / HELP_ROOT_PATHS[0]).read_text(encoding="utf-8")

            self.assertIn('url("data:,")', css)
            self.assertIn('src="data:,"', page)
            self.assertEqual(issues, [])

    def test_parameter_images_are_embedded_and_failures_are_reported(self):
        class Client:
            def get_asset(self, url):
                if url.endswith("missing.png"):
                    raise RuntimeError("unavailable")
                return b"image"

        files = {}
        issues = []
        html = localize_parameter_images(
            '<img src="https://example.test/ok.png"><img src="https://example.test/ok.png">'
            '<img src="https://example.test/missing.png">',
            Client(), files, issues,
        )
        self.assertEqual(len(files), 1)
        self.assertEqual(html.count("acopos_help/assets/parameter_images/"), 2)
        self.assertNotIn("https://example.test", html)
        self.assertEqual(len(issues), 1)

    def test_missing_help_assets_are_reported(self):
        class Client:
            workers = 1

            def get(self, path):
                return '<html><body><img src="/missing.png"></body></html>'

            def get_asset(self, url):
                raise RuntimeError("unavailable")

        with tempfile.TemporaryDirectory() as temp:
            issues = []
            download_help_tree(Client(), Path(temp) / "help", issues)
            self.assertTrue(any("https://help.br-automation.com/missing.png" in issue for issue in issues))

    def test_help_parameter_links_open_list_or_search_if_not_included(self):
        path = "acopos_help/ncsoftware/acp10_drivefunctions/page.html"
        files = {
            path: (
                b'<a href="https://help.br-automation.com/#/en/6/ncsoftware/acp10_parameter/html/'
                b'cmd_phasing.htm" target="_blank">CMD_PHASING</a>'
                b'<a href="https://help.br-automation.com/#/de/6/ncsoftware/acp10_parameter/html/'
                b'aut_event_id.htm">AUT_EVENT_ID</a>'
                b'<a href="https://example.test/#/en/6/ncsoftware/acp10_parameter/html/'
                b'cmd_phasing.htm">External</a>'
            ),
            "acopos_errors.html": (
                b'<a href="https://help.br-automation.com/#/en/6/ncsoftware/acp10_parameter/html/'
                b'cmd_phasing.htm">Error parameter</a>'
                b'<a href="https://help.br-automation.com/#/en/6/ncsoftware/acp10_parameter/html/'
                b'aut_event_id.htm">Missing parameter</a>'
            ),
        }
        issues = []
        rewrite_help_parameter_links(files, {"cmd_phasing.htm": 334}, issues)
        links = BeautifulSoup(files[path], "lxml").select("a")
        self.assertEqual(links[0]["href"], "../../../acopos_parameters.html#param-334")
        self.assertFalse(links[0].has_attr("target"))
        self.assertEqual(links[1]["href"], "../../../acopos_parameters.html#q=aut_event_id")
        self.assertTrue(links[2]["href"].startswith("https://example.test/"))
        error_links = BeautifulSoup(files["acopos_errors.html"], "lxml").select("a")
        self.assertEqual(error_links[0]["href"], "acopos_parameters.html#param-334")
        self.assertEqual(error_links[1]["href"], "acopos_parameters.html#q=aut_event_id")
        self.assertEqual(len(issues), 1)


if __name__ == "__main__":
    unittest.main()
