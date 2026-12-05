import importlib.util
from pathlib import Path
import unittest

spec = importlib.util.spec_from_file_location('proxy', Path(__file__).with_name('predeploy-web-ci.py'))
proxy = importlib.util.module_from_spec(spec)
spec.loader.exec_module(proxy)


class ProxyConfigurationTests(unittest.TestCase):
    def test_marker_addition_keeps_private_routes_and_native_proxy(self):
        original = '''server {
    listen 127.0.0.1:3082;
    location /api/ { proxy_pass http://127.0.0.1:3001; }
    location ~ \\.map$ { return 404; }
    location ~ ^/(?:login|overview)$ {
        try_files /app.html =404;
    }
    location = /app.html { add_header X-Robots-Tag "noindex, nofollow" always; }
    location / { try_files $uri =404; }
}
'''
        derived = proxy.proxy_config(original)
        self.assertEqual(derived.replace(proxy.MARKER_LOCATION, '', 1).replace(proxy.PRIVATE_HEADERS, '', 1), original)
        self.assertIn('Cache-Control "no-store" always', derived)
        self.assertIn(proxy.PRIVATE_HEADERS + proxy.PRIVATE_FALLBACK, derived)

    def test_missing_or_duplicate_private_fallback_requires_review(self):
        for text in ['    location / {', '    location / {\n' + proxy.PRIVATE_FALLBACK * 2]:
            with self.subTest(text=text), self.assertRaises(AssertionError):
                proxy.proxy_config(text)

    def test_missing_duplicate_or_existing_marker_requires_review(self):
        for text in ['', '    location / {\n    location / {', '    location / { # /build-info.json']:
            with self.subTest(text=text), self.assertRaises(AssertionError):
                proxy.proxy_config(text)


class GateStateTests(unittest.TestCase):
    def test_gate_reads_host_state_outside_the_home_directory(self):
        # The 2026-11-28 move left home-directory links dangling; the gate must read /srv/apps.
        read = []

        class Stop(Exception):
            pass

        class RecordingPath(type(Path())):
            def read_text(self, *args, **kwargs):
                read.append(str(self))
                raise Stop

        original = proxy.Path
        proxy.Path = RecordingPath
        try:
            with self.assertRaises(Stop):
                proxy.main()
        finally:
            proxy.Path = original
        self.assertEqual(read, ['/srv/apps/backline-web/deploy/state/registration.json'])
        source = Path(__file__).with_name('predeploy-web-ci.py').read_text()
        self.assertIn("Path('/srv/apps/backline-native/deploy/state')", source)
        self.assertNotIn('Path.home()', source)


if __name__ == '__main__':
    unittest.main()
