# Copyright 2026 Camptocamp SA
# @author Simone Orsi <simahawk@gmail.com>
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl)
from unittest.mock import patch

from odoo import Command
from odoo.exceptions import UserError

from .common import CONTENT_LOGGER, StockReceptionTestCommon


class TestStockPickingCancelation(StockReceptionTestCommon):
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
        batch.wms_exported = True
        return batch, picking_1, picking_2

    def _batch_json_values(self, batch, move):
        """Return the content values identifying a move of the batch."""
        return {
            "reference": batch.name,
            "position": move.batch_position,
            "purchase_order_number": move.purchase_line_id.order_id.name,
        }

    def test_cancelation_with_reception_same_run(self):
        """A line cancelled while the others are received cancels the picking.

        Scenario (BSALCT-1267):
            1. Confirm a purchase order of two lines.
            2. The WMS cancels the first line and receives the second one in
               full, in two messages processed in the same run.
        Expected:
            - The received line is validated in a backorder.
            - The original picking, only left with the first line, is cancelled.
        """
        picking = self._make_incoming_picking(
            [(self.product, 10), (self.product_2, 20)]
        )
        move_1, move_2 = picking.move_ids
        po_name = move_1.purchase_line_id.order_id.name
        contents = self._process_incoming_messages(
            [self._cancelation_json(move_1, purchase_order_number=po_name)],
            [self._reception_json(move_2, 20, purchase_order_number=po_name)],
        )
        self._process_contents()
        self.assertFalse(any(contents.mapped("error")))
        backorder = picking.backorder_ids
        self.assertEqual(backorder.state, "done")
        self.assertEqual(backorder.move_ids.quantity, 20)
        self.assertEqual(move_1.state, "cancel")
        self.assertEqual(picking.state, "cancel")

    def test_cancelation_with_failed_reception_same_run(self):
        """A line is not cancelled when its reception failed in the same run.

        Scenario:
            1. Remove the Quarantine Location of the warehouse.
            2. The WMS receives part of a line in quarantine stock, then cancels the
               rest of it, in two messages processed in the same run.
        Expected:
            - The reception fails, and the line stays open.
            - The cancelation is flagged with an error.
        """
        self.warehouse.wh_quarantine_stock_loc_id = False
        picking = self._make_incoming_picking([(self.product, 10)])
        move = picking.move_ids
        reception, cancelation = self._process_incoming_messages(
            [self._reception_json(move, 4, stock_type="quarantine")],
            [self._cancelation_json(move)],
        )
        error = (
            f"Could not receive the quarantine stock of picking {picking.name}: "
            f"No Quarantine Location is set on warehouse {self.warehouse.display_name}"
        )
        with self.assertLogs(CONTENT_LOGGER, level="WARNING") as logs:
            self._process_contents()
        self.assertEqual([log.getMessage() for log in logs.records], [error])
        self.assertEqual(reception.error, error)
        self.assertEqual(
            cancelation.error,
            f"Position {move.position} of {picking.name} is not cancelled, as its "
            "reception failed.",
        )
        self.assertEqual(move.state, "assigned")
        self.assertEqual(picking.state, "assigned")

    def test_cancelation_after_reception(self):
        """A line cancelled after the others were received cancels the picking.

        Scenario:
            1. Confirm a purchase order of two lines.
            2. The WMS receives the second line in full.
            3. In a later run, the WMS cancels the first line.
        Expected:
            - The received line is validated in a backorder.
            - The original picking, only left with the first line, is cancelled.
        """
        picking = self._make_incoming_picking(
            [(self.product, 10), (self.product_2, 20)]
        )
        move_1, move_2 = picking.move_ids
        po_name = move_1.purchase_line_id.order_id.name
        self._process_incoming_messages(
            [self._reception_json(move_2, 20, purchase_order_number=po_name)]
        )
        self._process_contents()
        backorder = picking.backorder_ids
        self.assertEqual(backorder.state, "done")
        self.assertEqual(picking.state, "assigned")

        self._process_incoming_messages(
            [self._cancelation_json(move_1, purchase_order_number=po_name)]
        )
        self._process_contents()
        self.assertEqual(move_1.state, "cancel")
        self.assertEqual(picking.state, "cancel")
        self.assertEqual(backorder.state, "done")

    def test_cancelation_after_partial_reception_same_run(self):
        """A line partially received and cancelled only cancels the open rest.

        Scenario:
            1. Confirm a purchase order of one line of 10 units.
            2. The WMS receives 4 units and cancels the line in the same run.
        Expected:
            - The 4 units are validated in a backorder.
            - The 6 units left open are cancelled, and so is the original picking.
        """
        picking = self._make_incoming_picking([(self.product, 10)])
        move = picking.move_ids
        po_name = move.purchase_line_id.order_id.name
        self._process_incoming_messages(
            [self._reception_json(move, 4, purchase_order_number=po_name)],
            [self._cancelation_json(move, purchase_order_number=po_name)],
        )
        self._process_contents()
        backorder = picking.backorder_ids
        self.assertEqual(backorder.state, "done")
        self.assertEqual(backorder.move_ids.quantity, 4)
        self.assertEqual(move.state, "cancel")
        self.assertEqual(move.product_uom_qty, 6)
        self.assertEqual(picking.state, "cancel")

    def test_cancelation_whole_picking(self):
        """Cancelling every line cancels the picking and tells why.

        Scenario:
            1. Confirm a purchase order of one line.
            2. The WMS cancels that line, in a message also holding a reception
               of another picking.
        Expected:
            - Both items of the message are stored for processing.
            - The picking is cancelled, with a message naming the position.
            - The other picking is received.
        """
        picking = self._make_incoming_picking([(self.product, 10)])
        other_picking = self._make_incoming_picking([(self.product_2, 5)])
        move = picking.move_ids
        other_move = other_picking.move_ids
        contents = self._process_incoming_messages(
            [
                self._cancelation_json(
                    move, purchase_order_number=move.purchase_line_id.order_id.name
                ),
                self._reception_json(
                    other_move,
                    5,
                    purchase_order_number=other_move.purchase_line_id.order_id.name,
                ),
            ]
        )
        self.assertEqual(len(contents), 2)
        self._process_contents()
        self.assertFalse(any(contents.mapped("error")))
        self.assertEqual(picking.state, "cancel")
        self.assertTrue(
            any(
                f"Position {move.position}" in str(message.body)
                and "cancelled by the WMS" in str(message.body)
                for message in picking.message_ids
            )
        )
        self.assertEqual(other_picking.state, "done")

    def test_cancelation_already_cancelled(self):
        """The cancelation of a move already cancelled is processed without error."""
        picking = self._make_incoming_picking([(self.product, 10)])
        move = picking.move_ids
        picking.action_cancel()
        contents = self._process_incoming_messages(
            [
                self._cancelation_json(
                    move, purchase_order_number=move.purchase_line_id.order_id.name
                )
            ]
        )
        self._process_contents()
        self.assertFalse(contents.error)
        self.assertEqual(picking.state, "cancel")

    def test_cancelation_already_received(self):
        """The cancelation of a move already fully received is reported as an error."""
        picking = self._make_incoming_picking([(self.product, 10)])
        move = picking.move_ids
        po_name = move.purchase_line_id.order_id.name
        self._process_incoming_messages(
            [self._reception_json(move, 10, purchase_order_number=po_name)]
        )
        self._process_contents()
        self.assertEqual(move.state, "done")

        contents = self._process_incoming_messages(
            [self._cancelation_json(move, purchase_order_number=po_name)]
        )
        self._process_contents()
        self.assertIn("already received", contents.error)
        self.assertEqual(move.state, "done")

    def test_cancelation_failing(self):
        """A cancelation that fails is reported without blocking the others.

        Scenario:
            1. Confirm two purchase orders of one line each.
            2. The WMS cancels both lines, but the first cancel fails.
        Expected:
            - The first message gets an error, and its picking stays open.
            - The second picking is cancelled.
        """
        picking = self._make_incoming_picking([(self.product, 10)])
        other_picking = self._make_incoming_picking([(self.product_2, 5)])
        move = picking.move_ids
        other_move = other_picking.move_ids
        contents = self._process_incoming_messages(
            [
                self._cancelation_json(
                    move, purchase_order_number=move.purchase_line_id.order_id.name
                )
            ],
            [
                self._cancelation_json(
                    other_move,
                    purchase_order_number=other_move.purchase_line_id.order_id.name,
                )
            ],
        )
        stock_move_cls = type(self.env["stock.move"])
        action_cancel = stock_move_cls._action_cancel

        def _action_cancel(moves):
            """Cancel the moves as Odoo does, except the locked one that fails."""
            if move in moves:
                raise UserError(self.env._("Locked move"))
            return action_cancel(moves)

        with (
            patch.object(stock_move_cls, "_action_cancel", _action_cancel),
            self.assertLogs(
                "odoo.addons.edi_wms_stock_reception_oca.models."
                "edi_wms_stock_move_content",
                level="WARNING",
            ) as logs,
        ):
            self._process_contents()
        self.assertEqual(
            logs.output,
            [
                "WARNING:odoo.addons.edi_wms_stock_reception_oca.models."
                "edi_wms_stock_move_content:Could not cancel position "
                f"{move.position} of picking {picking.name}: Locked move"
            ],
        )
        content = contents.filtered(
            lambda rec: rec.content["product"] == self.product.default_code
        )
        self.assertEqual(
            content.error,
            f"Could not cancel position {move.position} of picking {picking.name}: "
            "Locked move",
        )
        self.assertEqual(picking.state, "assigned")
        self.assertFalse((contents - content).error)
        self.assertEqual(other_picking.state, "cancel")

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
        self.assertTrue(picking_1.wms_exported)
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
