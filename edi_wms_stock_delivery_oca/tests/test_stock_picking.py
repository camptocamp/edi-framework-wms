# Copyright 2026 Camptocamp SA
# @author Simone Orsi <simahawk@gmail.com>
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl)

from odoo import fields

from .common import StockDeliveryTestCommon


class TestStockPickingDelivery(StockDeliveryTestCommon):
    def test_export_assigned_outbound_picking(self):
        """Outbound picking in assigned state should be eligible for export."""
        self._add_stock(self.product, 50)
        outgoing_picking = self._make_outgoing_picking([(self.product, 50)])
        # Ensure the picking is in assigned state and not exported yet
        self.assertEqual(outgoing_picking.state, "assigned")
        self.assertFalse(outgoing_picking.edi_exported_on)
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
        logger = "odoo.addons.edi_wms_stock_delivery_oca.models.stock_picking"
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
        """A delivery shipped all at once is exported once every line is reserved."""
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
        self.assertFalse(outgoing_picking.edi_exported_on)

        # First export
        self.env["stock.picking"]._edi_wms_cron_delivery_export()
        self.assertTrue(self._delivery_records_for(outgoing_picking))

        # Mark as exported
        outgoing_picking.edi_exported_on = fields.Datetime.now()

        # Clear the EDI records
        self._delivery_records_for(outgoing_picking).unlink()
        self.assertFalse(self._delivery_records_for(outgoing_picking))

        # Run export cron again
        self.env["stock.picking"]._edi_wms_cron_delivery_export()

        # Verify no new EDI record was created
        self.assertFalse(self._delivery_records_for(outgoing_picking))

    def test_edi_exported_on_flag_on_picking(self):
        """The export date of a delivery is empty until it is exported."""
        outgoing_picking = self._make_outgoing_picking([(self.product, 10)])
        self.assertFalse(outgoing_picking.edi_exported_on)
        outgoing_picking.edi_exported_on = fields.Datetime.now()
        self.assertTrue(outgoing_picking.edi_exported_on)

    def test_export_sent_once(self):
        """A delivery is exported once: sending its exchange stops the next export.

        Scenario:
            1. The cron exports a delivery.
            2. The exchange record is sent.
            3. The cron runs again.
        Expected:
            - The delivery has an export date after the sending.
            - No second exchange record is created.
        """
        self._add_stock(self.product, 10)
        outgoing_picking = self._make_outgoing_picking([(self.product, 10)])
        self.env["stock.picking"]._edi_wms_cron_delivery_export()
        exchange_record = self._delivery_records_for(outgoing_picking)
        self.assertEqual(len(exchange_record), 1)
        self.assertFalse(outgoing_picking.edi_exported_on)
        exchange_record.edi_exchange_state = "output_sent"
        self.assertTrue(outgoing_picking.edi_exported_on)
        self.env["stock.picking"]._edi_wms_cron_delivery_export()
        self.assertEqual(self._delivery_records_for(outgoing_picking), exchange_record)
