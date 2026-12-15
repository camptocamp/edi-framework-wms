# Copyright 2026 Camptocamp SA
# @author Simone Orsi <simahawk@gmail.com>
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).
from odoo.tests import tagged

from .common import EdiWmsStockLockBatchCommon


@tagged("post_install", "-at_install")
class TestStockMove(EdiWmsStockLockBatchCommon):
    def test_locked_fields(self):
        """The position in the batch of the moves is locked."""
        fields_ = self.env["stock.move"]._edi_lock_output_fields()
        self.assertIn("batch_position", fields_)

    def test_picking_locked_fields(self):
        """The batch of the transfers is locked."""
        fields_ = self.env["stock.picking"]._edi_lock_output_fields()
        self.assertIn("batch_id", fields_)
