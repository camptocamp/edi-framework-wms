# Copyright 2026 Camptocamp SA
# @author Simone Orsi <simahawk@gmail.com>
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl)
from odoo.fields import Command
from odoo.tests.common import new_test_user

from .common import StockDeliveryTestCommon


class TestWmsExportedTracking(StockDeliveryTestCommon):
    @classmethod
    def setUpClass(cls):
        """Enable the tracking of the fields, which the tests disable by default."""
        super().setUpClass()
        cls.env = cls.env(
            context=dict(cls.env.context, tracking_disable=False, mail_notrack=False)
        )
        cls.backend = cls.backend.with_env(cls.env)

    def _export(self, record):
        """Create the exchange record exporting the record."""
        # Tracking is discarded on records created since the last flush
        self.env.cr.flush()
        exchange_record = self.backend.create_record(
            self.exchange_type_delivery_create.code,
            {"model": record._name, "res_id": record.id},
        )
        exchange_record.edi_exchange_state = "output_sent"
        self.env.cr.flush()

    def assertWmsExportedTracked(self, record, old, new, author=None):
        """Assert the change of ``wms_exported`` was tracked on the record."""
        tracking = record.message_ids.tracking_value_ids.filtered(
            lambda tracking: (
                tracking.field_id.name == "wms_exported"
                and tracking.new_value_integer == new
            )
        )
        self.assertRecordValues(tracking, [{"old_value_integer": old}])
        author = author or self.env.user
        self.assertEqual(tracking.mail_message_id.author_id, author.partner_id)

    def test_export_picking(self):
        """Exporting a delivery logs the change in its chatter."""
        picking = self._make_outgoing_picking([(self.product, 3)])
        self._export(picking)
        self.assertWmsExportedTracked(picking, 0, 1)

    def test_export_batch(self):
        """Exporting a batch logs the change in the batch and transfers chatter.

        Scenario:
            1. Group two deliveries in a batch.
            2. Export the batch to the WMS.
        Expected:
            - The batch chatter shows "Exported to WMS" going from No to Yes.
            - The chatter of each delivery shows the same change.
        """
        picking_1 = self._make_outgoing_picking([(self.product, 3)])
        picking_2 = self._make_outgoing_picking([(self.product_lot, 5)])
        batch = self.env["stock.picking.batch"].create(
            {"picking_ids": [Command.set([picking_1.id, picking_2.id])]}
        )
        self._export(batch)
        for record in (batch, picking_1, picking_2):
            self.assertWmsExportedTracked(record, 0, 1)

    def test_reset_picking(self):
        """Resetting the flag logs the change with the user who did it.

        Scenario:
            1. Export a delivery to the WMS.
            2. A user resets the flag.
        Expected:
            - The chatter shows "Exported to WMS" going from Yes to No,
              posted by that user.
        """
        user = new_test_user(
            self.env,
            login="wms_bypass_user",
            groups="stock.group_stock_user",
        )
        picking = self._make_outgoing_picking([(self.product, 3)])
        self._export(picking)
        picking.with_user(user).wms_exported = False
        self.env.cr.flush()
        self.assertWmsExportedTracked(picking, 1, 0, user)
