Export the transfers and the batches of transfers to a warehouse
management system (WMS) through the EDI framework.

It provides what the WMS flows of the stock records share:

- the *Exported to WMS* flag of transfers and batches, and the rules that
  go with it: a record is exported only once, a batch is exported as a
  whole (its transfers are flagged with it), an exported record cannot join
  another batch;
- the checks run before a record is exported to a WMS backend (state,
  positions, not part of a batch...), which do not apply to the other
  exchanges of the same records, e.g. a despatch advice;
- the lock of the exported records (`edi_lock_output_oca`): their key fields
  cannot be changed anymore, except by the users allowed to bypass the lock;
- the *WMS Export Exchange Type* of the operation types: each operation type
  tells which exchange type exports its transfers and batches;
- the base handlers of the flows: `edi.wms.handler.generate` (units of
  measure sent as UNECE codes) and `edi.wms.handler.send` (it sends through
  the webservice endpoint of the exchange type, once, then flags the record
  as exported).

The stock types of the WMS (free, quality, blocked...) are mapped to the
locations of the warehouse by `stock_warehouse_stock_type` and
`stock_warehouse_quarantine_location_stock_type`.

The inbound, outbound and inventory flows built on it are in separate modules.
