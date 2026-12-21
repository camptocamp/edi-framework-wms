# Copyright 2026 Camptocamp SA
# @author Simone Orsi <simahawk@gmail.com>
# @author Akim Juillerat <akim.juillerat@camptocamp.com>
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).
from odoo.exceptions import UserError
from odoo.tests.common import TransactionCase


class TestHandlerGenerate(TransactionCase):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.handler = cls.env["edi.wms.handler.generate"]
        cls.uom_kg = cls.env.ref("uom.product_uom_kgm")

    def test_map_uom_returns_uppercased_unece_code(self):
        """The UoM is sent as its upper case UNECE code."""
        self.uom_kg.write({"unece_code": "kgm"})
        self.assertEqual(self.handler._map_uom(self.uom_kg), "KGM")

    def test_map_uom_raises_when_no_unece_code(self):
        """A UoM without UNECE code cannot be sent."""
        self.uom_kg.write({"unece_code": False})
        with self.assertRaisesRegex(
            UserError, "^No unece code found for this Unit of Measure$"
        ):
            self.handler._map_uom(self.uom_kg)
