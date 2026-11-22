Base module for the exchanges with a warehouse management system (WMS)
through the EDI framework.

It flags the EDI backend types that connect to a WMS, and gives their
backends the warehouse the WMS serves. The WMS modules rely on the
backend's *WMS Enabled* flag to apply their rules only to the records
exchanged with a WMS.

It also provides what the WMS integrations share:

- the base handlers `edi.wms.handler.generate` (units of measure as
  UNECE codes) and `edi.wms.handler.send` (a record is sent only once,
  then flagged *exported*);
- the *WMS* API key group, for the API keys a WMS uses to call Odoo's
  endpoints.
