# Copyright 2026 Camptocamp SA
# @author Simone Orsi <simone.orsi@camptocamp.com>
# @author Akim Juillerat <akim.juillerat@camptocamp.com>
# License LGPL-3.0 or later (https://www.gnu.org/licenses/lgpl).
{
    "name": "EDI WMS",
    "summary": "Base for the exchanges with a warehouse management system",
    "version": "19.0.1.0.0",
    "category": "EDI",
    "author": "Camptocamp, Odoo Community Association (OCA)",
    "website": "https://github.com/OCA/edi-framework-wms",
    "license": "LGPL-3",
    "maintainers": ["simahawk"],
    "depends": [
        "auth_api_key_group",
        "edi_component_oca",
        "edi_core_oca",
        "stock",
        "uom_unece",
    ],
    "data": [
        "data/auth_api_key_group.xml",
        "views/edi_backend_type_views.xml",
        "views/edi_backend_views.xml",
    ],
}
