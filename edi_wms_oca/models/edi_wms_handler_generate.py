# Copyright 2026 Camptocamp SA
# @author Akim Juillerat <akim.juillerat@camptocamp.com>
# @author Ricardo Almeida Soares <ricardo.almeidasoares@camptocamp.com>
# License LGPL-3.0 or later (https://www.gnu.org/licenses/lgpl).
from odoo import models
from odoo.exceptions import UserError


class EdiWmsHandlerGenerate(models.AbstractModel):
    _name = "edi.wms.handler.generate"
    _inherit = "edi.oca.handler.generate"
    _description = "Base handler to generate WMS payloads"

    def _map_uom(self, uom):
        """Return the UNECE code of `uom`, upper case, as WMS expect it."""
        if not uom.unece_code:
            raise UserError(self.env._("No unece code found for this Unit of Measure"))
        return uom.unece_code.upper()
