# Copyright 2026 Camptocamp SA
# @author Simone Orsi <simahawk@gmail.com>
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl)
from odoo import Command, fields

from odoo.addons.edi_wms_stock_reception_oca.tests.common import (
    StockReceptionTestCommon,
)


class TestStockPickingReceptionBatch(StockReceptionTestCommon):
    """The receptions reported on the batch of receipts sent to the WMS."""

    def test_lot_reception_batch_partial_pick(self):
        """A partial reception of a lot on a batch receives the reported quantity."""
        incoming_picking_1 = self._make_incoming_picking([(self.product_lot, 100)])
        incoming_picking_2 = self._make_incoming_picking([(self.product_lot, 100)])
        incoming_batch = self.env["stock.picking.batch"].create(
            {
                "picking_ids": [
                    Command.set([incoming_picking_1.id, incoming_picking_2.id])
                ]
            }
        )
        incoming_batch.action_renumber_lines_positions()
        incoming_batch.edi_exported_on = fields.Datetime.now()
        self.assertEqual(len(incoming_batch.wms_exported_picking_ids), 2)
        self.assertTrue(
            all(
                move.batch_position
                for move in incoming_batch.wms_exported_picking_ids.move_ids
            )
        )
        # Same product at the same position in both pickings, and no
        # purchase_order_number to disambiguate: two moves match —
        # each picking is numbered independently on creation, so
        # position alone cannot tell them apart; batch_position must.
        self.assertTrue(incoming_picking_1.move_ids.mapped("position"))
        self.assertEqual(
            incoming_picking_1.move_ids.mapped("position"),
            incoming_picking_2.move_ids.mapped("position"),
        )
        reception_json = self._reception_json(
            incoming_picking_1.move_ids,
            100,
            reference=incoming_batch.name,
            position=incoming_picking_1.move_ids.batch_position,
            uom="PCE",
            lot="LOT-00001",
        )
        captured_record = self._process_incoming_messages([reception_json])
        self.assertEqual(len(captured_record), 1)

        self.env["edi.wms.stock.move.content"]._edi_wms_cron_process_incoming_move()
        processed_picking = incoming_batch.wms_exported_picking_ids.filtered(
            lambda picking: picking.state == "done"
        )
        # A fully processed picking now correctly stays in
        # `batch.picking_ids`, so it can no longer be told apart from the
        # still-open one via `wms_exported_picking_ids - picking_ids`.
        self.assertEqual(processed_picking.state, "done")
        self.assertEqual(
            processed_picking.move_ids.product_id.default_code,
            reception_json["product"],
        )
        self.assertEqual(
            processed_picking.move_ids.quantity, reception_json["quantity"]
        )

    def test_lot_reception_batch_partial_move(self):
        """A partial reception of a lot on a batch splits the move."""
        incoming_picking_1 = self._make_incoming_picking([(self.product_lot, 100)])
        incoming_picking_2 = self._make_incoming_picking([(self.product_lot, 100)])
        incoming_batch = self.env["stock.picking.batch"].create(
            {
                "picking_ids": [
                    Command.set([incoming_picking_1.id, incoming_picking_2.id])
                ]
            }
        )
        incoming_batch.action_renumber_lines_positions()
        incoming_batch.edi_exported_on = fields.Datetime.now()
        self.assertEqual(len(incoming_batch.wms_exported_picking_ids), 2)
        self.assertTrue(
            all(
                move.batch_position
                for move in incoming_batch.wms_exported_picking_ids.move_ids
            )
        )
        # Same product at the same position in both pickings, and no
        # purchase_order_number to disambiguate: two moves match —
        # each picking is numbered independently on creation, so
        # position alone cannot tell them apart; batch_position must.
        self.assertTrue(incoming_picking_1.move_ids.mapped("position"))
        self.assertEqual(
            incoming_picking_1.move_ids.mapped("position"),
            incoming_picking_2.move_ids.mapped("position"),
        )
        reception_json = self._reception_json(
            incoming_picking_1.move_ids,
            50,
            reference=incoming_batch.name,
            position=incoming_picking_1.move_ids.batch_position,
            uom="PCE",
            lot="LOT-00001",
        )
        captured_record = self._process_incoming_messages([reception_json])
        self.assertEqual(len(captured_record), 1)

        self.env["edi.wms.stock.move.content"]._edi_wms_cron_process_incoming_move()
        processed_picking = incoming_batch.wms_exported_picking_ids.backorder_ids
        self.assertEqual(processed_picking.state, "done")
        self.assertEqual(
            processed_picking.move_ids.product_id.default_code,
            reception_json["product"],
        )
        self.assertEqual(
            processed_picking.move_ids.quantity, reception_json["quantity"]
        )

    def test_lot_reception_batch_partial_mixed(self):
        """Several partial receptions of lots on a batch are all received."""
        incoming_picking_1 = self._make_incoming_picking(
            [(self.product_lot, 100), (self.product_lot, 200)]
        )
        incoming_picking_2 = self._make_incoming_picking(
            [(self.product_lot, 100), (self.product_lot, 200)]
        )
        incoming_batch = self.env["stock.picking.batch"].create(
            {
                "picking_ids": [
                    Command.set([incoming_picking_1.id, incoming_picking_2.id])
                ]
            }
        )
        incoming_batch.action_renumber_lines_positions()
        incoming_batch.edi_exported_on = fields.Datetime.now()
        self.assertEqual(len(incoming_batch.wms_exported_picking_ids), 2)
        self.assertTrue(
            all(
                move.batch_position
                for move in incoming_batch.wms_exported_picking_ids.move_ids
            )
        )
        # Same product at the same position in both pickings, and no
        # purchase_order_number to disambiguate: two moves match —
        # each picking is numbered independently on creation, so
        # position alone cannot tell them apart; batch_position must.
        self.assertTrue(incoming_picking_1.move_ids.mapped("position"))
        self.assertEqual(
            incoming_picking_1.move_ids.mapped("position"),
            incoming_picking_2.move_ids.mapped("position"),
        )
        reception_json = [
            self._reception_json(
                move,
                100,
                reference=incoming_batch.name,
                position=move.batch_position,
                uom="PCE",
                lot=lot,
            )
            for move, lot in [
                (incoming_picking_1.move_ids[1], "LOT-00001"),
                (incoming_picking_2.move_ids[0], "LOT-00002"),
            ]
        ]
        captured_record = self._process_incoming_messages(reception_json)
        self.assertEqual(len(captured_record), 2)

        self.env["edi.wms.stock.move.content"]._edi_wms_cron_process_incoming_move()
        processed_pickings = incoming_batch.wms_exported_picking_ids.backorder_ids
        self.assertEqual(len(processed_pickings), 2)
        for processed, recept_json in zip(
            processed_pickings, reception_json, strict=False
        ):
            self.assertEqual(processed.state, "done")
            self.assertEqual(
                processed.move_ids.product_id.default_code,
                recept_json["product"],
            )
            self.assertEqual(processed.move_ids.quantity, recept_json["quantity"])

    def test_reception_batch_picking(self):
        """The reception of every receipt of a batch validates the batch."""
        incoming_picking_1 = self._make_incoming_picking([(self.product, 100)])
        incoming_picking_2 = self._make_incoming_picking(
            [(self.product, 100), (self.product_lot, 50)]
        )
        incoming_batch = self.env["stock.picking.batch"].create(
            {
                "picking_ids": [
                    Command.set([incoming_picking_1.id, incoming_picking_2.id])
                ]
            }
        )
        move_1 = incoming_picking_1.move_ids
        move_2_lot = incoming_picking_2.move_ids[1]
        self._process_incoming_messages(
            [
                self._reception_json(
                    move_2_lot,
                    50,
                    reference=incoming_batch.name,
                    purchase_order_number=move_2_lot.purchase_line_id.order_id.name,
                    lot="LOT-00001",
                )
            ],
            [
                self._reception_json(
                    move_1,
                    100,
                    reference=incoming_batch.name,
                    purchase_order_number=move_1.purchase_line_id.order_id.name,
                )
            ],
        )
        self.env["edi.wms.stock.move.content"]._edi_wms_cron_process_incoming_move()
        self.assertEqual(incoming_picking_1.state, "done")
        self.assertEqual(incoming_picking_2.state, "assigned")
        backorder_2 = incoming_picking_2.backorder_ids
        self.assertEqual(backorder_2.state, "done")

    def test_reception_batch_partial(self):
        """A partial reception of a batch validates the received part."""
        incoming_picking_1 = self._make_incoming_picking(
            [(self.product, 10), (self.product_2, 20)]
        )
        incoming_picking_2 = self._make_incoming_picking(
            [(self.product, 30), (self.product_2, 40)]
        )
        incoming_batch = self.env["stock.picking.batch"].create(
            {
                "picking_ids": [
                    Command.set([incoming_picking_1.id, incoming_picking_2.id])
                ]
            }
        )
        reception_jsons = [
            self._reception_json(
                move,
                quantity,
                reference=incoming_batch.name,
                purchase_order_number=move.purchase_line_id.order_id.name,
            )
            for move, quantity in zip(
                incoming_picking_1.move_ids | incoming_picking_2.move_ids,
                [10, 5, 7, 40],
                strict=False,
            )
        ]
        self._process_incoming_messages(reception_jsons)
        self.env["edi.wms.stock.move.content"]._edi_wms_cron_process_incoming_move()
        backorders = incoming_picking_1.backorder_ids | incoming_picking_2.backorder_ids
        self.assertEqual(len(backorders), 2)
        self.assertEqual(set(backorders.mapped("state")), {"done"})
        self.assertEqual(incoming_picking_1.state, "assigned")
        self.assertEqual(incoming_picking_2.state, "assigned")

    def _make_exported_batch(self, picking):
        """Return a batch of the picking, flagged as sent to the WMS."""
        batch = self.env["stock.picking.batch"].create(
            {"picking_ids": [Command.set(picking.ids)]}
        )
        batch.action_renumber_lines_positions()
        batch.edi_exported_on = fields.Datetime.now()
        return batch

    def _receive_on_batch(self, batch, *move_quantities):
        """Report the quantities received on the moves of the batch and process them."""
        self._process_incoming_messages(
            [
                self._reception_json(
                    move,
                    quantity,
                    reference=batch.name,
                    position=move.batch_position,
                )
                for move, quantity in move_quantities
            ]
        )
        self.env["edi.wms.stock.move.content"]._edi_wms_cron_process_incoming_move()

    def test_reception_batch_over_receipt(self):
        """A line received above its demand is validated in full.

        Scenario:
            1. Export a batch holding a receipt of 1000 A and 1000 B.
            2. The WMS reports 1200 A and 500 B against the batch.
        Expected:
            - The received part is done with 1200 A and 500 B.
            - The open receipt keeps only the 500 B left, at its positions.
            - The purchase order shows 1200 A received.
        """
        picking = self._make_incoming_picking(
            [(self.product, 1000), (self.product_2, 1000)]
        )
        batch = self._make_exported_batch(picking)
        move_a, move_b = picking.move_ids
        position_b, batch_position_b = move_b.position, move_b.batch_position
        self._receive_on_batch(batch, (move_a, 1200), (move_b, 500))
        received = picking.backorder_ids
        self.assertEqual(received.state, "done")
        self.assertRecordValues(
            received.move_ids.sorted("position"),
            [
                {"product_id": self.product.id, "quantity": 1200},
                {"product_id": self.product_2.id, "quantity": 500},
            ],
        )
        self.assertRecordValues(
            picking.move_ids,
            [
                {
                    "product_id": self.product_2.id,
                    "product_uom_qty": 500,
                    "quantity": 500,
                    "position": position_b,
                    "batch_position": batch_position_b,
                }
            ],
        )
        self.assertEqual(move_a.purchase_line_id.qty_received, 1200)

    def test_reception_batch_over_receipt_follow_up(self):
        """The rest of a receipt received above demand is still found.

        Scenario:
            1. Export a batch holding a receipt of 1000 A and 1000 B.
            2. The WMS reports 1200 A and 500 B against the batch.
            3. The WMS reports the 500 B left, at the same position.
        Expected:
            - The receipt is done.
            - The purchase order shows 1200 A and 1000 B received.
        """
        picking = self._make_incoming_picking(
            [(self.product, 1000), (self.product_2, 1000)]
        )
        batch = self._make_exported_batch(picking)
        move_a, move_b = picking.move_ids
        self._receive_on_batch(batch, (move_a, 1200), (move_b, 500))
        self._receive_on_batch(batch, (move_b, 500))
        self.assertEqual(picking.state, "done")
        self.assertEqual(move_a.purchase_line_id.qty_received, 1200)
        self.assertEqual(move_b.purchase_line_id.qty_received, 1000)
