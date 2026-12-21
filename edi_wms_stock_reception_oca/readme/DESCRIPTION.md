Reception stock flow with a warehouse management system (WMS) through the EDI
framework, on top of `edi_wms_stock_output_oca` (export) and
`edi_wms_stock_movement_oca` (the stock movements reported by the WMS).

- The receipts (incoming transfers) due on the day are exported to the WMS by
  a cron, once, with the exchange type set on their operation type. A receipt
  due on a past day that was not exported is still exported. A receipt the
  export refuses is logged and tried again in the next run.
- The movements the WMS reports are received:
  - *reception*: the quantity is received on the move found by reference,
    position and product, per stock type (the destination location comes from
    the stock type of the warehouse), with lots (and expiry dates, see `edi_wms_stock_reception_expiry_oca`). A message
    matching no move, or several, is marked as an error; the quantity
    reported over the demand is received too; a backorder is created per
    stock area when the receipt is only partly received;
  - *cancelation*: what is still open on the move is cancelled, after the
    receptions of the same run.
- A receipt sent to the WMS keeps its deadline: purchase order changes do
  not move it, nor split or regroup it.

The batches of receipts are handled by `edi_wms_stock_reception_batch_oca`.
