{{ read_raw_csv('ic_postings.csv', [
    'entity',
    'doc_id',
    'line_no',
    'posting_date',
    'account',
    'debit',
    'credit',
    'currency',
    'partner_entity',
    'ic_reference',
    'invoice_eur'
]) }}
