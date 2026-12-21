Once an exchange of a flagged exchange type is sent for a batch, the key fields
of the batch, of its transfers and of their lines cannot be changed: the user
gets the error *This record is locked because it has already been sent to the
WMS.* The other fields stay editable.

Code that changes the locked fields of the sent records on purpose runs with the
context key `edi_lock_output_bypass`.

The exchange of a transfer already sent with its batch is not sent: it ends in
error with *This record was already exchanged between the WMS and the ERP*.
