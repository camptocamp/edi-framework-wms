# Copyright 2026 Camptocamp SA
# @author Simone Orsi <simahawk@gmail.com>
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl)


from odoo import Command

from .common import StockDeliveryTestCommon


class TestStockPickingDelivery(StockDeliveryTestCommon):
    def test_export_assigned_outbound_picking(self):
        """Outbound picking in assigned state should be eligible for export."""
        self._add_stock(self.product, 50)
        outgoing_picking = self._make_outgoing_picking([(self.product, 50)])
        # Ensure the picking is in assigned state and not exported yet
        self.assertEqual(outgoing_picking.state, "assigned")
        self.assertFalse(outgoing_picking.wms_exported)
        self.assertFalse(self._delivery_records_for(outgoing_picking))

        # Run the export cron
        self.env["stock.picking"]._edi_wms_cron_delivery_export()

        # Verify EDI record was created
        self.assertTrue(self._delivery_records_for(outgoing_picking))

    def test_do_not_export_type_not_set_up(self):
        """A delivery of an operation type without exchange type is not exported.

        Scenario:
            1. The delivery's operation type has no WMS exchange type.
            2. Run the export cron.
        Expected:
            - No exchange record for the delivery.
        """
        self._add_stock(self.product, 50)
        outgoing_picking = self._make_outgoing_picking([(self.product, 50)])
        self.assertEqual(outgoing_picking.state, "assigned")
        outgoing_picking.picking_type_id.edi_wms_exchange_type_id = False
        self.env["stock.picking"]._edi_wms_cron_delivery_export()
        self.assertFalse(self._delivery_records_for(outgoing_picking))

    def test_export_no_type_set_up(self):
        """Without any outgoing type set up, the cron only logs a warning."""
        self.env["stock.picking.type"].with_context(active_test=False).search(
            [("code", "=", "outgoing")]
        ).edi_wms_exchange_type_id = False
        logger = "odoo.addons.edi_wms_stock_outbound_oca.models.stock_picking"
        with self.assertLogs(logger, "WARNING") as logs:
            self.env["stock.picking"]._edi_wms_cron_delivery_export()
        self.assertEqual(
            logs.output,
            [
                f"WARNING:{logger}:No outgoing operation type set up for WMS "
                "export, skipping WMS delivery export"
            ],
        )

    def test_do_not_export_confirmed_picking_without_stock(self):
        """Outbound picking in confirmed state (no stock) should not be exported."""
        # No stock added — picking will be in 'confirmed' state, not 'assigned'
        outgoing_picking = self._make_outgoing_picking([(self.product, 50)])
        self.assertEqual(outgoing_picking.state, "confirmed")
        self.assertFalse(self._delivery_records_for(outgoing_picking))

        # Run the export cron
        self.env["stock.picking"]._edi_wms_cron_delivery_export()

        # Verify no EDI record was created
        self.assertFalse(self._delivery_records_for(outgoing_picking))

    def test_export_all_at_once_picking_only_when_fully_reserved(self):
        """A delivery shipped all at once is exported only when every line is
        reserved."""
        product_2 = self.env["product.product"].create(
            {
                "name": "Widget 2",
                "default_code": "WID-2",
                "type": "consu",
                "is_storable": True,
                "list_price": 10.0,
            }
        )
        self._add_stock(self.product, 50)
        outgoing_picking = self._make_outgoing_picking(
            [(self.product, 50), (product_2, 10)], picking_policy="one"
        )
        self.assertEqual(outgoing_picking.move_type, "one")
        self.assertEqual(outgoing_picking.state, "confirmed")

        self.env["stock.picking"]._edi_wms_cron_delivery_export()
        self.assertFalse(self._delivery_records_for(outgoing_picking))

        self._add_stock(product_2, 10)
        outgoing_picking.action_assign()
        self.assertEqual(outgoing_picking.state, "assigned")

        self.env["stock.picking"]._edi_wms_cron_delivery_export()
        self.assertTrue(self._delivery_records_for(outgoing_picking))

    def test_do_not_export_already_exported_picking(self):
        """Already exported picking should not be exported again."""
        self._add_stock(self.product, 30)
        outgoing_picking = self._make_outgoing_picking([(self.product, 30)])
        self.assertFalse(outgoing_picking.wms_exported)

        # First export
        self.env["stock.picking"]._edi_wms_cron_delivery_export()
        self.assertTrue(self._delivery_records_for(outgoing_picking))

        # Manually mark as exported
        outgoing_picking.wms_exported = True

        # Clear the EDI records
        self._delivery_records_for(outgoing_picking).unlink()
        self.assertFalse(self._delivery_records_for(outgoing_picking))

        # Run export cron again
        self.env["stock.picking"]._edi_wms_cron_delivery_export()

        # Verify no new EDI record was created
        self.assertFalse(self._delivery_records_for(outgoing_picking))

    def test_export_batch_outbound_picking(self):
        """Batch picking with multiple outbound pickings should be exportable."""
        self._add_stock(self.product, 20)
        self._add_stock(self.product_lot, 15)
        outgoing_picking_1 = self._make_outgoing_picking([(self.product, 20)])
        outgoing_picking_2 = self._make_outgoing_picking([(self.product_lot, 15)])
        outbound_batch = self.env["stock.picking.batch"].create(
            {
                "picking_ids": [
                    Command.set([outgoing_picking_1.id, outgoing_picking_2.id])
                ]
            }
        )
        outbound_batch.action_confirm()
        outbound_batch.action_renumber_lines_positions()
        self.assertEqual(outbound_batch.state, "in_progress")
        self.assertFalse(self._delivery_records_for(outbound_batch))

        # Run the export cron
        self.env["stock.picking"]._edi_wms_cron_delivery_export()

        # Verify EDI record was created for the batch
        self.assertTrue(self._delivery_records_for(outbound_batch))

    def test_do_not_export_picking_in_not_ready_batch(self):
        """Picking whose batch is not yet ready for export (still draft)
        should not be exported individually, nor raise."""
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
        """A picking stuck in a not-ready batch must not block the cron
        from exporting other eligible deliveries in the same run."""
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

    def test_wms_exported_flag_on_picking(self):
        """Verify wms_exported field exists and defaults to False."""
        outgoing_picking = self._make_outgoing_picking([(self.product, 10)])
        self.assertFalse(outgoing_picking.wms_exported)

        # Mark as exported
        outgoing_picking.wms_exported = True
        self.assertTrue(outgoing_picking.wms_exported)
