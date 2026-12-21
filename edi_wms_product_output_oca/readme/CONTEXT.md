The WMS needs each product, with its packagings, before it can receive stock
of it. A product is sent when it is complete, and sent again when what the
WMS knows about it changes, but some data (tracking, dimensions) cannot
change anymore once the WMS has it: the WMS would not follow.

The fields that depend on the WMS (dimensions, expiration dates...) are not
known here: the integration of each WMS adds its own.

To know what was already sent, the module reads the *Exported on* date of the
products (`edi_send_once_oca`), set when an export of the product is sent;
their packagings get the same date. A user of the group *EDI Force send once* can
reset them, to unlock the product and send it again.
