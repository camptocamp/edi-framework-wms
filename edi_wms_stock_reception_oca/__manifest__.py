# Copyright 2026 Camptocamp SA
# @author Simone Orsi <simahawk@gmail.com>
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).
{
    "name": "EDI WMS Stock Reception",
    "summary": "Export the receipts to a WMS and process its stock movements",
    "version": "19.0.1.0.0",
    "category": "EDI",
    "author": "Camptocamp, Odoo Community Association (OCA)",
    "website": "https://github.com/OCA/edi-framework-wms",
    "license": "AGPL-3",
    "maintainers": ["simahawk"],
    "depends": [
        "edi_wms_oca",
        "edi_wms_stock_batch_output_oca",
        "edi_wms_stock_output_oca",
        "product_expiry",
        "purchase_delivery_split_date",
        "purchase_stock",
        "stock_picking_batch",
        "stock_warehouse_quarantine_location_stock_type",
    ],
    "data": [
        "security/ir.model.access.csv",
        "data/ir_cron.xml",
        "views/edi_wms_stock_move_content.xml",
    ],
}
