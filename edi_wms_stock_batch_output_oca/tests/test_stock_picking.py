# Copyright 2026 Camptocamp SA
# @author Simone Orsi <simahawk@gmail.com>
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).
from odoo import fields
from odoo.exceptions import UserError
from odoo.tests import tagged

from .common import EdiWmsStockBatchCommon


@tagged("post_install", "-at_install")
class TestStockPicking(EdiWmsStockBatchCommon):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.picking = cls._create_picking()
        cls.picking.action_confirm()

    def test_pre_export_hook_in_batch(self):
        """A transfer part of a batch is exported with its batch only."""
        self.picking.batch_id = self.env["stock.picking.batch"].create(
            {"picking_type_id": self.picking.picking_type_id.id}
        )
        with self.assertRaisesRegex(
            UserError, "^Cannot export single picking part of a batch$"
        ):
            self.picking._edi_wms_pre_export_hook()

    def test_pre_export_hook_without_batch(self):
        """A transfer out of a batch still passes the checks of the transfers."""
        self.assertFalse(self.picking.batch_id)
        self.picking._edi_wms_pre_export_hook()

    def test_keep_batch_context_empty(self):
        """No context is added to keep cancelled transfers in their batch."""
        self.assertEqual(self.picking._edi_wms_keep_batch_context(), {})

    def test_possible_batches_exclude_exported(self):
        """Exported batches and transfers are not offered to the auto batch."""
        batch = self._create_batch(self.picking)
        other = self._create_picking()
        other.action_confirm()
        self.assertIn(
            batch,
            self.env["stock.picking.batch"].search(
                other._get_possible_batches_domain()
            ),
        )
        batch.edi_exported_on = fields.Datetime.now()
        self.assertNotIn(
            batch,
            self.env["stock.picking.batch"].search(
                other._get_possible_batches_domain()
            ),
        )
        other.edi_exported_on = fields.Datetime.now()
        self.assertFalse(
            self.env["stock.picking"]
            .search(other._get_possible_pickings_domain())
            .filtered(lambda pick: pick == other)
        )
