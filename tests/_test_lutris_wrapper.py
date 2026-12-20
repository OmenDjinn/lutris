import importlib.machinery
import importlib.util
import os
import os.path
import shutil
import subprocess
import sys
import tempfile
import time
import unittest

if os.path.isfile("share/lutris/bin/lutris-wrapper"):
    lutris_wrapper_bin = "share/lutris/bin/lutris-wrapper"
else:
    lutris_wrapper_bin = "lutris-wrapper"


class LutrisWrapperTestCase(unittest.TestCase):
    def test_excluded_initial_process(self):
        "Test that an excluded process that starts a monitored process works"
        env = os.environ.copy()
        env["PYTHONPATH"] = ":".join(sys.path)
        # run the lutris-wrapper with a bash subshell. bash is "excluded"
        wrapper_proc = subprocess.Popen(
            [
                sys.executable,
                lutris_wrapper_bin,
                "title",
                "0",
                "1",
                "bash",
                "bash",
                "-c",
                "echo Hello World; exec 1>&-; while sleep infinity; do true; done",
            ],
            stdin=subprocess.DEVNULL,
            stdout=subprocess.PIPE,
            env=env,
        )
        try:
            # Wait for the "Hello World" message that indicates that the process
            # tree has started. This message arrives on stdout.
            for line in wrapper_proc.stdout:
                if line.strip() == b"Hello World":
                    # We found the output we're looking for.
                    break
            else:
                self.fail("stdout EOF unexpectedly")

            # Wait a short while to see if lutris-wrapper will exit (it shouldn't)
            try:
                wrapper_proc.wait(0.5)
            except subprocess.TimeoutExpired:
                # as expected, the process is still alive.
                pass
            else:
                # the test failed because the process exited for some reason.
                self.fail("Process exited unexpectedly")
        finally:
            if wrapper_proc.returncode is None:
                wrapper_proc.terminate()
                wrapper_proc.wait(30)
            wrapper_proc.stdout.close()

    def test_cleanup_children(self):
        "Test that nonresponsive child processes can be killed with 2x sigterm"
        env = os.environ.copy()
        env["PYTHONPATH"] = ":".join(sys.path)
        # First, we run the lutris-wrapper with a bash subshell which ignores
        # SIGTERMs, emits a message to indicate readiness, and then closes
        # stdout.
        wrapper_proc = subprocess.Popen(
            [
                sys.executable,
                lutris_wrapper_bin,
                "title",
                "0",
                "0",
                "bash",
                "-c",
                "trap '' SIGTERM; echo Hello World; exec 1>&-; while sleep infinity; do true; done",
            ],
            stdin=subprocess.DEVNULL,
            stdout=subprocess.PIPE,
            env=env,
        )
        try:
            # Wait for the "Hello World" message that indicates that the process
            # tree has started. This message arrives on stdout.
            for line in wrapper_proc.stdout:
                if line.strip() == b"Hello World":
                    # We found the output we're looking for.
                    break
            else:
                self.fail("stdout EOF unexpectedly")

            # Send first SIGTERM
            wrapper_proc.terminate()

            # Wait for confirmation that lutris-wrapper got our signal.
            for line in wrapper_proc.stdout:
                if line.strip() == b"--terminated processes--":
                    break
            else:
                self.fail("stdout EOF unexpectedly")

            wrapper_proc.stdout.close()  # don't need this anymore.

            # Wait a short while to see if lutris-wrapper will exit (it shouldn't)
            try:
                wrapper_proc.wait(0.5)
            except subprocess.TimeoutExpired:
                # as expected, the process is still alive.
                pass
            else:
                # the test failed because the process exited for some reason.
                self.fail("Process exited unexpectedly")

            # Send second SIGTERM
            wrapper_proc.terminate()

            # verify that lutris-wrapper closes.
            wrapper_proc.wait(30)
        finally:
            if wrapper_proc.returncode is None:
                wrapper_proc.kill()
                wrapper_proc.wait(30)
            wrapper_proc.stdout.close()

    def test_return_code(self):
        "Test that the exit code, not the raw wait status, is written and returned"
        cases = [("exit 0", "0", 0), ("exit 3", "3", 3), ("kill -9 $$", "-9", 128 + 9)]
        with tempfile.TemporaryDirectory() as tmpdir:
            for script, expected_file, expected_exit in cases:
                with self.subTest(script=script):
                    return_code_path = os.path.join(tmpdir, "return-code")
                    env = os.environ.copy()
                    env["PYTHONPATH"] = ":".join(sys.path)
                    env["LUTRIS_RETURN_CODE_FILE"] = return_code_path
                    wrapper_proc = subprocess.run(
                        [sys.executable, lutris_wrapper_bin, "title", "0", "0", "sh", "-c", script],
                        stdin=subprocess.DEVNULL,
                        stdout=subprocess.DEVNULL,
                        env=env,
                        timeout=30,
                    )
                    with open(return_code_path, encoding="utf-8") as return_code_file:
                        self.assertEqual(return_code_file.read(), expected_file)
                    self.assertEqual(wrapper_proc.returncode, expected_exit)

    def test_return_code_of_a_child_that_exits_at_once(self):
        "Test that the exit code is not lost when Popen is slow to return after the game has already exited"
        # Slow down Popen() after the child exists, so the child is already a zombie when
        # Popen() returns. If the wrapper drops its Popen object, Popen.__del__ reaps the
        # child and the wrapper never sees the exit code.
        sitecustomize = (
            "import subprocess, time\n"
            "_orig = subprocess.Popen._execute_child\n"
            "def _slow(self, *args, **kwargs):\n"
            "    _orig(self, *args, **kwargs)\n"
            "    time.sleep(0.3)\n"
            "subprocess.Popen._execute_child = _slow\n"
        )
        with tempfile.TemporaryDirectory() as tmpdir:
            if ":" in tmpdir:
                self.skipTest("PYTHONPATH cannot hold a directory name with a colon")
            with open(os.path.join(tmpdir, "sitecustomize.py"), "w", encoding="utf-8") as f:
                f.write(sitecustomize)
            return_code_path = os.path.join(tmpdir, "return-code")
            env = os.environ.copy()
            env["PYTHONPATH"] = ":".join([tmpdir] + sys.path)
            env["LUTRIS_RETURN_CODE_FILE"] = return_code_path
            wrapper_proc = subprocess.run(
                [sys.executable, lutris_wrapper_bin, "title", "0", "0", "sh", "-c", "exit 3"],
                stdin=subprocess.DEVNULL,
                stdout=subprocess.DEVNULL,
                env=env,
                timeout=30,
            )
            with open(return_code_path, encoding="utf-8") as return_code_file:
                self.assertEqual(return_code_file.read(), "3")
            self.assertEqual(wrapper_proc.returncode, 3)


def load_wrapper_module():
    """Load the lutris-wrapper script as a module, without running main()"""
    loader = importlib.machinery.SourceFileLoader("lutris_wrapper_under_test", lutris_wrapper_bin)
    spec = importlib.util.spec_from_loader(loader.name, loader)
    module = importlib.util.module_from_spec(spec)
    loader.exec_module(module)
    return module


class ProcessWatcherTestCase(unittest.TestCase):
    def test_process_scan(self):
        "Test the wrapper's process scan: odd names, excluded names, zombies and missing processes"
        sleep_bin = shutil.which("sleep")
        if not sleep_bin:
            self.skipTest("no sleep command")
        wrapper = load_wrapper_module()
        odd_name = "a (b) [c] d e f gh"  # longer than the 15 characters that /proc keeps
        children = []
        with tempfile.TemporaryDirectory() as tmpdir:
            os.symlink(sleep_bin, os.path.join(tmpdir, odd_name))
            odd = subprocess.Popen([os.path.join(tmpdir, odd_name), "30"])
            children.append(odd)
            zombie = subprocess.Popen(["true"])  # never waited for, so it stays a zombie
            children.append(zombie)
            try:
                deadline = time.time() + 10
                while wrapper.ProcessWatcher.get_name_and_state(zombie.pid)[1] != "Z":
                    self.assertLess(time.time(), deadline, "the child did not become a zombie")
                    time.sleep(0.05)
                name, state = wrapper.ProcessWatcher.get_name_and_state(odd.pid)
                self.assertEqual(name, odd_name[:15])
                self.assertNotEqual(state, "Z")
                self.assertEqual(wrapper.ProcessWatcher.get_name_and_state(2**30), (None, None))

                # Only these two children are checked: the test runner may have others
                def watched(include, exclude):
                    return list(wrapper.ProcessWatcher(include, exclude).iterate_processes())

                watcher = wrapper.ProcessWatcher([], [])
                self.assertIn(zombie.pid, list(watcher.iterate_children()))
                self.assertIn(odd.pid, watched([], []))
                self.assertNotIn(zombie.pid, watched([], []))
                self.assertTrue(watcher.is_alive())

                self.assertNotIn(odd.pid, watched([], [odd_name]))
                self.assertIn(odd.pid, watched([odd_name], [odd_name]))
                # names from /proc are cut to 15 characters, so the list entries are cut too
                self.assertNotIn(odd.pid, watched([], [odd_name[:15] + "xyz"]))
                self.assertIn(odd.pid, watched([], [odd_name[:14]]))
            finally:
                for child in children:
                    child.kill()
                    child.wait()
        self.assertNotIn(odd.pid, list(wrapper.ProcessWatcher([], []).iterate_processes()))
