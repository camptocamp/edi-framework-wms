# Copyright 2026 Camptocamp SA
# @author Simone Orsi <simahawk@gmail.com>
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl)
from odoo import models


class StockPicking(models.Model):
    _name = "stock.picking"
    _inherit = ["stock.picking", "edi.lock.output.consumer.mixin"]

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
        ]
        # The carrier is added by `delivery`, which is not a dependency.
        if "carrier_id" in self._fields:
            fnames.append("carrier_id")
        return list(set(res + fnames))
