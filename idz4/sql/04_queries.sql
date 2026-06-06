SELECT count() FROM events_distributed;

SELECT
    sum(c) AS sum_local
FROM (
    SELECT count() AS c FROM remote('ch-s1-r1', default.events_local)
    UNION ALL
    SELECT count() FROM remote('ch-s2-r1', default.events_local)
);

SELECT user_id, count() AS events
FROM events_distributed
GROUP BY user_id
ORDER BY events DESC
LIMIT 10;

SELECT page_url, count() AS visits
FROM events_distributed
GROUP BY page_url
ORDER BY visits DESC
LIMIT 10;

SELECT
    e.user_id,
    d.name,
    d.segment,
    count() AS events
FROM events_distributed AS e
INNER JOIN user_dict AS d ON e.user_id = d.user_id
GROUP BY e.user_id, d.name, d.segment
ORDER BY events DESC
LIMIT 10;

SELECT
    e.user_id,
    d.name,
    count() AS events
FROM events_distributed AS e
GLOBAL INNER JOIN user_dict AS d ON e.user_id = d.user_id
GROUP BY e.user_id, d.name
ORDER BY events DESC
LIMIT 10;
