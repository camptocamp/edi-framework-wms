# Copyright 2026 Camptocamp SA
# @author Simone Orsi <simahawk@gmail.com>
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl)
from odoo import models


class StockPickingBatch(models.Model):
    _name = "stock.picking.batch"
    _inherit = ["stock.picking.batch", "edi.lock.output.consumer.mixin"]

    def _edi_lock_output_message(self):
        # The same message as the transfers.
        return self.env["stock.picking"]._edi_lock_output_message()

    def _edi_lock_output_fields(self):
        # The key fields of a batch, which the WMS works from.
        res = super()._edi_lock_output_fields()
        return list(set(res + ["name", "scheduled_date", "picking_ids"]))
