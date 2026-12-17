"""Combined roles must be enforced by the server, not only by the sidebar."""
import json
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'server'))
import app
import roles


class AdminAccessTests(unittest.TestCase):
    def test_combination_and_extra_permissions(self):
        user = {'role': 'admin', 'admin_role': 'support',
                'admin_roles': json.dumps(['support', 'content']),
                'admin_extra_permissions': json.dumps(['database'])}
        self.assertTrue(roles.can_user(user, 'support'))
        self.assertTrue(roles.can_user(user, 'content'))
        self.assertTrue(roles.can_user(user, 'database'))
        self.assertFalse(roles.can_user(user, 'admins'))
        self.assertFalse(roles.can_user(user, 'sales'))

    def test_legacy_roles_and_owner(self):
        self.assertEqual(roles.assigned_roles({'role': 'admin', 'admin_role': 'sales'}), ['sales'])
        self.assertEqual(set(roles.permissions_of({'role': 'admin', 'admin_role': None})), set(roles.PERMISSIONS))
        self.assertFalse(roles.can_user({'role': 'customer', 'admin_role': 'owner'}, 'admins'))

    def test_cannot_inject_owner_or_admin_permission(self):
        for data in ({'admin_roles': ['owner']}, {'extra_permissions': ['admins']},
                     {'admin_roles': ['support', 'unknown']}, {'extra_permissions': 'database'}):
            with self.assertRaises(ValueError):
                app.validate_admin_access(data, 'support')
        self.assertFalse(roles.can_user({'role': 'admin', 'admin_role': 'support',
                                       'admin_extra_permissions': '["admins"]'}, 'admins'))
