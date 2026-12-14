# Copyright 2026 Camptocamp SA
# @author Simone Orsi <simahawk@gmail.com>
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).

from odoo import api, models
from odoo.exceptions import UserError, ValidationError

# Code of the EDI configuration trigger selecting the product export types
EXPORT_TRIGGER = "edi_wms_product_export"


class ProductProduct(models.Model):
    _name = "product.product"
    _inherit = [
        "product.product",
        "edi.exchange.consumer.mixin",
        "edi.payload.consumer.mixin",
    ]

    @api.model
    def _edi_wms_product_exchange_types(self):
        """Return the exchange types the products are exported to the WMS with.

        They are the exchange types of the active global EDI configurations
        of the products with the *WMS product export* trigger: the WMS
        integration modules ship one for their exchange type, and the users
        can change it per backend.
        """
        confs = self.env["edi.configuration"].search(
            [
                ("is_global", "=", True),
                ("trigger_id.code", "=", EXPORT_TRIGGER),
                ("model_name", "=", self._name),
                ("type_id", "!=", False),
            ]
        )
        # Archived exchange types are not used: archiving one stops its export
        return confs.type_id.filtered("active")

    def _edi_wms_product_export_required_fields(self):
        """Fields required for the first export, tracked at every change."""
        return {
            "name",
            "default_code",
            "uom_id",
        }

    def _edi_wms_product_export_only_once_fields(self):
        """Fields required for the first export, locked once the product is exported."""
        return {
            "is_storable",
            "tracking",
            "use_expiration_date",
            "product_length",
            "product_width",
            "product_height",
            "dimensional_uom_id",
        }

    def _edi_wms_product_export_untracked_required_fields(self):
        """Fields required for the first export, but never tracked nor locked."""
        return {
            "weight",
        }

    def _edi_wms_product_export_anytime_fields(self):
        """Fields tracked at every change, before and after the first export."""
        return {
            "active",
            "barcode",
            "expiration_time",
            "use_time",
        }

    def _edi_wms_product_tracked_fields(self):
        """Fields whose change could trigger a WMS product update EDI record."""
        return (
            self._edi_wms_product_export_required_fields()
            | self._edi_wms_product_export_only_once_fields()
            | self._edi_wms_product_export_anytime_fields()
        )

    def _edi_wms_product_export_trigger_fields(self):
        """Fields whose change could trigger a WMS export, the first one included.

        Untracked required fields never trigger an update, but they can still
        complete a product for its first export.
        """
        return (
            self._edi_wms_product_tracked_fields()
            | self._edi_wms_product_export_untracked_required_fields()
        )

    def _edi_wms_ready_for_first_export(self):
        """Tell if the product has everything the WMS needs for its first export."""
        self.ensure_one()
        required_fields_ok = all(
            self[fname] for fname in self._edi_wms_product_export_required_fields()
        )
        only_once_fields_ok = all(
            self[fname]
            for fname in self._edi_wms_product_export_only_once_fields()
            if self._fields[fname].type != "boolean"
        )
        untracked_required_fields_ok = all(
            self[fname]
            for fname in self._edi_wms_product_export_untracked_required_fields()
        )

        tracking_fields_ok = True
        if not self.is_storable or (
            self.tracking == "lot"
            and self.use_expiration_date
            and not (self.expiration_time and self.use_time)
        ):
            tracking_fields_ok = False
        other_fields_ok = all(
            self[fname]
            for fname in self._edi_wms_product_export_anytime_fields()
            if self._fields[fname].type != "boolean"
            and fname not in ("expiration_time", "use_time")
        )
        return (
            required_fields_ok
            and only_once_fields_ok
            and untracked_required_fields_ok
            and tracking_fields_ok
            and other_fields_ok
        )

    @api.model_create_multi
    def create(self, vals_list):
        # Export the new products that are ready.
        res = super().create(vals_list)
        for rec, vals in zip(res, vals_list, strict=False):
            rec._edi_wms_export_if_needed(vals)
        return res

    def write(self, vals):
        # Export the products whose tracked fields changed.
        res = super().write(vals)
        self._edi_wms_export_if_needed(vals)
        return res

    def _edi_wms_export_if_needed(self, vals):
        """Create the export records for the products changed by ``vals``.

        Nothing is exported when the context key ``skip_edi_wms_product`` is
        set, or when no exchange type is set up (see
        ``_edi_wms_product_exchange_types``).
        """
        if self.env.context.get("skip_edi_wms_product"):
            return
        tracked = self._edi_wms_product_export_trigger_fields() & set(vals)
        if not tracked:
            return
        exchange_types = self._edi_wms_product_exchange_types()
        if not exchange_types:
            return
        for record in self:
            exported_payload = record.edi_payload_get_output()
            if (not exported_payload and record._edi_wms_ready_for_first_export()) or (
                # Already exported once: only a change of the required or
                # anytime fields exports it again
                exported_payload
                and (
                    self._edi_wms_product_export_required_fields()
                    | self._edi_wms_product_export_anytime_fields()
                )
                & set(vals)
            ):
                for exchange_type in exchange_types:
                    record._edi_wms_product_trigger(exchange_type)

    def action_edi_wms_send(self):
        """Export the ready products now, without waiting for the ETA.

        Create the EDI records of the products eligible for a manual export,
        and clear the ETA of their queue jobs so that they run immediately.

        If any products are not eligible for export, return a warning
        notification listing them.

        :raise UserError: when no exchange type is set up
        """
        exchange_types = self._edi_wms_product_exchange_types()
        if not exchange_types:
            raise UserError(
                self.env._("No exchange type is set up to send products to the WMS.")
            )
        exchange_records_created = self.env["edi.exchange.record"]
        not_ready = self.env["product.product"]
        for product in self:
            if product._edi_wms_ready_for_first_export():
                for exchange_type in exchange_types:
                    exchange_records_created |= product._edi_create_exchange_record(
                        exchange_type
                    )
            else:
                not_ready |= product

        # Execute the exchanges without waiting for the ETA of the exchange type
        for rec in exchange_records_created:
            # TODO: the jobs are found through their description, as the queue
            # job object field cannot be searched.
            rec.env["queue.job"].search([("func_string", "like", str(rec))]).eta = None

        if not_ready:
            product_lines = "\n".join(
                f"{p.display_name} (ID: {p.id})" for p in not_ready
            )
            return {
                "type": "ir.actions.client",
                "tag": "display_notification",
                "params": {
                    "title": self.env._("Some products were not sent to WMS"),
                    "message": self.env._(
                        "The following products are not ready for export:\n%s",
                        product_lines,
                    ),
                    "type": "warning",
                    "sticky": True,
                },
            }
        return True

    def _edi_wms_product_trigger(self, exchange_type):
        """Create the export record of the product, unless the export is disabled.

        The export is disabled by ``edi_disable_auto`` on the product or on its
        template, or by an archived exchange type.
        """
        self.ensure_one()
        if (
            self.edi_disable_auto
            or self.product_tmpl_id.edi_disable_auto
            or not exchange_type.sudo().active
        ):
            return
        return self._edi_create_exchange_record(exchange_type)

    @api.constrains(lambda self: list(self._edi_wms_product_export_only_once_fields()))
    def _edi_wms_check_exported_only_once_fields(self):
        """Refuse to change the only-once fields of a product already exported."""
        for product in self:
            if product.edi_payload_get_output():
                raise ValidationError(
                    self.env._("WMS exported fields are not allowed to be modified.")
                )
