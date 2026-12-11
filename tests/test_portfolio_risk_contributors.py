import datetime as dt
import unittest

from backend.portfolio_risk import summarize_portfolio_risk


class WorstSessionContributorsTests(unittest.TestCase):
    def test_contributions_include_gains_and_sum_to_portfolio_move(self):
        dates = [(dt.date(2026, 1, 1) + dt.timedelta(days=index)).isoformat() for index in range(21)]
        bars = {
            'AAA': [{'date': date, 'close': 90 if index == 20 else 100} for index, date in enumerate(dates)],
            'BBB': [{'date': date, 'close': 105 if index == 20 else 100} for index, date in enumerate(dates)],
        }
        result = summarize_portfolio_risk([{'symbol': 'AAA', 'quantity': 2}, {'symbol': 'BBB', 'quantity': 1}], bars, dates, True)
        self.assertEqual(result['status'], 'ready')
        self.assertEqual((result['worst_day_from'], result['worst_day_to']), tuple(dates[-2:]))
        self.assertEqual([item['symbol'] for item in result['worst_day_contributors']], ['AAA', 'BBB'])
        self.assertEqual([item['change_value'] for item in result['worst_day_contributors']], [-20, 5])
        self.assertAlmostEqual(sum(item['contribution_pct'] for item in result['worst_day_contributors']), result['worst_day_pct'])

    def test_missing_holding_never_creates_attribution(self):
        result = summarize_portfolio_risk([{'symbol': 'AAA', 'quantity': 1}], {}, [], True)
        self.assertEqual(result['status'], 'incomplete_coverage')
        self.assertEqual(result['worst_day_contributors'], [])


if __name__ == '__main__':
    unittest.main()
