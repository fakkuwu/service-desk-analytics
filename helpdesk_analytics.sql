-- Run from this directory using psql -v ON_ERROR_STOP=1 -f helpdesk_analytics.sql
-- All database objects are temporary and disappear at disconnect.
BEGIN;
SET LOCAL datestyle='ISO, MDY';
CREATE TEMP TABLE intake(submitted timestamp,issue text,urgency text,steps text,id text,department text);
CREATE TEMP TABLE resolution(id text,tech text,status text,resolved timestamp,fcr text,reopened text,category text);
\copy intake FROM 'form_responses_tickets.csv' CSV HEADER
\copy resolution FROM 'ticket_resolution_log.csv' CSV HEADER
-- 1. Reconcile both sources before joining. Nonzero results require review.
SELECT (SELECT count(*)-count(distinct id) FROM intake) AS duplicate_intake,
       (SELECT count(*)-count(distinct id) FROM resolution) AS duplicate_log,
       count(*) FILTER(WHERE r.id IS NULL) AS no_log,
       count(*) FILTER(WHERE i.id IS NULL) AS no_form
FROM intake i FULL JOIN resolution r USING(id);
ALTER TABLE intake ADD PRIMARY KEY(id);
ALTER TABLE resolution ADD PRIMARY KEY(id);
CREATE TEMP VIEW tickets AS
SELECT id,submitted,trim(issue) issue,urgency,department,steps,tech,status,
       status='Resolved' AS closed, fcr='Yes' AS first_contact, reopened='Yes' AS returned,
       round(extract(epoch FROM (resolved-submitted))/3600,2) AS hours
FROM intake LEFT JOIN resolution USING(id);
-- 2. Eight report measures. The string None is an explicit answer.
SELECT count(*) total,count(*) FILTER(WHERE closed) resolved,count(*) FILTER(WHERE NOT closed) backlog,
       round(100*avg(first_contact::int) FILTER(WHERE closed),1) fcr_pct,
       round(avg(hours),1) avg_hours,
       round((percentile_cont(.5) WITHIN GROUP(ORDER BY hours))::numeric,1) median_hours,
       round(100*avg(returned::int) FILTER(WHERE closed),1) reopen_pct,
       round(100*avg((steps='None')::int),1) no_steps_pct FROM tickets;
-- 3. Monthly intake
SELECT to_char(submitted,'YYYY-MM') AS month,count(*) FROM tickets GROUP BY 1 ORDER BY 1;
-- 4. Resolution speed by urgency
SELECT urgency,round(avg(hours),1) avg_hours FROM tickets GROUP BY 1 ORDER BY 2;
-- 5. Issue volume and resolution outcomes
SELECT issue,count(*) total,round(100*avg(first_contact::int) FILTER(WHERE closed),1) fcr_pct,
       round(100*avg(returned::int) FILTER(WHERE closed),1) reopen_pct,
       round(avg(hours),2) avg_hours FROM tickets GROUP BY 1 ORDER BY 2 DESC;
-- 6. Workload by technician
SELECT tech,count(*) FILTER(WHERE closed) resolved,count(*) FILTER(WHERE NOT closed) backlog,
       round(avg(hours),1) avg_hours,round(100*avg(first_contact::int) FILTER(WHERE closed),1) fcr_pct
FROM tickets GROUP BY 1 ORDER BY 1;
COMMIT;
