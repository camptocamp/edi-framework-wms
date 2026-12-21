Delivery stock flow with a warehouse management system (WMS) through the EDI
framework, on top of `edi_wms_stock_output_oca`.

- The deliveries (outgoing transfers) that are ready are exported to the WMS by
  a cron, once, with the exchange type set on their operation type.
- The changes the confirmation makes on the exported records bypass the lock
  of `edi_wms_stock_lock_output_oca`, if it is installed.
- Helpers for the integration of a WMS that confirms the deliveries:
  - set the tracking reference and the carrier confirmed by the WMS;
  - select the move a confirmed quantity applies to, when several moves share
    a product and a position;
  - cancel the deliveries with nothing confirmed;
  - validate the confirmed delivery.

The module does not read any WMS message by itself: the integration of a
given WMS reads the confirmation and uses these helpers.

The deliveries grouped in batches are handled by `edi_wms_stock_delivery_batch_oca`.
