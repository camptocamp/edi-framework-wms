# Copyright 2026 Camptocamp SA
# @author Simone Orsi <simahawk@gmail.com>
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl)
from odoo import models


class StockPicking(models.Model):
    _name = "stock.picking"
    _inherit = ["stock.picking", "edi.lock.output.consumer.mixin"]

    def _edi_lock_output_is_locked(self):
        # A transfer is also locked with the batch it was sent with.
        locked = super()._edi_lock_output_is_locked()
        locked_batches = (
            self.batch_id | self.wms_batch_id
        )._edi_lock_output_is_locked()
        return locked | self.filtered(
            lambda picking: (picking.batch_id | picking.wms_batch_id) & locked_batches
        )

    def _edi_lock_output_message(self):
        # The same message for the transfers, the batches and the moves.
        return self.env._(
            "This record is locked because it has already been sent to the WMS."
        )

    def _edi_lock_output_fields(self):
        # The key fields of a transfer, which the WMS works from.
        res = super()._edi_lock_output_fields()
        fnames = [
            "company_id",
            "name",
            "partner_id",
            "picking_type_id",
            "scheduled_date",
            "batch_id",
        ]
        # The carrier is added by `delivery`, which is not a dependency.
        if "carrier_id" in self._fields:
            fnames.append("carrier_id")
        return list(set(res + fnames))
