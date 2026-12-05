from pathlib import Path
import tempfile
import unittest

from rhino_slot_lease import LeaseConflict, LeaseLedger


def candidate(project, owner, slot, pid, port, role="main", scope="document"):
    return {
        "project": project,
        "owner": owner,
        "client": "codex",
        "router_id": owner + ":router",
        "role": role,
        "slot_id": slot,
        "rhino_pid": pid,
        "port": port,
        "document": "",
        "write_scope": scope,
    }


class LeaseLedgerTest(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.ledger = LeaseLedger(Path(self.temp.name))

    def tearDown(self):
        self.temp.cleanup()

    def test_claim_is_idempotent_and_can_be_released(self):
        first = self.ledger.claim(candidate("project-a", "owner-a", "slot-a", 101, 10500))
        repeated = self.ledger.claim(candidate("project-a", "owner-a", "slot-a", 101, 10500))
        self.assertEqual(repeated["lease_id"], first["lease_id"])
        verified = self.ledger.verify(
            first["lease_id"],
            "owner-a",
            {"slot_id": "slot-a", "rhino_pid": 101, "port": 10500},
        )
        self.assertTrue(verified["verified_at"])
        released = self.ledger.release(first["lease_id"], "owner-a")
        self.assertEqual(released["lease_id"], first["lease_id"])
        self.assertEqual(self.ledger.list_leases(), [])

    def test_same_project_second_agent_needs_its_own_scope(self):
        self.ledger.claim(candidate("project-a", "owner-a", "aardvark", 101, 10500, scope="3F"))
        second = self.ledger.claim(candidate("project-a", "owner-b", "aardvark", 102, 10501, scope="4F"))
        self.assertEqual(second["write_scope"], "4F")       # 另一個 agent、同名的 slot、不同的 Rhino：可以
        with self.assertRaises(LeaseConflict):               # 寫入範圍一樣：拒絕
            self.ledger.claim(candidate("project-a", "owner-c", "aardvark", 103, 10502, scope="3F"))
        self.assertEqual(len(self.ledger.list_leases()), 2)

    def test_main_agent_can_hold_slots_for_sub_agents(self):
        self.ledger.claim(candidate("project-a", "owner-a", "aardvark", 101, 10500, role="main", scope="合併"))
        self.ledger.claim(candidate("project-a", "owner-a", "armadillo", 102, 10501, role="sub-1", scope="3F"))
        self.ledger.claim(candidate("project-a", "owner-a", "badger", 103, 10502, role="sub-2", scope="4F"))
        self.assertEqual(len(self.ledger.list_leases()), 3)

    def test_fourth_slot_needs_the_users_approval(self):
        for n, role in enumerate(("main", "sub-1", "sub-2")):
            self.ledger.claim(candidate("project-a", "owner-a", "s%d" % n, 101 + n, 10500 + n, role=role, scope=role))
        fourth = candidate("project-a", "owner-a", "s3", 104, 10503, role="sub-3", scope="sub-3")
        with self.assertRaises(LeaseConflict):
            self.ledger.claim(fourth)
        self.ledger.claim(candidate("project-a", "owner-b", "t0", 201, 10600, scope="other"))   # 別的工作階段不受影響
        self.ledger.claim(dict(fourth, approved_slots=4))
        self.assertEqual(len(self.ledger.list_leases()), 5)

    def test_one_agent_keeps_one_slot(self):
        self.ledger.claim(candidate("project-a", "owner-a", "aardvark", 101, 10500))
        with self.assertRaises(LeaseConflict):               # 同一個 agent（同 role）想換到另一個 Rhino
            self.ledger.claim(candidate("project-a", "owner-a", "armadillo", 102, 10501))

    def test_nobody_can_reuse_a_rhino_pid_or_port(self):
        self.ledger.claim(candidate("project-a", "owner-a", "slot-a", 101, 10500))
        collisions = (
            candidate("project-b", "owner-b", "slot-b", 101, 10501),
            candidate("project-b", "owner-b", "slot-b", 102, 10500),
            candidate("project-a", "owner-b", "slot-b", 101, 10501, scope="other"),
        )
        for lease in collisions:
            with self.subTest(lease=lease), self.assertRaises(LeaseConflict):
                self.ledger.claim(lease)
        self.ledger.claim(candidate("project-b", "owner-b", "slot-a", 102, 10501))    # slot 同名但 Rhino 不同：可以

    def test_pid_alive(self):
        import os
        from rhino_slot_lease import pid_alive
        self.assertTrue(pid_alive(os.getpid()))
        self.assertIs(pid_alive(4000000), False)

    def test_owner_cannot_verify_or_release_another_lease(self):
        first = self.ledger.claim(candidate("project-a", "owner-a", "slot-a", 101, 10500))
        with self.assertRaises(LeaseConflict):
            self.ledger.verify(
                first["lease_id"],
                "owner-b",
                {"slot_id": "slot-a", "rhino_pid": 101, "port": 10500},
            )
        with self.assertRaises(LeaseConflict):
            self.ledger.release(first["lease_id"], "owner-b")


if __name__ == "__main__":
    unittest.main()
