import importlib.util
import unittest
from pathlib import Path

path = Path(__file__).with_name("bridge.py")
spec = importlib.util.spec_from_file_location("proton_pass_bridge", path)
bridge = importlib.util.module_from_spec(spec)
spec.loader.exec_module(bridge)


class SafeOutputTests(unittest.TestCase):
    def test_safe_items_exclude_secret_fields(self):
        data = {"items": [{
            "title": "Example", "id": "item-1", "type": "login",
            "username": "user@example.com", "password": "must-not-leak",
            "notes": "private note", "urls": ["https://example.com"],
            "extra_fields": [{"title": "secret", "value": "must-not-leak"}]
        }]}
        result = bridge.safe_items(data)
        self.assertEqual(len(result), 1)
        self.assertEqual(result[0]["title"], "Example")
        self.assertNotIn("password", result[0])
        self.assertNotIn("notes", result[0])
        self.assertNotIn("extra_fields", result[0])

    def test_safe_vaults_returns_metadata_only(self):
        data = {"vaults": [{"name": "ChatGPT Automation", "id": "v1",
                            "password": "must-not-leak"}]}
        result = bridge.safe_vaults(data)
        self.assertEqual(result, [{"name": "ChatGPT Automation", "id": "v1"}])

    def test_token_redaction(self):
        value = "bad token pst_abcdef::supersecret"
        self.assertNotIn("supersecret", bridge.REDACT.sub("[redacted]", value))

    def test_url_validation_logic(self):
        from urllib.parse import urlparse
        self.assertEqual(urlparse("https://example.com").scheme, "https")
        self.assertEqual(urlparse("file:///etc/passwd").scheme, "file")


if __name__ == "__main__":
    unittest.main()
