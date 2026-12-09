# 14 — Promo free credit campaign (`credits grant-campaign`)

> **Written from the tree 2026-12-07 (`feat/promo-free-credit`). None of it has been run on the
> host yet.** The commands below assume the release carrying `bayram.tools.campaign_grant` is
> deployed. Before that release, `grant-campaign` does not exist on the host and the command
> fails with an argparse usage error. It cannot write anything in that state.

The campaign has two steps: give **every reachable account one free song credit**, then
broadcast the 17-second Mini App promo video with a button that opens the Mini App, where the
credit can be spent. This page covers the grant and the order of the whole operation. The
broadcast itself is built in the panel, as for any other campaign.

---

## 1. What the command does and does not do

- **Who is eligible is "reachable" as the broadcast defines it.** That means an account that
  has pressed Start in the bot (`users.bot_chat_started_at` set), is not barred by an
  operator (`users.is_blocked` false), and has not blocked the bot (`users.blocked_bot_at`
  null). The predicate is not restated anywhere. The command compiles the panel's own
  `is_reachable` segment field and ANDs it with the same "has a bot chat" rule the broadcast
  expansion applies to every campaign. A broadcast with segment **`is_reachable` = yes** (or an
  empty "everyone" segment) therefore has the grant list as its PENDING recipients. A test
  (`test_the_grant_list_is_exactly_the_broadcasts_pending_recipients`) holds the two equal.
- **Each account gets the credit once per campaign.** Every grant is keyed
  `grant:campaign:<campaign>:<telegram_user_id>` on the unique `credit_ledger.idempotency_key`.
  Running `--apply` again grants nobody twice. A crash, a Ctrl-C or a `failed` count is fixed
  by running **the identical command** again, and only the accounts still missing the credit
  are granted.
- **The grant is not revenue.** Each row carries `reason = 'promo_grant'` and
  `kind = 'grant'`. Revenue on this system comes only from receipts (`topup_purchases`,
  `plan_purchases` and settled payment intents, all joined by their own keys), never from
  ledger grants. Finance tells promo liability apart with `GROUP BY reason`.
- **Every write goes through the product's own `grant()`** (the same function the panel's
  grant and the single-account CLI use). The ledger row, `credit_accounts.balance` and
  `lifetime_granted` all move together, so `verify_balances` stays clean. The signup and
  period allowance is not touched.
- **A grant cannot be undone.** No revoke path exists in the CLI or the panel (§9). The safety
  rails are there because of this: a dry run by default, `--credits` capped at 1–5, a
  campaign name of 3–40 characters from `[a-z0-9-]`, `--expect-environment` and
  `--expect-database` checked before any write, and a `--limit` canary.
- **`lifetime_granted` goes up for every recipient.** The admin user screen ("lifetime credits
  granted") and the segment field built on that column include promo credits from then on.
  This is expected.

## 2. Preconditions

1. **The release is deployed** with the ordinary one-command release on the host
   (`bayram-release deploy`; see 11-ci-cd §3 and 08-payme §11.4). The release also adds
   `promo_grant` to the admin console's credit-reason list. **Never run `--apply` from a build
   that lacks the console half**: the panel's credit history fails to parse for every account
   holding a `promo_grant` row.
2. **Credits are enforced**, otherwise a free credit changes nothing for the customer:

   ```bash
   sudo grep -E '^BAYRAM_CREDITS_ENFORCED=' /etc/bayram/bayram.env    # expect =true
   ```

3. **The schema is at head:**

   ```bash
   sudo -u postgres psql -d hbd -Atc "select version_num from alembic_version"
   ```

   No migration is needed for this feature. `credit_ledger.reason` is a `VARCHAR(32)` with no
   CHECK constraint, the same property revision 0015 relied on.

4. **Decide the campaign name now and never change it.** This page uses `promo-2026-12`. Every
   re-run, verification query and later dry run must spell it exactly the same way. A
   different name is a different campaign and grants everyone again.

## 3. Dry run, on the host

Run it as the service user (`hbd`; `/etc/bayram/*.env` is `0640 root:hbd`), with the bot's env
file, from the units' working directory (05-operations §How to run any of these commands):

```bash
cd /var/lib/hbd
sudo -u hbd env \
  BAYRAM_ENV_FILE=/etc/bayram/bayram.env \
  BAYRAM_ADMIN_ENV_FILE=/etc/bayram/bayram-admin.env \
  /opt/bayram/venv/bin/python -m bayram.tools.credits grant-campaign \
    --campaign promo-2026-12 --credits 1 --actor <your panel username>
```

`BAYRAM_ADMIN_ENV_FILE` is read only for the panel's audit chain key (§5). The database and
everything else come from `BAYRAM_ENV_FILE`.

Expected output (JSON log lines omitted):

```
Database: 127.0.0.1:5432/hbd | environment: prod | campaign: promo-2026-12 | credits each: 1 | mode: DRY RUN
eligible=N, already granted this campaign=0, would grant=N (x1 = N credits); campaign rows so far=0
Dry run: nothing was written. Add --apply (with the --expect-* flags) to grant.
```

**Stop and read the first line.** The database label must be `127.0.0.1:5432/hbd` and the
environment must be `prod`. The label never contains the user or the password. `eligible` should
be close to the "reachable" count the panel's broadcast wizard shows for `is_reachable = yes`.

## 4. Optional canary

```bash
sudo -u hbd env BAYRAM_ENV_FILE=/etc/bayram/bayram.env \
  BAYRAM_ADMIN_ENV_FILE=/etc/bayram/bayram-admin.env \
  /opt/bayram/venv/bin/python -m bayram.tools.credits grant-campaign \
    --campaign promo-2026-12 --credits 1 --actor <name> \
    --apply --expect-environment prod --expect-database hbd --limit 20
```

The canary grants 20 accounts and stops. Check one of them in the panel (user → Credits): the
new row should read `promo grant`, delta +1, actor `admin:<name>`.

## 5. Apply

Use the same command without `--limit`:

```bash
sudo -u hbd env BAYRAM_ENV_FILE=/etc/bayram/bayram.env \
  BAYRAM_ADMIN_ENV_FILE=/etc/bayram/bayram-admin.env \
  /opt/bayram/venv/bin/python -m bayram.tools.credits grant-campaign \
    --campaign promo-2026-12 --credits 1 --actor <name> \
    --apply --expect-environment prod --expect-database hbd
```

- `--apply` is **refused** unless both `--expect-*` flags are given, and refused again when
  they do not match the loaded `BAYRAM_ENVIRONMENT` and the database name in the DSN. Nothing is
  written in either case. The database has no environment marker of its own, so these two
  facts are all the command can check.
- The command walks the audience in batches of 500 (`--batch-size`, 50–2000), with one
  transaction per batch, and prints `batch k: scanned=…, granted=…, already=…, failed=…`. A
  batch that fails is rolled back and retried one account at a time, so one bad account is
  counted as `failed` and does not stop the run. The ids of failed accounts go to the JSON
  log (`a campaign grant failed for one account`), never to the terminal.
- It ends with
  `Summary: eligible=… | granted now=… | already granted=… | failed=… | campaign rows total=…`.
- **Exit codes:** `0` means done. `3` means some accounts failed, so run the identical command
  again. `1` means refused (nothing written). `2` is a configuration error.
- **The audit row.** If the panel's `BAYRAM_ADMIN_AUDIT_HMAC_KEY` is readable (from either env
  file), the run writes **one** `credit.grant` row to the audit log: subject
  `system / campaign:promo-2026-12`, actor `cli:<name>`, `record_count` = credits granted, and
  outcome `error`/`partial` if any account failed. It never writes one row per recipient. With
  no key, the run prints `No audit row: …` and the ledger rows (actor + key on each) are the
  record. A dry run writes no audit row.

## 6. Verify with SQL

```bash
sudo -u postgres psql -d hbd
```

```sql
-- (a) what the campaign wrote; equals "campaign rows total"
select count(*), sum(delta) from credit_ledger
 where reason = 'promo_grant' and idempotency_key like 'grant:campaign:promo-2026-12:%';

-- (b) nobody twice; must return 0 rows
select telegram_user_id, count(*) from credit_ledger
 where idempotency_key like 'grant:campaign:promo-2026-12:%'
 group by 1 having count(*) > 1;

-- (c) reachable accounts still without the credit; 0, or only people who pressed Start since
select count(*) from users u
 where u.bot_chat_started_at is not null and not u.is_blocked and u.blocked_bot_at is null
   and not exists (select 1 from credit_ledger l
                    where l.idempotency_key = 'grant:campaign:promo-2026-12:' || u.telegram_user_id);

-- (d) balance drift across all accounts; must be 0
select count(*) from credit_accounts a
 where a.balance <> (select coalesce(sum(l.delta), 0) from credit_ledger l
                      where l.telegram_user_id = a.telegram_user_id);
```

Query (d) assumes the ledger-sum invariant `verify_balances` checks (05-operations §Credits and
entitlements). If it was already non-zero before the campaign, compare against the number from
before the run, not against zero.

## 7. Broadcast, in this order

1. In the panel, create the broadcast with segment **`is_reachable` = yes** (or no rules, which
   means everyone). The broadcast starts in **EXPANDING**: the audience is built page by
   page, and each page is read *live* when it is expanded. Someone who presses Start before
   their page is scanned is added. The audience is fixed only once the broadcast shows
   **READY**. A narrower segment would message fewer people than were granted. That is safe,
   but it wastes promo credits.
2. **Wait until the broadcast shows READY.** Then check that *recipients minus skipped* is
   close to `eligible` from §5.
3. **Send the test message to the owner** and check the video, the caption in each language
   and the button that opens the Mini App.
4. **Re-run the §5 apply command, only after step 2 shows READY.** It is idempotent and
   grants only the people who pressed Start after the first apply. Because the audience is
   already fixed, everyone the broadcast will message then holds the credit. If you re-apply
   while the broadcast is still EXPANDING, a few people who press Start in the meantime get
   the "you have a free song" message without the credit.
5. Then schedule or send the broadcast.
6. After the send, run the §3 dry run again. Expect `would grant` = 0, or only people who
   pressed Start after step 4. Those people were not messaged.

Someone who blocks the bot between the grant and the send keeps the credit. That costs
nothing.

## 8. Afterwards

- Run the §3 dry run again. `would grant` should be only the newcomers since the last apply.
- To see how many promo credits were spent, run this, substituting the apply time:

  ```sql
  select count(*) from credit_ledger
   where reason = 'order_render' and created_at > '<apply time>'
     and telegram_user_id in (select telegram_user_id from credit_ledger
                               where idempotency_key like 'grant:campaign:promo-2026-12:%');
  ```

  This is an upper bound. Credits are fungible (a debit does not record which grant it spends),
  so a renderer who also topped up is counted too.

## 9. If something goes wrong

| What happened | What to do |
| --- | --- |
| The command crashed, was killed, or exited `3` | Run the identical command again. The keys make it resume, and it grants only the accounts that are missing the credit. |
| Wrong database or environment | The `--expect-*` check refuses before the first write. If the printed label is wrong on a dry run, fix `BAYRAM_ENV_FILE`. |
| Wrong campaign name or wrong `--credits` on an apply | **Stop.** Do not "fix" it with a second run. Grants cannot be silently undone (next row). |
| One account must lose its promo credit | There is **no** reversal path. The CLI and the panel can only grant or block. A per-user reversal needs new code (a negative-adjustment ledger kind and reason), so ask for it. `credits block` bars the whole account from ordering and is the wrong tool. |
| Tempted to `UPDATE credit_accounts` by hand | Do not do it. The balance would no longer equal the ledger sum and `verify_balances` would report the account as drifted forever (05-operations §The operator CLIs). |
| The panel's credit history for a user fails to load | The console build lacks `promo_grant` in its reason list. Deploy the release that carries it (§2.1). The data is fine. |
| Accounts erased with `/forget` received a credit | Expected. An erased account keeps its `users` row and stays reachable by the broadcast predicate, so the grant follows the broadcast. Excluding them would break parity with the message list. |

## 10. Capacity during the rush

**One queue for everything.** The worker reads a single ARQ queue, the library default
`arq:queue` (no `queue_name` is set anywhere in `src/bayram/`). The music renders, the
broadcast send chunks, the web lyric writes and the Mini App's "use a song from my balance"
start (`start_web_song`) all wait in that one queue. The worker runs at most
**`BAYRAM_WORKER_CONCURRENCY`** jobs at once (`worker_concurrency`, **default 15**, allowed
1–200). A render holds its slot for the whole render, so right after the broadcast the spend
can wait behind a backlog of renders.

**What the customer sees.** The web API waits up to 45 s for the start (`DEFAULT_SONG_WAIT_S`).
If the job is still queued after that, the answer is **503 `still_starting`** with
`Retry-After: 5`, and the Mini App shows "Qoʻshiq navbatda — bir necha soniyadan keyin yana
bosing…" with the button still usable. Nothing has been taken from the balance. The job keeps
its place for 15 minutes (`WEB_SONG_JOB_EXPIRES_S`). A second press joins that same job, and it
cannot start a second song or take a second credit, because the job id and the order id are
both the draft's (D31). If the customer never presses again, the job still starts the song
when it reaches the front of the queue. A plain 503 `service_unavailable` is something else:
Redis or the worker is down.

**How to send.**

1. Read the concurrency the host actually runs with:

   ```bash
   ssh aizu 'grep -h "^BAYRAM_WORKER_CONCURRENCY" /etc/bayram/bayram.env || echo "unset: default 15"'
   ```

2. Send the broadcast **in the evening, in one go, at the default pace**
   (`BAYRAM_BROADCAST_SEND_RATE_PER_S`, default 12 messages a second). Do not raise the pace
   and do not split the send into several pushes; the pace already spreads the spends that
   follow over the length of the send.
3. While it sends and for the first hour after, **watch the queue depth** every few minutes:

   ```bash
   ssh aizu 'redis-cli ZCARD arq:queue; redis-cli --scan --pattern "arq:in-progress:*" | wc -l'
   ```

   The first number is the jobs waiting, the second the jobs running (at most the
   concurrency). If `BAYRAM_REDIS_URL` names a database other than 0, add `-n <db>` to each
   `redis-cli`. Expect the waiting count to rise after the send and then fall. If it keeps
   rising for more than about 30 minutes, renders are arriving faster than the providers
   finish them. Customers then see `still_starting` more often. That is safe, but slow.
4. If the queue keeps growing, pause the broadcast in the panel until the waiting count falls,
   then resume it. Raising `BAYRAM_WORKER_CONCURRENCY` helps only if the lyric and music
   providers' rate limits have room. Check those first, because a render refused by a provider
   is refunded, but the customer still waits.

No second worker unit is part of this campaign. A separate queue for the short jobs is D31's
listed follow-up.
