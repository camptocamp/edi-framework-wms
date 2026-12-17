Inbox of the stock movements a warehouse management system (WMS) reports,
through the EDI framework.

- The movements the WMS reports are stored as *Stock Move Content* records,
  one per reported line, and processed by a cron:
  - *correction*: the inventory of the stock type is corrected;
  - *internal*: the stock is moved from a stock type to another.
- Every correction and internal move is processed in its own savepoint: a
  failing one is reported on its records and neither undoes the others nor
  stops the cron.
- Other types of movements (e.g. the receptions, see
  `edi_wms_stock_reception_oca`) are added by the modules extending the
  content model.

The module does not read any WMS message by itself: the integration of a
given WMS creates the *Stock Move Content* records from its messages, using
the keys described in the usage section.
