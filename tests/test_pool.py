import unittest
from unittest.mock import MagicMock, patch
from backend import db

class PoolTest(unittest.TestCase):
    def test_lock_and_exception_reach_pool(self):
        pool = MagicMock()
        lease = pool.connection.return_value
        with patch.object(db, "PG", True), patch.object(db, "_pool", pool):
            with self.assertRaises(ValueError):
                with db.transaction("u", True) as c:
                    c.execute.assert_called_once_with("SELECT id FROM users WHERE id=%s FOR UPDATE", ("u",))
                    raise ValueError("abort")
            self.assertIs(lease.__exit__.call_args.args[0], ValueError)
            with db.transaction() as c:
                self.assertIs(c, lease.__enter__.return_value)
            lease.__exit__.assert_called_with(None, None, None)
            db.stop_pool()
            db.stop_pool()
            pool.close.assert_called_once()
