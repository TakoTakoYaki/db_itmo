CREATE TABLE IF NOT EXISTS shop.monthly_sales
(
    month          Date,
    category       LowCardinality(String),
    region         LowCardinality(String),
    total_qty      UInt64,
    total_revenue  Decimal(18, 2)
)
ENGINE = SummingMergeTree()
PARTITION BY toYYYYMM(month)
ORDER BY (category, region, month);
