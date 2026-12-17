# Copyright 2026 Camptocamp SA
# @author Simone Orsi <simahawk@gmail.com>
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl)
from odoo import models


class PurchaseOrderLine(models.Model):
    _inherit = "purchase.order.line"

    def _update_move_date_deadline(self, new_date):
        # OVERRIDE: the frozen moves keep their Deadline, only the line's other
        # open moves follow its new date, and none of the next moves in the
        # chain.
        open_moves = self.move_ids.filtered(
            lambda move: move.state not in ("done", "cancel")
        )
        frozen_moves = open_moves.filtered(
            lambda move: move._edi_wms_is_deadline_frozen()
        )
        if not frozen_moves:
            return super()._update_move_date_deadline(new_date)
        for move in open_moves - frozen_moves:
            move.date_deadline = new_date
