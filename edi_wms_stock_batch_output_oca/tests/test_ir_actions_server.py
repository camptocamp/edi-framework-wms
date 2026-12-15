# Copyright 2026 Camptocamp SA
# @author Simone Orsi <simahawk@gmail.com>
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).
from odoo.tests import tagged

from .common import EdiWmsStockBatchCommon


@tagged("post_install", "-at_install")
class TestIrActionsServer(EdiWmsStockBatchCommon):
    def test_action_exports_batches(self):
        """The server action bound to the batches exports the selected ones."""
        picking = self._create_picking()
        picking.action_confirm()
        batch = self._create_batch(picking)
        batch.picking_type_id.edi_wms_exchange_type_id = self.exchange_type
        action = self.env.ref(
            "edi_wms_stock_batch_output_oca.ir_actions_server_edi_wms_export_batch"
        )
        self.assertEqual(action.binding_model_id.model, "stock.picking.batch")
        self.assertEqual(action.name, "EDI Export to WMS")
        action.with_context(
            active_model="stock.picking.batch", active_ids=batch.ids
        ).run()
        self.assertEqual(batch.exchange_record_ids.type_id, self.exchange_type)
