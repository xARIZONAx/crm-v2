import json
import os
import tempfile
import unittest

import app


class CRMTests(unittest.TestCase):
    def setUp(self):
        self.tmpdir = tempfile.TemporaryDirectory()
        os.environ["CRM_DB_PATH"] = os.path.join(self.tmpdir.name, "test.sqlite3")
        app.init_db(seed=True)

    def tearDown(self):
        self.tmpdir.cleanup()
        os.environ.pop("CRM_DB_PATH", None)

    def test_seed_state_has_pipeline_data(self):
        state = app.get_state()
        self.assertGreaterEqual(len(state["stages"]), 5)
        self.assertGreaterEqual(len(state["deals"]), 4)
        self.assertGreater(state["stats"]["pipeline_value"], 0)

    def test_create_and_move_deal(self):
        created = app.create_deal({"title": "Nowy kontrakt", "stage_id": "new", "value": 12000})
        app.update_deal(created["id"], {"stage_id": "offer", "probability": 70})
        state = app.get_state()
        deal = next(item for item in state["deals"] if item["id"] == created["id"])
        self.assertEqual(deal["stage_id"], "offer")
        self.assertEqual(deal["probability"], 70)

    def test_company_contact_task_note_flow(self):
        company = app.create_company({"name": "Acme Sp. z o.o.", "city": "Gdansk"})
        contact = app.create_contact({"first_name": "Jan", "last_name": "Nowak", "company_id": company["id"]})
        deal = app.create_deal({"title": "Pakiet wdrozeniowy", "stage_id": "qualified", "company_id": company["id"], "contact_id": contact["id"]})
        task = app.create_task({"title": "Umowic demo", "deal_id": deal["id"], "contact_id": contact["id"], "priority": "high"})
        app.update_task(task["id"], {"status": "done"})
        note = app.create_note({"deal_id": deal["id"], "body": "Klient czeka na termin."})

        state = app.get_state()
        self.assertTrue(any(item["id"] == note["id"] for item in state["notes"]))
        self.assertTrue(any(item["id"] == task["id"] and item["status"] == "done" for item in state["tasks"]))

    def test_requires_deal_title(self):
        with self.assertRaises(ValueError):
            app.create_deal({"stage_id": "new"})


if __name__ == "__main__":
    unittest.main()
