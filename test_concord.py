import unittest
from datetime import date
from unittest.mock import patch

import refresh as r


@patch.object(r, 'TODAY', date(2026, 12, 21))
class TestConcord(unittest.TestCase):
    def test_months(self):
        self.assertEqual(list(r.concord_months(r.TODAY, date(2027, 1, 25))),
                         [date(2026, 12, 1), date(2027, 1, 1)])
        self.assertEqual(list(r.concord_months(date(2027, 1, 31), date(2027, 3, 7))),
                         [date(2027, m, 1) for m in (1, 2, 3)])

    def test_year_boundary_and_cutoff(self):
        grid = [(str(i), []) for i in range(1, 32)]
        for i in (1, 25, 26):
            grid[i-1][1].append(('12:00pm', 'to 1:30pm Enter through Rink 1'))
        grid[1][1].append(('11:30am', 'to 1:00pm CANCELLED'))
        rows = r.concord_rows(grid, 'stick', date(2027, 1, 1))
        self.assertEqual([row[1] for row in rows], ['2027-01-01', '2027-01-25'])
        self.assertEqual(rows[0][2:5], ['12:00','13:30','stick'])
        self.assertIn('Enter through Rink 1', rows[0][5])
        december = r.concord_rows(grid, 'skate', date(2026, 12, 1))
        self.assertEqual([row[1] for row in december], ['2026-12-25', '2026-12-26'])
        with self.assertRaises(ValueError):
            r.concord_rows(grid[1:], 'skate', date(2027, 1, 1))
        with self.assertRaises(ValueError):
            r.concord_rows(grid[1:]+grid[-1:], 'skate', date(2027, 1, 1))


if __name__ == '__main__':
    unittest.main()
