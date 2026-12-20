import json
import subprocess
from unittest import TestCase
from unittest.mock import patch

from lutris.util.graphics import vkquery

ANSWER = {"supported": True, "api_version": 4202496, "devices": [["Some GPU", 4202496]]}


class TestVkQuery(TestCase):
    def setUp(self):
        vkquery._query.cache_clear()

    def tearDown(self):
        vkquery._query.cache_clear()

    def test_answer_comes_from_the_child_process(self):
        done = subprocess.CompletedProcess([], 0, stdout=json.dumps(ANSWER), stderr="")
        with patch.object(vkquery.subprocess, "run", return_value=done) as run:
            with patch.object(vkquery, "_query_in_process") as in_process:
                self.assertTrue(vkquery.is_vulkan_supported())
                self.assertEqual(vkquery.get_vulkan_api_version(), 4202496)
                self.assertEqual(vkquery.get_device_info(), [vkquery.DeviceInfo("Some GPU", 4202496)])
        run.assert_called_once()  # asked once, then cached
        in_process.assert_not_called()

    def test_falls_back_to_this_process_when_the_child_fails(self):
        failures = (
            subprocess.CalledProcessError(-11, "python"),
            subprocess.TimeoutExpired("python", 30),
            OSError("no python"),
            subprocess.CompletedProcess([], 0, stdout="driver noise", stderr=""),
            subprocess.CompletedProcess([], 0, stdout="5", stderr=""),  # valid JSON, wrong shape
            subprocess.CompletedProcess([], 0, stdout="{}", stderr=""),
        )
        for failure in failures:
            vkquery._query.cache_clear()
            kwargs = (
                {"return_value": failure}
                if isinstance(failure, subprocess.CompletedProcess)
                else {"side_effect": failure}
            )
            with patch.object(vkquery.subprocess, "run", **kwargs):
                with patch.object(vkquery, "_query_in_process", return_value=ANSWER) as in_process:
                    self.assertTrue(vkquery.is_vulkan_supported(), failure)
            in_process.assert_called_once()
