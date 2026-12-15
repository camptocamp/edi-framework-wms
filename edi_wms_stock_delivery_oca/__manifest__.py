# Copyright 2026 Camptocamp SA
# @author Simone Orsi <simahawk@gmail.com>
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).
{
    "name": "EDI WMS Stock Delivery",
    "summary": "Export the deliveries to a WMS and confirm them from its messages",
    "version": "19.0.1.0.0",
    "category": "EDI",
    "author": "Camptocamp, Odoo Community Association (OCA)",
    "website": "https://github.com/OCA/edi-framework-wms",
    "license": "AGPL-3",
    "maintainers": ["simahawk"],
    "depends": [
        "delivery",
        "edi_wms_oca",
        "edi_wms_stock_batch_output_oca",
        "edi_wms_stock_output_oca",
        "product_expiry",
        "purchase_stock",
        "sale_stock",
        "stock_delivery",
        "stock_picking_batch",
    ],
    "data": [
        "data/ir_cron.xml",
    ],
}
