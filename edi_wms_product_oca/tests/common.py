# Copyright 2026 Camptocamp SA
# @author Simone Orsi <simahawk@gmail.com>
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).

from odoo.tests import tagged
from odoo.tests.common import TransactionCase

from odoo.addons.base.tests.common import DISABLED_MAIL_CONTEXT


@tagged("edi")
class ProductExportTestCommon(TransactionCase):
    @classmethod
    def _setup_wms_exchange_type(cls):
        """Export the products with a test WMS backend and exchange type only.

        The global configurations of the installed WMS integrations are
        archived, so that the tests do not depend on any of them.
        """
        backend_type = cls.env["edi.backend.type"].create(
            {"name": "Test WMS", "code": "test_edi_wms_product_oca", "wms": True}
        )
        cls.backend = cls.env["edi.backend"].create(
            {"name": "Test WMS", "backend_type_id": backend_type.id}
        )
        cls.exchange_type = cls.env["edi.exchange.type"].create(
            {
                "name": "Test WMS product update",
                "code": "test_edi_wms_product_oca.product_update",
                "direction": "output",
                "backend_type_id": backend_type.id,
                "backend_id": cls.backend.id,
                "exchange_file_ext": "json",
                "send_model_id": cls.env["ir.model"]
                .search([("is_edi_sender", "=", True)], limit=1)
                .id,
            }
        )
        trigger = cls.env.ref("edi_wms_product_oca.edi_conf_trigger_product_export")
        cls.env["edi.configuration"].search(
            [("trigger_id", "=", trigger.id)]
        ).active = False
        cls.export_conf = cls.env["edi.configuration"].create(
            {
                "name": "Test WMS product export",
                "is_global": True,
                "trigger_id": trigger.id,
                "model_id": cls.env["ir.model"]._get_id("product.product"),
                "type_id": cls.exchange_type.id,
                "backend_id": cls.backend.id,
            }
        )

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.env = cls.env(
            context=dict(
                cls.env.context,
                # Avoid the cron-less "quick exec" path firing the generate
                # handler (and any side-effects like webservice sending)
                # during the test, unless a specific test enables it.
                edi__skip_quick_exec=True,
                queue_job__no_delay=True,
                **DISABLED_MAIL_CONTEXT,
            )
        )
        cls._setup_wms_exchange_type()
        cls.package_type = cls.env["stock.package.type"].create(
            {
                "name": "Box",
                "packaging_length": 1230,
                "width": 4560,
                "height": 7890,
            }
        )
        # ``uom.product_uom_dozen`` is reused here to stand in for a "pallet"
        # packaging unit; ``unece_code`` is a plain Char field, so it can be
        # overwritten directly.
        cls.pallet_uom = cls.env.ref("uom.product_uom_dozen")
        cls.pallet_uom.write({"unece_code": "PL"})
        # Millimetre already carries the ``MMT`` code seeded by ``uom_unece``.
        cls.uom_mm = cls.env.ref("uom.product_uom_millimeter")
        cls.uom_g = cls.env.ref("uom.product_uom_gram")
        cls.uom_kg = cls.env.ref("uom.product_uom_kgm")
        product_vals = {
            "name": "Test Product",
            "default_code": "TP-001",
            "barcode": "TESTBARCODE001",
            "is_storable": True,
            "tracking": "lot",
            "use_expiration_date": True,
            "expiration_time": 100,
            "use_time": 50,
            "product_length": 123,
            "product_width": 456,
            "product_height": 789,
            "dimensional_uom_id": cls.uom_mm.id,
            "weight": 7.0,
            "uom_id": cls.uom_kg.id,
            "packaging_ids": [
                (
                    0,
                    0,
                    {
                        "uom_id": cls.uom_g.id,
                        "packaging_length": 100.0,
                        "width": 200.0,
                        "height": 300.0,
                        "net_weight": 7000.0,
                        "weight": 8000.0,
                        "volume": 9.0,
                        "qty": 1.0,
                    },
                )
            ],
        }

        cls.product = cls.env["product.product"].create(product_vals)

    def _exchange_records_for(self, product):
        """Return the export records of the product with the test exchange type."""
        return self.env["edi.exchange.record"].search(
            [
                ("model", "=", "product.product"),
                ("res_id", "=", product.id),
                ("type_id", "=", self.exchange_type.id),
            ]
        )

    def _create_exchange_record(self, product=None):
        """Create an export record of the product (default: the test product)."""
        product = product or self.product
        return self.backend.create_record(
            self.exchange_type.code,
            {"model": "product.product", "res_id": product.id},
        )
