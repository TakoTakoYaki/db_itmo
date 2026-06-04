INSERT INTO events_db.events
SELECT
    now() - toIntervalSecond(number),
    arrayElement(['login', 'click', 'purchase', 'logout'], (number % 4) + 1),
    number % 50000,
    concat('payload-', toString(number))
FROM numbers(100000);
