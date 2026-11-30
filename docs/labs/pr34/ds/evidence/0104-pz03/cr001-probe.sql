\set ON_ERROR_STOP on
SELECT current_setting('server_version') AS version,
       current_setting('fsync') AS fsync,
       current_setting('full_page_writes') AS full_page_writes,
       current_setting('synchronous_commit') AS synchronous_commit;
DO $$ BEGIN
  IF (SELECT count(*) FROM hp_delivery.schema_version WHERE version = 1) <> 1 THEN
    RAISE EXCEPTION 'expected the pinned Delivery migration';
  END IF;
  IF pg_has_role('hp_delivery_app', 'hp_delivery_purge', 'member') THEN
    RAISE EXCEPTION 'app unexpectedly inherits maintenance access';
  END IF;
END $$;

BEGIN;
SET LOCAL ROLE hp_delivery_worker;
SET LOCAL hp.workspace_id = '00000000-0000-4000-8000-000000000001';
INSERT INTO hp_delivery.destination_connections
  (workspace_id, connection_id, external_workspace_id, security_epoch, token_fingerprint, health)
VALUES (current_setting('hp.workspace_id')::uuid, '00000000-0000-4000-8000-000000000003',
        'fixture-workspace', 1, decode(repeat('00', 32), 'hex'), 'healthy');
DO $$ BEGIN
  IF (SELECT count(*) FROM hp_delivery.destination_connections) <> 1 THEN
    RAISE EXCEPTION 'worker must see its synthetic row';
  END IF;
END $$;
COMMIT;

BEGIN;
SET LOCAL ROLE hp_delivery_worker;
SET LOCAL hp.workspace_id = '00000000-0000-4000-8000-000000000002';
DO $$ BEGIN
  IF EXISTS (SELECT FROM hp_delivery.destination_connections) THEN
    RAISE EXCEPTION 'scope check failed';
  END IF;
END $$;
ROLLBACK;

BEGIN;
SET LOCAL ROLE hp_delivery_worker;
SET LOCAL hp.workspace_id = '00000000-0000-4000-8000-000000000001';
SAVEPOINT before_failure;
UPDATE hp_delivery.destination_connections SET health = 'partial';
\set ON_ERROR_STOP off
UPDATE hp_delivery.destination_connections SET security_epoch = 0;
\set fault_state :SQLSTATE
\set ON_ERROR_STOP on
ROLLBACK TO SAVEPOINT before_failure;
SELECT 1 / CASE WHEN :'fault_state' = '23514' AND
  (SELECT health FROM hp_delivery.destination_connections) = 'healthy' THEN 1 ELSE 0 END AS rollback_verified;
COMMIT;

SELECT 1 / CASE WHEN coalesce(current_setting('hp.workspace_id', true), '') = ''
  THEN 1 ELSE 0 END AS scope_released;
SELECT 'migration, role separation, scope, rollback and release verified' AS outcome;
