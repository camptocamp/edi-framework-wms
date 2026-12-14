# Copyright 2026 Camptocamp SA
# @author Simone Orsi <simahawk@gmail.com>
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).
from odoo.tests.common import new_test_user

from odoo.addons.edi_wms_stock_output_oca.tests.common import EdiWmsStockCommon

MESSAGE = "This record is locked because it has already been sent to the WMS."


class EdiWmsStockLockCommon(EdiWmsStockCommon):
    """Exchange type locking the sent records, and a user not bypassing it.

    The superuser belongs to the bypass group: the changes are made by a
    stock user.
    """

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        # The lock is tested alone: the export once rule is not involved.
        cls.exchange_type.write({"lock_record_on_send": True, "wms_export_once": False})
        cls.stock_user = new_test_user(
            cls.env, login="edi_wms_stock_lock_user", groups="stock.group_stock_user"
        )

    @classmethod
    def _send(cls, record):
        """Create the exchange of `record`, already sent."""
        return cls.backend.create_record(
            cls.exchange_type.code,
            {
                "model": record._name,
                "res_id": record.id,
                "edi_exchange_state": "output_sent",
            },
        )
