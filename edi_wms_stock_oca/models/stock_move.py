# Copyright 2026 Camptocamp SA
# @author Simone Orsi <simahawk@gmail.com>
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl)
from odoo import models


class StockMove(models.Model):
    _name = "stock.move"
    _inherit = ["stock.move", "edi.lock.output.consumer.mixin"]

    def _edi_lock_output_is_locked(self):
        locked_pickings = self.picking_id._edi_lock_output_is_locked()
        return super()._edi_lock_output_is_locked() | self.filtered(
            lambda move: move.picking_id in locked_pickings
        )

    def _edi_lock_output_message(self):
        return self.env["stock.picking"]._edi_lock_output_message()

    def _edi_lock_output_fields(self):
        res = super()._edi_lock_output_fields()
        return list(
            set(
                res
                + [
                    "picking_id",
                    "product_id",
                    "product_uom",
                    "product_uom_qty",
                    "position",
                    "batch_position",
                ]
            )
        )
