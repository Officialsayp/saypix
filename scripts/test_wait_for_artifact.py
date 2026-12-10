import unittest
from urllib.error import HTTPError, URLError

from wait_for_artifact import wait_for_artifact


class ArtifactVisibilityTests(unittest.TestCase):
    def setUp(self):
        self.now = 0
        self.calls = 0
        self.id = 42
        self.name = "saypix-" + "a" * 40 + "-123-1"

    def clock(self):
        return self.now

    def sleep(self, seconds):
        self.now += seconds

    def wait(self, values, timeout=15):
        seq = iter(values)

        def fetch(remaining):
            self.assertGreater(remaining, 0)
            self.calls += 1
            value = next(seq)
            if isinstance(value, Exception):
                raise value
            return value

        return wait_for_artifact(fetch, self.id, self.name, timeout=timeout,
                                 clock=self.clock, sleep=self.sleep)

    def good(self, **overrides):
        return {"artifacts": [dict(id=self.id, name=self.name, expired=False,
                                   **overrides)]}

    def test_visibility_lag(self):
        self.wait([{"artifacts": []}, {"artifacts": [{"id": 9}]}, self.good()])
        self.assertEqual(self.calls, 3)

    def test_transient_api_failure(self):
        self.wait([HTTPError("https://api.github.com", 503, "", {}, None),
                   URLError("temporary"), self.good()])
        self.assertEqual(self.calls, 3)

    def test_wrong_name(self):
        with self.assertRaisesRegex(RuntimeError, "metadata"):
            self.wait([{"artifacts": [{"id": self.id, "name": "wrong", "expired": False}]}])
        self.assertEqual(self.calls, 1)

    def test_expired(self):
        with self.assertRaisesRegex(RuntimeError, "metadata"):
            self.wait([{"artifacts": [{"id": self.id, "name": self.name, "expired": True}]}])

    def test_auth_failure_is_not_retried(self):
        with self.assertRaisesRegex(RuntimeError, "HTTP 403"):
            self.wait([HTTPError("https://api.github.com", 403, "", {}, None)])
        self.assertEqual(self.calls, 1)

    def test_timeout(self):
        with self.assertRaisesRegex(RuntimeError, "not visible"):
            self.wait([{"artifacts": []}] * 8, timeout=5)

    def test_malformed_response(self):
        with self.assertRaisesRegex(RuntimeError, "Unexpected"):
            self.wait([{"artifacts": None}])


if __name__ == "__main__":
    unittest.main()
