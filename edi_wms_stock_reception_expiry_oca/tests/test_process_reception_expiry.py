# Copyright 2026 Camptocamp SA
# @author Simone Orsi <simahawk@gmail.com>
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl)
from odoo import fields

from .common import StockReceptionExpiryTestCommon


class TestStockPickingReceptionExpiry(StockReceptionExpiryTestCommon):
    """The expiry dates reported in the receptions."""

    def test_lot_reception_expiry_date_names_lot(self):
        """A reception with an expiry date and no lot is received in that lot."""
        incoming_picking = self._make_incoming_picking([(self.product_expiry, 100)])
        move = incoming_picking.move_ids
        record = self._process_incoming_messages(
            [
                self._reception_json(
                    move,
                    100,
                    purchase_order_number=move.purchase_line_id.order_id.name,
                    expiry_date="2066-06-06",
                )
            ]
        )
        self.env["edi.wms.stock.move.content"]._edi_wms_cron_process_incoming_move()
        self.assertFalse(record.error)
        self.assertEqual(incoming_picking.state, "done")
        lot = move.move_line_ids.lot_id
        self.assertEqual(lot.name, "2066-06-06")
        self.assertEqual(lot.expiration_date.date().isoformat(), "2066-06-06")

    def test_lot_reception_multiple_lots_expiry_dates(self):
        """Several lots with their expiry date received on the same move."""
        incoming_picking = self._make_incoming_picking([(self.product_expiry, 100)])
        move = incoming_picking.move_ids
        captured_records = self._process_incoming_messages(
            *(
                [
                    self._reception_json(
                        move,
                        quantity,
                        purchase_order_number=move.purchase_line_id.order_id.name,
                        lot=lot,
                        expiry_date=expiry_date,
                    )
                ]
                for quantity, lot, expiry_date in [
                    (52, "LOT-2026-05-D", "2028-12-30"),
                    (48, "LOT-2026-05-E", "2028-12-31"),
                ]
            )
        )
        self.env["edi.wms.stock.move.content"]._edi_wms_cron_process_incoming_move()
        self.assertFalse(any(captured_records.mapped("error")))
        self.assertEqual(incoming_picking.state, "done")
        self.assertEqual(
            {
                (
                    line.lot_id.name,
                    line.quantity,
                    str(line.lot_id.expiration_date.date()),
                )
                for line in move.move_line_ids
            },
            {
                ("LOT-2026-05-D", 52, "2028-12-30"),
                ("LOT-2026-05-E", 48, "2028-12-31"),
            },
        )

    def test_lot_reception_expired(self):
        """A reception with an expired lot is validated.

        Scenario:
            1. Receive a product with an expiry date of today.
        Expected:
            - The receipt is done, without asking to confirm the expired lot.
            - No error is reported on the message.
        """
        incoming_picking = self._make_incoming_picking([(self.product_expiry, 100)])
        reception_json = self._reception_json(
            incoming_picking.move_ids,
            100,
            expiry_date=fields.Date.to_string(fields.Date.today()),
        )
        captured_record = self._process_incoming_messages([reception_json])

        self.env["edi.wms.stock.move.content"]._edi_wms_cron_process_incoming_move()

        self.assertFalse(captured_record.error)
        self.assertEqual(incoming_picking.state, "done")
        self.assertTrue(incoming_picking.move_line_ids.lot_id.product_expiry_alert)
