{{ read_raw_csv('ap_invoices.csv', [
    'invoice_id',
    'entity',
    'vendor_id',
    'issue_date',
    'paid_date',
    'currency',
    'amount',
    'category'
]) }}
