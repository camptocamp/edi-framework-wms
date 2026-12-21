Lock the batches of transfers once they were sent to a WMS, with the lock of
`edi_lock_output_oca`, on top of `edi_wms_stock_lock_output_oca`.

A batch is locked when an output exchange of an exchange type flagged
*Lock record on send* was sent for it. Then its key fields (reference, date,
transfers) cannot be changed anymore, except by the users allowed to bypass
the lock.

The transfers of a locked batch, and the ones that were exported in it, are
locked with it, and so are their lines. The batch of a transfer and the
position of a line in the batch are key fields of the transfers and their
lines.

A transfer sent with its batch is not sent again on its own: the exchange is
refused as any other exchange of a record already sent.
