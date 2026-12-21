# Copyright 2026 Camptocamp SA
# @author Simone Orsi <simahawk@gmail.com>
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl)
from freezegun import freeze_time

from odoo import Command, fields

from odoo.addons.edi_wms_stock_reception_oca.tests.common import (
    StockReceptionTestCommon,
)
from odoo.addons.edi_wms_stock_reception_oca.tests.test_stock_picking import (
    ReceptionExportTestMixin,
)


@freeze_time("2026-01-15 12:00:00")
class TestStockPickingBatch(ReceptionExportTestMixin, StockReceptionTestCommon):
    """The batches of receipts are exported with their receipts due."""

    def test_export_batch_picking(self):
        """A batch with a receipt due today is exported as a whole."""
        incoming_picking_1 = self._make_due_incoming_picking(
            self.product, fields.Datetime.now()
        )
        incoming_picking_2 = self._make_due_incoming_picking(
            self.product_lot, fields.Datetime.add(fields.Datetime.now(), days=2)
        )
        incoming_batch = self.env["stock.picking.batch"].create(
            {
                "picking_ids": [
                    Command.set([incoming_picking_1.id, incoming_picking_2.id])
                ]
            }
        )
        incoming_batch.action_confirm()
        incoming_batch.action_renumber_lines_positions()
        self.assertFalse(self._outbound_records_for(incoming_batch))
        self.env["stock.picking"]._edi_wms_cron_reception_export()
        self.assertFalse(self._outbound_records_for(incoming_picking_1))
        self.assertFalse(self._outbound_records_for(incoming_picking_2))
        self.assertTrue(self._outbound_records_for(incoming_batch))

    def test_export_batch_picking_missed_on_its_day(self):
        """A batch with a receipt due on a past day is exported."""
        incoming_picking_1 = self._make_due_incoming_picking(
            self.product, fields.Datetime.subtract(fields.Datetime.now(), days=1)
        )
        incoming_picking_2 = self._make_due_incoming_picking(
            self.product_lot, fields.Datetime.add(fields.Datetime.now(), days=3)
        )
        incoming_batch = self.env["stock.picking.batch"].create(
            {
                "picking_ids": [
                    Command.set([incoming_picking_1.id, incoming_picking_2.id])
                ]
            }
        )
        incoming_batch.action_confirm()
        incoming_batch.action_renumber_lines_positions()
        self.env["stock.picking"]._edi_wms_cron_reception_export()
        self.assertTrue(self._outbound_records_for(incoming_batch))


class TestStockPickingBatchLocalDay(ReceptionExportTestMixin, StockReceptionTestCommon):
    """The batches are due by the warehouse's local day.

    In January, Europe/Zurich is UTC+1: 15 January local runs from
    14 January 23:00 to 15 January 23:00 UTC.
    """

    @classmethod
    def setUpClass(cls):
        """Give the warehouse a time zone with an offset to UTC."""
        super().setUpClass()
        cls.warehouse.partner_id.tz = "Europe/Zurich"

    @freeze_time("2026-01-15 05:00:00")
    def test_export_batch_at_local_midnight(self):
        """A batch is due with its earliest receipt, at the local midnight."""
        # The batch is due with its earliest picking: 15 January 00:00 local
        picking_1 = self._make_due_incoming_picking(self.product, "2026-01-14 23:00:00")
        picking_2 = self._make_due_incoming_picking(
            self.product_lot, "2026-01-15 10:00:00"
        )
        batch = self.env["stock.picking.batch"].create(
            {"picking_ids": [Command.set([picking_1.id, picking_2.id])]}
        )
        batch.action_confirm()
        batch.action_renumber_lines_positions()
        self.env["stock.picking"]._edi_wms_cron_reception_export()
        self.assertTrue(self._outbound_records_for(batch))
        self.assertFalse(self._outbound_records_for(picking_1))
        self.assertFalse(self._outbound_records_for(picking_2))
