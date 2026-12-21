{{ read_raw_csv('gl_NL01.csv', [
    'doc_id',
    'line_no',
    'posting_date',
    'account',
    'debit',
    'credit',
    'currency',
    'partner_id'
]) }}
