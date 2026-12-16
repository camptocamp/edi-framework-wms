# Copyright 2026 Camptocamp SA
# @author Simone Orsi <simahawk@gmail.com>
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl)
from odoo import models


class StockPicking(models.Model):
    _inherit = "stock.picking"

    def _edi_lock_output_is_locked(self):
        # A transfer is also locked with the batch it was sent with.
        locked = super()._edi_lock_output_is_locked()
        locked_batches = (
            self.batch_id | self.wms_batch_id
        )._edi_lock_output_is_locked()
        return locked | self.filtered(
            lambda picking: (picking.batch_id | picking.wms_batch_id) & locked_batches
        )

    def _edi_lock_output_fields(self):
        # The batch of a transfer is a key field, which the WMS works from.
        res = super()._edi_lock_output_fields()
        return list(set(res + ["batch_id"]))
