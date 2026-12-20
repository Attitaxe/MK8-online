"""(#428) Linux links fall back to GNU ld only when ld.lld cannot read the system's GCC runtime."""
from pathlib import Path
import sys
import tempfile
import unittest
from unittest import mock

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT/'toolchain'))
import host  # noqa: E402

ARGS = ['clang++', '--target=x86_64-linux-gnu', '-fuse-ld=lld', '-rdynamic', '@host.rsp', '-o', 'mk8drecomp']
CACHYOS = ('host-link.log:\nld.lld: error: /usr/lib64/gcc/x86_64-pc-linux-gnu/16/libgcc.a: unknown file type\n'
           'clang++: error: linker command failed with exit code 1')


class LinkFallbackTests(unittest.TestCase):
    def link(self, outcomes, which=lambda name: '/usr/bin/' + name):
        calls = []

        def run(args, log, env):
            calls.append(list(args))
            outcome = outcomes[len(calls) - 1]
            log.write_bytes(f'attempt {len(calls)}'.encode())
            if outcome:
                raise ValueError(outcome)

        with tempfile.TemporaryDirectory() as folder, mock.patch.object(host, 'run', run):
            log = Path(folder)/'host-link.log'
            try:
                host.link_linux(ARGS, log, {}, which=which)
                error = None
            except ValueError as raised:
                error = str(raised)
            return calls, error, log.read_bytes() if log.exists() else b''

    def test_working_lld_is_used_alone(self):
        calls, error, _ = self.link([None])
        self.assertIsNone(error)
        self.assertEqual(calls, [ARGS])

    def test_unreadable_gcc_runtime_retries_with_gnu_ld(self):
        calls, error, _ = self.link([CACHYOS, None])
        self.assertIsNone(error)
        self.assertEqual(len(calls), 2)
        self.assertIn('-fuse-ld=bfd', calls[1])
        self.assertNotIn('-fuse-ld=lld', calls[1])
        self.assertEqual([a for a in calls[1] if a != '-fuse-ld=bfd'], [a for a in ARGS if a != '-fuse-ld=lld'])

    def test_other_link_errors_are_not_retried(self):
        calls, error, _ = self.link(['ld.lld: error: undefined symbol: foo'])
        self.assertEqual(len(calls), 1)
        self.assertIn('undefined symbol', error)

    def test_without_gnu_ld_the_lld_error_stays(self):
        calls, error, _ = self.link([CACHYOS], which=lambda name: None)
        self.assertEqual(len(calls), 1)
        self.assertIn('unknown file type', error)

    def test_both_failures_are_reported_and_logged(self):
        calls, error, log = self.link([CACHYOS, 'ld.bfd: cannot find -lSDL3'])
        self.assertEqual(len(calls), 2)
        self.assertIn('unknown file type', error)
        self.assertIn('cannot find -lSDL3', error)
        self.assertEqual(log, b'attempt 1\n--- ld.bfd ---\nattempt 2')


if __name__ == '__main__':
    unittest.main()
