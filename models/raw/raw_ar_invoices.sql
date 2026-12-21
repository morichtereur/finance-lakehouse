{{ read_raw_csv('ar_invoices.csv', [
    'invoice_id',
    'entity',
    'customer_id',
    'issue_date',
    'due_date',
    'paid_date',
    'currency',
    'amount'
]) }}
