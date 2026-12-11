# Copyright 2026 Camptocamp SA
# @author Simone Orsi <simahawk@gmail.com>
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).
from odoo.exceptions import ValidationError
from odoo.tests import tagged
from odoo.tests.common import new_test_user

from .common import EdiWmsStockCommon

MESSAGE = "This record is locked because it has already been exported to WMS."


@tagged("post_install", "-at_install")
class TestLock(EdiWmsStockCommon):
    """The exported transfers, batches and their lines are locked.

    The superuser belongs to the bypass group: the changes are made by a
    stock user.
    """

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.stock_user = new_test_user(
            cls.env, login="edi_wms_stock_user", groups="stock.group_stock_user"
        )
        cls.picking = cls._create_picking()
        cls.picking.action_confirm()
        cls.batch = cls._create_batch(cls._create_picking())

    def _change_picking(self, picking, user=None):
        """Change a key field of `picking` as the stock user."""
        picking.with_user(
            user or self.stock_user
        ).scheduled_date = "2026-01-01 10:00:00"

    def test_not_exported_not_locked(self):
        """A record not exported is not locked."""
        self.assertFalse(self.picking._edi_lock_output_is_locked())
        self._change_picking(self.picking)

    def test_exported_picking_locked(self):
        """The key fields of an exported transfer cannot be changed."""
        self.picking.wms_exported = True
        with self.assertRaisesRegex(ValidationError, f"^{MESSAGE}$"):
            self._change_picking(self.picking)

    def test_exported_picking_moves_locked(self):
        """The quantity of the lines of an exported transfer cannot be changed."""
        self.picking.wms_exported = True
        with self.assertRaisesRegex(ValidationError, f"^{MESSAGE}$"):
            self.picking.move_ids.with_user(self.stock_user).product_uom_qty = 20

    def test_exported_batch_locked(self):
        """The key fields of an exported batch cannot be changed."""
        self.batch.wms_exported = True
        with self.assertRaisesRegex(ValidationError, f"^{MESSAGE}$"):
            batch = self.batch.with_user(self.stock_user)
            batch.scheduled_date = "2026-01-01 10:00:00"

    def test_bypass(self):
        """The users of the bypass group can change an exported transfer."""
        self.picking.wms_exported = True
        self.stock_user.group_ids |= self.env.ref(
            "edi_lock_output_oca.group_bypass_lock"
        )
        self._change_picking(self.picking)

    def test_locked_when_sent(self):
        """A transfer is locked once an exchange of a locking type was sent."""
        record = self.picking._edi_create_exchange_record(self.exchange_type)
        self.assertFalse(self.picking._edi_lock_output_is_locked())
        record.edi_exchange_state = "output_sent"
        self.assertEqual(self.picking._edi_lock_output_is_locked(), self.picking)
        with self.assertRaisesRegex(ValidationError, f"^{MESSAGE}$"):
            self._change_picking(self.picking)
