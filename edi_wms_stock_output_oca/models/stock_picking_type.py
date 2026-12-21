# Copyright 2026 Camptocamp SA
# @author Simone Orsi <simahawk@gmail.com>
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).
from odoo import api, fields, models


class StockPickingType(models.Model):
    _inherit = "stock.picking.type"

    edi_wms_exchange_type_id = fields.Many2one(
        comodel_name="edi.exchange.type",
        string="WMS Export Exchange Type",
        domain=[("direction", "=", "output")],
        index="btree_not_null",
        help="Exchange type used to export the transfers and batches of this "
        "operation type to the WMS. Leave empty if they are not exported.",
    )

    @api.model
    def _edi_wms_export_types(self, code):
        """Return the operation types of `code` set up for WMS export."""
        return self.search(
            [("code", "=", code), ("edi_wms_exchange_type_id", "!=", False)]
        )
