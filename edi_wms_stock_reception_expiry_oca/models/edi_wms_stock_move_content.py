# Copyright 2026 Camptocamp SA
# @author Simone Orsi <simahawk@gmail.com>
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl)
from odoo import models


class EdiWmsStockMoveContent(models.Model):
    _inherit = "edi.wms.stock.move.content"

    def _edi_wms_validate_picking_context(self):
        # OVERRIDE: the goods are already booked at the WMS, accept expired
        # lots instead of stopping on the confirmation wizard of
        # product_expiry.
        res = super()._edi_wms_validate_picking_context()
        return {**res, "skip_expired": True}

    def _edi_wms_reported_lot_name(self):
        # OVERRIDE: a lot reported by its expiry date alone is named by it.
        return super()._edi_wms_reported_lot_name() or self.content.get("expiry_date")

    def _edi_wms_prepare_move_line_lot_values(self):
        # OVERRIDE: set the expiry date reported by the WMS on the lot.
        values = super()._edi_wms_prepare_move_line_lot_values()
        if values and (expiry_date := self.content.get("expiry_date")):
            values["expiration_date"] = expiry_date
        return values
