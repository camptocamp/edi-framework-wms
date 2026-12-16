On the output exchange types of a WMS backend, *Export to WMS only once* (on
by default) flags the related record as *Exported to WMS* when an exchange of
this type is sent (state *Sent*, *Sent and processed* or *Sent and error*),
and the sending of another exchange of the same record is refused with an
error on the exchange. Untick it for a WMS accepting the same record more than
once.

Developers add the flag and the rule to a model by inheriting
`edi.wms.export.consumer.mixin`: the flag is set by `_edi_wms_exchange_sent()`
and the refusal is raised by `_edi_wms_check_export_once()`.
