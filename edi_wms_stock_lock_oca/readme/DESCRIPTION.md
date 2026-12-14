Lock the transfers, the batches of transfers and their lines once they were
sent to a WMS, with the lock of `edi_lock_output_oca`.

A record is locked when an output exchange of an exchange type flagged
*Lock record on send* was sent for it. Then its key fields (reference,
partner, operation type, date, batch, lines, quantities, positions...)
cannot be changed anymore, except by the users allowed to bypass the lock.
The transfers of a locked batch and the lines of a locked transfer are locked
with it. The deadline of the lines of a locked receipt is locked too.

The *Exported to WMS* flag of `edi_wms_stock_oca` does not lock anything by
itself: the lock is opt-in, and is installed only by projects that need it.
