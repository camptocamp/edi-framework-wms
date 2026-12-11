# Copyright 2026 Camptocamp SA
# @author Simone Orsi <simahawk@gmail.com>
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).
{
    "name": "EDI WMS Stock",
    "summary": "Export transfers and batches to a WMS, with the exchange type "
    "set on the operation type",
    "version": "19.0.1.0.0",
    "category": "EDI",
    "author": "Camptocamp, Odoo Community Association (OCA)",
    "website": "https://github.com/OCA/edi-framework-wms",
    "license": "AGPL-3",
    "maintainers": ["simahawk"],
    "depends": [
        "edi_lock_output_oca",
        "edi_webservice_core_oca",
        "edi_wms_oca",
        "stock",
        "stock_move_position",
        "stock_picking_batch",
        "stock_picking_batch_move_position",
        "stock_warehouse_quarantine_location_stock_type",
        "uom_unece",
    ],
    "data": [
        "data/ir_actions_server.xml",
        "views/stock_picking.xml",
        "views/stock_picking_batch.xml",
        "views/stock_picking_type.xml",
    ],
}
