The WMS needs each product, with its packagings, before it can receive stock
of it. A product is sent when it is complete, and sent again when what the
WMS knows about it changes, but some data (tracking, dimensions) cannot
change anymore once the WMS has it: the WMS would not follow.

To know what was already sent, the module relies on the payload tracking of
`edi_payload_tracking_oca`: a product with a tracked output payload is a
product the WMS knows.
