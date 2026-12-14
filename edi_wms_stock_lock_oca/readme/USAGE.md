Once an exchange of a flagged exchange type is sent, the key fields of its
transfer or batch, and of the lines of the transfer, cannot be changed: the
user gets the error *This record is locked because it has already been sent to
the WMS.* The other fields stay editable.

Code that changes the locked fields of the sent records on purpose (e.g. the
processing of a message of the WMS) runs with the context key
`edi_lock_output_bypass`.
