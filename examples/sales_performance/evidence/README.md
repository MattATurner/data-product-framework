# Gate G4 Evidence — `sales_performance`

Evidence files recorded against a live deployed build live in `evidence/sales_performance/` (or here for local sandbox runs).

DPF never ships stale or fabricated G4 evidence: running `dpf check sales_performance --gate G4` on a fresh clone is **expected** to fail until you deploy the generated build into your own Google Cloud project and record live runs:

```bash
dpf test run sales_performance --live
dpf test attest sales_performance AT-5 --by finance-controller@example.com --role finance --authored-by data-engineer@example.com
dpf test attest sales_performance AT-8 --by merchandising-lead@example.com --role merchandising --authored-by data-engineer@example.com
dpf check sales_performance --gate G4
```
