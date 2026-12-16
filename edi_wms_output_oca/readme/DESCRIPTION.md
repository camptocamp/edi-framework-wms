The *export once* rule of the records sent to a warehouse management system
(WMS) through the EDI framework: a record is flagged *Exported to WMS* when
an exchange of it is sent, and the sending of another exchange of the same
record is refused.

The mixin `edi.wms.export.consumer.mixin` gives a model the flag and the rule;
the modules exporting a kind of record to a WMS (transfers, products...)
inherit it.
