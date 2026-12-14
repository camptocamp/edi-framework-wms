# Copyright 2026 Camptocamp SA
# @author Simone Orsi <simahawk@gmail.com>
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).
from odoo.exceptions import ValidationError
from odoo.tests import tagged

from .common import MESSAGE, EdiWmsStockLockCommon


@tagged("post_install", "-at_install")
class TestLock(EdiWmsStockLockCommon):
    """The transfers, batches and lines sent to the WMS are locked."""

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.picking = cls._create_picking()
        cls.picking.action_confirm()
        cls.batch = cls._create_batch(cls._create_picking())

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
        """The flag of the export alone does not lock the record."""
        self.picking.wms_exported = True
        self.batch.wms_exported = True
        self.assertFalse(self.picking._edi_lock_output_is_locked())
        self.assertFalse(self.batch._edi_lock_output_is_locked())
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

    def test_sent_batch_locked(self):
        """The key fields of a batch sent cannot be changed."""
        self._send(self.batch)
        self.assertEqual(self.batch._edi_lock_output_is_locked(), self.batch)
        with self.assertRaisesRegex(ValidationError, f"^{MESSAGE}$"):
            batch = self.batch.with_user(self.stock_user)
            batch.scheduled_date = "2026-01-01 10:00:00"

    def test_sent_batch_picking_locked(self):
        """The transfers of a batch sent are locked with it."""
        self._send(self.batch)
        self.assertEqual(
            self.batch.picking_ids._edi_lock_output_is_locked(), self.batch.picking_ids
        )
        with self.assertRaisesRegex(ValidationError, f"^{MESSAGE}$"):
            self._change_picking(self.batch.picking_ids)

    def test_sent_batch_moves_locked(self):
        """The lines of the transfers of a batch sent are locked with it."""
        self._send(self.batch)
        with self.assertRaisesRegex(ValidationError, f"^{MESSAGE}$"):
            self.batch.move_ids.with_user(self.stock_user).product_uom_qty = 20

    def test_sent_batch_exported_picking_locked(self):
        """A transfer exported in a batch stays locked once out of it."""
        self._send(self.batch)
        picking = self.batch.picking_ids
        picking.wms_batch_id = self.batch
        picking.batch_id = False
        self.assertEqual(picking._edi_lock_output_is_locked(), picking)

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
