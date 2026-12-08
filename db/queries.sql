-- Запросы для отчёта (выполняются в VS Code или psql).

-- 1. Группировка: выпуск и брак по станкам
SELECT e.code, e.name, SUM(r.total) AS total, SUM(r.defects) AS defects
FROM production_record r
JOIN equipment e ON e.id = r.equipment_id
GROUP BY e.code, e.name
ORDER BY e.code;

-- 2. Соединение: суммарный простой по причинам, LEFT JOIN сохраняет записи без простоев
SELECT COALESCE(d.reason, 'без простоев') AS reason,
       ROUND(SUM(EXTRACT(EPOCH FROM (d.end_ts - d.start_ts))) / 60) AS minutes
FROM production_record r
LEFT JOIN downtime d ON d.record_id = r.id
GROUP BY COALESCE(d.reason, 'без простоев')
ORDER BY minutes DESC NULLS LAST;

-- 3. Фильтр по времени: записи за период
SELECT r.shift_date, s.code AS shift, e.code AS equipment, r.total, r.defects
FROM production_record r
JOIN shift s ON s.id = r.shift_id
JOIN equipment e ON e.id = r.equipment_id
WHERE r.shift_date BETWEEN DATE '2026-11-20' AND DATE '2026-11-22'
ORDER BY r.shift_date, s.code, e.code;
