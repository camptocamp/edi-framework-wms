# Copyright 2026 Camptocamp SA
# @author Simone Orsi <simahawk@gmail.com>
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl)
from .common import CONTENT_LOGGER, StockReceptionTestCommon


class TestInternalMove(StockReceptionTestCommon):
    def test_move_product(self):
        """An internal move from a stock type to another moves the quantity."""
        self._update_quantity(self.product, 10)
        move_json = {
            "movement_type": "internal",
            "product": self.product.default_code,
            "quantity": 5,
            "old_stock_type": "free",
            "stock_type": "quality",
        }
        exchange_record = self._create_incoming_message([move_json])
        self._split_incoming_message(exchange_record)
        self.env["edi.wms.stock.move.content"]._edi_wms_cron_process_incoming_move()
        product_quants = self.env["stock.quant"].search(
            [("product_id", "=", self.product.id)]
        )
        self.assertEqual(len(product_quants), 2)
        wh = exchange_record.backend_id.warehouse_id
        self.assertIn(wh.lot_stock_id, product_quants.mapped("location_id"))
        self.assertIn(wh.wh_qc_stock_loc_id, product_quants.mapped("location_id"))

    def test_move_product_to_and_from_quarantine(self):
        """Internal moves to and from quarantine use the warehouse Quarantine Location.

        Scenario:
            1. Move 5 units from free to quarantine stock.
            2. Move 2 units back from quarantine to free stock.
        Expected:
            - The Quarantine Location holds 5 units, then 3.
        """
        self._update_quantity(self.product, 10)
        wh = self.warehouse
        contents = self._process_incoming(
            [{**self._internal_move_json(self.product), "stock_type": "quarantine"}]
        )
        self.assertFalse(contents.error)
        quarantine_quant = self.env["stock.quant"].search(
            [
                ("product_id", "=", self.product.id),
                ("location_id", "=", wh.wh_quarantine_stock_loc_id.id),
            ]
        )
        self.assertEqual(quarantine_quant.quantity, 5)
        contents = self._process_incoming(
            [
                {
                    **self._internal_move_json(self.product, quantity=2),
                    "old_stock_type": "quarantine",
                    "stock_type": "free",
                }
            ]
        )
        self.assertFalse(contents.error)
        self.assertEqual(quarantine_quant.quantity, 3)

    def test_move_product_creates_single_stock_move(self):
        """An internal move creates a single stock move for the product."""
        self._update_quantity(self.product, 10)
        move_json = {
            "movement_type": "internal",
            "product": self.product.default_code,
            "quantity": 5,
            "old_stock_type": "free",
            "stock_type": "quality",
        }
        exchange_record = self._create_incoming_message([move_json])
        self._split_incoming_message(exchange_record)
        self.env["edi.wms.stock.move.content"]._edi_wms_cron_process_incoming_move()
        moves = self.env["stock.move"].search([("product_id", "=", self.product.id)])
        self.assertEqual(len(moves), 1)
        self.assertEqual(moves.state, "done")

    def _internal_move_json(self, product, quantity=5):
        """Return the content of an internal move of the product, free to quality."""
        return {
            "movement_type": "internal",
            "product": product.default_code,
            "quantity": quantity,
            "old_stock_type": "free",
            "stock_type": "quality",
        }

    def _process_incoming(self, payload):
        """Process the message and return its contents."""
        exchange_record = self._create_incoming_message(payload)
        self._split_incoming_message(exchange_record)
        self.env["edi.wms.stock.move.content"]._edi_wms_cron_process_incoming_move()
        return self.env["edi.wms.stock.move.content"].search(
            [("exchange_record_id", "=", exchange_record.id)]
        )

    def _process_incoming_failing(self, payload, failing_product):
        """Process the message, in which ``failing_product`` fails with a log."""
        # Moves that cannot be processed are logged as warnings
        with self.assertLogs(CONTENT_LOGGER, level="WARNING") as logs:
            contents = self._process_incoming(payload)
        self.assertEqual(
            [log.getMessage() for log in logs.records],
            [
                f"Internal move of product {failing_product.default_code} could not "
                "be processed: You need to supply a Lot/Serial Number for product:\n"
                f"- [{failing_product.default_code}] {failing_product.name}"
            ],
        )
        return contents

    def _content_for(self, contents, product):
        """Return the contents of the product."""
        return contents.filtered(
            lambda rec: rec.content["product"] == product.default_code
        )

    def test_move_lot_product_without_lot_stock(self):
        """A tracked product without stock on a lot is refused with an error."""
        # Stock known to Odoo without any lot: no lot can be reserved for the
        # move, which is what makes the transfer validation fail.
        self._update_quantity(self.product_lot, 10)
        contents = self._process_incoming_failing(
            [self._internal_move_json(self.product_lot)], self.product_lot
        )
        self.assertTrue(contents.process_date)
        self.assertIn(self.product_lot.default_code, contents.error)
        moves = self.env["stock.move"].search(
            [("product_id", "=", self.product_lot.id)]
        )
        self.assertFalse(moves)

    def test_move_lot_product_failure_keeps_sibling_moves(self):
        """A failing internal move does not undo the other moves of the run."""
        self._update_quantity(self.product, 10)
        self._update_quantity(self.product_lot, 10)
        contents = self._process_incoming_failing(
            [
                self._internal_move_json(self.product),
                self._internal_move_json(self.product_lot),
            ],
            self.product_lot,
        )
        self.assertFalse(self._content_for(contents, self.product).error)
        self.assertTrue(self._content_for(contents, self.product_lot).error)
        move = self.env["stock.move"].search([("product_id", "=", self.product.id)])
        self.assertEqual(move.state, "done")
        self.assertEqual(move.picking_id.move_ids, move)
        self.assertEqual(move.location_dest_id, self.warehouse.wh_qc_stock_loc_id)

    def test_move_products_valid_group_single_picking(self):
        """The valid moves of a stock type pair are grouped in a single transfer."""
        self._update_quantity(self.product, 10)
        self._update_quantity(self.product_2, 10)
        contents = self._process_incoming(
            [
                self._internal_move_json(self.product),
                self._internal_move_json(self.product_2),
            ]
        )
        self.assertFalse(any(contents.mapped("error")))
        moves = self.env["stock.move"].search(
            [("product_id", "in", (self.product | self.product_2).ids)]
        )
        self.assertEqual(len(moves), 2)
        self.assertEqual(len(moves.picking_id), 1)
        self.assertEqual(moves.picking_id.state, "done")

    def test_move_lot_product_with_lot_stock(self):
        """A tracked product with stock on a lot is moved with its lot."""
        lot = self.env["stock.lot"].create(
            {"name": "LOT-INTERNAL", "product_id": self.product_lot.id}
        )
        self._update_quantity(self.product_lot, 10, lot=lot)
        contents = self._process_incoming([self._internal_move_json(self.product_lot)])
        self.assertFalse(contents.error)
        move = self.env["stock.move"].search([("product_id", "=", self.product_lot.id)])
        self.assertEqual(move.state, "done")
        self.assertEqual(move.move_line_ids.lot_id, lot)

    def test_move_unknown_product(self):
        """An internal move of an unknown product is marked as an error."""
        contents = self._process_incoming(
            [
                {
                    "movement_type": "internal",
                    "product": "UNKNOWN-CODE",
                    "quantity": 5,
                    "old_stock_type": "free",
                    "stock_type": "quality",
                }
            ]
        )
        self.assertTrue(contents.process_date)
        self.assertEqual(contents.error, "no_product_found")

    def test_move_lot_product_failure_keeps_other_movement_types(self):
        """A failing internal move does not stop the other movement types."""
        incoming_picking = self._make_incoming_picking([(self.product, 100)])
        self._update_quantity(self.product_2, 10)
        self._update_quantity(self.product_lot, 10)
        contents = self._process_incoming_failing(
            [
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
                self._internal_move_json(self.product_lot),
            ],
            self.product_lot,
        )
        self.assertEqual(incoming_picking.backorder_ids.state, "done")
        self.assertEqual(self.product_2.qty_available, 5)
        self.assertFalse(self._content_for(contents, self.product).error)
        self.assertFalse(self._content_for(contents, self.product_2).error)
        self.assertTrue(self._content_for(contents, self.product_lot).error)
