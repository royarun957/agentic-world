import os
import sys
import unittest
from pathlib import Path
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import app  # noqa: E402


class LaunchTests(unittest.TestCase):
    def test_hosted_launch_uses_render_port_and_binds_all_interfaces(self):
        with (
            patch.dict(os.environ, {"PORT": "10000", "GRADIO_SERVER_NAME": "127.0.0.1"}),
            patch.object(app, "build_ui") as build_ui,
        ):
            app.launch()

        build_ui.assert_called_once_with(app.chat)
        options = build_ui.return_value.launch.call_args.kwargs
        self.assertEqual(options["server_port"], 10000)
        self.assertEqual(options["server_name"], "0.0.0.0")

    def test_local_launch_leaves_gradio_server_defaults_unchanged(self):
        with (
            patch.dict(os.environ, {}, clear=True),
            patch.object(app, "build_ui") as build_ui,
        ):
            app.launch()

        options = build_ui.return_value.launch.call_args.kwargs
        self.assertNotIn("server_port", options)
        self.assertNotIn("server_name", options)
