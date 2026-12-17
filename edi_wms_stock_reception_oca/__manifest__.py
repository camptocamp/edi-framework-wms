# Copyright 2026 Camptocamp SA
# @author Simone Orsi <simahawk@gmail.com>
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).
{
    "name": "EDI WMS Stock Reception",
    "summary": "Export the receipts to a WMS and receive what it reports",
    "version": "19.0.1.0.0",
    "category": "EDI",
    "author": "Camptocamp, Odoo Community Association (OCA)",
    "website": "https://github.com/OCA/edi-framework-wms",
    "license": "AGPL-3",
    "maintainers": ["simahawk"],
    "depends": [
        "edi_wms_oca",
        "edi_wms_stock_movement_oca",
        "edi_wms_stock_output_oca",
        "purchase_delivery_split_date",
        "purchase_stock",
    ],
    "data": [
        "data/ir_cron.xml",
    ],
}
