Lock the transfers and their lines once they were sent to a WMS, with the
lock of `edi_lock_output_oca`.

A transfer is locked when an output exchange of an exchange type flagged
*Lock record on send* was sent for it. Then its key fields (reference,
partner, operation type, date, lines, quantities, positions...) cannot be
changed anymore, except by the users allowed to bypass the lock. The lines of
a locked transfer are locked with it. The deadline of the lines of a locked
receipt is locked too.

An exchange of a flagged type is also refused when another one was already
sent for the record: it is sent only once.

The *Exported to WMS* flag of `edi_wms_stock_output_oca` does not lock anything by
itself: the lock is opt-in, and is installed only by projects that need it.

The batches of transfers are locked by `edi_wms_stock_lock_batch_output_oca`.
