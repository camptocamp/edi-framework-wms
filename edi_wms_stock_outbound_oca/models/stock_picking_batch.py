# Copyright 2026 Camptocamp SA
# @author Simone Orsi <simahawk@gmail.com>
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl)
from odoo import models


class StockPickingBatch(models.Model):
    _inherit = "stock.picking.batch"

    def _edi_wms_validate_delivery(self):
        """Validate the batch confirmed by the WMS, with its deliveries.

        The lock of the sent records is bypassed, as for a delivery.
        """
        batches = self.with_context(edi_lock_output_bypass=True)
        batches.action_done()
        # The lock also checks the computed fields (e.g. the scheduled date).
        batches.env.flush_all()
