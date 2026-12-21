# Copyright 2026 Camptocamp SA
# @author Simone Orsi <simahawk@gmail.com>
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl)
from unittest.mock import patch

from .common import StockDeliveryTestCommon


class TestConfirmationHelpers(StockDeliveryTestCommon):
    """The helpers a WMS integration calls to apply a delivery confirmation."""

    @classmethod
    def setUpClass(cls):
        """Put stock of the products to deliver."""
        super().setUpClass()
        cls._add_stock(cls.product, 50)
        cls._add_stock(cls.product_lot, 50, lot_name="LOT-1")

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
        """A delivery with nothing confirmed is cancelled."""
        picking = self._make_outgoing_picking([(self.product, 3)])
        picking._edi_wms_cancel_unconfirmed()
        self.assertEqual(picking.state, "cancel")

    def test_cancel_unconfirmed_context(self):
        """The context of the hook is applied to the cancellation."""
        picking = self._make_outgoing_picking([(self.product, 3)])
        picking_cls = type(picking)
        with (
            patch.object(
                picking_cls,
                "_edi_wms_cancel_unconfirmed_context",
                return_value={"wms_test_context": True},
            ),
            patch.object(picking_cls, "action_cancel", autospec=True) as cancel,
        ):
            picking._edi_wms_cancel_unconfirmed()
        cancel.assert_called_once()
        self.assertTrue(cancel.call_args.args[0].env.context["wms_test_context"])
        self.assertTrue(cancel.call_args.args[0].env.context["edi_lock_output_bypass"])

    def test_validate_delivery_context(self):
        """The validation of a delivery bypasses the lock of the sent records."""
        picking = self._make_outgoing_picking([(self.product, 3)])
        picking.action_confirm()
        with patch.object(type(picking), "button_validate", autospec=True) as validate:
            picking._edi_wms_validate_delivery()
        validate.assert_called_once()
        self.assertTrue(
            validate.call_args.args[0].env.context["edi_lock_output_bypass"]
        )
