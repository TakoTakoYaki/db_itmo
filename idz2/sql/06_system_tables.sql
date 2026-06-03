SELECT
    column,
    formatReadableSize(sum(column_data_compressed_bytes)) AS compressed,
    formatReadableSize(sum(column_data_uncompressed_bytes)) AS uncompressed,
    round(sum(column_data_uncompressed_bytes) / sum(column_data_compressed_bytes), 2) AS ratio
FROM system.parts_columns
WHERE database = 'shop' AND table = 'orders_flat' AND active
GROUP BY column
ORDER BY sum(column_data_uncompressed_bytes) DESC;

SELECT
    formatReadableSize(sum(bytes_on_disk)) AS disk_size,
    sum(rows) AS rows
FROM system.parts
WHERE database = 'shop' AND table = 'orders_flat' AND active;
