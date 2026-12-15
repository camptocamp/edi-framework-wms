# Copyright 2026 Camptocamp SA
# @author Simone Orsi <simahawk@gmail.com>
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).
"""Packaging units of measure for the WMS: the Odoo 19 part of the packagings.

In Odoo 19 (``product_packaging`` of OCA/product-attribute) a packaging is
defined by a unit of measure (``uom_id``) and its quantity is computed. Odoo 18
has a free name and a stored quantity instead, so everything that relies on
``uom_id`` is kept here, to be replaced on the 18.0 branch.
"""

# Kept apart from product_packaging.py on purpose: the only part to rewrite on 18.0
# pylint: disable=consider-merging-classes-inherited
from odoo import fields, models


class ProductPackaging(models.Model):
    _inherit = "product.packaging"

    # Override the domain to add unece_code != False
    uom_id = fields.Many2one(
        domain="[('id', '!=', product_uom_id), ('unece_code', '!=', False)]",
    )
    unece_code = fields.Char(
        string="UNECE Code",
        related="uom_id.unece_code",
        readonly=True,
        help="UNECE code for the packaging unit of measure.",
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
        return super()._edi_wms_exported_locked_fields() | {"uom_id"}
