# Copyright 2026 Camptocamp SA
# @author Simone Orsi <simahawk@gmail.com>
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).
from odoo.fields import Command

from odoo.addons.edi_wms_stock_output_oca.tests.common import EdiWmsStockCommon


class EdiWmsStockBatchCommon(EdiWmsStockCommon):
    """Test backend, exchange type, transfers and batches shared by the tests."""

    @classmethod
    def _create_batch(cls, pickings, picking_type=None):
        """Return a new in progress batch of `pickings`."""
        batch = cls.env["stock.picking.batch"].create(
            {
                "picking_type_id": (picking_type or pickings.picking_type_id[:1]).id,
                "picking_ids": [Command.set(pickings.ids)],
            }
        )
        batch.action_confirm()
        return batch
