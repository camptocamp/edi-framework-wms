# Copyright 2026 Camptocamp SA
# @author Simone Orsi <simahawk@gmail.com>
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl)
from odoo import models


class EdiWmsStockMoveContent(models.Model):
    _inherit = "edi.wms.stock.move.content"

    def _edi_wms_lot_names(self):
        # OVERRIDE: a lot can be reported by its expiry date alone, which then
        # names it.
        names = super()._edi_wms_lot_names()
        if expiry_date := self.content.get("expiry_date"):
            names = [*names, expiry_date]
        return names

    def _edi_wms_prepare_lot_values(self, product, lot_name):
        # OVERRIDE: set the expiry date reported by the WMS on the lot.
        values = super()._edi_wms_prepare_lot_values(product, lot_name)
        if expiry_date := self.content.get("expiry_date"):
            values["expiration_date"] = expiry_date
        return values
