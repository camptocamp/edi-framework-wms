# Copyright 2026 Camptocamp SA
# @author Simone Orsi <simahawk@gmail.com>
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).

from odoo import fields, models


class EdiWmsExportConsumerTest(models.Model):
    _name = "edi.wms.export.consumer.test"
    _inherit = ["edi.wms.export.consumer.mixin"]
    _description = "Model used only for test"

    name = fields.Char()
