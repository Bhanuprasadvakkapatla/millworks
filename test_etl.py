"""Isolated integration tests for generated and mutated source snapshots."""
from pathlib import Path
import os
import tempfile
import unittest
import pandas as pd
from etl import generate, transform


class Pipeline(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.addCleanup(os.chdir, os.getcwd())
        os.chdir(tmp.name)
        generate()

    def test_seed_and_replay(self):
        files = {p:p.read_bytes() for p in Path('source').glob('*.csv')}
        generate()
        for p, data in files.items():
            self.assertEqual(data,p.read_bytes())
        run = transform()
        self.assertEqual(run['bronze'],run['silver']+run['quarantined'])
        self.assertEqual(run['silver'],run['gold']+run['excluded'])
        rejects = pd.read_csv('gold/quarantine.csv')
        self.assertEqual(set(rejects.reason), {'duplicate','unknown_customer','invalid_date','invalid_price',
                                               'invalid_quantity','invalid_unit_standard_cost','unsupported_currency','reconciliation'})
        raw = pd.read_csv(Path('bronze')/run['ingest_run_id']/'sales_order_lines.csv')
        self.assertEqual(raw.iloc[rejects.source_row_number-2].order_id.tolist(), rejects.order_id.tolist())
        sales = pd.read_csv('gold/sales_order_lines.csv')
        self.assertEqual(sales.status.unique().tolist(), ['Posted'])
        self.assertFalse(sales.duplicated(['order_id','line_id']).any())
        self.assertTrue((sales.net_sales-sales.quantity*sales.unit_net_price).abs().max()<.005)
        self.assertTrue((sales.gross_sales-sales.net_sales-sales.discount_amount).abs().max()<.005)
        self.assertTrue((sales.gross_margin-sales.net_sales+sales.quantity*sales.unit_standard_cost).abs().max()<.005)
        monthly = pd.read_csv('gold/monthly_sales.csv')
        self.assertEqual(len(monthly),3456)
        self.assertAlmostEqual(monthly.net_sales.sum(), sales.net_sales.sum(), places=2)
        self.assertAlmostEqual((monthly.net_sales-monthly.budget_revenue).sum(),
                               sales.net_sales.sum()-pd.read_csv('source/budget_monthly.csv').budget_revenue.sum(), places=2)
        self.assertNotEqual(run['ingest_run_id'], transform()['ingest_run_id'])
        pd.testing.assert_frame_equal(monthly.iloc[:,:5],pd.read_csv('gold/monthly_sales.csv').iloc[:,:5])
        self.assertEqual(sales.net_sales.tolist(),pd.read_csv('gold/sales_order_lines.csv').net_sales.tolist())

    def test_missing_budget_blocks(self):
        name = 'source/budget_monthly.csv'
        pd.read_csv(name).iloc[1:].to_csv(name,index=False)
        with self.assertRaisesRegex(ValueError,'budget'):
            transform()
        self.assertFalse(Path('gold/run.json').exists())


if __name__ == '__main__':
    unittest.main()
