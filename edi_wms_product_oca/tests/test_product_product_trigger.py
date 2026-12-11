# Copyright 2026 Camptocamp SA
# @author Simone Orsi <simahawk@gmail.com>
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).
from unittest.mock import patch

from odoo import Command
from odoo.exceptions import UserError, ValidationError
from odoo.tests.common import RecordCapturer

from .common import ProductExportTestCommon


class TestProductProductTrigger(ProductExportTestCommon):
    def test_new_record_exchange_record(self):
        """A ready product is exported on creation, with the test exchange type."""
        created = self._exchange_records_for(self.product)
        self.assertEqual(len(created), 1)
        self.assertEqual(created.model, "product.product")
        self.assertEqual(created.res_id, self.product.id)
        self.assertEqual(created.backend_id, self.backend)
        self.assertEqual(created.direction, "output")

    def test_each_tracked_field_trigger_export(self):
        """A change of each tracked field triggers one export."""
        sample_values = {
            "name": "Another Name",
            "default_code": "TP-002",
            "barcode": "234567890",
            "expiration_time": 80,
            "use_time": 40,
            "active": False,
        }
        with patch(
            "odoo.addons.edi_wms_product_oca.models.product_product.ProductProduct._edi_wms_product_trigger"
        ) as mock:
            for fname, value in sample_values.items():
                self.product.write({fname: value})
            self.assertEqual(mock.call_count, len(sample_values))

    def test_untracked_field_does_not_trigger_export(self):
        """A change of a field that is not tracked triggers no export."""
        with patch(
            "odoo.addons.edi_wms_product_oca.models.product_product.ProductProduct._edi_wms_product_trigger"
        ) as mock:
            self.product.write({"sequence": 42})
            self.assertEqual(mock.call_count, 0)

    def test_trigger_on_multiple_products(self):
        """A change on several products exports each of them once."""
        other = self.env["product.product"].create(
            {
                "name": "Other",
                "default_code": "OTHER",
                "barcode": "12121212",
                "is_storable": True,
                "product_length": 12,
                "product_width": 45,
                "product_height": 78,
                "weight": 2,
                "dimensional_uom_id": self.env.ref("uom.product_uom_millimeter").id,
                "packaging_ids": [
                    (
                        0,
                        0,
                        {
                            "uom_id": self.env.ref("uom.product_uom_millimeter").id,
                            "packaging_length": 100.0,
                            "width": 200.0,
                            "height": 300.0,
                            "net_weight": 7.0,
                            "weight": 8.0,
                            "volume": 9.0,
                        },
                    )
                ],
            }
        )
        records = self.product | other
        before_a = self._exchange_records_for(self.product)
        before_b = self._exchange_records_for(other)
        records.write({"use_time": 30})
        self.assertEqual(len(self._exchange_records_for(self.product) - before_a), 1)
        self.assertEqual(len(self._exchange_records_for(other) - before_b), 1)

    def test_weight_required_for_first_export(self):
        """A product without weight is not ready for its first export."""
        self.assertTrue(self.product._edi_wms_ready_for_first_export())
        self.product.weight = 0
        self.assertFalse(self.product._edi_wms_ready_for_first_export())

    def test_weight_triggers_first_export(self):
        """Filling in the weight of a never exported product triggers its export.

        Scenario:
            1. Take a product never sent to the WMS, ready except for its weight.
            2. Fill in its weight.
        Expected:
            - One WMS product exchange record is created.
        """
        self.product.weight = 0
        with RecordCapturer(self.env["edi.exchange.record"]) as records:
            self.product.weight = 0.25
        self.assertEqual(records.records.res_id, self.product.id)
        self.assertEqual(records.records.type_id, self.exchange_type)

    def test_weight_no_first_export_when_not_ready(self):
        """Filling in the weight doesn't export a product still missing other data.

        Scenario:
            1. Take a product never sent to the WMS, missing its weight and barcode.
            2. Fill in its weight.
        Expected:
            - No WMS product exchange record is created.
        """
        self.product.write({"weight": 0, "barcode": False})
        with RecordCapturer(self.env["edi.exchange.record"]) as records:
            self.product.weight = 0.25
        self.assertFalse(records.records)

    def test_weight_editable_after_export_without_trigger(self):
        """The weight stays editable after the export, without a new export."""
        self.product.edi_payload_set_output({"name": "Test"})
        before = self._exchange_records_for(self.product)
        self.product.write({"weight": 42.0})
        self.assertEqual(self.product.weight, 42.0)
        self.assertEqual(self._exchange_records_for(self.product), before)

    def test_only_once_fields_still_locked_after_export(self):
        """The only-once fields cannot be changed once the product is exported."""
        self.product.edi_payload_set_output({"name": "Test"})
        with self.assertRaises(ValidationError):
            self.product.write({"product_length": 999})

    def test_exchange_types_from_global_configurations(self):
        """The export types are those of the active global configurations."""
        product_model = self.env["product.product"]
        self.assertEqual(
            product_model._edi_wms_product_exchange_types(), self.exchange_type
        )
        self.export_conf.active = False
        self.assertFalse(product_model._edi_wms_product_exchange_types())

    def test_no_export_without_configuration(self):
        """Without a configuration, no product is exported."""
        self.export_conf.active = False
        self.product.write({"name": "Not exported"})
        self.assertEqual(len(self._exchange_records_for(self.product)), 1)

    def test_send_now_without_configuration(self):
        """Sending a product now without a configuration is refused."""
        self.export_conf.active = False
        with self.assertRaisesRegex(
            UserError, "No exchange type is set up to send products to the WMS."
        ):
            self.product.action_edi_wms_send()

    def _create_ready_product(self, **extra):
        """Create a product ready for its first export."""
        vals = {
            "name": "Other",
            "default_code": "OTHER",
            "barcode": "12121212",
            "is_storable": True,
            "product_length": 12,
            "product_width": 45,
            "product_height": 78,
            "weight": 2,
            "dimensional_uom_id": self.uom_mm.id,
            "packaging_ids": [
                Command.create(
                    {
                        "uom_id": self.uom_mm.id,
                        "packaging_length": 100.0,
                        "width": 200.0,
                        "height": 300.0,
                        "net_weight": 7.0,
                        "weight": 8.0,
                        "volume": 9.0,
                    }
                )
            ],
        }
        vals.update(extra)
        return self.env["product.product"].create(vals)

    def test_edi_disable_auto_on_template(self):
        """Disabling the automatic EDI on the template covers its variants.

        Scenario:
            1. Disable the automatic EDI on the product template.
            2. Change a field the WMS export tracks on its variant.
        Expected:
            - No WMS product exchange record is created.
        """
        self.product.product_tmpl_id.edi_disable_auto = True
        with RecordCapturer(self.env["edi.exchange.record"]) as records:
            self.product.default_code = "TP-002"
        self.assertFalse(records.records)

    def test_edi_disable_auto_on_product(self):
        """Disabling the automatic EDI on the product stops its export.

        Scenario:
            1. Disable the automatic EDI on the product.
            2. Change a field the WMS export tracks.
        Expected:
            - No WMS product exchange record is created.
        """
        self.product.edi_disable_auto = True
        with RecordCapturer(self.env["edi.exchange.record"]) as records:
            self.product.default_code = "TP-002"
        self.assertFalse(records.records)

    def test_skip_context_does_not_trigger_export(self):
        """The context key skip_edi_wms_product disables the automatic export.

        Scenario:
            1. Change a tracked field with the context key set.
        Expected:
            - No WMS product exchange record is created.
        """
        with RecordCapturer(self.env["edi.exchange.record"]) as records:
            self.product.with_context(skip_edi_wms_product=True).default_code = "X"
        self.assertFalse(records.records)

    def test_archived_exchange_type_does_not_trigger_export(self):
        """Archiving the exchange type disables the automatic export.

        Scenario:
            1. Archive the WMS product exchange type.
            2. Change a field the WMS export tracks.
        Expected:
            - No WMS product exchange record is created.
        """
        self.exchange_type.active = False
        with RecordCapturer(self.env["edi.exchange.record"]) as records:
            self.product.default_code = "TP-002"
        self.assertFalse(records.records)

    def test_archived_exchange_type_does_not_export_on_create(self):
        """No product is exported on creation while the exchange type is archived.

        Scenario:
            1. Archive the WMS product exchange type.
            2. Create a product ready for its first export.
        Expected:
            - No WMS product exchange record is created.
        """
        self.exchange_type.active = False
        with RecordCapturer(self.env["edi.exchange.record"]) as records:
            self._create_ready_product()
        self.assertFalse(records.records)

    def test_send_now_archived_exchange_type(self):
        """Sending a product now with an archived exchange type is refused."""
        self.exchange_type.active = False
        with self.assertRaisesRegex(
            UserError, "No exchange type is set up to send products to the WMS."
        ):
            self.product.action_edi_wms_send()

    def test_send_now(self):
        """Sending ready products now creates their records and clears the ETA.

        Scenario:
            1. Take a product ready for its export and one that is not ready.
            2. Send both now.
        Expected:
            - A record is created for the ready product only.
            - A warning notification names the product that is not ready.
        """
        other = self._create_ready_product()
        not_ready = self._create_ready_product(
            default_code="NOT-READY", barcode="NOTREADY01", weight=0
        )
        before = self._exchange_records_for(other)
        res = (self.product | other | not_ready).action_edi_wms_send()
        self.assertEqual(len(self._exchange_records_for(other) - before), 1)
        self.assertEqual(len(self._exchange_records_for(not_ready)), 0)
        self.assertEqual(res["tag"], "display_notification")
        self.assertEqual(
            res["params"]["message"],
            "The following products are not ready for export:\n"
            f"{not_ready.display_name} (ID: {not_ready.id})",
        )

    def test_send_now_all_ready(self):
        """Sending only ready products now returns True, without warning."""
        self.assertIs(self.product.action_edi_wms_send(), True)
