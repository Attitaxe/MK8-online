"""(#424) A generator process that ends with a fault while modules run in parallel is retried on its own."""
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from unittest import mock

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT/'toolchain'))
from recompiler import generate as generator  # noqa: E402

FAULT = 0xC0000409  # what python.exe returned in #424 (Windows fail-fast / abort)
PROFILE = {"modules": {"main": "0x7000000000", "sdk": "0x7004000000", "subsdk0": "0x7008000000"},
           "module_window_bytes": 64 << 20, "simd": "c"}


class GenerateRetryTests(unittest.TestCase):
    def generate(self, outcomes):
        """outcomes: module -> list of return codes, one per gen.py run (0 = generated)."""
        runs = []

        def run(args, cwd=None, check=False):
            name, stage = args[2], Path(args[5])
            runs.append(name)
            code = outcomes[name].pop(0)
            stage.mkdir(parents=True)
            (stage/'partial.c').write_text('// interrupted')
            if code:
                raise subprocess.CalledProcessError(code, args)
            (stage/'partial.c').unlink()
            (stage/(name + '_table.c')).write_text('const int f_fn_count = 1;')
            return subprocess.CompletedProcess(args, 0)

        with tempfile.TemporaryDirectory() as folder:
            folder = Path(folder)
            (folder/'tools').mkdir()
            (folder/'tools/gen.py').write_text('# stub')
            (folder/'exefs').mkdir()
            for name in PROFILE["modules"]:
                (folder/'exefs'/name).write_bytes(name.encode())
            output = folder/'generated'
            with mock.patch.object(generator, 'validate_nso', lambda path, window: 'id'), \
                    mock.patch.object(generator.subprocess, 'run', run), \
                    mock.patch.object(generator.os, 'cpu_count', lambda: 8):
                try:
                    result, error = generator.generate(folder, folder/'exefs', output, PROFILE), None
                except subprocess.CalledProcessError as raised:
                    result, error = None, raised
            leftovers = sorted(p.name for p in output.glob('*-pending-*'))
            published = sorted(p.name for p in output.iterdir() if p.is_dir())
        return runs, result, error, leftovers, published

    def test_parallel_fault_is_retried_alone(self):
        runs, result, error, leftovers, published = self.generate({"main": [FAULT, 0], "sdk": [0], "subsdk0": [0]})
        self.assertIsNone(error)
        self.assertEqual(list(result), ["main", "sdk", "subsdk0"])
        self.assertEqual(runs.count("main"), 2)
        self.assertEqual(runs[-1], "main")  # after the others finished
        self.assertEqual(leftovers, [])
        self.assertEqual(published, ["main", "sdk", "subsdk0"])

    def test_negative_signal_is_also_a_fault(self):
        runs, result, error, _, _ = self.generate({"main": [0], "sdk": [-11, 0], "subsdk0": [0]})
        self.assertIsNone(error)
        self.assertEqual(runs.count("sdk"), 2)

    def test_reported_error_is_not_retried(self):
        runs, result, error, leftovers, _ = self.generate({"main": [1], "sdk": [0], "subsdk0": [0]})
        self.assertEqual(error.returncode, 1)
        self.assertEqual(runs.count("main"), 1)
        self.assertEqual(leftovers, [])

    def test_second_fault_stops_the_build(self):
        with mock.patch('builtins.print') as printed:
            runs, result, error, leftovers, _ = self.generate({"main": [FAULT, FAULT], "sdk": [0], "subsdk0": [0]})
        self.assertEqual(error.returncode, FAULT)
        self.assertEqual(runs.count("main"), 2)
        self.assertEqual(leftovers, [])
        messages = [call.args[0] for call in printed.call_args_list if call.args]
        self.assertIn(generator.RETRY_ALONE, messages)
        self.assertIn(generator.CRASHED_AGAIN, messages)


if __name__ == '__main__':
    unittest.main()
