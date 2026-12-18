import importlib.util
import sys
import tempfile
import unittest
from pathlib import Path
from urllib.parse import quote

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "sources"))

from generate_acopos_parameter_list import (
    HELP_ROOT_PATHS, ErrorEntry, NcConstant, Parameter, download_help_tree, parse_error_pages,
    render_constants, render_errors, render_html,
    rewrite_help_parameter_links, sanitize_and_enrich,
)
from offline_bundle import render_offline_reference

if importlib.util.find_spec("playwright") is not None:
    from playwright.sync_api import sync_playwright
else:
    sync_playwright = None


@unittest.skipIf(sync_playwright is None, "Playwright is not installed")
class ParameterPreviewTests(unittest.TestCase):
    def test_parameter_access_filters(self):
        browsers = [
            path for path in (
                Path(r"C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe"),
                Path(r"C:\Program Files\Google\Chrome\Application\chrome.exe"),
            ) if path.is_file()
        ]
        if not browsers:
            self.skipTest("Edge or Chrome is not installed")
        access_values = ["RD", "WR", "RD WR", "WR / RD", "RW", "", "RD_EXTRA", "not documented"]
        parameters = [
            Parameter(index, f"PARAM_{index}", "Test", "UINT" if index != 4 else "INT", access, "")
            for index, access in enumerate(access_values, 1)
        ]
        with tempfile.TemporaryDirectory() as temp, sync_playwright() as playwright:
            for language in ("en", "de"):
                output = Path(temp) / f"parameters-{language}.html"
                output.write_text(render_html(parameters, language, "6"), encoding="utf-8")
                for executable in browsers:
                    with self.subTest(language=language, browser=executable.name):
                        browser = playwright.chromium.launch(executable_path=str(executable), headless=True)
                        try:
                            page = browser.new_page(offline=True)
                            page.goto(output.as_uri())
                            for selection, expected in (("RW", [3, 4, 5]), ("RD", [1]), ("WR", [2]),
                                                        ("", [1, 2, 3, 4, 5, 6, 7, 8]),
                                                        ("not documented", [8])):
                                page.locator("#access").select_option(selection)
                                self.assertEqual(page.locator(".param:not(.hidden)").evaluate_all(
                                    "(rows) => rows.map(row => Number(row.dataset.id))"), expected)
                                self.assertEqual(page.locator("#count").inner_text(),
                                                 f"{len(expected)} / {len(parameters)}")
                            self.assertEqual(page.locator("#access option").all_text_contents(),
                                             ["Alle Zugriffsarten" if language == "de" else "All access",
                                              "RD only", "WR only", "RW", "not documented"])
                            page.locator("#access").select_option("RW")
                            page.locator("#type").select_option("INT")
                            self.assertEqual(page.locator(".param:not(.hidden)").count(), 1)
                            self.assertEqual(page.locator(".param:not(.hidden)").get_attribute("data-id"), "4")
                        finally:
                            browser.close()

    def test_bilingual_switch_and_original_context_menu(self):
        browsers = [
            path for path in (
                Path(r"C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe"),
                Path(r"C:\Program Files\Google\Chrome\Application\chrome.exe"),
            ) if path.is_file()
        ]
        if not browsers:
            self.skipTest("Edge or Chrome is not installed")
        help_root = "acopos_help/ncsoftware/acp10_drivefunctions/acopos_index.html"
        files = {}
        for language in ("en", "de"):
            parameter = Parameter(334, "CMD_PHASING", "Alpha", "UINT", "RW",
                                  f"ncsoftware/acp10_parameter/html/{language}_parameter.htm")
            errors = [
                ErrorEntry("-10", "10", "First", "Error", "", source_path="ncsoftware/acp10_errortext/html/10.htm"),
                ErrorEntry("-20", "20", "Second", "Error", "", source_path="ncsoftware/acp10_errortext/html/20.htm"),
            ]
            if language == "de":
                errors = errors[1:]
            localized = {
                "acopos_parameters.html": render_html([parameter], language, "6").encode(),
                "acopos_errors.html": render_errors(errors, language, "6").encode(),
                "nc_constants.html": render_constants({}, language, "6").encode(),
                help_root: f"<h1>{language} help</h1>".encode(),
            }
            if language == "en":
                localized["acopos_help/ncsoftware/acp10_drivefunctions/only-en.html"] = b'<h1 id="section">Only EN</h1>'
            files.update({language + "/" + path: content for path, content in localized.items()})

        with tempfile.TemporaryDirectory() as temp, sync_playwright() as playwright:
            output = Path(temp) / "reference.html"
            output.write_text(render_offline_reference(
                files, issues=["EN: Help page could not be loaded: example.html"], version="7"
            ), encoding="utf-8")
            for executable in browsers:
                with self.subTest(browser=executable.name):
                    browser = playwright.chromium.launch(executable_path=str(executable), headless=True)
                    context = browser.new_context(locale="en-US", offline=True)
                    page = context.new_page()
                    try:
                        page.goto(output.as_uri())
                        frame = page.frame_locator("#viewer")
                        frame.locator("#param-334").wait_for()
                        page.evaluate("""() => {
                          window.copiedURL = null;
                          Object.defineProperty(navigator, 'clipboard', { configurable: true, value: {
                            writeText: async value => { window.copiedURL = value; }
                          }});
                          window.open = (url, target, features) => { window.openedURL = [url, target, features]; };
                        }""")
                        frame.locator("#search").fill("Alpha")
                        frame.locator("#access").select_option("RW")
                        frame.locator("h1").click(button="right")
                        page.locator("#copy-original").click()
                        self.assertEqual(page.evaluate("window.copiedURL"),
                            "https://help.br-automation.com/#/en/7/ncsoftware/acp10_parameter/acp10_parameter_nach_nummern.htm")
                        frame.locator("#param-334 summary").click()
                        frame.locator("#param-334 summary").click(button="right")
                        page.locator("#copy-original").click()
                        self.assertEqual(page.evaluate("window.copiedURL"),
                            "https://help.br-automation.com/#/en/7/ncsoftware/acp10_parameter/html/en_parameter.htm")

                        page.locator("#language").click()
                        page.locator('html[lang="de"]').wait_for()
                        frame.locator('html[lang="de"] #param-334').wait_for()
                        self.assertIn("Hilfeseite konnte nicht geladen werden", page.locator("#warnings-dialog li").text_content())
                        self.assertEqual(frame.locator("#search").input_value(), "Alpha")
                        self.assertEqual(frame.locator("#access").input_value(), "RW")
                        self.assertTrue(frame.locator("#param-334").is_visible())
                        self.assertTrue(frame.locator("#param-334").evaluate("(row) => row.open"))
                        frame.locator("#param-334 summary").click(button="right")
                        page.locator("#open-original").click()
                        self.assertEqual(page.evaluate("window.openedURL"), [
                            "https://help.br-automation.com/#/de/7/ncsoftware/acp10_parameter/html/de_parameter.htm",
                            "_blank", "noopener,noreferrer",
                        ])
                        page.go_back()
                        page.locator('html[lang="en"]').wait_for()
                        frame.locator('html[lang="en"] #param-334').wait_for()

                        page.locator('button[data-page="acopos_errors.html"]').click()
                        frame.locator("#error-1 summary").click()
                        page.locator("#language").click()
                        frame.locator('html[lang="de"] #error-0').wait_for()
                        self.assertTrue(frame.locator("#error-0").evaluate("(row) => row.open"))
                        frame.locator("#error-0 summary").click(button="right")
                        page.locator("#copy-original").click()
                        self.assertEqual(page.evaluate("window.copiedURL"),
                            "https://help.br-automation.com/#/de/7/ncsoftware/acp10_errortext/html/20.htm")

                        page.go_back()
                        frame.locator('html[lang="en"] #error-0').wait_for()
                        frame.locator("#error-1 summary").click()
                        frame.locator("#error-0 summary").click()
                        page.locator("#language").click()
                        page.wait_for_function("document.querySelector('#error').textContent.includes('unavailable')")
                        self.assertEqual(page.locator("html").get_attribute("lang"), "en")

                        page.goto(output.as_uri() + "#offline=" + quote(
                            "en/acopos_help/ncsoftware/acp10_drivefunctions/only-en.html#section", safe=""))
                        page.reload()
                        frame.get_by_role("heading", name="Only EN").wait_for()
                        page.locator("#language").click()
                        self.assertEqual(page.locator("html").get_attribute("lang"), "en")
                        self.assertIn("unavailable", page.locator("#error").inner_text())

                        page.evaluate("""() => Object.defineProperty(navigator, 'clipboard', {
                          configurable: true, value: { writeText: async () => { throw new Error('denied'); } }
                        })""")
                        frame.get_by_role("heading", name="Only EN").click(button="right")
                        page.locator("#copy-original").click()
                        self.assertIn("denied", page.locator("#error").inner_text())
                        page.evaluate("""() => Object.defineProperty(navigator, 'clipboard', {
                          configurable: true, value: { writeText: async value => { window.copiedURL = value; } }
                        })""")
                        frame.get_by_role("heading", name="Only EN").click(button="right")
                        page.locator("#copy-original").click()
                        self.assertEqual(page.evaluate("window.copiedURL"),
                            "https://help.br-automation.com/#/en/7/ncsoftware/acp10_drivefunctions/only-en.html#section")
                    finally:
                        context.close()
                    german_context = browser.new_context(locale="de-DE", offline=True)
                    try:
                        german_page = german_context.new_page()
                        german_page.goto(output.as_uri())
                        german_page.frame_locator("#viewer").locator('html[lang="de"] #param-334').wait_for()
                        german_page.locator("#language").click()
                        german_page.frame_locator("#viewer").locator('html[lang="en"] #param-334').wait_for()
                        reopened = german_context.new_page()
                        reopened.goto(output.as_uri())
                        reopened.frame_locator("#viewer").locator('html[lang="en"] #param-334').wait_for()
                    finally:
                        german_context.close()
                        browser.close()

    def test_tab_navigation_tracks_displayed_page(self):
        browsers = [
            Path(r"C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe"),
            Path(r"C:\Program Files\Google\Chrome\Application\chrome.exe"),
        ]
        browsers = [path for path in browsers if path.is_file()]
        if not browsers:
            self.skipTest("Edge or Chrome is not installed")
        help_root = "acopos_help/ncsoftware/acp10_drivefunctions/acopos_index.html"
        help_detail = "acopos_help/ncsoftware/acp10_drivefunctions/detail.html"
        files = {
            "acopos_parameters.html": b"<h1>Parameters page</h1>",
            "acopos_errors.html": b"<h1>Errors page</h1>",
            "nc_constants.html": b"<h1>Constants page</h1>",
            help_root: b'<h1>Help page</h1><a href="detail.html">Details</a>',
            help_detail: b'<h1>Help details</h1><a href="../../../acopos_parameters.html">Parameters</a>',
        }
        with tempfile.TemporaryDirectory() as temp, sync_playwright() as playwright:
            for lang in ("EN", "DE"):
                output = Path(temp) / f"reference-{lang}.html"
                output.write_text(render_offline_reference(files, lang, ["warning"]), encoding="utf-8")
                for executable in browsers:
                    with self.subTest(lang=lang, browser=executable.name):
                        browser = playwright.chromium.launch(executable_path=str(executable), headless=True)
                        try:
                            page = browser.new_page(offline=True)
                            page.goto(output.as_uri())
                            frame = page.frame_locator("#viewer")

                            def selected(path):
                                page.locator(f'nav button[data-page="{path}"][aria-current="page"]').wait_for()
                                self.assertEqual(page.locator('nav button[aria-current="page"]').count(), 1)

                            selected("acopos_parameters.html")
                            buttons = page.locator("nav button[data-page]")
                            self.assertNotEqual(
                                buttons.nth(0).evaluate("(button) => getComputedStyle(button).backgroundColor"),
                                buttons.nth(1).evaluate("(button) => getComputedStyle(button).backgroundColor"),
                            )
                            for path, heading in (("acopos_errors.html", "Errors page"),
                                                  ("nc_constants.html", "Constants page"),
                                                  (help_root, "Help page")):
                                page.locator(f'nav button[data-page="{path}"]').click()
                                frame.get_by_role("heading", name=heading).wait_for()
                                selected(path)
                            frame.get_by_role("link", name="Details").click()
                            frame.get_by_role("heading", name="Help details").wait_for()
                            selected(help_root)
                            frame.get_by_role("link", name="Parameters").click()
                            frame.get_by_role("heading", name="Parameters page").wait_for()
                            selected("acopos_parameters.html")
                            page.go_back()
                            frame.get_by_role("heading", name="Help details").wait_for()
                            selected(help_root)
                            page.goto(output.as_uri() + "#offline=" + quote("acopos_errors.html", safe=""))
                            page.reload()
                            frame.get_by_role("heading", name="Errors page").wait_for()
                            selected("acopos_errors.html")
                            self.assertIsNone(page.locator("#warnings-button").get_attribute("aria-current"))
                        finally:
                            browser.close()

    def test_acp10_manual_link_opens_external_site(self):
        browsers = [
            Path(r"C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe"),
            Path(r"C:\Program Files\Google\Chrome\Application\chrome.exe"),
        ]
        browsers = [path for path in browsers if path.is_file()]
        if not browsers:
            self.skipTest("Edge or Chrome is not installed")
        manual = "ncsoftware/acp10/ncaxis_controller.html"
        for lang in ("EN", "DE"):
            href = f"https://help.br-automation.com/#/{lang.lower()}/6/{manual}"
            description = sanitize_and_enrich(
                f'<a href="#/{lang.lower()}/6/{manual}">ACP10 manual</a>', {}, {},
                Path("acopos_help"), Path("acopos_parameters.html"), {manual},
            )
            parameter = Parameter(1, "TEST", "Test", "UINT", "", "test.htm", description_html=description)
            files = {"acopos_parameters.html": render_html([parameter], lang, "6").encode()}
            with self.subTest(lang=lang), tempfile.TemporaryDirectory() as temp:
                output = Path(temp) / "reference.html"
                output.write_text(render_offline_reference(files, lang), encoding="utf-8")
                with sync_playwright() as playwright:
                    for executable in browsers:
                        with self.subTest(browser=executable.name):
                            browser = playwright.chromium.launch(executable_path=str(executable), headless=True)
                            try:
                                context = browser.new_context()
                                context.route("https://**/*", lambda route: route.fulfill(
                                    status=200, content_type="text/html", body="<h1>External manual</h1>"
                                ))
                                page = context.new_page()
                                page.goto(output.as_uri())
                                frame = page.frame_locator("#viewer")
                                frame.locator("#param-1 summary").click()
                                with page.expect_popup() as popup_info:
                                    frame.get_by_role("link", name="ACP10 manual").click()
                                popup = popup_info.value
                                popup.get_by_role("heading", name="External manual").wait_for()
                                self.assertEqual(popup.url, href)
                            finally:
                                browser.close()

    def test_error_links_open_direct_help_and_parameter_offline(self):
        browsers = [
            Path(r"C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe"),
            Path(r"C:\Program Files\Google\Chrome\Application\chrome.exe"),
        ]
        browsers = [path for path in browsers if path.is_file()]
        if not browsers:
            self.skipTest("Edge or Chrome is not installed")
        error_path = "ncsoftware/acp10_errortext/html/1.htm"
        help_path = "ncsoftware/acp10sdc/hardware.html"

        class Client:
            workers = 1

            def get(self, path):
                if path == HELP_ROOT_PATHS[1]:
                    return f'<a href="#/en/6/{error_path}">Error</a>'
                if path == error_path:
                    return (
                        '<h1>-1 [1]: First</h1><div><h2>Description</h2>'
                        f'<a href="#/en/6/{help_path}">Hardware</a>'
                        '<a href="#/en/6/ncsoftware/acp10_parameter/html/test.htm">Parameter</a></div>'
                    )
                if path == help_path:
                    return "<h1>Hardware information</h1>"
                return "<html><body></body></html>"

        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            help_dir = download_help_tree(Client(), root / "acopos_help")
            files = {
                "acopos_help/" + path.relative_to(help_dir).as_posix(): path.read_bytes()
                for path in help_dir.rglob("*") if path.is_file()
            }
            parameter = Parameter(1, "TEST", "Test", "UINT", "", "test.htm")
            files["acopos_parameters.html"] = render_html([parameter], "EN", "6").encode()
            files["acopos_errors.html"] = render_errors(parse_error_pages(help_dir), "EN", "6").encode()
            rewrite_help_parameter_links(files, {"test.htm": 1}, [])
            output = root / "reference.html"
            output.write_text(render_offline_reference(files, "EN"), encoding="utf-8")
            with sync_playwright() as playwright:
                for executable in browsers:
                    with self.subTest(browser=executable.name):
                        browser = playwright.chromium.launch(executable_path=str(executable), headless=True)
                        try:
                            page = browser.new_page(offline=True)
                            page.goto(output.as_uri())
                            page.get_by_role("button", name="Errors", exact=True).click()
                            frame = page.frame_locator("#viewer")
                            frame.locator("#error-0 summary").click()
                            frame.get_by_role("link", name="Hardware").click()
                            frame.get_by_role("heading", name="Hardware information").wait_for()
                            page.get_by_role("button", name="Errors", exact=True).click()
                            frame.locator("#error-0 summary").click()
                            frame.get_by_role("link", name="Parameter").click()
                            self.assertTrue(frame.locator("#param-1").evaluate("(element) => element.open"))
                        finally:
                            browser.close()

    def test_constant_quickinfo_across_views_and_parameter_preview(self):
        browsers = [
            Path(r"C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe"),
            Path(r"C:\Program Files\Google\Chrome\Application\chrome.exe"),
        ]
        browsers = [path for path in browsers if path.is_file()]
        if not browsers:
            self.skipTest("Edge or Chrome is not installed")
        constants = {
            "ncSWITCH_ON": NcConstant("ncSWITCH_ON", "UINT", "0x0102", 258, "Switch on"),
            "ncACOPOSmicro": NcConstant("ncACOPOSmicro", "UINT", "1", 1, "Drive type"),
        }
        parameters = [
            Parameter(1, "TEST", "First", "UINT", "RW", "first.htm",
                      fields={"Value": "<p>Use ncSWITCH_ON and ncSWITCH_ON_EXTRA; ncACOPOSmicro.</p>"}),
            Parameter(2, "NEXT", "Next", "UINT", "RW", "next.htm",
                      description_html="<p>Choose ncSWITCH_ON.</p>"),
        ]
        help_path = "acopos_help/ncsoftware/acp10_drivefunctions/acopos_index.html"
        files = {
            "acopos_parameters.html": render_html(parameters, "EN", "6", constants).encode(),
            "nc_constants.html": render_constants(constants, "EN", "6").encode(),
            "acopos_errors.html": render_errors([
                ErrorEntry("-1", "1", "Failure", "Error", "Use ncSWITCH_ON")
            ], "EN", "6").encode(),
            help_path: (
                b'<html><body><p id="help-text">Use ncSWITCH_ON and xncSWITCH_ON.</p>'
                b'<a id="param-link" href="../../../acopos_parameters.html#param-2">Next parameter</a>'
                b'<a id="constant-link" href="../../../acopos_parameters.html#param-2">ncSWITCH_ON</a>'
                b'<a id="bottom" style="position:fixed;bottom:1px;right:1px">ncACOPOSmicro</a>'
                b'<script>window.marker="ncSWITCH_ON";</script></body></html>'
            ),
        }
        with tempfile.TemporaryDirectory() as temp:
            output = Path(temp) / "reference.html"
            output.write_text(render_offline_reference(files, "EN"), encoding="utf-8")
            german_output = Path(temp) / "reference-de.html"
            german_output.write_text(render_offline_reference(files, "DE"), encoding="utf-8")
            with sync_playwright() as playwright:
                for executable in browsers:
                    with self.subTest(browser=executable.name):
                        browser = playwright.chromium.launch(executable_path=str(executable), headless=True)
                        try:
                            page = browser.new_page(offline=True, viewport={"width": 1000, "height": 700})
                            page.set_default_timeout(10000)
                            page_errors = []
                            page.on("pageerror", lambda exc: page_errors.append(str(exc)))
                            page.goto(output.as_uri())
                            frame = page.frame_locator("#viewer")
                            frame.locator("#param-1 summary").click()
                            trigger = frame.locator('#param-1 .nc-constant-ref[data-nc-constant="ncSWITCH_ON"]')
                            trigger.wait_for()
                            self.assertEqual(frame.locator("#param-1 .nc-constant-ref").count(), 2)
                            self.assertIn("ncSWITCH_ON_EXTRA", frame.locator("#param-1 .details").inner_text())
                            self.assertNotIn("258", frame.locator("#param-1 .details").inner_text())
                            trigger.hover()
                            tooltip = frame.locator("#nc-constant-preview")
                            tooltip.wait_for(state="visible")
                            self.assertIn("258", tooltip.locator(".box").inner_text())
                            self.assertIn("0x0102", tooltip.locator(".box").inner_text())
                            self.assertIn("Switch on", tooltip.locator(".box").inner_text())
                            tooltip.hover(position={"x": 20, "y": 20})
                            page.wait_for_timeout(250)
                            self.assertTrue(tooltip.is_visible())
                            page.mouse.move(2, 2)
                            tooltip.wait_for(state="detached")
                            trigger.focus()
                            tooltip.wait_for(state="visible")
                            page.keyboard.press("Escape")
                            tooltip.wait_for(state="detached")

                            page.get_by_role("button", name="Drive help").click()
                            help_text = frame.locator("#help-text")
                            help_text.locator(".nc-constant-ref").wait_for()
                            self.assertEqual(help_text.locator(".nc-constant-ref").count(), 1)
                            self.assertEqual(frame.locator("body").evaluate("() => window.marker"), "ncSWITCH_ON")
                            frame.locator("body").evaluate(
                                """body => body.insertAdjacentHTML('beforeend',
                                   '<p id="dynamic">Dynamic ncACOPOSmicro</p>')"""
                            )
                            dynamic = frame.locator("#dynamic .nc-constant-ref")
                            dynamic.wait_for()
                            dynamic.hover()
                            self.assertIn("Drive type", tooltip.locator(".box").inner_text())
                            frame.locator("#dynamic").evaluate("(node) => { node.textContent = 'Changed ncSWITCH_ON'; }")
                            frame.locator('#dynamic .nc-constant-ref[data-nc-constant="ncSWITCH_ON"]').wait_for()
                            frame.locator("#bottom .nc-constant-ref").hover()
                            tooltip.wait_for(state="visible")
                            box = tooltip.bounding_box()
                            viewer = page.locator("#viewer").bounding_box()
                            self.assertGreaterEqual(box["x"], viewer["x"])
                            self.assertGreaterEqual(box["y"], viewer["y"])
                            self.assertLessEqual(box["x"] + box["width"], viewer["x"] + viewer["width"])
                            self.assertLessEqual(box["y"] + box["height"], viewer["y"] + viewer["height"])
                            frame.locator("#param-link").hover()
                            preview = frame.locator("#parameter-preview")
                            preview.wait_for(state="visible")
                            preview.locator(".nc-constant-ref").hover()
                            self.assertIn("Switch on", tooltip.locator(".box").inner_text())
                            self.assertTrue(preview.is_visible())
                            page.mouse.move(2, 2)
                            preview.wait_for(state="detached")
                            frame.locator("#constant-link .nc-constant-ref").hover()
                            self.assertIn("Switch on", tooltip.locator(".box").inner_text())
                            preview.wait_for(state="visible")
                            self.assertGreater(
                                int(tooltip.evaluate("(element) => getComputedStyle(element).zIndex")),
                                int(preview.evaluate("(element) => getComputedStyle(element).zIndex")),
                            )
                            frame.locator("#constant-link").click()
                            frame.locator("#param-2").wait_for(state="visible")
                            self.assertTrue(frame.locator("#param-2").evaluate("(item) => item.open"))

                            page.get_by_role("button", name="Errors", exact=True).click()
                            frame.get_by_role("heading", name="ACOPOS Error List").wait_for()
                            frame.locator("#error-0 summary").click()
                            frame.locator("#error-0 .nc-constant-ref").hover()
                            self.assertIn("Switch on", tooltip.locator(".box").inner_text())
                            page.get_by_role("button", name="NC constants").click()
                            frame.get_by_role("heading", name="NC Constants").wait_for()
                            frame.locator('tr.constant .nc-constant-ref[data-nc-constant="ncSWITCH_ON"]').hover()
                            self.assertIn("258", tooltip.locator(".box").inner_text())
                            page.goto(german_output.as_uri() + "#offline=" + quote(help_path, safe=""))
                            frame.locator("#help-text .nc-constant-ref").hover()
                            self.assertIn("Dezimal", tooltip.locator(".box").inner_text())
                            self.assertIn("Bedeutung", tooltip.locator(".box").inner_text())
                            self.assertEqual(page_errors, [])
                        finally:
                            browser.close()

    def test_error_details_and_cross_reference_open_in_list(self):
        browsers = [
            Path(r"C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe"),
            Path(r"C:\Program Files\Google\Chrome\Application\chrome.exe"),
        ]
        browsers = [path for path in browsers if path.is_file()]
        if not browsers:
            self.skipTest("Edge or Chrome is not installed")
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            error_dir = root / "acopos_help" / "ncsoftware" / "acp10_errortext" / "html"
            error_dir.mkdir(parents=True)
            (error_dir / "1.htm").write_text(
                '<h1>-1 [1]: First</h1><div><h2>Description</h2><p>First detail</p></div>'
                '<div><h2>Reaction</h2><p>Stop safely</p></div>'
                '<div><h2>Cause and remedy</h2><p>See <a href="2.htm">2</a>.</p></div>',
                encoding="utf-8",
            )
            (error_dir / "2.htm").write_text(
                '<h1>-2 [2]: Second</h1><div><h2>Description</h2><p>Second detail</p></div>',
                encoding="utf-8",
            )
            output = root / "reference.html"
            errors = parse_error_pages(root / "acopos_help")
            files = {
                "acopos_parameters.html": render_html([], "EN", "6").encode(),
                "acopos_errors.html": render_errors(errors, "EN", "6").encode(),
            }
            output.write_text(render_offline_reference(files, "EN"), encoding="utf-8")
            with sync_playwright() as playwright:
                for executable in browsers:
                    with self.subTest(browser=executable.name):
                        browser = playwright.chromium.launch(executable_path=str(executable), headless=True)
                        try:
                            page = browser.new_page(offline=True)
                            page.goto(output.as_uri())
                            page.get_by_role("button", name="Errors", exact=True).click()
                            frame = page.frame_locator("#viewer")
                            frame.get_by_role("heading", name="ACOPOS Error List").wait_for()
                            frame.locator('[data-filter="description"]').fill("stop safely")
                            self.assertEqual(frame.locator(".error:visible").count(), 1)
                            frame.locator("#error-0 summary").click()
                            self.assertTrue(frame.get_by_text("Stop safely").is_visible())
                            frame.locator("#error-0").get_by_role("link", name="2", exact=True).click()
                            target = frame.locator("#error-1")
                            self.assertTrue(target.evaluate("(element) => element.open"))
                            self.assertTrue(target.get_by_text("Second detail").is_visible())
                            self.assertEqual(frame.locator('[data-filter="description"]').input_value(), "")
                            self.assertIn("%23error-1", page.url)
                            page.reload()
                            frame.get_by_role("heading", name="ACOPOS Error List").wait_for()
                            self.assertTrue(frame.locator("#error-1").evaluate("(element) => element.open"))
                        finally:
                            browser.close()

    def test_drive_help_links_open_in_new_tabs_from_both_lists(self):
        browsers = [
            Path(r"C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe"),
            Path(r"C:\Program Files\Google\Chrome\Application\chrome.exe"),
        ]
        browsers = [path for path in browsers if path.is_file()]
        if not browsers:
            self.skipTest("Edge or Chrome is not installed")
        path = "ncsoftware/acp10_drivefunctions/test.html"
        description = sanitize_and_enrich(
            f'<p><a href="#/en/6/{path}#details">Drive help</a></p>', {}, {},
            Path("acopos_help"), Path("acopos_parameters.html"),
        )
        parameter = Parameter(1, "TEST", "Test", "UINT", "", "test.htm", description_html=description)
        error = ErrorEntry(
            "-1", "1", "Failure", "Error", "Description",
            '<p><a href="../../acp10_drivefunctions/test.html#details">Drive help</a></p>',
            "ncsoftware/acp10_errortext/html/1.htm",
        )
        files = {
            "acopos_parameters.html": render_html([parameter], "EN", "6").encode(),
            "acopos_errors.html": render_errors([error], "EN", "6").encode(),
            "acopos_help/" + path: (
                b'<html><head><link rel="stylesheet" href="help.css"></head>'
                b'<body style="background-color:white"><h1>Drive Help</h1>'
                b'<p id="details" style="background-color:white">Details</p><a href="next.html">Next</a>'
                b'</body></html>'
            ),
            "acopos_help/ncsoftware/acp10_drivefunctions/next.html": b'<h1>Next Help</h1>',
            "acopos_help/ncsoftware/acp10_drivefunctions/help.css": (
                b'html, body { background-color: white !important; }'
            ),
        }
        with tempfile.TemporaryDirectory() as temp:
            output = Path(temp) / "reference.html"
            output.write_text(render_offline_reference(files, "EN"), encoding="utf-8")
            with sync_playwright() as playwright:
                for executable in browsers:
                    with self.subTest(browser=executable.name):
                        browser = playwright.chromium.launch(executable_path=str(executable), headless=True)
                        try:
                            page = browser.new_page(offline=True)
                            page.set_default_timeout(5000)
                            page.goto(output.as_uri())
                            frame = page.frame_locator("#viewer")
                            for list_name, row in [("Parameters", "#param-1"), ("Errors", "#error-0")]:
                                with self.subTest(list=list_name):
                                    page.get_by_role("button", name=list_name, exact=True).click()
                                    frame.locator(row + " summary").click()
                                    original_url = page.url
                                    with page.expect_popup() as popup_info:
                                        frame.locator(row).get_by_role("link", name="Drive help").click()
                                    popup = popup_info.value
                                    popup_frame = popup.frame_locator("#viewer")
                                    popup_frame.get_by_role("heading", name="Drive Help").wait_for()
                                    for selector in ("html", "body"):
                                        self.assertEqual(
                                            popup_frame.locator(selector).evaluate(
                                                "(element) => getComputedStyle(element).backgroundColor"
                                            ),
                                            "rgb(244, 241, 234)",
                                        )
                                    self.assertEqual(
                                        popup_frame.locator("#details").evaluate(
                                            "(element) => getComputedStyle(element).backgroundColor"
                                        ),
                                        "rgb(255, 255, 255)",
                                    )
                                    self.assertIn("%23details", popup.url)
                                    self.assertEqual(page.url, original_url)
                                    self.assertTrue(frame.locator(row).evaluate("(element) => element.open"))
                                    popup_frame.get_by_role("link", name="Next").click()
                                    popup_frame.get_by_role("heading", name="Next Help").wait_for()
                                    self.assertEqual(
                                        popup_frame.locator("body").evaluate(
                                            "(element) => getComputedStyle(element).backgroundColor"
                                        ),
                                        "rgb(244, 241, 234)",
                                    )
                                    popup.close()
                        finally:
                            browser.close()

    def test_parameter_help_link_opens_offline(self):
        browsers = [
            Path(r"C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe"),
            Path(r"C:\Program Files\Google\Chrome\Application\chrome.exe"),
        ]
        browsers = [path for path in browsers if path.is_file()]
        if not browsers:
            self.skipTest("Edge or Chrome is not installed")
        path = "ncsoftware/acp10sdc/ncaxis_controller.html"
        description = sanitize_and_enrich(
            f'<p><a href="#/en/6/{path}#details">Controller</a></p>', {}, {},
            Path("acopos_help"), Path("acopos_parameters.html"), {path},
        )
        parameter = Parameter(1, "TEST", "Test", "UINT", "", "test.htm", description_html=description)
        files = {
            "acopos_parameters.html": render_html([parameter], "EN", "6").encode(),
            "acopos_help/" + path: b'<h1>Controller Help</h1><p id="details">Details</p>',
        }
        with tempfile.TemporaryDirectory() as temp:
            output = Path(temp) / "reference.html"
            output.write_text(render_offline_reference(files, "EN"), encoding="utf-8")
            with sync_playwright() as playwright:
                for executable in browsers:
                    with self.subTest(browser=executable.name):
                        browser = playwright.chromium.launch(executable_path=str(executable), headless=True)
                        try:
                            page = browser.new_page(offline=True)
                            page.goto(output.as_uri())
                            frame = page.frame_locator("#viewer")
                            frame.locator("#param-1 summary").click()
                            frame.get_by_role("link", name="Controller").click()
                            frame.get_by_role("heading", name="Controller Help").wait_for()
                            self.assertIn("%23details", page.url)
                            page.go_back()
                            frame.locator("#param-1 summary").wait_for()
                        finally:
                            browser.close()

    def test_constants_search_and_navigation(self):
        browsers = [
            Path(r"C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe"),
            Path(r"C:\Program Files\Google\Chrome\Application\chrome.exe"),
        ]
        browsers = [path for path in browsers if path.is_file()]
        if not browsers:
            self.skipTest("Edge or Chrome is not installed")
        constants = {
            "ncSWITCH_ON": NcConstant("ncSWITCH_ON", "UINT", "0x0102", 258, "Switch on"),
            "ncMAINPROG": NcConstant("ncMAINPROG", "DINT", "-1", -1, "Beginning of main program"),
        }
        files = {
            "acopos_parameters.html": render_html([], "EN", "6").encode(),
            "nc_constants.html": render_constants(constants, "EN", "6").encode(),
        }
        with tempfile.TemporaryDirectory() as temp:
            output = Path(temp) / "reference.html"
            output.write_text(render_offline_reference(files, "EN"), encoding="utf-8")
            with sync_playwright() as playwright:
                for executable in browsers:
                    with self.subTest(browser=executable.name):
                        browser = playwright.chromium.launch(executable_path=str(executable), headless=True)
                        try:
                            page = browser.new_page(offline=True)
                            page.set_default_timeout(10000)
                            page.goto(output.as_uri())
                            page.get_by_role("button", name="NC constants").click()
                            frame = page.frame_locator("#viewer")
                            frame.get_by_role("heading", name="NC Constants").wait_for()
                            search = frame.locator("#search")
                            search.wait_for()
                            self.assertEqual(frame.locator("tr.constant:visible").count(), 2)
                            for term, expected in (("0x0102", "ncSWITCH_ON"), ("0x102", "ncSWITCH_ON"), ("258", "ncSWITCH_ON"),
                                                   ("MAIN program", "ncMAINPROG"), ("-0x1", "ncMAINPROG")):
                                search.fill(term)
                                page.wait_for_function(
                                    """args => {
                                        const doc = document.querySelector('#viewer').contentDocument;
                                        const rows = [...doc.querySelectorAll('tr.constant:not(.hidden)')];
                                        return rows.length === 1 && rows[0].textContent.includes(args.expected) &&
                                            location.hash.includes(encodeURIComponent('#q=' + encodeURIComponent(args.term)));
                                    }""", arg={"expected": expected, "term": term}
                                )
                                self.assertIn(expected, frame.locator("tr.constant:visible").inner_text())
                            search.fill("not found")
                            page.wait_for_function(
                                "() => document.querySelector('#viewer').contentDocument.querySelector('#count').textContent === '0 / 2'"
                            )
                            frame.get_by_role("button", name="Clear").click()
                            self.assertEqual(frame.locator("tr.constant:visible").count(), 2)
                            search.fill("258")
                            page.wait_for_function("() => location.hash.includes('%23q%3D258')")
                            page.reload()
                            frame.get_by_role("heading", name="NC Constants").wait_for()
                            self.assertEqual(frame.locator("#search").input_value(), "258")
                            self.assertIn("ncSWITCH_ON", frame.locator("tr.constant:visible").inner_text())
                            page.get_by_role("button", name="Parameters", exact=True).click()
                            frame.get_by_role("heading", name="ACOPOS Parameter List").wait_for()
                            page.go_back()
                            frame.get_by_role("heading", name="NC Constants").wait_for()
                            self.assertEqual(frame.locator("#search").input_value(), "258")
                        finally:
                            browser.close()

    def test_hover_preview_and_navigation(self):
        browsers = [
            Path(r"C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe"),
            Path(r"C:\Program Files\Google\Chrome\Application\chrome.exe"),
        ]
        browsers = [path for path in browsers if path.is_file()]
        if not browsers:
            self.skipTest("Edge or Chrome is not installed")

        parameters = [
            Parameter(334, "CMD_PHASING", "Phasing", "UINT", "WR", "cmd_phasing.htm",
                      fields={"Define": "CMD_PHASING", "Access": "WR"}),
            Parameter(8192, "CURVE_MODE", "Curve mode", "UINT", "RW", "curve_mode.htm",
                      fields={"Define": "CURVE_MODE", "Access": "RW"},
                      description_html='<p>See <a href="#param-334">phasing</a>.</p>'),
            Parameter(936, "AUT_EVENT_ID1", "Event", "UINT", "RW", "aut_event_id1.htm",
                      fields={"Define": "AUT_EVENT_ID1"}),
        ]
        help_path = "acopos_help/test.html"
        files = {
            help_path: (
                b'<html><body><p><a id="curve" href="https://help.br-automation.com/#/en/6/'
                b'ncsoftware/acp10_parameter/html/curve_mode.htm">CURVE_MODE</a></p>'
                b'<p><a id="phasing" href="https://help.br-automation.com/#/en/6/'
                b'ncsoftware/acp10_parameter/html/cmd_phasing.htm">CMD_PHASING</a></p>'
                b'<p><a id="search" href="https://help.br-automation.com/#/en/6/'
                b'ncsoftware/acp10_parameter/html/aut_event_id.htm">AUT_EVENT_ID</a></p>'
                b'<p><a id="external" href="https://example.test/">External</a></p>'
                b'<a id="bottom" style="position:fixed;bottom:1px;right:1px" '
                b'href="https://help.br-automation.com/#/en/6/'
                b'ncsoftware/acp10_parameter/html/curve_mode.htm">Bottom</a></body></html>'
            ),
            "acopos_parameters.html": render_html(parameters, "EN", "6").encode("utf-8"),
        }
        issues = []
        rewrite_help_parameter_links(files, {"curve_mode.htm": 8192, "cmd_phasing.htm": 334}, issues)
        with tempfile.TemporaryDirectory() as temp:
            output = Path(temp) / "reference.html"
            output.write_text(render_offline_reference(files, "EN", issues), encoding="utf-8")
            url = output.as_uri() + "#offline=" + quote(help_path, safe="")
            with sync_playwright() as playwright:
                for executable in browsers:
                    with self.subTest(browser=executable.name):
                        browser = playwright.chromium.launch(executable_path=str(executable), headless=True)
                        try:
                            page = browser.new_page(viewport={"width": 900, "height": 650})
                            page.set_default_timeout(10000)
                            page.route("https://**/*", lambda route: route.abort())
                            page.route("http://**/*", lambda route: route.abort())
                            page.goto(url)
                            frame = page.frame_locator("#viewer")
                            curve = frame.locator("#curve")
                            curve.wait_for()
                            page.evaluate("""() => {
                                const original = Response.prototype.arrayBuffer;
                                Response.prototype.arrayBuffer = async function() {
                                    await new Promise(resolve => setTimeout(resolve, 300));
                                    return original.call(this);
                                };
                            }""")
                            curve.hover()
                            page.mouse.move(2, 2)
                            page.wait_for_timeout(600)
                            self.assertEqual(frame.locator("#parameter-preview").count(), 0)

                            curve.hover()
                            preview = frame.locator("#parameter-preview")
                            preview.wait_for(state="visible")
                            self.assertIn("8192", preview.locator("h2").inner_text())
                            self.assertIn("CURVE_MODE", preview.locator("table").inner_text())
                            self.assertIn("RW", preview.locator("table").inner_text())
                            preview.hover(position={"x": 20, "y": 20})
                            page.wait_for_timeout(250)
                            self.assertTrue(preview.is_visible())
                            page.mouse.move(2, 2)
                            preview.wait_for(state="detached")

                            frame.locator("#phasing").hover()
                            preview.wait_for(state="visible")
                            self.assertIn("CMD_PHASING", preview.locator("h2").inner_text())
                            frame.locator("#search").hover()
                            preview.wait_for(state="visible")
                            self.assertIn("Search: aut_event_id", preview.locator("h2").inner_text())
                            self.assertIn("AUT_EVENT_ID1", preview.locator("li").inner_text())
                            page.mouse.move(2, 2)
                            preview.wait_for(state="detached")
                            frame.locator("#external").hover()
                            page.wait_for_timeout(200)
                            self.assertEqual(preview.count(), 0)

                            frame.locator("#bottom").hover()
                            preview.wait_for(state="visible")
                            box = preview.bounding_box()
                            viewer = page.locator("#viewer").bounding_box()
                            self.assertGreaterEqual(box["x"], viewer["x"])
                            self.assertGreaterEqual(box["y"], viewer["y"])
                            self.assertLessEqual(box["x"] + box["width"], viewer["x"] + viewer["width"])
                            self.assertLessEqual(box["y"] + box["height"], viewer["y"] + viewer["height"])
                            page.mouse.move(2, 2)
                            curve.hover()
                            preview.wait_for(state="visible")
                            preview.get_by_role("link", name="phasing").click()
                            frame.locator("#param-334").wait_for(state="visible")
                            self.assertTrue(frame.locator("#param-334").evaluate("(element) => element.open"))
                            page.go_back()
                            curve.wait_for()
                            curve.click()
                            frame.locator("#param-8192").wait_for(state="visible")
                            self.assertTrue(frame.locator("#param-8192").evaluate("(element) => element.open"))
                        finally:
                            browser.close()


if __name__ == "__main__":
    unittest.main()
