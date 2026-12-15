Delivery stock flow with a warehouse management system (WMS) through the EDI
framework, on top of `edi_wms_stock_output_oca` and
`edi_wms_stock_batch_output_oca`.

- The deliveries (outgoing transfers) that are ready, and their batches, are
  exported to the WMS by a cron, once, with the exchange type set on their
  operation type. A delivery of a batch is exported with its batch.
- The changes the confirmation makes on the exported records bypass the lock
  of `edi_wms_stock_lock_output_oca` and `edi_wms_stock_lock_batch_output_oca`, if
  they are installed.
- Helpers for the integration of a WMS that confirms the deliveries:
  - set the tracking reference and the carrier confirmed by the WMS;
  - select the move a confirmed quantity applies to, when several moves share
    a product and a position;
  - cancel the deliveries of a batch with nothing confirmed (with the context
    that keeps them in their batch, if a module defines it);
  - take the backorders out of the batch already exported, so that they are
    exported again on their own;
  - validate the confirmed delivery or batch.

The module does not read any WMS message by itself: the integration of a
given WMS reads the confirmation and uses these helpers.
