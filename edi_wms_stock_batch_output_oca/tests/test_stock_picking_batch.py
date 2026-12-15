# Copyright 2026 Camptocamp SA
# @author Simone Orsi <simahawk@gmail.com>
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).
from odoo import fields
from odoo.exceptions import UserError
from odoo.tests import tagged

from .common import EdiWmsStockBatchCommon


@tagged("post_install", "-at_install")
class TestStockPickingBatch(EdiWmsStockBatchCommon):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.picking = cls._create_picking()
        cls.picking.action_confirm()
        cls.batch = cls._create_batch(cls.picking)

    def test_pre_export_hook_ok(self):
        """An in progress batch with positions can be exported."""
        self.assertEqual(self.batch.state, "in_progress")
        self.assertTrue(self.batch.move_ids.batch_position)
        self.batch._edi_wms_pre_export_hook()

    def test_pre_export_hook_state(self):
        """A batch not in progress cannot be exported."""
        self.batch.state = "draft"
        with self.assertRaisesRegex(
            UserError, "^Only in progress batch pickings can be exported to WMS$"
        ):
            self.batch._edi_wms_pre_export_hook()

    def test_pre_export_hook_already_exported(self):
        """A batch already exported cannot be exported again."""
        self.batch.edi_exported_on = fields.Datetime.now()
        with self.assertRaisesRegex(
            UserError, "^Cannot export already exported batch picking$"
        ):
            self.batch._edi_wms_pre_export_hook()

    def test_pre_export_hook_missing_position(self):
        """A batch with a line without batch position cannot be exported."""
        self.batch.move_ids.batch_position = False
        with self.assertRaisesRegex(
            UserError, "^Cannot export batch picking with missing positions$"
        ):
            self.batch._edi_wms_pre_export_hook()

    def test_exported_batch_flags_its_transfers(self):
        """Flagging a batch exported flags its transfers and links them to it."""
        self.batch.edi_exported_on = fields.Datetime.now()
        self.assertTrue(self.picking.edi_exported_on)
        self.assertEqual(self.picking.wms_batch_id, self.batch)
        self.assertEqual(self.batch.wms_exported_picking_ids, self.picking)

    def test_export_creates_exchange_record(self):
        """Exporting a batch creates the exchange record of the exchange type."""
        self.batch.picking_type_id.edi_wms_exchange_type_id = self.exchange_type
        self.batch.action_edi_wms_export()
        self.assertEqual(self.batch.exchange_record_ids.type_id, self.exchange_type)
