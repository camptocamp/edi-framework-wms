# Copyright 2026 Camptocamp SA
# @author Simone Orsi <simahawk@gmail.com>
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl)
from unittest.mock import patch

from odoo import fields

from .common import StockDeliveryBatchTestCommon


class TestBatchConfirmationHelpers(StockDeliveryBatchTestCommon):
    """The helpers a WMS integration calls to apply a batch confirmation."""

    @classmethod
    def setUpClass(cls):
        """Put stock of the products to deliver."""
        super().setUpClass()
        cls._add_stock(cls.product, 50)
        cls._add_stock(cls.product_lot, 50, lot_name="LOT-1")

    def test_validate_delivery_batch(self):
        """A batch with its deliveries fully done is validated as a whole."""
        batch = self._make_exported_batch()
        for move in batch.move_ids:
            move.quantity = move.product_uom_qty
        batch._edi_wms_validate_delivery()
        self.assertEqual(batch.state, "done")
        self.assertEqual(set(batch.picking_ids.mapped("state")), {"done"})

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
        batch.edi_exported_on = fields.Datetime.now()
        backorder = batch.picking_ids[:1]
        free = self._make_outgoing_picking([(self.product, 3)])
        self.assertTrue(backorder.move_ids.batch_position)
        (backorder | free)._edi_wms_detach_backorders_from_exported_batch()
        self.assertFalse(backorder.batch_id)
        self.assertFalse(backorder.move_ids.batch_position)
        self.assertFalse(free.batch_id)
