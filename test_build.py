import unittest
from datetime import date
from build_site import parse_rows, plan_dates

class ImportTests(unittest.TestCase):
    def test_dates_roll_over_month_and_year(self):
        self.assertEqual(plan_dates(date(2026,12,30), ['30','31','01']), ['2026-12-30','2026-12-31','2027-01-01'])

    def test_mismatched_dates_are_rejected(self):
        with self.assertRaises(ValueError):
            plan_dates(date(2026,12,3), ['04','05'])

    def test_inventory_and_zero_shipment_stay_distinct(self):
        rows=[['title'],['품목번호','품목명','품목분류','창고명','구분','전일재고','03','04','합계'],
              ['A','Part','2.상품','창고','기아(주)-광주',600,0,25,25],
              ['A','Part','2.상품','창고','우신',100,0,800,800]]
        items,dates=parse_rows(rows,date(2026,12,3))
        self.assertEqual(items[0]['production']['stock'],600)
        self.assertEqual(items[0]['shipping']['stock'],100)
        self.assertEqual(items[0]['shipping']['values'],[0,800])
        self.assertEqual(len(dates),2)

    def test_missing_stock_is_rejected(self):
        rows=[['title'],['품목번호','품목명','품목분류','창고명','구분','전일재고','03','합계'],
              ['A','Part','2.상품','창고','기아(주)-광주',None,0,0],
              ['A','Part','2.상품','창고','우신',100,0,0]]
        with self.assertRaises(ValueError):parse_rows(rows,date(2026,12,3))

    def test_incorrect_total_and_incomplete_pair_are_rejected(self):
        rows=[['title'],['품목번호','품목명','품목분류','창고명','구분','전일재고','03','合계'],
              ['A','Part','2.상품','창고','기아(주)-광주',600,30,50]]
        rows[1][-1]='합계'
        with self.assertRaises(ValueError):parse_rows(rows,date(2026,12,3))
        rows[2][-1]=30
        with self.assertRaises(ValueError):parse_rows(rows,date(2026,12,3))

    def test_unknown_category_is_not_published(self):
        rows=[['title'],['품목번호','품목명','품목분류','창고명','구분','전일재고','03','합계'],
              ['A','Part','1.제품','창고','기아(주)-광주',600,30,30]]
        with self.assertRaises(ValueError):parse_rows(rows,date(2026,12,3))

if __name__=='__main__':unittest.main()
