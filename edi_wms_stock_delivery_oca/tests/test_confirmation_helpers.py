# Copyright 2026 Camptocamp SA
# @author Simone Orsi <simahawk@gmail.com>
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl)
from unittest.mock import patch

from odoo import Command

from .common import StockDeliveryTestCommon


class TestConfirmationHelpers(StockDeliveryTestCommon):
    """The helpers a WMS integration calls to apply a delivery confirmation."""

    @classmethod
    def setUpClass(cls):
        """Put stock of the products to deliver."""
        super().setUpClass()
        cls._add_stock(cls.product, 50)
        cls._add_stock(cls.product_lot, 50, lot_name="LOT-1")

    def _make_exported_batch(self):
        """Return an exported batch of two deliveries."""
        picking_1 = self._make_outgoing_picking([(self.product, 3)])
        picking_2 = self._make_outgoing_picking([(self.product_lot, 5)])
        batch = self.env["stock.picking.batch"].create(
            {"picking_ids": [Command.set([picking_1.id, picking_2.id])]}
        )
        batch.action_confirm()
        batch.action_renumber_lines_positions()
        batch._edi_wms_export(self.exchange_type_delivery_create)
        batch.wms_exported = True
        return batch

    def test_set_confirmed_tracking_ref(self):
        """The tracking reference of the confirmation is set on the transfers."""
        picking = self._make_outgoing_picking([(self.product, 3)])
        picking._edi_wms_set_confirmed_tracking_ref("TRACK-1")
        self.assertEqual(picking.carrier_tracking_ref, "TRACK-1")

    def test_set_confirmed_carrier_name_does_nothing(self):
        """Recording the carrier of the shipping method is up to the integration."""
        picking = self._make_outgoing_picking([(self.product, 3)])
        carrier = picking.carrier_id
        picking._edi_wms_set_confirmed_carrier_name("any shipping method")
        self.assertEqual(picking.carrier_id, carrier)

    def test_validate_delivery(self):
        """A delivery with the full quantity done is validated."""
        picking = self._make_outgoing_picking([(self.product, 3)])
        picking.move_ids.quantity = 3
        picking._edi_wms_validate_delivery()
        self.assertEqual(picking.state, "done")

    def test_validate_delivery_batch(self):
        """A batch with its deliveries fully done is validated as a whole."""
        batch = self._make_exported_batch()
        for move in batch.move_ids:
            move.quantity = move.product_uom_qty
        batch._edi_wms_validate_delivery()
        self.assertEqual(batch.state, "done")
        self.assertEqual(set(batch.picking_ids.mapped("state")), {"done"})

    def test_select_move_to_confirm_empty(self):
        """No candidate, no move."""
        moves = self.env["stock.move"]
        self.assertFalse(
            self.env["stock.picking"]._edi_wms_select_move_to_confirm(moves)
        )

    def test_select_move_to_confirm_oldest_incomplete(self):
        """The quantity goes to the oldest move still missing quantity.

        Scenario:
            1. Two moves share the product and the position, as a move and
               its split do.
            2. The first one is complete, the second one is not.
        Expected:
            - The second one is selected.
        """
        picking = self._make_outgoing_picking([(self.product, 3)])
        move_1 = picking.move_ids
        move_2 = move_1.copy({"picking_id": picking.id, "product_uom_qty": 2})
        move_1.quantity = 3
        move_2.quantity = 0
        moves = move_1 | move_2
        selected = self.env["stock.picking"]._edi_wms_select_move_to_confirm(moves)
        self.assertEqual(selected, move_2)

    def test_select_move_to_confirm_all_complete(self):
        """When every move is complete, the oldest one is selected again."""
        picking = self._make_outgoing_picking([(self.product, 3)])
        move_1 = picking.move_ids
        move_2 = move_1.copy({"picking_id": picking.id, "product_uom_qty": 2})
        move_1.quantity = 3
        move_2.quantity = 2
        selected = self.env["stock.picking"]._edi_wms_select_move_to_confirm(
            move_2 | move_1
        )
        self.assertEqual(selected, move_1)

    def test_cancel_unconfirmed(self):
        """A delivery of a batch with nothing confirmed is cancelled."""
        batch = self._make_exported_batch()
        picking = batch.picking_ids[:1]
        picking._edi_wms_cancel_unconfirmed()
        self.assertEqual(picking.state, "cancel")

    def test_cancel_unconfirmed_keep_batch_context(self):
        """The context keeping the cancelled deliveries in their batch is used."""
        batch = self._make_exported_batch()
        picking = batch.picking_ids[:1]
        picking_cls = type(picking)
        with (
            patch.object(
                picking_cls,
                "_edi_wms_keep_batch_context",
                return_value={"wms_test_keep_batch": True},
            ),
            patch.object(picking_cls, "action_cancel", autospec=True) as cancel,
        ):
            picking._edi_wms_cancel_unconfirmed()
        cancel.assert_called_once()
        self.assertTrue(cancel.call_args.args[0].env.context["wms_test_keep_batch"])

    def test_detach_backorders_from_exported_batch(self):
        """The backorder of a delivery of an exported batch leaves the batch.

        Scenario:
            1. A delivery of an exported batch has a backorder in the batch.
            2. A backorder of a delivery out of any batch is not concerned.
        Expected:
            - The first one leaves its batch, its positions in the batch
              are cleared.
            - The second one is not touched.
        """
        batch = self._make_exported_batch()
        backorder = batch.picking_ids[:1]
        free = self._make_outgoing_picking([(self.product, 3)])
        self.assertTrue(backorder.move_ids.batch_position)
        (backorder | free)._edi_wms_detach_backorders_from_exported_batch()
        self.assertFalse(backorder.batch_id)
        self.assertFalse(backorder.move_ids.batch_position)
        self.assertFalse(free.batch_id)
