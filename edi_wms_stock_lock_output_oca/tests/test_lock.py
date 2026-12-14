# Copyright 2026 Camptocamp SA
# @author Simone Orsi <simahawk@gmail.com>
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).
from odoo import fields
from odoo.exceptions import ValidationError
from odoo.tests import tagged

from .common import MESSAGE, EdiWmsStockLockCommon


@tagged("post_install", "-at_install")
class TestLock(EdiWmsStockLockCommon):
    """The transfers and lines sent to the WMS are locked."""

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.picking = cls._create_picking()
        cls.picking.action_confirm()

    def _change_picking(self, picking, user=None):
        """Change a key field of `picking` as the stock user."""
        picking.with_user(
            user or self.stock_user
        ).scheduled_date = "2026-01-01 10:00:00"

    def test_not_sent_not_locked(self):
        """A record not sent is not locked."""
        self.assertFalse(self.picking._edi_lock_output_is_locked())
        self._change_picking(self.picking)

    def test_exported_flag_does_not_lock(self):
        """The date of the export alone does not lock the record."""
        self.picking.edi_exported_on = fields.Datetime.now()
        self.assertFalse(self.picking._edi_lock_output_is_locked())
        self._change_picking(self.picking)

    def test_exchange_type_not_locking(self):
        """A record sent with an exchange type not flagged to lock is free."""
        self.exchange_type.lock_record_on_send = False
        self._send(self.picking)
        self.assertFalse(self.picking._edi_lock_output_is_locked())
        self._change_picking(self.picking)

    def test_exchange_not_sent(self):
        """A record with an exchange not sent yet is not locked."""
        self.backend.create_record(
            self.exchange_type.code,
            {"model": self.picking._name, "res_id": self.picking.id},
        )
        self.assertFalse(self.picking._edi_lock_output_is_locked())

    def test_sent_picking_locked(self):
        """The key fields of a transfer sent cannot be changed."""
        self._send(self.picking)
        self.assertEqual(self.picking._edi_lock_output_is_locked(), self.picking)
        with self.assertRaisesRegex(ValidationError, f"^{MESSAGE}$"):
            self._change_picking(self.picking)

    def test_sent_picking_other_fields(self):
        """The other fields of a transfer sent can be changed."""
        self._send(self.picking)
        self.picking.with_user(self.stock_user).origin = "WMS note"
        self.assertEqual(self.picking.origin, "WMS note")

    def test_sent_picking_moves_locked(self):
        """The quantity of the lines of a transfer sent cannot be changed."""
        self._send(self.picking)
        with self.assertRaisesRegex(ValidationError, f"^{MESSAGE}$"):
            self.picking.move_ids.with_user(self.stock_user).product_uom_qty = 20

    def test_bypass_group(self):
        """The users of the bypass group can change a transfer sent."""
        self._send(self.picking)
        self.stock_user.group_ids |= self.env.ref(
            "edi_lock_output_oca.group_bypass_lock"
        )
        self._change_picking(self.picking)

    def test_bypass_context(self):
        """The context key bypasses the lock of a transfer sent."""
        self._send(self.picking)
        picking = self.picking.with_context(edi_lock_output_bypass=True)
        self._change_picking(picking)
