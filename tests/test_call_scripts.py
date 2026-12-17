import tempfile
import unittest
from pathlib import Path

from features.call_scripts import CallScriptsStore, panel_payload
from shared.call_script_defaults import default_call_script_body
from shared.vocabulary import (
    DEFAULT_CALL_SCRIPT_INDUSTRY,
    DEFAULT_CALL_SCRIPT_PROSPECT_TYPE,
    DEFAULT_CALL_SCRIPT_VARIATION,
    browser_vocabulary,
)


class CallScriptsTests(unittest.TestCase):
    def test_script_library_round_trip(self):
        with tempfile.TemporaryDirectory() as directory:
            store = CallScriptsStore(crm_path=Path(directory) / "crm.json")
            state = store.load_library_state(None)
            first_id = state["active_script_id"]
            store.save_script_body(None, first_id, "Hello from script one")
            store.create_script(None, name="Follow-up")
            state = store.load_library_state(None)
            second_id = state["active_script_id"]
            self.assertNotEqual(first_id, second_id)
            store.save_script_body(None, second_id, "Second body")
            store.set_active_script(None, first_id)
            payload = panel_payload(store, None, script_id=first_id)
            self.assertEqual(payload["body"], "Hello from script one")
            self.assertEqual(len(payload["scripts"]), 2)
            names = {item["name"] for item in payload["scripts"]}
            self.assertIn("Follow-up", names)

    def test_default_library_has_builtin_body(self):
        with tempfile.TemporaryDirectory() as directory:
            store = CallScriptsStore(crm_path=Path(directory) / "crm.json")
            payload = panel_payload(store, None)
            expected = default_call_script_body(
                DEFAULT_CALL_SCRIPT_INDUSTRY,
                DEFAULT_CALL_SCRIPT_PROSPECT_TYPE,
                DEFAULT_CALL_SCRIPT_VARIATION,
            )
            self.assertIn("{{first_name}}", payload["body"])
            self.assertIn("Opener", payload["body"])
            self.assertEqual(payload["body"], expected)
            self.assertEqual(payload["name"], "Script 1")
            self.assertTrue(payload["script_id"])

    def test_browser_vocabulary_exposes_default_script_body(self):
        vocab = browser_vocabulary()
        expected = default_call_script_body(
            DEFAULT_CALL_SCRIPT_INDUSTRY,
            DEFAULT_CALL_SCRIPT_PROSPECT_TYPE,
            DEFAULT_CALL_SCRIPT_VARIATION,
        )
        self.assertEqual(vocab.get("defaultCallScriptBody"), expected)
        self.assertIn("{{first_name}}", vocab["defaultCallScriptBody"])

    def test_legacy_local_scripts_migrate_to_library(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "call_scripts.json"
            path.write_text(
                '{"industry":"daycare","prospect_type":"decision_maker","scripts":{"daycare|decision_maker":"Legacy script"}}',
                encoding="utf-8",
            )
            store = CallScriptsStore(crm_path=path)
            payload = panel_payload(store, None)
            self.assertEqual(payload["body"], "Legacy script")
            self.assertEqual(len(payload["scripts"]), 1)
            store.rename_script(None, payload["script_id"], "Imported legacy")
            payload = panel_payload(store, None)
            self.assertEqual(payload["name"], "Imported legacy")


if __name__ == "__main__":
    unittest.main()