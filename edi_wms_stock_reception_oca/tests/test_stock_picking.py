# Copyright 2026 Camptocamp SA
# @author Simone Orsi <simahawk@gmail.com>
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl)


from freezegun import freeze_time

from odoo import Command, fields

from .common import StockReceptionTestCommon


class ReceptionExportTestMixin:
    def _make_due_incoming_picking(self, product, deadline):
        """Return a receipt whose goods arrive on ``deadline``."""
        purchase_order = self._make_purchase_order([(product, 100)])
        purchase_order.order_line.date_planned = deadline
        purchase_order.button_confirm()
        picking = purchase_order.picking_ids
        picking.action_renumber_lines_positions()
        return picking


@freeze_time("2026-01-15 12:00:00")
class TestStockPicking(ReceptionExportTestMixin, StockReceptionTestCommon):
    def test_export_picking_arriving_today(self):
        """A receipt with a deadline today is exported."""
        incoming_picking = self._make_due_incoming_picking(
            self.product, fields.Datetime.now()
        )
        # The warehouse handles the goods two days after they arrive
        incoming_picking.scheduled_date = fields.Datetime.add(
            fields.Datetime.now(), days=2
        )
        self.assertFalse(self._outbound_records_for(incoming_picking))
        self.env["stock.picking"]._edi_wms_cron_reception_export()
        self.assertTrue(self._outbound_records_for(incoming_picking))

    def test_do_not_export_future_picking(self):
        """A receipt with a deadline in the future is not exported."""
        incoming_picking = self._make_due_incoming_picking(
            self.product, fields.Datetime.add(fields.Datetime.now(), days=2)
        )
        self.env["stock.picking"]._edi_wms_cron_reception_export()
        self.assertFalse(self._outbound_records_for(incoming_picking))

    def test_export_picking_missed_on_its_day(self):
        """A receipt due on a past day that was not exported is exported."""
        incoming_picking = self._make_due_incoming_picking(
            self.product, fields.Datetime.subtract(fields.Datetime.now(), days=1)
        )
        self.env["stock.picking"]._edi_wms_cron_reception_export()
        self.assertTrue(self._outbound_records_for(incoming_picking))

    def test_export_picking_without_deadline_on_scheduled_date(self):
        """A receipt without deadline is exported on its scheduled date."""
        incoming_picking = self._make_incoming_picking(
            [(self.product, 100)], with_purchase_order=False
        )
        incoming_picking.action_renumber_lines_positions()
        self.assertFalse(incoming_picking.date_deadline)
        self.env["stock.picking"]._edi_wms_cron_reception_export()
        self.assertTrue(self._outbound_records_for(incoming_picking))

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

    def test_refused_picking_does_not_stop_the_export(self):
        """A receipt the export refuses is logged and the others are exported."""
        refused_picking = self._make_due_incoming_picking(
            self.product, fields.Datetime.now()
        )
        refused_picking.move_ids.position = False
        incoming_picking = self._make_due_incoming_picking(
            self.product_2, fields.Datetime.now()
        )

        logger = "odoo.addons.edi_wms_stock_output_oca.models.stock_picking"
        with self.assertLogs(logger, "ERROR") as logs:
            self.env["stock.picking"]._edi_wms_cron_reception_export()

        self.assertEqual(
            logs.output,
            [
                f"ERROR:{logger}:{refused_picking.name} not exported to WMS: "
                "Cannot export picking with missing positions"
            ],
        )
        self.assertFalse(self._outbound_records_for(refused_picking))
        self.assertTrue(self._outbound_records_for(incoming_picking))


class TestStockPickingWarehouseLocalDay(
    ReceptionExportTestMixin, StockReceptionTestCommon
):
    """The export selects the receipts due by the warehouse's local day.

    In January, Europe/Zurich is UTC+1: 15 January local runs from
    14 January 23:00 to 15 January 23:00 UTC.
    """

    @classmethod
    def setUpClass(cls):
        """Give the warehouse a time zone with an offset to UTC."""
        super().setUpClass()
        cls.warehouse.partner_id.tz = "Europe/Zurich"

    @freeze_time("2026-01-15 05:00:00")
    def test_export_picking_at_local_midnight(self):
        """A receipt due at the local midnight opening the day is exported."""
        # 15 January 00:00 local
        picking = self._make_due_incoming_picking(self.product, "2026-01-14 23:00:00")
        self.env["stock.picking"]._edi_wms_cron_reception_export()
        self.assertTrue(self._outbound_records_for(picking))

    @freeze_time("2026-01-15 05:00:00")
    def test_do_not_export_tomorrow_early_picking(self):
        """A receipt due early tomorrow, local time, is not exported today."""
        # 16 January 01:00 local
        picking = self._make_due_incoming_picking(self.product, "2026-01-16 00:00:00")
        self.env["stock.picking"]._edi_wms_cron_reception_export()
        self.assertFalse(self._outbound_records_for(picking))

    @freeze_time("2026-01-14 23:30:00")
    def test_export_just_after_local_midnight(self):
        """A receipt due just after the local midnight is exported that day."""
        # Run at 15 January 00:30 local, picking at 15 January 08:00 local
        picking = self._make_due_incoming_picking(self.product, "2026-01-15 07:00:00")
        self.env["stock.picking"]._edi_wms_cron_reception_export()
        self.assertTrue(self._outbound_records_for(picking))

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

    def test_do_not_export_type_not_set_up(self):
        """A reception of an operation type without exchange type is not exported.

        Scenario:
            1. The reception's operation type has no WMS exchange type.
            2. Run the export cron.
        Expected:
            - No exchange record for the reception.
        """
        incoming_picking = self._make_incoming_picking([(self.product, 100)])
        incoming_picking.action_renumber_lines_positions()
        incoming_picking.picking_type_id.edi_wms_exchange_type_id = False
        self.env["stock.picking"]._edi_wms_cron_reception_export()
        self.assertFalse(self._outbound_records_for(incoming_picking))

    def test_export_no_type_set_up(self):
        """Without any incoming type set up, the cron only logs a warning."""
        self.env["stock.picking.type"].with_context(active_test=False).search(
            [("code", "=", "incoming")]
        ).edi_wms_exchange_type_id = False
        logger = "odoo.addons.edi_wms_stock_reception_oca.models.stock_picking"
        with self.assertLogs(logger, "WARNING") as logs:
            self.env["stock.picking"]._edi_wms_cron_reception_export()
        self.assertEqual(
            logs.output,
            [
                f"WARNING:{logger}:No incoming operation type set up for WMS "
                "export, skipping WMS reception export"
            ],
        )
