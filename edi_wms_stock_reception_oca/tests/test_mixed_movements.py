# Copyright 2026 Camptocamp SA
# @author Simone Orsi <simahawk@gmail.com>
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl)
from odoo.addons.edi_wms_stock_movement_oca.tests.common import CONTENT_LOGGER

from .common import StockReceptionTestCommon


class TestMixedMovements(StockReceptionTestCommon):
    def test_failing_internal_move_keeps_other_movement_types(self):
        """A failing internal move does not stop the other movement types."""
        incoming_picking = self._make_incoming_picking([(self.product, 100)])
        self._update_quantity(self.product_2, 10)
        self._update_quantity(self.product_lot, 10)
        payload = [
            {
                "movement_type": "reception",
                "reference": incoming_picking.name,
                "purchase_order_number": (
                    incoming_picking.move_ids.purchase_line_id.order_id.name
                ),
                "position": incoming_picking.move_ids.position,
                "product": self.product.default_code,
                "quantity": 20,
                "stock_type": "free",
            },
            {
                "movement_type": "correction",
                "product": self.product_2.default_code,
                "quantity": -5,
                "stock_type": "free",
            },
            {
                "movement_type": "internal",
                "product": self.product_lot.default_code,
                "quantity": 5,
                "old_stock_type": "free",
                "stock_type": "quality",
            },
        ]
        exchange_record = self._create_incoming_message(payload)
        self._split_incoming_message(exchange_record)
        with self.assertLogs(CONTENT_LOGGER, level="WARNING") as logs:
            self.env["edi.wms.stock.move.content"]._edi_wms_cron_process_incoming_move()
        self.assertEqual(
            [log.getMessage() for log in logs.records],
            [
                "Internal move of product WIDLOT-1 could not be processed: "
                "You need to supply a Lot/Serial Number for product:\n"
                "- [WIDLOT-1] Widget lot"
            ],
        )
        contents = self.env["edi.wms.stock.move.content"].search(
            [("exchange_record_id", "=", exchange_record.id)]
        )
        self.assertEqual(incoming_picking.backorder_ids.state, "done")
        self.assertEqual(self.product_2.qty_available, 5)
        by_product = {rec.content["product"]: rec for rec in contents}
        self.assertFalse(by_product[self.product.default_code].error)
        self.assertFalse(by_product[self.product_2.default_code].error)
        self.assertTrue(by_product[self.product_lot.default_code].error)
