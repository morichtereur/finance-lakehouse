-- Every intercompany journal balances in its own currency.

select
    entity,
    doc_id,
    sum(debit_dc) - sum(credit_dc) as imbalance
from {{ ref('stg_ic_postings') }}
group by entity, doc_id
having abs(sum(debit_dc) - sum(credit_dc)) > 0.005
