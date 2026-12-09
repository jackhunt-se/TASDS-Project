"""Verify menu visibility, callback wiring and unchanged action permissions."""
import ast
from pathlib import Path
import unittest

from auth import ROLES
from dashboard import MENU_SECTIONS, column_count, sections_for_role

OWNER = {
    "Shifts & Jobs": ["Add Shift", "View Timetable", "Add Job", "View Jobs"],
    "Inventory & Materials": ["Add Material", "Update Material Stock", "View Materials",
                              "Add Part", "Update Part Stock", "View Parts", "View Stock Changes"],
    "Engineers & Vans": ["View Engineers", "Add Van", "Update Van Mileage", "Assign Van to Engineer"],
    "Owner Options": ["Assign Admin", "Add Engineer", "Add Cash Log", "View Cash Logs"],
}
ADMIN = {key: value for key, value in OWNER.items() if key != "Owner Options"}
WORKER = {
    "Shifts & Jobs": ["View Timetable", "View Jobs"],
    "Inventory & Materials": ["View Materials", "View Parts"],
    "Engineers & Vans": ["Update Van Mileage"],
}
UI = Path(__file__).resolve().parents[1] / "ui.py"


def visible(role):
    return {section.title: [action.label for action in section.actions]
            for section in sections_for_role(role)}


class DashboardTests(unittest.TestCase):
    def test_owner_menu(self):
        self.assertEqual(list(visible("owner").items()), list(OWNER.items()))

    def test_admin_menu(self):
        self.assertEqual(list(visible("admin").items()), list(ADMIN.items()))

    def test_worker_menu(self):
        self.assertEqual(list(visible("worker").items()), list(WORKER.items()))

    def test_invalid_roles_fail_closed(self):
        for role in ("guest", "Owner", "", None):
            with self.subTest(role=role), self.assertRaises(ValueError):
                sections_for_role(role)

    def test_actions_have_unique_keys_and_valid_roles(self):
        actions = [action for section in MENU_SECTIONS for action in section.actions]
        self.assertEqual(len({action.callback for action in actions}), len(actions))
        for action in actions:
            self.assertTrue(action.roles)
            self.assertTrue(action.roles <= set(ROLES))

    def test_callback_wiring_and_permissions(self):
        # Inspect source without importing Tkinter or opening a window.
        functions = {node.name: node for node in ast.parse(UI.read_text(encoding="utf-8")).body
                     if isinstance(node, ast.FunctionDef)}
        assignments = [node for node in functions["show_dashboard"].body
                       if isinstance(node, ast.Assign) and isinstance(node.targets[0], ast.Name)
                       and node.targets[0].id == "callbacks"]
        self.assertEqual(len(assignments), 1)
        mapping = {key.value: val.id for key, val in zip(assignments[0].value.keys, assignments[0].value.values)}
        expected = {action.callback for section in MENU_SECTIONS for action in section.actions}
        self.assertEqual(set(mapping), expected)
        for section in MENU_SECTIONS:
            for action in section.actions:
                self.assertEqual(mapping[action.callback], action.callback)
                function = functions[mapping[action.callback]]
                guard = next(d for d in function.decorator_list if isinstance(d, ast.Call)
                             and isinstance(d.func, ast.Name) and d.func.id == "requires_roles")
                roles = set()
                for arg in guard.args:
                    if isinstance(arg, ast.Starred) and isinstance(arg.value, ast.Name) and arg.value.id == "ROLES":
                        roles.update(ROLES)
                    else:
                        roles.add(ast.literal_eval(arg))
                self.assertEqual(roles, action.roles)

    def test_responsive_columns(self):
        self.assertEqual(column_count(320, 4), 1)
        self.assertEqual(column_count(650, 4), 2)
        self.assertEqual(column_count(1000, 4), 3)
        self.assertEqual(column_count(1500, 4), 4)
        self.assertEqual(column_count(1500, 3), 3)


if __name__ == "__main__":
    unittest.main()
