"""One writer per generated file (SYSTEM/SCHEMA.md): `log-line --is-writer` answers "am I the
writer host?", and regen-all.sh run off the writer hands the run to the writer over ssh (a fake
ssh here) or fails loudly. Run: python3 -m unittest discover -s SYSTEM/bin/tests"""
import os
import shutil
import stat
import subprocess
import tempfile
import time
import unittest
from pathlib import Path

BIN = Path(__file__).resolve().parent.parent

# Stands in for `ssh [opts] <target> <command>`: logs the call; "down" fails like an unreachable
# host (exit 255). The writer's vault path (FAKE_REMOTE_PATH) is mapped onto the local temp vault,
# so a read of the sync token runs locally (shared folder = the "synced" vault) and the regen run
# is simulated by copying this host's sync token to its done token.
FAKE_SSH = """#!/usr/bin/env bash
cmd="${@: -1}"
printf '%s\\n' "$*" >> "$FAKE_SSH_LOG"
[ "$FAKE_SSH_MODE" = down ] && exit 255
[ "$FAKE_SSH_MODE" = cmdfail ] && exit 1
bash -n -c "$cmd" || exit 99   # the command the writer's shell would parse must parse
inner="${cmd#*bash -lc '}"; inner="${inner%%'*}"; bash -n -c "$inner" || exit 98   # and so must the command inside
[ -n "$FAKE_REMOTE_PATH" ] && cmd="${cmd//$FAKE_REMOTE_PATH/$FAKE_VAULT}"
pat="sudo -n -H -u 'kb' "; cmd="${cmd//"$pat"/}"   # no real sudo in tests
cmd="${cmd//bash -lc/bash -c}"        # no login profile in tests
[ "$FAKE_SSH_MODE" = noisy ] && echo "welcome from a chatty profile"
[ "$FAKE_SSH_MODE" = nonl ] && printf "no newline here: "
case "$cmd" in
  *REGEN_LOCAL=1*)
    [ "$FAKE_SSH_MODE" = nosync ] && exit 0
    [ "$FAKE_SSH_MODE" = runfail ] && exit 3
    cp "$FAKE_VAULT/SYSTEM/.sync/regen-sync-token.laptop" "$FAKE_VAULT/SYSTEM/.sync/regen-done-token.laptop"; exit 0 ;;
  *) bash -c "$cmd" ;;
esac
"""


class Base(unittest.TestCase):
    def tmp(self, prefix):
        d = Path(tempfile.mkdtemp(prefix=prefix))
        self.addCleanup(shutil.rmtree, d, ignore_errors=True)
        return d

    def vault(self, conf="host=writer-box\nssh=fake-writer\n"):
        v = self.tmp("writerv-")
        (v / "SYSTEM/bin").mkdir(parents=True)
        for name in ("regen-all.sh", "log-line"):
            shutil.copy(BIN / name, v / "SYSTEM/bin" / name)
        if conf is not None:
            (v / "SYSTEM/writer-host.conf").write_text(conf)
        return v


class IsWriter(Base):
    def run_it(self, v, host):
        env = dict(os.environ, LOG_LINE_HOST=host)
        return subprocess.run(["python3", str(v / "SYSTEM/bin/log-line"), "--is-writer"],
                              capture_output=True, text=True, env=env)

    def test_writer_host_is_the_writer(self):
        r = self.run_it(self.vault(), "writer-box")
        self.assertEqual((r.returncode, r.stdout.strip()), (0, "writer-box"))

    def test_other_host_is_not_and_names_the_writer(self):
        r = self.run_it(self.vault(), "laptop")
        self.assertEqual((r.returncode, r.stdout.strip()), (1, "writer-box"))

    def test_no_conf_means_every_host_is_the_writer(self):
        r = self.run_it(self.vault(conf=None), "laptop")
        self.assertEqual((r.returncode, r.stdout.strip()), (0, ""))

    def test_is_writer_never_writes_the_log(self):
        v = self.vault()
        self.run_it(v, "laptop")
        self.assertFalse((v / "SYSTEM/log.md").exists())
        self.assertFalse((v / "SYSTEM/log.d").exists())


class RegenOnWriter(Base):
    def run_regen(self, v, host, mode="up", wait="2", **extra):
        fake = self.tmp("fakessh-")
        for name, body in (("ssh", FAKE_SSH), ("uv", "#!/bin/sh\nexit 0\n")):  # uv: keep local runs quiet
            (fake / name).write_text(body)
            (fake / name).chmod((fake / name).stat().st_mode | stat.S_IEXEC)
        log = fake / "calls.log"
        env = {k: val for k, val in os.environ.items() if k != "REGEN_LOCAL"}
        env.update(PATH=f"{fake}:{os.environ['PATH']}", LOG_LINE_HOST=host, FAKE_SSH_MODE=mode,
                   FAKE_SSH_LOG=str(log), FAKE_VAULT=str(v), FAKE_REMOTE_PATH="", REGEN_WAIT_S=wait)
        env.update(extra)
        r = subprocess.run(["bash", str(v / "SYSTEM/bin/regen-all.sh")], capture_output=True, text=True, env=env)
        calls = log.read_text().splitlines() if log.exists() else []
        return r, calls

    def test_off_writer_runs_there_and_waits_for_the_outputs(self):
        v = self.vault()
        r, calls = self.run_regen(v, "laptop")
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        self.assertIn("regenerating there", r.stdout)
        self.assertIn("outputs synced back from writer-box", r.stdout)
        self.assertNotIn("== .claude mirrors ==", r.stdout)  # nothing ran locally
        self.assertTrue(all("fake-writer" in c for c in calls))
        self.assertTrue(any("REGEN_LOCAL=1" in c for c in calls))
        self.assertFalse(any("sudo" in c for c in calls))
        self.assertTrue((v / "SYSTEM/.sync/regen-sync-token.laptop").exists())  # per-host token

    def test_path_key_names_the_vault_on_the_writer(self):
        v = self.vault("host=writer-box\nssh=fake-writer\npath=/srv/kb vault\n")
        r, calls = self.run_regen(v, "laptop", FAKE_REMOTE_PATH="/srv/kb vault")
        self.assertEqual(r.returncode, 0, r.stdout)
        self.assertTrue(calls and all("/srv/kb vault" in c for c in calls))
        self.assertFalse(any(str(v) in c for c in calls))

    def test_user_key_switches_account_on_the_writer(self):
        v = self.vault("host=writer-box\nssh=fake-writer\nuser=kb\n")
        _, calls = self.run_regen(v, "laptop")
        run = [c for c in calls if "REGEN_LOCAL=1" in c][0]
        self.assertIn("sudo -n -H -u 'kb'", run)

    def test_user_key_also_wraps_the_token_check(self):
        v = self.vault("host=writer-box\nssh=fake-writer\nuser=kb\n")
        r, calls = self.run_regen(v, "laptop")
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        self.assertTrue(calls and all("sudo -n -H -u 'kb'" in c for c in calls))

    def test_account_switch_failure_fails_at_once(self):
        v = self.vault("host=writer-box\nssh=fake-writer\nuser=kb\n")
        r, calls = self.run_regen(v, "laptop", mode="cmdfail", wait="90")
        self.assertEqual(r.returncode, 1)
        self.assertIn("can't run commands on writer-box as kb", r.stdout)
        self.assertEqual(len(calls), 1)

    def test_chatty_login_profile_does_not_break_the_handshake(self):
        r, _ = self.run_regen(self.vault(), "laptop", mode="noisy")
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        self.assertIn("outputs synced back", r.stdout)

    def test_profile_output_without_newline_still_matches(self):
        r, _ = self.run_regen(self.vault(), "laptop", mode="nonl")
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)

    def test_quote_in_this_vaults_path_gets_the_right_hint(self):
        v = self.vault("host=writer-box\nssh=fake-writer\n")
        q = v.parent / (v.name + "-it's")
        v.rename(q)
        self.addCleanup(shutil.rmtree, q, ignore_errors=True)
        r, calls = self.run_regen(q, "laptop")
        self.assertEqual((r.returncode, calls), (1, []))
        self.assertIn("move the vault to a plain path", r.stdout)

    def test_ssh_never_reads_the_callers_stdin(self):
        _, calls = self.run_regen(self.vault(), "laptop")
        self.assertTrue(calls and all(c.startswith("-n ") for c in calls))

    def test_leading_zero_wait_is_fine(self):
        r, _ = self.run_regen(self.vault(), "laptop", wait="08")
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)

    def test_ssh_defaults_to_the_host_name(self):
        v = self.vault("host=writer-box\n")
        _, calls = self.run_regen(v, "laptop")
        self.assertTrue(calls)
        self.assertTrue(all("writer-box" in c and "fake-writer" not in c for c in calls))

    def test_unreachable_writer_fails_at_once(self):
        v = self.vault()
        t = time.monotonic()
        r, calls = self.run_regen(v, "laptop", mode="down", wait="90")
        self.assertLess(time.monotonic() - t, 10)
        self.assertEqual(r.returncode, 1)
        self.assertIn("FAIL  regen-all: can't reach writer-box", r.stdout)
        self.assertEqual(len(calls), 1)
        self.assertNotIn("== .claude mirrors ==", r.stdout)

    def test_token_never_arriving_is_a_declared_failure(self):
        v = self.vault("host=writer-box\nssh=fake-writer\npath=/elsewhere\n")  # path not mapped: cat finds nothing
        r, _ = self.run_regen(v, "laptop")
        self.assertEqual(r.returncode, 1)
        self.assertIn("hasn't received this host's token", r.stdout)

    def test_failed_run_on_the_writer_is_reported(self):
        r, _ = self.run_regen(self.vault(), "laptop", mode="runfail")
        self.assertEqual(r.returncode, 3)
        self.assertIn("FAIL  regen-all: the run on writer-box failed (exit 3)", r.stdout)

    def test_outputs_not_synced_back_warns(self):
        r, _ = self.run_regen(self.vault(), "laptop", mode="nosync")
        self.assertEqual(r.returncode, 0)
        self.assertIn("WARN  regen-all: ran on writer-box", r.stdout)

    def test_unsafe_values_are_refused_before_any_ssh(self):
        cases = {
            "host=writer-box\npath=/srv/it's\n": "path= in SYSTEM/writer-host.conf",
            "host=writer-box\nuser=kb;rm\n": "user=",
            "host=writer-box\nssh=-oProxyCommand=x\n": "ssh=",
        }
        for conf, word in cases.items():
            with self.subTest(conf=conf):
                r, calls = self.run_regen(self.vault(conf), "laptop")
                self.assertEqual(r.returncode, 1)
                self.assertIn(word, r.stdout)
                self.assertEqual(calls, [])
        r, calls = self.run_regen(self.vault(), "laptop", wait="soon")
        self.assertEqual((r.returncode, calls), (1, []))
        self.assertIn("REGEN_WAIT_S", r.stdout)

    def test_writer_host_no_conf_and_regen_local_run_here(self):
        for label, conf, host, extra in (("writer", "host=writer-box\n", "writer-box", {}),
                                         ("no conf", None, "laptop", {}),
                                         ("REGEN_LOCAL", "host=writer-box\n", "laptop", {"REGEN_LOCAL": "1"})):
            with self.subTest(label):
                r, calls = self.run_regen(self.vault(conf), host, **extra)
                self.assertEqual(calls, [])
                self.assertIn("== .claude mirrors ==", r.stdout)
                self.assertNotIn("regenerating there", r.stdout)


if __name__ == "__main__":
    unittest.main()
