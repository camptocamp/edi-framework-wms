# Copyright 2026 Camptocamp SA
# @author Simone Orsi <simahawk@gmail.com>
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).
from odoo import fields
from odoo.exceptions import ValidationError
from odoo.tests import tagged

from odoo.addons.edi_wms_stock_lock_output_oca.tests.common import MESSAGE

from .common import EdiWmsStockLockBatchCommon


@tagged("post_install", "-at_install")
class TestLock(EdiWmsStockLockBatchCommon):
    """The batches sent to the WMS are locked with their transfers and lines."""

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.batch = cls._create_batch(cls._create_picking())

    def _change_picking(self, picking, user=None):
        """Change a key field of `picking` as the stock user."""
        picking.with_user(
            user or self.stock_user
        ).scheduled_date = "2026-01-01 10:00:00"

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

    def test_exported_flag_does_not_lock(self):
        """The date of the export alone does not lock the batch."""
        self.batch.edi_exported_on = fields.Datetime.now()
        self.assertFalse(self.batch._edi_lock_output_is_locked())

    def test_batch_bypass_group(self):
        """The users of the bypass group can change a batch sent."""
        self._send(self.batch)
        self.stock_user.group_ids |= self.env.ref(
            "edi_lock_output_oca.group_bypass_lock"
        )
        self.batch.with_user(self.stock_user).scheduled_date = "2026-01-01 10:00:00"
