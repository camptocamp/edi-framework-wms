# Copyright 2026 Camptocamp SA
# @author Simone Orsi <simahawk@gmail.com>
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl)
from odoo.orm.commands import Command

from odoo.addons.edi_wms_stock_delivery_oca.tests.common import (
    StockDeliveryTestCommon,
)


class BatchTestMixin:
    """Helpers to build the batches of deliveries sent to the WMS."""

    @classmethod
    def _make_batch(cls, lines_specs, confirm=True):
        """Return a batch with a delivery per list of lines of `lines_specs`.

        The batch is confirmed and its positions renumbered, as the cron
        expects it.
        """
        pickings = cls.env["stock.picking"].union(
            *[cls._make_outgoing_picking(lines) for lines in lines_specs]
        )
        batch = cls.env["stock.picking.batch"].create(
            {"picking_ids": [Command.set(pickings.ids)]}
        )
        if confirm:
            batch.action_confirm()
            batch.action_renumber_lines_positions()
        return batch

    def _make_exported_batch(self):
        """Return a batch of two deliveries, with its exchange record created."""
        batch = self._make_batch([[(self.product, 3)], [(self.product_lot, 5)]])
        batch._edi_wms_export(self.exchange_type_delivery_create)
        return batch


class StockDeliveryBatchTestCommon(BatchTestMixin, StockDeliveryTestCommon):
    """Deliveries and batches exported to a test WMS backend."""
