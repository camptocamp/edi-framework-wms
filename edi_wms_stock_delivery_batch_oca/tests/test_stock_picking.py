# Copyright 2026 Camptocamp SA
# @author Simone Orsi <simahawk@gmail.com>
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl)
from odoo import Command

from .common import StockDeliveryBatchTestCommon


class TestStockPickingDeliveryBatch(StockDeliveryBatchTestCommon):
    """The cron exports the batches of deliveries, with their deliveries."""

    def test_export_batch_outbound_picking(self):
        """Batch picking with multiple outbound pickings should be exportable."""
        self._add_stock(self.product, 20)
        self._add_stock(self.product_lot, 15)
        outbound_batch = self._make_batch(
            [[(self.product, 20)], [(self.product_lot, 15)]]
        )
        self.assertEqual(outbound_batch.state, "in_progress")
        self.assertFalse(self._delivery_records_for(outbound_batch))

        # Run the export cron
        self.env["stock.picking"]._edi_wms_cron_delivery_export()

        # Verify EDI record was created for the batch, and not for its pickings
        self.assertTrue(self._delivery_records_for(outbound_batch))
        for picking in outbound_batch.picking_ids:
            self.assertFalse(self._delivery_records_for(picking))

    def test_do_not_export_picking_in_not_ready_batch(self):
        """A picking of a batch not ready for export is neither exported nor raises."""
        self._add_stock(self.product, 10)
        outgoing_picking = self._make_outgoing_picking([(self.product, 10)])
        self.env["stock.picking.batch"].create(
            {"picking_ids": [Command.set([outgoing_picking.id])]}
        )
        self.assertTrue(outgoing_picking.batch_id)
        self.assertEqual(outgoing_picking.batch_id.state, "draft")

        # Run the export cron - must not raise
        self.env["stock.picking"]._edi_wms_cron_delivery_export()

        # Picking must not have been exported individually
        self.assertFalse(self._delivery_records_for(outgoing_picking))

    def test_cron_continues_when_a_batch_picking_is_not_ready(self):
        """A picking stuck in a not-ready batch does not block the others."""
        self._add_stock(self.product, 10)
        self._add_stock(self.product_lot, 5)
        picking_in_draft_batch = self._make_outgoing_picking([(self.product, 10)])
        self.env["stock.picking.batch"].create(
            {"picking_ids": [Command.set([picking_in_draft_batch.id])]}
        )
        standalone_picking = self._make_outgoing_picking([(self.product_lot, 5)])

        # Run the export cron - must not raise despite the not-ready batch picking
        self.env["stock.picking"]._edi_wms_cron_delivery_export()

        self.assertFalse(self._delivery_records_for(picking_in_draft_batch))
        self.assertTrue(self._delivery_records_for(standalone_picking))

    def test_do_not_export_already_exported_batch(self):
        """A batch with an export date is not exported again."""
        self._add_stock(self.product, 20)
        self._add_stock(self.product_lot, 15)
        batch = self._make_batch([[(self.product, 20)], [(self.product_lot, 15)]])
        self.env["stock.picking"]._edi_wms_cron_delivery_export()
        records = self._delivery_records_for(batch)
        self.assertEqual(len(records), 1)
        records.edi_exchange_state = "output_sent"
        self.assertTrue(batch.edi_exported_on)
        self.env["stock.picking"]._edi_wms_cron_delivery_export()
        self.assertEqual(self._delivery_records_for(batch), records)
