# Copyright 2026 Camptocamp SA
# @author Simone Orsi <simahawk@gmail.com>
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).
{
    "name": "EDI WMS Stock Batch Output",
    "summary": "Export batches of transfers to a WMS",
    "version": "19.0.1.0.0",
    "category": "EDI",
    "author": "Camptocamp, Odoo Community Association (OCA)",
    "website": "https://github.com/OCA/edi-framework-wms",
    "license": "AGPL-3",
    "maintainers": ["simahawk"],
    "depends": [
        "edi_stock_picking_batch_oca",
        "edi_wms_stock_output_oca",
        "stock_picking_batch",
        "stock_picking_batch_move_position",
    ],
    "data": [
        "data/ir_actions_server.xml",
        "views/stock_picking_batch.xml",
    ],
}
