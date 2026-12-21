{{ read_raw_csv('inventory_snapshots.csv', [
    'entity',
    'month',
    'currency',
    'closing_value'
]) }}
