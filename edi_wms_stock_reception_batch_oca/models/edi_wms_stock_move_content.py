# Copyright 2026 Camptocamp SA
# @author Simone Orsi <simahawk@gmail.com>
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl)
from odoo import models
from odoo.osv import expression


class EdiWmsStockMoveContent(models.Model):
    _inherit = "edi.wms.stock.move.content"

    def _edi_wms_incoming_picking_domain(self, reference):
        # OVERRIDE: the reference can be the name of a batch of receipts.
        domain = super()._edi_wms_incoming_picking_domain(reference)
        if domain:
            return domain
        batch = self.env["stock.picking.batch"].search([("name", "=", reference)])
        if batch:
            return [("picking_id", "in", batch.picking_ids.ids)]
        return False

    def _search_incoming_move(self, move_domain):
        # OVERRIDE: fall back on the position in the batch if the position does
        # not yield exactly one match. A position is numbered independently per
        # picking, so two moves from different pickings of the same batch can
        # share it; the batch position (unique across the whole batch) is what
        # tells them apart.
        move = super()._search_incoming_move(move_domain)
        if len(move) != 1:
            move = self.env["stock.move"].search(
                expression.AND(
                    [
                        move_domain,
                        [("batch_position", "=", self.content.get("position"))],
                    ]
                )
            )
        return move

    def _edi_wms_cancel_move_context(self, move):
        # OVERRIDE: a picking left without any open move gets cancelled, and
        # stays in its batch as both were exported to the WMS.
        res = super()._edi_wms_cancel_move_context(move)
        return {**res, **move.picking_id._edi_wms_keep_batch_context()}
