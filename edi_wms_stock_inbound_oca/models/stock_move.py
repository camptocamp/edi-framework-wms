# Copyright 2026 Camptocamp SA
# @author Simone Orsi <simahawk@gmail.com>
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl)
from odoo import api, models


class StockMove(models.Model):
    _inherit = "stock.move"

    @api.constrains("date_deadline")
    def _edi_wms_check_date_deadline_on_sent_receipt(self):
        # Only receipts are concerned: a sent delivery's Deadline still
        # follows the receipt it waits for.
        self.filtered(
            lambda move: move.picking_code == "incoming"
        )._edi_lock_output_check()

    def _edi_lock_output_fields(self):
        res = super()._edi_lock_output_fields()
        return list(
            set(
                res
                + [
                    "purchase_line_id",
                ]
            )
        )

    def _edi_wms_is_sent(self):
        """Return whether this move is on a receipt already sent to the WMS."""
        self.ensure_one()
        return self.picking_code == "incoming" and self.picking_id.wms_exported

    def _edi_wms_is_deadline_frozen(self):
        """Return whether this move keeps its Deadline when the purchase
        order line's date changes or a linked move passes its own on.

        A receipt sent to the WMS keeps its dates: the WMS expects the goods
        on the day it was given.
        """
        self.ensure_one()
        return self._edi_wms_is_sent()

    def _set_date_deadline(self, new_deadline):
        # Odoo passes a Deadline change on to the linked moves, except to the
        # ones listed in date_deadline_propagate_ids: list the frozen ones.
        frozen_moves = (self.move_dest_ids | self.move_orig_ids).filtered(
            lambda move: move._edi_wms_is_deadline_frozen()
        )
        if not frozen_moves:
            return super()._set_date_deadline(new_deadline)
        propagated_ids = self.env.context.get("date_deadline_propagate_ids", set())
        moves = self.with_context(
            date_deadline_propagate_ids=propagated_ids | set(frozen_moves.ids)
        )
        return super(StockMove, moves)._set_date_deadline(new_deadline)

    def _purchase_split_by_date(self, new_deadline):
        # A receipt sent to the WMS is never regrouped: its moves stay on it,
        # with their dates.
        moves = self.filtered(lambda move: not move._edi_wms_is_sent())
        return super(StockMove, moves)._purchase_split_by_date(new_deadline)
