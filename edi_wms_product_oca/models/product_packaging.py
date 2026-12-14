# Copyright 2026 Camptocamp SA
# @author Simone Orsi <simahawk@gmail.com>
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).

from odoo import api, fields, models
from odoo.exceptions import UserError


class ProductPackaging(models.Model):
    _inherit = "product.packaging"

    wms_ready_sync = fields.Boolean(
        string="WMS Ready",
        compute="_compute_edi_wms_ready_sync",
        store=True,
        help="Checked automatically when all required fields for the WMS are filled.",
    )
    wms_exported = fields.Boolean(
        string="WMS Synced",
        help="Checked once this packaging has been exported to WMS. "
        "After that, the packaging unit and quantity cannot be changed. "
        "An administrator can uncheck this to unlock modifications and re-export.",
        copy=False,
    )

    def _edi_wms_required_fields(self):
        """Fields that must be filled for the packaging to be WMS-ready."""
        return {
            "weight",
            "packaging_length",
            "width",
            "height",
        }

    def _edi_wms_check_missing_fields(self):
        """Return a list of required fields that are not filled."""
        missing_fields = []
        for pack in self:
            for field_name in pack._edi_wms_required_fields():
                if not pack[field_name]:
                    missing_fields.append(
                        f"[{pack.id}]{pack.display_name}: {field_name}"
                    )
        return missing_fields

    @api.depends(lambda self: list(self._edi_wms_required_fields()))
    def _compute_edi_wms_ready_sync(self):
        """Flag the packagings with all the fields the WMS requires."""
        required = self._edi_wms_required_fields()
        for packaging in self:
            packaging.wms_ready_sync = all(packaging[fname] for fname in required)

    def write(self, vals):
        # Refuse to change an exported packaging, then re-export the product.
        self._edi_wms_check_exported(vals)
        res = super().write(vals)
        self._edi_wms_trigger_product_export()
        return res

    @api.model_create_multi
    def create(self, vals_list):
        # Re-export the product of the new packagings that are ready.
        res = super().create(vals_list)
        res._edi_wms_trigger_product_export()
        return res

    def _edi_wms_exported_locked_fields(self):
        """Fields that cannot be changed once a packaging has been synced to WMS."""
        return {"product_id", "qty"}

    def _edi_wms_check_exported(self, vals):
        """Raise if trying to modify locked fields on a synced packaging.

        Dimension and weight fields can still be updated in the UI but those
        changes are not sent to WMS.  Only the packaging unit (see
        ``product_packaging_uom.py``), the quantity and the product link are
        locked.  ``wms_exported`` itself is always writable
        so an administrator can uncheck it to unlock the packaging.
        """
        if self.env.context.get("skip_edi_wms_product"):
            return
        locked = self._edi_wms_exported_locked_fields() & set(vals)
        if not locked:
            return
        synced = self.filtered("wms_exported")
        if synced:
            raise UserError(
                self.env._(
                    "Cannot change %(fields)s on packaging(s) already exported "
                    "to WMS: %(names)s",
                    fields=", ".join(sorted(locked)),
                    names=", ".join(synced.mapped("display_name")),
                )
            )

    def _edi_wms_trigger_product_export(self):
        """Trigger product export for packagings that are ready but not yet synced."""
        if self.env.context.get("skip_edi_wms_product"):
            return
        exchange_types = self.env["product.product"]._edi_wms_product_exchange_types()
        if not exchange_types:
            return
        for packaging in self:
            if packaging.wms_ready_sync and not packaging.wms_exported:
                product = packaging.product_id
                # Only trigger if the product itself has been exported at least once
                if product.edi_payload_get_output():
                    for exchange_type in exchange_types:
                        product._edi_wms_product_trigger(exchange_type)
