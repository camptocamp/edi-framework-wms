Batches of deliveries with a warehouse management system (WMS), on top of
`edi_wms_stock_delivery_oca` and `edi_wms_stock_batch_output_oca`.

- The batches in progress that have a ready delivery are exported to the WMS by
  the cron of the deliveries, once, with the exchange type set on the operation
  type of their deliveries. A delivery of a batch is exported with its batch,
  never alone.
- The changes the confirmation makes on the exported batches bypass the lock
  of `edi_wms_stock_lock_batch_output_oca`, if it is installed.
- Helpers for the integration of a WMS that confirms the batches:
  - cancel the deliveries of the batch with nothing confirmed, with the context
    that keeps them in their batch, if a module defines it
    (`_edi_wms_keep_batch_context()`);
  - take the backorders out of the batch already exported, so that they are
    exported again on their own;
  - validate the confirmed batch with its deliveries.
