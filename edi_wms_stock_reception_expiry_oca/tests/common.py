# Copyright 2026 Camptocamp SA
# @author Simone Orsi <simahawk@gmail.com>
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl)
from odoo.addons.edi_wms_stock_reception_oca.tests.common import (
    StockReceptionTestCommon,
)


class StockReceptionExpiryTestCommon(StockReceptionTestCommon):
    """Test base with a lot-tracked product that expires."""

    @classmethod
    def setUpClass(cls):
        """Create the product with an expiration date."""
        super().setUpClass()
        cls.product_expiry = cls.env["product.product"].create(
            {
                "name": "Widget expiry",
                "default_code": "WIDEXP-1",
                "type": "consu",
                "tracking": "lot",
                "use_expiration_date": True,
                "expiration_time": 365,
                "use_time": 90,
                "is_storable": True,
                "list_price": 10.0,
            }
        )
