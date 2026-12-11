# Copyright 2026 Camptocamp SA
# @author Simone Orsi <simahawk@gmail.com>
# @author Akim Juillerat <akim.juillerat@camptocamp.com>
# @author Ricardo Almeida Soares <ricardo.almeidasoares@camptocamp.com>
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl)
from odoo import models
from odoo.exceptions import UserError


class EdiWmsHandlerGenerate(models.AbstractModel):
    """Base handler to generate the payloads sent to a WMS."""

    _name = "edi.wms.handler.generate"
    _inherit = "edi.oca.handler.generate"
    _description = "Base handler to generate WMS payloads"

    def _map_uom(self, uom):
        """Return the UNECE code of `uom`, upper case, as WMS expect it."""
        if not uom.unece_code:
            raise UserError(self.env._("No unece code found for this Unit of Measure"))
        return uom.unece_code.upper()
