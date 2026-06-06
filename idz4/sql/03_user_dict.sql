CREATE TABLE IF NOT EXISTS user_dict ON CLUSTER cluster_2x2
(
    user_id UInt64,
    name    String,
    segment LowCardinality(String)
)
ENGINE = ReplicatedMergeTree(
    '/clickhouse/tables/{shard}/user_dict',
    '{replica}'
)
ORDER BY user_id;

INSERT INTO user_dict
SELECT
    number AS user_id,
    concat('user_', toString(number)) AS name,
    arrayElement(['free', 'pro', 'team'], (number % 3) + 1) AS segment
FROM numbers(50000);
