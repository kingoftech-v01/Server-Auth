# 5. Architecture et Scalabilité

## Principes architecturaux

### Stateless par défaut
- Chaque requête doit être traitée indépendamment
- Pas d'état en mémoire (session en RAM)
- État stocké uniquement en DB/Cache
- Permet horizontal scaling (ajouter des serveurs)

### Asynchrone pour les longs traitements
- Emails : queue async (Celery, SQS)
- Webhooks Stripe : durables (retry avec backoff)
- Analytics : traitement différé
- API responses : rapide, jamais bloquée

### Immutable audit trail
- Aucune suppression de logs
- Toutes les actions tracées
- Timestamps monotones croissants

---

## Couches de l'architecture

```
┌─────────────────────────────────┐
│       Load Balancer (Nginx)     │  Port 443 (HTTPS)
├─────────────────────────────────┤
│  API Servers (Django)           │  N replicas
│  - Server 1                     │  Horizontal scaling
│  - Server 2                     │  Auto-scale sur CPU/mem
│  - Server N                     │
├─────────────────────────────────┤
│  Cache Layer (Redis)            │  Tokens, Sessions
│  - Master (write)               │  Replication
│  - Replica (read)               │
├─────────────────────────────────┤
│  Primary Database (PostgreSQL)  │  Master DB
│  - Replication (3 replicas)     │  Streaming replication
│  - Backups (hourly)             │
├─────────────────────────────────┤
│  Queue (SQS/Celery)             │  Emails, Webhooks
├─────────────────────────────────┤
│  External Services              │  Stripe, Email, DNS
└─────────────────────────────────┘
```

### Composants critiques

**Load Balancer (Nginx)**
- Distribue traffic sur plusieurs serveurs API
- Terminaison SSL/TLS
- Health checks (tous les 10s)
- Draining connections au redéploiement
- Sticky sessions NON (stateless)
- Rate limiting au niveau LB

**API Servers**
- Django + Gunicorn/uWSGI
- N workers (scalable)
- Health endpoint : `/health/` → 200 OK
- Graceful shutdown (30s drain)
- Error handling centralisé

**Cache (Redis)**
- Tokens blacklist (revocation)
- Session data (optionnel)
- Rate limiting (counters)
- Email verification tokens (TTL 24h)
- Password reset tokens (TTL 1h)
- Cross-server coherence (pubsub)

**Database (PostgreSQL)**
- Master (write)
- 3 replicas (read)
- Streaming replication (synchronous)
- WAL archiving (backup)
- Backups quotidiens (S3)

**Queue (SQS/Celery)**
- Emails (registration, reset, invoice)
- Webhook retries (exponential backoff)
- Analytics events
- Cleanup jobs (expired tokens)
- Poison pill handling

---

## Scalabilité jusqu'à 1M users

### Phase 1 : 0-100k users
- Single primary DB
- 2-3 API servers
- Redis single node
- Nginx simple LB
- Queue async (messages, pas persistent)

**Bottleneck** : BD (IOPS écriture)

### Phase 2 : 100k-500k users
- DB : Primary + 3 replicas (streaming)
- DB : Sharding par org_id (optionnel encore)
- 5-10 API servers (auto-scaling)
- Redis cluster (3+ nodes)
- Queue persistent (SQS)
- Read replicas pour analytics

**Bottleneck** : Cache coherency, connection pooling

### Phase 3 : 500k-1M users
- Subscription sharding (10+ shards)
- User table centralisé (toujours)
- Product/Plan centralisés (read-heavy)
- 20+ API servers
- Redis cluster (10+ nodes)
- Multi-region setup

**Bottleneck** : Sharding complexity, network latency

---

## Scaling la base de données

### Repérage précoce des bottlenecks

**Monitoring DB**
- Query latency (95e percentile)
- Slow queries (>100ms)
- Connection count
- Disk I/O (IOPS, throughput)
- Cache hit ratio
- Replication lag

**Thresholds d'alerte**
- Query latency 95e > 50ms → investigate
- Slow query count > 10/min → add index
- Connections > 80% pool → scale API
- Replication lag > 5s → increase sync_commit

### Stratégies avant sharding

1. **Indexing**
   - Ajouter indices sur (organization_id, is_active)
   - Indices composites : (org_id, product_id, status)
   - Analyse EXPLAIN PLAN avant deployment

2. **Partitioning**
   - Partitions par date sur Invoices
   - Partitions par org_id sur Subscriptions
   - Range partitioning sur AuditLog (date)
   - Améliore vacuum et maintenance

3. **Connection pooling**
   - PgBouncer ou pgpool-II
   - Pool size = (cores * 2) + connections_for_queue
   - Mode transaction (optimisé pour stateless)

4. **Caching**
   - Cache plans (rarement changent)
   - Cache product list
   - Invalidation explicite via pubsub

5. **Read replicas**
   - Analytics sur replica
   - Reads lourds sur replica
   - Writes toujours sur master
   - Replica lag acceptable (< 5s)

### Sharding (au besoin)

**Décision de sharding**
- Trigger : 500k+ users, ou 10k+ req/s
- Shards 1M users : 10-16 shards
- Key : organization_id (hash-based)
- Stripe IDs restent centralisés

**Schéma sharding**

```
Shards (0-9) : Hash(org_id) % 10
├── Shard 0 : Subscriptions, Invoices
├── Shard 1 : Subscriptions, Invoices
...
├── Shard 9 : Subscriptions, Invoices

Central DB :
├── Users (non-shardé)
├── Organizations (non-shardé)
├── Products (non-shardé, cached)
├── Plans (non-shardé, cached)
```

**Logique de routing**

```
query(org_id, subscription_id):
  shard_id = hash(org_id) % 10
  db = get_db_for_shard(shard_id)  # DNS routing
  return db.query(subscription_id)
```

**Opérations cross-shard**
- Lister toutes les subscriptions d'une org : 1 shard (car org_id fixe)
- Lister top 10 customers : query central DB
- Bilans financiers : async MapReduce sur tous shards

**Risques et mitigations**

| Risque | Mitigation |
|--------|-----------|
| Hotspot shard | Répartition uniforme, monitoring |
| Resharding | Versioned shards, migration graduelle |
| Cross-shard transactions | Éviter, ou saga pattern |
| Increased latency | Replica locales, caching |

---

## Cache strategy

### Données à cacher

**Plans et Products**
- TTL : 1 heure (changements rares)
- Key : `product:{code}`
- Invalidation : explicite via pubsub
- Hit rate : > 99% attendu

**User subscriptions**
- TTL : 5 minutes
- Key : `subscriptions:{org_id}`
- Invalidation : explicite au changement
- Hit rate : > 90% attendu

**Email verification tokens**
- TTL : 24 heures
- Key : `email_token:{token_hash}`
- Pas de hit rate applicable (tokens uniques)

**Password reset tokens**
- TTL : 1 heure
- Key : `reset_token:{token_hash}`
- Pas de hit rate applicable

**Rate limit counters**
- TTL : 1 minute (IP) ou 1 minute (token)
- Key : `ratelimit:{identifier}:{minute}`
- Atomic increment

**Token blacklist (revocation)**
- TTL : durée du token
- Key : `token_revoked:{token_jti}`
- Bloom filter optionnel pour optimization

### Stratégies de synchronisation

**Cache-Aside**
- Request : Check cache
- Si miss : Query DB
- Store résultat en cache
- Risque : stale data
- Mitigation : TTL court (5 min)

**Write-Through**
- Update DB
- Update cache
- Return réponse
- Slighly slower writes, garantit cohérence

**Pubsub invalidation**
- Cache update partout
- Channel Redis : `cache:invalidate`
- Tous les servers reçoivent
- Évite les staleness partout

---

## Queue de messages (Async)

### Cas d'usage

**Emails (transactionnel)**
- Registration verification
- Password reset
- Subscription confirmation
- Invoice sent

**Emails (non-transactionnel)**
- Welcome email
- Newsletter (future)
- Promotional (future)

**Webhooks**
- Stripe events (customer.subscription.*)
- Retry logic : exponential backoff
- Deadletter handling

**Analytics**
- Track login, signup, subscription
- Batch processing
- Non-critical (peut être perdu)

**Cleanup jobs**
- Expired tokens (daily)
- Unverified users (7 days)
- Failed webhook retries (> 5 attempts)

### Pattern de queue

**SQS (AWS)**
- Pros : managed, durable, scaling automatique
- Cons : latency 1-5s, costs
- Idéal pour : production, high-volume

**Celery (Redis-backed)**
- Pros : low latency, simple setup
- Cons : needs Redis cluster, not persistent
- Idéal pour : dev, testing, small volume

**Hybrid**
- Celery pour transactionnel immédiat (< 1s)
- SQS pour durabilité long-terme

### Garanties de livraison

**At-least-once**
- Message peut être traité 2+ fois
- Idempotency key : `idempotency_id` en header
- Deduplication : vérifier avant d'insérer

**Poison pill handling**
- Message ne peut pas être traité (parse error, DB down)
- Retry 5 fois avec backoff
- Envoyer à deadletter queue après
- Alert ops

**Circuit breaker**
- Si DB timeout : stopper processing
- Garder messages en queue
- Retry après 5 min
- Alert ops

---

## Monitorage et alertes

### Métriques critiques

**Performance**
- API response latency (p50, p95, p99)
- Endpoint-specific latencies
- Queue depth (backlog)
- Cache hit ratio

**Disponibilité**
- Error rate (5xx)
- Auth failures (4xx)
- DB uptime
- Stripe API status

**Capacité**
- DB connections (% used)
- DB disk space (% used)
- Cache memory (% used)
- API server CPU/memory

**Business**
- New signups (daily/hourly)
- Active subscriptions
- Churn rate
- Revenue (from invoices)

### Alertes critiques

| Alert | Threshold | Action |
|-------|-----------|--------|
| API latency p95 | > 1s | Page on-call |
| Error rate | > 1% | Page on-call |
| DB replication lag | > 10s | Page on-call |
| Queue backlog | > 10k messages | Page on-call |
| Cache hit ratio | < 80% | Investigate |
| Connection pool | > 90% | Auto-scale API |

### Dashboard KPIs

- Uptime (%) - Target : 99.95%
- Error rate (%) - Target : < 0.1%
- P95 latency (ms) - Target : < 500ms
- Queue backlog - Target : < 1000
- Active users (today)
- Signups (today)
- Subscriptions (active)
- Revenue MRR

---

## Disaster recovery

### Backup strategy

**Frequency**
- Continuous : WAL archiving (streaming)
- Hourly : snapshots
- Daily : full backup

**Storage**
- Primary : EBS volumes
- Secondary : S3 (cross-region)
- Retention : 30 days

**Recovery testing**
- Monthly : restore from backup to staging
- Verify : data integrity, recovery time
- Update runbooks

### Failover procedure

**Automatic failover**
- DB master dies : promote replica (< 30s)
- API server dies : LB removes from pool
- Cache dies : rebuild on-demand
- Queue dies : messages in S3 backup

**Manual failover (disaster)**
1. Declare incident
2. Stop all writes (circuit breaker)
3. Promote replica to master
4. Verify data consistency
5. Update DNS (LB points to new primary)
6. Resume writes
7. RTO < 5 minutes, RPO < 1 minute

### Post-mortem

- Document what happened
- Root cause analysis
- Action items pour prevenir
- Communicate avec users

---

## Load testing

### Baseline (capacité connue)

Avant production, tester :
- 1000 concurrent users
- 10 req/s sustained
- Peak : 50 req/s
- Duration : 1 hour
- Monitor : latency, error rate, resource usage

### Tools
- k6 ou JMeter
- Cloud load testing (ex: k6 Cloud)
- Realistic payloads (real data)
- Warm up 5 min avant measuring

### Résultats attendus

| Metric | Target |
|--------|--------|
| Error rate | 0% |
| P95 latency | < 500ms |
| P99 latency | < 1s |
| Throughput | > 100 req/s |
| CPU usage | < 70% |
| Memory usage | < 80% |

---

## Auto-scaling

### Triggers

- CPU > 70% → add 1 server
- CPU < 20% → remove 1 server (min 2)
- Memory > 80% → add 1 server
- Scale up : 5 min, Scale down : 15 min

### Draining

- New server : take 2 min to warm up
- Removing server : drain 30s (stop accepting, finish in-flight)

### Limits

- Min servers : 2 (high availability)
- Max servers : 50 (cost control)
- Scale velocity : max 1 server per 5 min

---

## Cost optimization

### Database
- Use read replicas for analytics
- Archive old audit logs (> 90 days)
- Partition by date (faster cleanup)

### Cache
- Monitor hit ratio (> 90%)
- Right-size TTLs
- Compress values (if > 1KB)

### Queue
- Batch small messages
- Delete processed messages
- Monitor deadletter queue

### API servers
- Idle timeout : 30s
- Connection keep-alive : 60s
- Monitor and right-size instances

### Data transfer
- Minimize inter-region calls
- Local caches reduce DB calls
- Gzip responses

