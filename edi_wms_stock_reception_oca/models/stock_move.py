# Copyright 2026 Camptocamp SA
# @author Simone Orsi <simahawk@gmail.com>
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl)
from odoo import models


class StockMove(models.Model):
    _inherit = "stock.move"

    def _edi_wms_is_sent(self):
        """Return whether this move is on a receipt already sent to the WMS."""
        self.ensure_one()
        return self.picking_code == "incoming" and self.picking_id.edi_exported_on

    def _edi_wms_is_deadline_frozen(self):
        """Return whether this move keeps its Deadline.

        The Deadline is kept when the purchase order line's date changes or a
        linked move passes its own on. A receipt sent to the WMS keeps its
        dates: the WMS expects the goods on the day it was given.
        """
        self.ensure_one()
        return self._edi_wms_is_sent()

    def _set_date_deadline(self, new_deadline):
        # OVERRIDE: Odoo passes a Deadline change on to the linked moves,
        # except to the ones listed in date_deadline_propagate_ids: list the
        # frozen ones.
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
        # OVERRIDE: a receipt sent to the WMS is never regrouped, its moves
        # stay on it with their dates.
        moves = self.filtered(lambda move: not move._edi_wms_is_sent())
        return super(StockMove, moves)._purchase_split_by_date(new_deadline)
