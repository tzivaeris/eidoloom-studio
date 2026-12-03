import unittest

import server


class Notes(unittest.TestCase):
    def test_list(self):
        self.assertEqual(server.list_notes(), (200, {"notes": server.NOTES}))


if __name__ == "__main__":
    unittest.main()
