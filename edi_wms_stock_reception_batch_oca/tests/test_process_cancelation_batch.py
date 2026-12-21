# Copyright 2026 Camptocamp SA
# @author Simone Orsi <simahawk@gmail.com>
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl)
from odoo import Command, fields

from odoo.addons.edi_wms_stock_reception_oca.tests.common import (
    StockReceptionTestCommon,
)


class TestStockPickingCancelationBatch(StockReceptionTestCommon):
    """The cancelations reported on the batch of receipts sent to the WMS."""

    def _process_contents(self):
        """Run the cron processing the reported lines."""
        self.env["edi.wms.stock.move.content"]._edi_wms_cron_process_incoming_move()

    def _make_exported_batch(self):
        """Return a batch flagged as sent to the WMS, and its two receipts."""
        picking_1 = self._make_incoming_picking([(self.product, 10)])
        picking_2 = self._make_incoming_picking([(self.product_2, 20)])
        batch = self.env["stock.picking.batch"].create(
            {"picking_ids": [Command.set([picking_1.id, picking_2.id])]}
        )
        batch.action_renumber_lines_positions()
        batch.edi_exported_on = fields.Datetime.now()
        return batch, picking_1, picking_2

    def _batch_json_values(self, batch, move):
        """Return the content values identifying a move of the batch."""
        return {
            "reference": batch.name,
            "position": move.batch_position,
            "purchase_order_number": move.purchase_line_id.order_id.name,
        }

    def test_cancelation_exported_batch(self):
        """Cancelling a whole picking of an exported batch is not locked.

        Scenario:
            1. Export a batch of two pickings to the WMS.
            2. The WMS cancels every line of the first picking.
        Expected:
            - The first picking is cancelled.
            - The second picking is untouched.
        """
        batch, picking_1, picking_2 = self._make_exported_batch()
        self.assertTrue(picking_1.edi_exported_on)
        move = picking_1.move_ids
        contents = self._process_incoming_messages(
            [self._cancelation_json(move, **self._batch_json_values(batch, move))]
        )
        self._process_contents()
        self.assertFalse(contents.error)
        self.assertEqual(picking_1.state, "cancel")
        self.assertEqual(picking_2.state, "assigned")

    def test_cancelation_exported_batch_then_reception(self):
        """A batch is done once its pickings are cancelled or received.

        Scenario:
            1. Export a batch of two pickings to the WMS.
            2. The WMS cancels the first picking.
            3. In a later run, the WMS receives the second picking in full.
        Expected:
            - The batch is done.
        """
        batch, picking_1, picking_2 = self._make_exported_batch()
        self._process_incoming_messages(
            [
                self._cancelation_json(
                    picking_1.move_ids,
                    **self._batch_json_values(batch, picking_1.move_ids),
                )
            ]
        )
        self._process_contents()

        contents = self._process_incoming_messages(
            [
                self._reception_json(
                    picking_2.move_ids,
                    20,
                    **self._batch_json_values(batch, picking_2.move_ids),
                )
            ]
        )
        self._process_contents()
        self.assertFalse(contents.error)
        self.assertEqual(picking_1.state, "cancel")
        self.assertEqual(picking_2.state, "done")
        self.assertEqual(batch.state, "done")

    def test_reception_exported_batch_then_cancelation(self):
        """A picking of a batch is cancelled after the other one is received.

        Scenario:
            1. Export a batch of two pickings to the WMS.
            2. The WMS receives the second picking in full.
            3. In a later run, the WMS cancels the first picking.
        Expected:
            - The first picking is cancelled, the second one is done.
        """
        batch, picking_1, picking_2 = self._make_exported_batch()
        self._process_incoming_messages(
            [
                self._reception_json(
                    picking_2.move_ids,
                    20,
                    **self._batch_json_values(batch, picking_2.move_ids),
                )
            ]
        )
        self._process_contents()
        self.assertEqual(picking_2.state, "done")

        contents = self._process_incoming_messages(
            [
                self._cancelation_json(
                    picking_1.move_ids,
                    **self._batch_json_values(batch, picking_1.move_ids),
                )
            ]
        )
        self._process_contents()
        self.assertFalse(contents.error)
        self.assertEqual(picking_1.state, "cancel")
        self.assertEqual(picking_2.state, "done")

    def test_cancelation_exported_batch_then_partial_reception(self):
        """A cancelled picking does not prevent backorders in its batch.

        Scenario:
            1. Export a batch of two pickings to the WMS.
            2. The WMS cancels the first picking.
            3. In a later run, the WMS receives part of the second picking.
        Expected:
            - The received part is validated in a backorder.
        """
        batch, picking_1, picking_2 = self._make_exported_batch()
        self._process_incoming_messages(
            [
                self._cancelation_json(
                    picking_1.move_ids,
                    **self._batch_json_values(batch, picking_1.move_ids),
                )
            ]
        )
        self._process_contents()

        contents = self._process_incoming_messages(
            [
                self._reception_json(
                    picking_2.move_ids,
                    5,
                    **self._batch_json_values(batch, picking_2.move_ids),
                )
            ]
        )
        self._process_contents()
        self.assertFalse(contents.error)
        backorder = picking_2.backorder_ids
        self.assertEqual(backorder.state, "done")
