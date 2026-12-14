# Copyright 2026 Camptocamp SA
# @author Simone Orsi <simahawk@gmail.com>
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).
from odoo.exceptions import ValidationError
from odoo.tests import tagged

from .common import MESSAGE, EdiWmsStockLockCommon


@tagged("post_install", "-at_install")
class TestStockMove(EdiWmsStockLockCommon):
    """The moves of the transfers sent."""

    def test_move_locked_with_picking(self):
        """A move is locked as its transfer."""
        picking = self._create_picking()
        move = picking.move_ids
        self.assertFalse(move._edi_lock_output_is_locked())
        self._send(picking)
        self.assertEqual(move._edi_lock_output_is_locked(), move)

    def test_locked_fields(self):
        """The position of the moves is locked."""
        fields_ = self.env["stock.move"]._edi_lock_output_fields()
        self.assertIn("position", fields_)
        self.assertIn("batch_position", fields_)
        self.assertIn("product_uom_qty", fields_)

    def test_receipt_deadline_locked(self):
        """The deadline of a move of a receipt sent cannot be changed."""
        picking = self._create_picking()
        move = picking.move_ids.with_user(self.stock_user)
        move.date_deadline = "2026-01-01 10:00:00"
        self._send(picking)
        with self.assertRaisesRegex(ValidationError, f"^{MESSAGE}$"):
            move.date_deadline = "2026-01-02 10:00:00"

    def test_delivery_deadline_not_locked(self):
        """The deadline of a move of a delivery sent can be changed."""
        picking = self._create_picking(self.warehouse.out_type_id)
        self._send(picking)
        picking.move_ids.with_user(self.stock_user).date_deadline = (
            "2026-01-02 10:00:00"
        )
        self.assertTrue(picking.move_ids.date_deadline)
