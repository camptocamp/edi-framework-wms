# Copyright 2026 Camptocamp SA
# @author Simone Orsi <simahawk@gmail.com>
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl)
from .common import StockDeliveryBatchTestCommon


class TestBatchExportedOn(StockDeliveryBatchTestCommon):
    """The export date of a batch follows the sending of its exchange."""

    def test_export_batch(self):
        """Sending the exchange of a batch dates the batch and its deliveries.

        Scenario:
            1. Group two deliveries in a batch.
            2. Export the batch to the WMS, and send the exchange.
        Expected:
            - The batch has an export date, and so have its deliveries.
        """
        self._add_stock(self.product, 3)
        self._add_stock(self.product_lot, 5)
        batch = self._make_batch([[(self.product, 3)], [(self.product_lot, 5)]])
        exchange_record = batch._edi_wms_export(self.exchange_type_delivery_create)
        self.assertFalse(batch.edi_exported_on)
        exchange_record.edi_exchange_state = "output_sent"
        self.assertTrue(batch.edi_exported_on)
        self.assertEqual(batch.wms_exported_picking_ids, batch.picking_ids)
        for picking in batch.picking_ids:
            self.assertEqual(picking.edi_exported_on, batch.edi_exported_on)
