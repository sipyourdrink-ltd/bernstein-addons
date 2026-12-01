from __future__ import annotations

import json
import os
import stat
import unittest

from _support import WorkspaceCase, run_cli
from bernstein.core.replay.run_receipt import verify_run_receipt

from bernstein_broadcast import asrun, attest
from bernstein_broadcast.gate import BroadcastScheduleGate
from bernstein_broadcast.schedule import read_day


class KeyCustodyTests(WorkspaceCase):
    def test_keygen_writes_0600_pem_and_jwks(self) -> None:
        priv = self.root / "keys" / "station.pem"
        pub = self.root / "keys" / "station.pub.pem"
        jwks = self.root / "keys" / "bernstein-keys.json"
        code, out, err = run_cli(
            "keygen",
            "--private-out",
            str(priv),
            "--public-out",
            str(pub),
            "--jwks-out",
            str(jwks),
            "--kid",
            "test-station-1",
        )
        self.assertEqual(code, 0, err)
        self.assertIn("kid=test-station-1", out)
        if os.name == "posix":
            self.assertEqual(stat.S_IMODE(priv.stat().st_mode), 0o600)
        doc = json.loads(jwks.read_text(encoding="utf-8"))
        self.assertEqual(doc["keys"][0]["kid"], "test-station-1")
        self.assertEqual(doc["keys"][0]["crv"], "Ed25519")
        # Refuses overwrite without --force
        code2, _, err2 = run_cli("keygen", "--private-out", str(priv))
        self.assertEqual(code2, 2)
        self.assertIn("overwrite", err2)

    @unittest.skipUnless(os.name == "posix", "POSIX file mode check")
    def test_world_readable_private_key_is_refused(self) -> None:
        priv = self.root / "keys" / "leaky.pem"
        attest.generate_keypair_files(priv)
        os.chmod(priv, 0o644)
        with self.assertRaises(attest.AttestError) as ctx:
            attest.load_signer_from_file(priv)
        self.assertIn("0600", str(ctx.exception))

    def test_env_signer_loads_and_scrubs_env(self) -> None:
        priv = self.root / "keys" / "env.pem"
        attest.generate_keypair_files(priv, kid="env-kid")
        pem_text = priv.read_text(encoding="utf-8").strip().replace("\n", "\\n")
        var = "TEST_BCAST_ED25519_KEY"
        os.environ[var] = pem_text
        try:
            signer = attest.load_signer_from_env(var, kid="env-kid")
            self.assertNotIn(var, os.environ)
            self.assertEqual(signer.kid, "env-kid")
        finally:
            os.environ.pop(var, None)

    def test_env_signer_scrubs_env_on_failed_load(self) -> None:
        var = "TEST_BCAST_BAD_ED25519_KEY"
        for bad_payload in ("raw:not-hex!!", "rawb64:%%%bad%%%", "-----BEGIN PRIVATE KEY-----\nbad\n", "   "):
            os.environ[var] = bad_payload
            with self.assertRaises(attest.AttestError):
                attest.load_signer_from_env(var)
            self.assertNotIn(var, os.environ, f"failed load leaked env var for payload {bad_payload!r}")

    @unittest.skipUnless(hasattr(os, "symlink"), "OS symlink support required")
    def test_keygen_and_load_refuse_symlinks(self) -> None:
        real_target = self.root / "keys" / "real.txt"
        real_target.parent.mkdir(parents=True, exist_ok=True)
        real_target.write_text("do-not-clobber", encoding="utf-8")
        sym_priv = self.root / "keys" / "sym.pem"
        sym_priv.symlink_to(real_target)
        with self.assertRaises(attest.AttestError) as ctx:
            attest.generate_keypair_files(sym_priv, force=True)
        self.assertIn("symlink", str(ctx.exception))
        self.assertEqual(real_target.read_text(encoding="utf-8"), "do-not-clobber")

        # Dangling symlink must also be refused
        dangling = self.root / "keys" / "dangling.pem"
        dangling.symlink_to(self.root / "keys" / "nonexistent-target.pem")
        with self.assertRaises(attest.AttestError):
            attest.generate_keypair_files(dangling, force=True)

        # Loading through a symlinked key path must also be refused
        valid_priv = self.root / "keys" / "valid.pem"
        attest.generate_keypair_files(valid_priv)
        sym_valid = self.root / "keys" / "sym-valid.pem"
        sym_valid.symlink_to(valid_priv)
        with self.assertRaises(attest.AttestError):
            attest.load_signer_from_file(sym_valid)


class AttestAndVerifyTests(WorkspaceCase):
    def setUp(self) -> None:
        super().setUp()
        self.compile(2)
        self.day = read_day(self.out, "2026-01-05")
        self.log = self.out / "asrun.jsonl"
        for idx in range(5):
            it = self.day["items"][idx]
            offset = 0 if idx != 2 else 12
            asrun.append_entry(self.out, self.log, it["h"], it["t"] + offset, it["t"] + offset + it["d"])
        self.priv = self.root / "keys" / "station.pem"
        self.pub = self.root / "keys" / "station.pub.pem"
        self.jwks = self.root / "keys" / "bernstein-keys.json"
        self.signer = attest.generate_keypair_files(
            self.priv, public_pem_out=self.pub, jwks_out=self.jwks, kid="patefona-test-2026"
        )

    def test_attest_roundtrip_verifies_with_bernstein_core_and_cli(self) -> None:
        silences = self.root / "silences.jsonl"
        silences.write_text(
            json.dumps(
                {
                    "epoch": self.day["start"] + 120,
                    "event": "silence_end",
                    "mount": "/radio-eu.mp3",
                    "duration_s": 2.5,
                }
            )
            + "\n",
            encoding="utf-8",
        )
        aircheck_seg = self.root / "00-eu.opus"
        aircheck_seg.write_bytes(b"OggS-simulated-opus-aircheck-segment")

        receipt_path = self.out / "receipts" / "2026-01-05.receipt.json"
        code, out, err = run_cli(
            "attest",
            "2026-01-05",
            "--station",
            str(self.station),
            "--out",
            str(self.out),
            "--key-file",
            str(self.priv),
            "--kid",
            "patefona-test-2026",
            "--silences",
            str(silences),
            "--aircheck",
            str(aircheck_seg),
            "--receipt-out",
            str(receipt_path),
        )
        self.assertEqual(code, 0, err)
        self.assertTrue(receipt_path.is_file())

        # Byte-deterministic across a second run
        second = attest.attest_day(
            station_path=self.station,
            schedule_dir=self.out,
            day_date="2026-01-05",
            signer=self.signer,
            silences_path=silences,
            aircheck_files=[aircheck_seg],
        )
        self.assertEqual(receipt_path.read_bytes(), second.receipt_bytes)

        # Direct Bernstein core `verify_run_receipt` check (with pinned PEM)
        core_res = verify_run_receipt(receipt_path.read_bytes(), public_key_pem=self.pub.read_bytes())
        self.assertTrue(core_res.ok, core_res.errors)
        self.assertEqual(core_res.status, "ok")

        # CLI `verify-receipt` with JWKS + live workspace files
        v_code, v_out, v_err = run_cli(
            "verify-receipt",
            str(receipt_path),
            "--public-key",
            str(self.jwks),
            "--station",
            str(self.station),
            "--out",
            str(self.out),
            "--silences",
            str(silences),
        )
        self.assertEqual(v_code, 0, v_err)
        self.assertIn("status=ok", v_out)

    def test_tampered_asrun_fails_both_attest_and_verify_receipt(self) -> None:
        receipt_path = self.out / "receipts" / "2026-01-05.receipt.json"
        attest.attest_day(
            station_path=self.station,
            schedule_dir=self.out,
            day_date="2026-01-05",
            signer=self.signer,
            output_path=receipt_path,
        )

        # 1. Tamper embedded slot_aired journal row inside the receipt -> fails at exact divergent step
        doc = json.loads(receipt_path.read_text(encoding="utf-8"))
        doc["journal"]["events"][3]["deviation_ms"] = -9999
        tampered_bytes = (json.dumps(doc, sort_keys=True, separators=(",", ":")) + "\n").encode("utf-8")
        res_embedded = attest.verify_day_receipt(tampered_bytes, public_key_path=self.pub)
        self.assertFalse(res_embedded.ok)
        self.assertEqual(res_embedded.status, "tampered")
        self.assertEqual(res_embedded.divergent_step, 3)

        # 2. Tamper on-disk asrun.jsonl row -> `attest` refuses AND `verify-receipt --out` fails
        lines = self.log.read_text(encoding="utf-8").splitlines()
        edited = json.loads(lines[2])
        edited["deviation_s"] = 0
        lines[2] = json.dumps(edited, sort_keys=True, separators=(",", ":"))
        self.log.write_text("\n".join(lines) + "\n", encoding="utf-8")

        with self.assertRaises(attest.AttestError) as ctx:
            attest.attest_day(
                station_path=self.station,
                schedule_dir=self.out,
                day_date="2026-01-05",
                signer=self.signer,
            )
        self.assertIn("as-run chain broken", str(ctx.exception))

        res_disk = attest.verify_day_receipt(
            receipt_path,
            public_key_path=self.jwks,
            schedule_dir=self.out,
            station_path=self.station,
        )
        self.assertFalse(res_disk.ok)
        self.assertEqual(res_disk.status, "tampered")
        self.assertTrue(
            any("schedule/asrun/2026-01-05.jsonl" in e or "asrun.jsonl" in e for e in res_disk.errors),
            res_disk.errors,
        )

    def test_wrong_pinned_public_key_is_rejected(self) -> None:
        receipt_path = self.out / "receipts" / "2026-01-05.receipt.json"
        attest.attest_day(
            station_path=self.station,
            schedule_dir=self.out,
            day_date="2026-01-05",
            signer=self.signer,
            output_path=receipt_path,
        )
        other_priv = self.root / "keys" / "other.pem"
        other_pub = self.root / "keys" / "other.pub.pem"
        attest.generate_keypair_files(other_priv, public_pem_out=other_pub, kid="other-key")

        res = attest.verify_day_receipt(receipt_path, public_key_path=other_pub)
        self.assertFalse(res.ok)
        self.assertEqual(res.status, "tampered")
        self.assertIn("pinned public key", res.errors[0])

    def test_malformed_silences_line_fails_closed(self) -> None:
        bad_silences = self.root / "bad-silences.jsonl"
        bad_silences.write_text('{"epoch": 1767571300, "duration_s": 3}\n{not-json\n', encoding="utf-8")
        with self.assertRaises(attest.AttestError) as ctx:
            attest.attest_day(
                station_path=self.station,
                schedule_dir=self.out,
                day_date="2026-01-05",
                signer=self.signer,
                silences_path=bad_silences,
            )
        self.assertIn("line 2", str(ctx.exception))

    def test_missing_silences_file_raises_in_attest_and_verify(self) -> None:
        missing = self.root / "does-not-exist-silences.jsonl"
        with self.assertRaises(attest.AttestError) as ctx_a:
            attest.attest_day(
                station_path=self.station,
                schedule_dir=self.out,
                day_date="2026-01-05",
                signer=self.signer,
                silences_path=missing,
            )
        self.assertIn("silences file not found", str(ctx_a.exception))

        receipt_path = self.out / "receipts" / "2026-01-05.receipt.json"
        attest.attest_day(
            station_path=self.station,
            schedule_dir=self.out,
            day_date="2026-01-05",
            signer=self.signer,
            output_path=receipt_path,
        )
        with self.assertRaises(attest.AttestError) as ctx_v:
            attest.verify_day_receipt(receipt_path, public_key_path=self.jwks, silences_path=missing)
        self.assertIn("silences file not found", str(ctx_v.exception))

    def test_multiday_append_only_stability_across_days_and_gate(self) -> None:
        # Day 1: compile 2026-01-05 only, append day-1 as-run + silences, attest 2026-01-05
        sched = self.root / "multiday"
        code1, _, err1 = run_cli("compile", "--station", str(self.station), "--out", str(sched), "--days", "1")
        self.assertEqual(code1, 0, err1)
        d1 = read_day(sched, "2026-01-05")
        log = sched / "asrun.jsonl"
        it1_0, it1_1 = d1["items"][0], d1["items"][1]
        asrun.append_entry(sched, log, it1_0["h"], it1_0["t"], it1_0["t"] + it1_0["d"])
        asrun.append_entry(sched, log, it1_1["h"], it1_1["t"] + 2, it1_1["t"] + 2 + it1_1["d"])

        silences = self.root / "multiday-silences.jsonl"
        silences.write_text(
            json.dumps({"epoch": d1["start"] + 60, "event": "silence_end", "mount": "/eu", "duration_s": 1.5}) + "\n",
            encoding="utf-8",
        )

        r1_path = sched / "receipts" / "2026-01-05.receipt.json"
        r1 = attest.attest_day(
            station_path=self.station,
            schedule_dir=sched,
            day_date="2026-01-05",
            signer=self.signer,
            silences_path=silences,
            output_path=r1_path,
        )
        r1_initial_bytes = r1_path.read_bytes()
        self.assertEqual(r1.receipt_bytes, r1_initial_bytes)

        # Day 2: compile 2026-01-05..2026-01-06, append day-2 as-run + silences, attest 2026-01-06
        code2, _, err2 = run_cli("compile", "--station", str(self.station), "--out", str(sched), "--days", "2")
        self.assertEqual(code2, 0, err2)
        d2 = read_day(sched, "2026-01-06")
        it2_0 = d2["items"][0]
        asrun.append_entry(sched, log, it2_0["h"], it2_0["t"], it2_0["t"] + it2_0["d"])
        with silences.open("a", encoding="utf-8") as fh:
            s2 = {"epoch": d2["start"] + 90, "event": "silence_end", "mount": "/eu", "duration_s": 2.0}
            fh.write(json.dumps(s2) + "\n")

        # Re-attesting 2026-01-05 after 2026-01-06 rows exist must yield the exact same receipt bytes
        r1_after_d2 = attest.attest_day(
            station_path=self.station,
            schedule_dir=sched,
            day_date="2026-01-05",
            signer=self.signer,
            silences_path=silences,
        )
        self.assertEqual(r1_after_d2.receipt_bytes, r1_initial_bytes)

        r2_path = sched / "receipts" / "2026-01-06.receipt.json"
        attest.attest_day(
            station_path=self.station,
            schedule_dir=sched,
            day_date="2026-01-06",
            signer=self.signer,
            silences_path=silences,
            output_path=r2_path,
        )

        # Verify BOTH receipts against the 2-day schedule directory + silences + CLI
        for r_p in (r1_path, r2_path):
            ver = attest.verify_day_receipt(
                r_p,
                public_key_path=self.jwks,
                schedule_dir=sched,
                station_path=self.station,
                silences_path=silences,
            )
            self.assertTrue(ver.ok, f"{r_p.name} failed: {ver.errors}")
            self.assertEqual(ver.status, "ok")

        # Verify BOTH receipts + schedule files via BroadcastScheduleGate (`broadcast.json`)
        (self.root / "broadcast.json").write_text(
            json.dumps({"station": "station/station.json", "public_key": "keys/bernstein-keys.json"}),
            encoding="utf-8",
        )
        gate_res = BroadcastScheduleGate().run(
            [
                "multiday/index.json",
                "multiday/2026-01-05.json",
                "multiday/2026-01-06.json",
                "multiday/asrun.jsonl",
                "multiday/receipts/2026-01-05.receipt.json",
                "multiday/receipts/2026-01-06.receipt.json",
            ],
            self.root,
            "multiday",
            "verify both days",
        )
        self.assertEqual(gate_res.status, "pass", gate_res.details)

        # Mutate a 2026-01-05 row in asrun.jsonl -> 2026-01-05 receipt returns status="tampered"
        orig_log = log.read_text(encoding="utf-8")
        log_lines = orig_log.splitlines()
        row0 = json.loads(log_lines[1])
        row0["deviation_s"] = 999
        log_lines[1] = json.dumps(row0, sort_keys=True, separators=(",", ":"))
        log.write_text("\n".join(log_lines) + "\n", encoding="utf-8")
        tampered_asrun = attest.verify_day_receipt(
            r1_path, public_key_path=self.jwks, schedule_dir=sched, station_path=self.station
        )
        self.assertFalse(tampered_asrun.ok)
        self.assertEqual(tampered_asrun.status, "tampered")

        # Restore asrun.jsonl and mutate 2026-01-05's head in index.json -> status="tampered"
        log.write_text(orig_log, encoding="utf-8")
        self.edit_json(sched / "index.json", lambda idx: idx["days"][0].update(head="f" * 64))
        tampered_idx = attest.verify_day_receipt(
            r1_path, public_key_path=self.jwks, schedule_dir=sched, station_path=self.station
        )
        self.assertFalse(tampered_idx.ok)
        self.assertEqual(tampered_idx.status, "tampered")
        self.assertTrue(any("schedule/index/2026-01-05.json" in e for e in tampered_idx.errors), tampered_idx.errors)

    def test_gate_verifies_receipts_and_catches_tamper(self) -> None:
        (self.root / "broadcast.json").write_text(
            json.dumps({"station": "station/station.json", "public_key": "keys/bernstein-keys.json"}),
            encoding="utf-8",
        )
        receipt_rel = "schedule/receipts/2026-01-05.receipt.json"
        attest.attest_day(
            station_path=self.station,
            schedule_dir=self.out,
            day_date="2026-01-05",
            signer=self.signer,
            output_path=self.root / receipt_rel,
        )
        ok_res = BroadcastScheduleGate().run([receipt_rel], self.root, "t", "d")
        self.assertEqual(ok_res.status, "pass", ok_res.details)

        # Corrupt signature in receipt -> gate blocks
        r_path = self.root / receipt_rel
        doc = json.loads(r_path.read_text(encoding="utf-8"))
        doc["signing"]["signature_b64"] = "A" * 86 + "=="
        r_path.write_text(json.dumps(doc), encoding="utf-8")
        bad_res = BroadcastScheduleGate().run([receipt_rel], self.root, "t", "d")
        self.assertEqual(bad_res.status, "fail")
        self.assertTrue(bad_res.blocked)


if __name__ == "__main__":
    unittest.main()
