# Copyright 2026 Camptocamp SA
# @author Simone Orsi <simahawk@gmail.com>
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).
from odoo.addons.edi_wms_stock_batch_output_oca.tests.common import (
    EdiWmsStockBatchCommon,
)
from odoo.addons.edi_wms_stock_lock_output_oca.tests.common import (
    EdiWmsStockLockCommon,
)


class EdiWmsStockLockBatchCommon(EdiWmsStockLockCommon, EdiWmsStockBatchCommon):
    """Exchange type locking the sent records, batches and a plain user."""
