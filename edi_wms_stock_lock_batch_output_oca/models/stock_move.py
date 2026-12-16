# Copyright 2026 Camptocamp SA
# @author Simone Orsi <simahawk@gmail.com>
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl)
from odoo import models


class StockMove(models.Model):
    _inherit = "stock.move"

    def _edi_lock_output_fields(self):
        # The position in the batch is a key field, which the WMS works from.
        res = super()._edi_lock_output_fields()
        return list(set(res + ["batch_position"]))
