# Copyright 2026 Camptocamp SA
# @author Simone Orsi <simahawk@gmail.com>
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).
{
    "name": "EDI WMS Product Output",
    "summary": "Decide when the products are sent to a WMS, and which fields "
    "are frozen once sent",
    "version": "19.0.1.0.0",
    "category": "EDI",
    "author": "Camptocamp, Odoo Community Association (OCA)",
    "website": "https://github.com/OCA/edi-framework-wms",
    "license": "AGPL-3",
    "maintainers": ["simahawk"],
    "depends": [
        # OCA/community-data-files
        "uom_unece",
        # OCA/edi-framework
        "edi_core_oca",
        "edi_product_oca",
        "edi_send_once_oca",
        # OCA/edi-framework-wms
        "edi_wms_oca",
        # OCA/product-attribute
        "product_packaging_dimension",
    ],
    "data": [
        "data/edi_configuration_trigger.xml",
        "data/ir_actions_server.xml",
        "views/product_packaging_views.xml",
        "views/product_packaging_uom_views.xml",
        "views/product_product_views.xml",
    ],
}
