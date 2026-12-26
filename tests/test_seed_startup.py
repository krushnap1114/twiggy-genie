"""Run from repository root with python -m unittest discover -s tests -p test_seed_startup.py."""
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch
from backend import db

class CatalogStartup(unittest.TestCase):
    def test_idempotent_and_repair(self):
        with tempfile.TemporaryDirectory() as tmp, patch.object(db, "PG", False), patch.object(
            db, "DATABASE_URL", "sqlite:///" + str(Path(tmp) / "test.db")
        ), patch.object(db, "sql", wraps=db.sql) as log:
            self.assertEqual(db.initialize(), {"restaurants":120, "dishes":3000})
            self.assertEqual(sum(call.args[1].startswith("INSERT") for call in log.call_args_list),13)
            with db.transaction(write=True) as c:
                c.execute("INSERT INTO users VALUES (?,?,?,?)", ("u","test@example.invalid","unused","{}"))
                c.execute("INSERT INTO orders VALUES (?,?,?,?,?)", ("o","u",1,"{}",0))
                c.execute("UPDATE restaurants SET data=? WHERE id=?", ("custom","R001"))
            log.reset_mock()
            self.assertEqual(db.initialize(), {"restaurants":0, "dishes":0})
            self.assertFalse(any(call.args[1].startswith("INSERT") for call in log.call_args_list))
            with db.transaction(write=True) as c:
                c.execute("DELETE FROM dishes WHERE id='D0001'")
            self.assertEqual(db.initialize(), {"restaurants":0, "dishes":1})
            with db.transaction() as c:
                self.assertEqual(c.execute("SELECT COUNT(*) FROM dishes").fetchone()[0],3000)
                self.assertEqual(c.execute("SELECT data FROM restaurants WHERE id='R001'").fetchone()[0],"custom")
                self.assertEqual(c.execute("SELECT user_id FROM orders WHERE id='o'").fetchone()[0],"u")
                self.assertEqual(c.execute("SELECT id FROM users").fetchone()[0],"u")
