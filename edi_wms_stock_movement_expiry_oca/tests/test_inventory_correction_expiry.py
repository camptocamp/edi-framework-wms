# Copyright 2026 Camptocamp SA
# @author Simone Orsi <simahawk@gmail.com>
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl)
from .common import StockMovementExpiryTestCommon


class TestInventoryCorrectionExpiry(StockMovementExpiryTestCommon):
    """The expiry dates reported in the corrections."""

    def test_change_existing_quantity_expiry_date(self):
        """A correction identifies the lot by its expiry date when it has no name."""
        expiry_date = "2026-07-01"
        lot = self.env["stock.lot"].create(
            {"name": expiry_date, "product_id": self.product_expiry.id}
        )
        self.assertEqual(self.product_expiry.qty_available, 0)
        self._update_quantity(self.product_expiry, 10, lot=lot)
        self.assertEqual(self.product_expiry.qty_available, 10)
        correction_json = {
            "movement_type": "correction",
            "product": self.product_expiry.default_code,
            "quantity": -5,
            "stock_type": "free",
            "expiry_date": expiry_date,
        }
        exchange_record = self._create_incoming_message([correction_json])
        self._split_incoming_message(exchange_record)
        self.env["edi.wms.stock.move.content"]._edi_wms_cron_process_incoming_move()
        self.assertEqual(self.product_expiry.qty_available, 5)

    def test_create_missing_quantity_expiry_datet(self):
        """A correction creates the lot named by the expiry date when it has no name."""
        expiry_date = "2026-07-01"
        self.assertEqual(self.product_expiry.qty_available, 0)
        correction_json = {
            "movement_type": "correction",
            "product": self.product_expiry.default_code,
            "quantity": 5,
            "stock_type": "free",
            "expiry_date": expiry_date,
        }
        exchange_record = self._create_incoming_message([correction_json])
        self._split_incoming_message(exchange_record)
        self.env["edi.wms.stock.move.content"]._edi_wms_cron_process_incoming_move()
        self.assertEqual(self.product_expiry.qty_available, 5)

    def test_create_missing_quantity_lot_expiry_date(self):
        """A correction creates the lot with the expiry date reported."""
        correction_json = {
            "movement_type": "correction",
            "product": self.product_expiry.default_code,
            "quantity": 5,
            "stock_type": "free",
            "lot": "LOT-EXP-1",
            "expiry_date": "2026-07-01",
        }
        exchange_record = self._create_incoming_message([correction_json])
        self._split_incoming_message(exchange_record)
        self.env["edi.wms.stock.move.content"]._edi_wms_cron_process_incoming_move()
        lot = self.env["stock.lot"].search(
            [("product_id", "=", self.product_expiry.id), ("name", "=", "LOT-EXP-1")]
        )
        self.assertEqual(lot.expiration_date.date().isoformat(), "2026-07-01")
        self.assertEqual(self.product_expiry.qty_available, 5)
