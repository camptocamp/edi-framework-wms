Export the batches of transfers to a warehouse management system (WMS)
through the EDI framework, on top of `edi_wms_stock_output_oca`.

- A batch is exported as a whole: it is exported only once it is in progress
  and all its lines have a batch position, and the *Exported to WMS* flag set
  on it is set on its transfers too, which are then linked to it
  (*Done transfers*).
- A transfer part of a batch is not exported alone, an exported batch is never
  offered to the transfers that are batched automatically, and an exported
  transfer cannot join another batch.
- The batch positions of an exported batch are not renumbered anymore.
- The exchange type exporting a batch is the *WMS Export Exchange Type* of its
  operation type.
