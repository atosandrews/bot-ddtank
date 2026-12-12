"""Offline lifecycle regression: no browser process, navigation, or credentials."""
import importlib.util
import os
from pathlib import Path
import unittest
from unittest.mock import patch


def load_proxy():
    default = Path(__file__).resolve().parents[4] / "codigo/run/browser_proxy.py"
    source = Path(os.environ.get("PROBE_BROWSER_SOURCE", default))
    spec = importlib.util.spec_from_file_location("blank_page_fixture_proxy", source)
    proxy = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(proxy)
    return proxy


class FakePage:
    def __init__(self, context, url="about:blank"):
        self.context, self.url, self.closed = context, url, False

    def close(self):
        if self.closed:
            return
        self.closed = True
        self.context.pages.remove(self)
        # Real headed Chrome exits when its last window/tab is closed.
        if not self.context.headless and not self.context.pages:
            self.context.close()

    def is_closed(self):
        return self.closed

    def set_default_timeout(self, timeout):
        self.timeout = timeout


class FakeContext:
    def __init__(self, headless):
        self.headless, self.closed = headless, False
        self.pages, self.handlers, self.routes = [], {}, []
        self.pages.append(FakePage(self))

    def on(self, event, callback):
        self.handlers.setdefault(event, []).append(callback)

    def route(self, pattern, callback):
        if self.closed:
            raise RuntimeError("fixture context already closed")
        self.routes.append((pattern, callback))

    def new_page(self):
        if self.closed:
            raise RuntimeError("fixture cannot create page in closed context")
        page = FakePage(self)
        self.pages.append(page)
        return page

    def cookies(self):
        return []

    def close(self):
        if self.closed:
            return
        self.closed = True
        for callback in self.handlers.get("close", []):
            callback()


class FakeChromium:
    def launch_persistent_context(self, profile, **options):
        self.options = options
        self.context = FakeContext(options["headless"])
        return self.context


class FakeDriver:
    def __init__(self):
        self.chromium, self.stopped = FakeChromium(), False

    def stop(self):
        self.stopped = True


class FakePlaywright:
    def __init__(self, driver):
        self.driver = driver

    def start(self):
        return self.driver


class BrowserBackendBlankPageTests(unittest.TestCase):
    def exercise_startup(self, headless):
        proxy, driver, unexpected = load_proxy(), FakeDriver(), []
        backend = proxy.BrowserBackend("unused-offline-fixture-profile", {},
                                       lambda: unexpected.append("closed"))
        self.addCleanup(backend.close, preserve_cookies=False)
        # Patch the actual import site; no Playwright driver/browser is started.
        with patch.dict(os.environ, {"CHROME_HEADLESS": str(headless).lower()}, clear=True), \
                patch("playwright.sync_api.sync_playwright", return_value=FakePlaywright(driver)):
            backend.open()
        self.assertTrue(backend.active, "startup must leave a usable browser context")
        self.assertFalse(backend.context.closed)
        self.assertEqual(unexpected, [])
        self.assertEqual(driver.chromium.options["headless"], headless)
        return backend, driver, unexpected

    def test_headed_last_blank_page_keeps_context_alive_for_first_request(self):
        backend, driver, unexpected = self.exercise_startup(headless=False)
        original = backend.context.pages[0]
        self.assertEqual(len(backend.context.pages), 1)
        self.assertFalse(original.closed)
        request_page = backend.proxy._page("ddclassico.com")
        self.assertEqual(len(backend.context.pages), 2)
        request_page.close()
        self.assertFalse(backend.context.closed)
        self.assertEqual(backend.context.pages, [original])
        backend.close(preserve_cookies=False)
        self.assertTrue(driver.stopped)
        self.assertEqual(unexpected, [])

    def test_headless_still_discards_startup_blank_page(self):
        backend, driver, unexpected = self.exercise_startup(headless=True)
        self.assertEqual(backend.context.pages, [])
        self.assertEqual(len(backend.context.routes), 1)
        backend.close(preserve_cookies=False)
        self.assertTrue(driver.stopped)
        self.assertEqual(unexpected, [])


if __name__ == "__main__":
    unittest.main()
