# Copyright 2026 Camptocamp SA
# @author Simone Orsi <simahawk@gmail.com>
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl)
from odoo import api, models


class StockMove(models.Model):
    _name = "stock.move"
    _inherit = ["stock.move", "edi.lock.output.consumer.mixin"]

    @api.constrains("date_deadline")
    def _edi_wms_check_date_deadline_on_sent_receipt(self):
        """Refuse the change of the deadline of a move of a receipt sent.

        Only the receipts are concerned: the deadline of a sent delivery
        still follows the receipt it waits for.
        """
        self.filtered(
            lambda move: move.picking_code == "incoming"
        )._edi_lock_output_check()

    def _edi_lock_output_is_locked(self):
        # A move is locked with its transfer.
        locked_pickings = self.picking_id._edi_lock_output_is_locked()
        return super()._edi_lock_output_is_locked() | self.filtered(
            lambda move: move.picking_id in locked_pickings
        )

    def _edi_lock_output_message(self):
        # The same message as the transfers.
        return self.env["stock.picking"]._edi_lock_output_message()

    def _edi_lock_output_fields(self):
        # The key fields of a line, which the WMS works from.
        res = super()._edi_lock_output_fields()
        fnames = [
            "picking_id",
            "product_id",
            "product_uom",
            "product_uom_qty",
            "position",
            "batch_position",
        ]
        # The purchase line is added by `purchase_stock`, not a dependency.
        if "purchase_line_id" in self._fields:
            fnames.append("purchase_line_id")
        return list(set(res + fnames))
