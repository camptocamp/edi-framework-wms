# Copyright 2026 Camptocamp SA
# @author Simone Orsi <simahawk@gmail.com>
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).
"""Packaging units for the WMS: the UNECE code of the packagings.

In Odoo 19 a packaging is defined by a unit of measure (``uom_id``) whose UNECE
code is sent to the WMS. In Odoo 18 a packaging has a free name and a quantity
in the unit of its product, so its unit is a UNECE code set on the packaging
itself.
"""

# Kept apart from product_packaging.py on purpose: the part that differs per version
# pylint: disable=consider-merging-classes-inherited
from odoo import fields, models


class ProductPackaging(models.Model):
    _inherit = "product.packaging"

    unece_code = fields.Char(
        string="UNECE Code",
        help="UNECE code of the packaging unit (e.g. CT for a carton, PX for a "
        "pallet), as expected by the WMS.",
    )
    unece_packaging_level = fields.Integer(
        string="UNECE Packaging Level",
        help="Packaging hierarchy level expected by the WMS "
        "(e.g. each, inner pack, case, pallet).",
    )

    def _edi_wms_required_fields(self):
        # OVERRIDE: the WMS identifies the packaging unit by its UNECE code
        return super()._edi_wms_required_fields() | {"unece_code"}

    def _edi_wms_exported_locked_fields(self):
        # OVERRIDE: the packaging unit cannot change once exported
        return super()._edi_wms_exported_locked_fields() | {"unece_code"}
