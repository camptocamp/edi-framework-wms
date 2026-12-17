Reception stock flow with a warehouse management system (WMS) through the EDI
framework, on top of `edi_wms_stock_output_oca` and
`edi_wms_stock_batch_output_oca`.

- The receipts (incoming transfers and their batches) due on the day are
  exported to the WMS by a cron, once, with the exchange type set on their
  operation type. A receipt due on a past day that was not exported is still
  exported. A receipt or batch the export refuses is logged and tried again
  in the next run.
- The stock movements the WMS reports are stored as *Stock Move Content*
  records, one per reported line, and processed by a cron:
  - *reception*: the quantity is received on the move found by reference,
    position and product, per stock type (the destination location comes from
    the stock type of the warehouse), with lots and expiry dates. A message
    matching no move, or several, is marked as an error; the quantity
    reported over the demand is received too; a backorder is created per
    stock area when the receipt is only partly received;
  - *cancelation*: what is still open on the move is cancelled, after the
    receptions of the same run;
  - *correction*: the inventory of the stock type is corrected;
  - *internal*: the stock is moved from a stock type to another.
- Every reception, cancelation, correction and internal move is processed in
  its own savepoint: a failing one is reported on its records and neither
  undoes the others nor stops the cron.
- A receipt sent to the WMS keeps its deadline: purchase order changes do
  not move it, nor split or regroup it.

The module does not read any WMS message by itself: the integration of a
given WMS creates the *Stock Move Content* records from its messages, using
the keys described in the usage section.
