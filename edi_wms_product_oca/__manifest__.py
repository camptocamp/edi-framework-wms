# Copyright 2026 Camptocamp SA
# @author Simone Orsi <simahawk@gmail.com>
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).
{
    "name": "EDI WMS Product",
    "summary": "Decide when the products are exported to a WMS, and which fields "
    "are frozen once exported",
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
        "edi_payload_tracking_oca",
        "edi_payload_tracking_queue_oca",
        "edi_product_oca",
        # OCA/edi-framework-wms
        "edi_wms_oca",
        "edi_wms_queue_oca",
        # OCA/product-attribute
        "product_dimension",
        "product_packaging",
        "product_packaging_dimension",
        "product_packaging_net_weight",
        # OCA/queue
        "queue_job",
        # odoo
        "product_expiry",
    ],
    "data": [
        "data/edi_configuration_trigger.xml",
        "data/ir_actions_server.xml",
        "data/queue_job.xml",
        "views/product_packaging_views.xml",
        "views/product_packaging_uom_views.xml",
    ],
}
