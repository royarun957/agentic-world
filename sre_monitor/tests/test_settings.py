import os
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from sre_monitor.backend import settings


class CABundleSettingsTests(unittest.TestCase):
    def setUp(self):
        temp = self.enterContext(tempfile.TemporaryDirectory())
        self.bundle = Path(temp, "ca-bundle.pem")
        self.bundle.touch()
        config = Path(temp, "config.yaml")
        config.write_text(f"services: []\nca_bundle: {self.bundle}\n")
        self.enterContext(patch.dict(os.environ, {"SRE_CONFIG": str(config)}, clear=True))
        settings.get_settings.cache_clear()
        self.addCleanup(settings.get_settings.cache_clear)

    def test_environment_bundle_configures_http_clients_and_ssl_context(self):
        os.environ["CA_BUNDLE"] = str(self.bundle)
        with patch.object(settings.ssl, "create_default_context") as create_context:
            settings.ssl_context()

        self.assertEqual(os.environ["SSL_CERT_FILE"], str(self.bundle))
        self.assertEqual(os.environ["REQUESTS_CA_BUNDLE"], str(self.bundle))
        create_context.assert_called_once_with(cafile=str(self.bundle))

    def test_missing_environment_bundle_does_not_use_yaml_bundle(self):
        for value in (None, str(self.bundle.with_name("missing.pem"))):
            with self.subTest(value=value):
                settings.get_settings.cache_clear()
                if value is not None:
                    os.environ["CA_BUNDLE"] = value
                settings.get_settings()
                self.assertNotIn("SSL_CERT_FILE", os.environ)
                self.assertNotIn("REQUESTS_CA_BUNDLE", os.environ)

    def test_explicit_client_environment_is_preserved(self):
        os.environ.update(CA_BUNDLE=str(self.bundle), SSL_CERT_FILE="ssl.pem", REQUESTS_CA_BUNDLE="requests.pem")
        settings.get_settings()
        self.assertEqual(os.environ["SSL_CERT_FILE"], "ssl.pem")
        self.assertEqual(os.environ["REQUESTS_CA_BUNDLE"], "requests.pem")
