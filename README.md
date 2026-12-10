# RandomCatBot
Telegram bot which sends random media of cats, chosen from different categories.\
Avaliable here: @RandomPushaBot

The bot picks a random photo from CommanderCRM's posts in the configured
subreddits from the last 90 days. A Reddit gallery contributes its first
supported still image. If no recent photos are available, the daily send
is skipped rather than falling back to older posts.

## Manual deployment to alwaysdata

After this workflow is merged into the default branch, go to **Actions →
Deploy RandomCatBot to alwaysdata → Run workflow**, select a **branch**, and
leave **mode** set to **preview** for the first run. Preview reports counts
without changing the server. Select **apply** explicitly to write files. The
workflow uses the commit selected at dispatch time, not whatever is at the
branch tip when the job runs. The selected branch must contain the workflow.

The workflow syncs the selected commit's tracked files to
`scsbot@ssh-scsbot.alwaysdata.net:/home/scsbot/cattg/` with rsync. It does
not install dependencies or start, stop, or restart the bot or any service.
**Apply removes files absent from the source** except for these server-local
paths at the destination root: `.git`, `.env`, `.env.*`, `.venv`,
`venv`, `env`, `ENV`, and `pusha.db` plus its `pusha.db-*` sidecars.
These exclusions also prevent a source file from overwriting them. Back up
the directory and move any other server-local data out of it before the
first apply. This is a file sync, not an atomic directory swap.

### One-time SSH setup

1. Generate a dedicated deploy key on your computer. The runner needs a key
   without a passphrase; do not reuse your personal key.

   ```sh
   ssh-keygen -t ed25519 -N '' -C 'RandomCatBot GitHub Actions' -f ~/.ssh/randomcatbot-deploy
   ```

2. Using your existing alwaysdata access, add the **public** key
   (`~/.ssh/randomcatbot-deploy.pub`) to `~/.ssh/authorized_keys` for the
   `scsbot` SSH account, on a new line. That line can start with
   `restrict ` to disable forwarding and interactive features while
   still allowing rsync. Keep `~/.ssh` at mode 700 and
   `authorized_keys` at mode 600.
   [alwaysdata SSH key instructions](https://help.alwaysdata.com/en/docs/web-hosting/remote-access/ssh/use-keys/)

3. Get the server's public host key and show its fingerprint:

   ```sh
   ssh-keyscan -t ed25519 ssh-scsbot.alwaysdata.net > randomcatbot-known_hosts
   ssh-keygen -lf randomcatbot-known_hosts
   ```

   Compare the fingerprint with the ED25519 fingerprint in the alwaysdata
   panel under **Remote access → SSH/SFTP**. Do not use the scanned key if
   it differs or if you cannot verify it.
   [alwaysdata SSH settings](https://help.alwaysdata.com/en/docs/web-hosting/remote-access/ssh/)

4. In GitHub, create an environment named `alwaysdata` under **Settings →
   Environments**, then add these **environment secrets**:
   - `ALWAYSDATA_SSH_PRIVATE_KEY`: the complete private key from
     `~/.ssh/randomcatbot-deploy` (not the `.pub` file).
   - `ALWAYSDATA_SSH_KNOWN_HOSTS`: the verified line from
     `randomcatbot-known_hosts` (not just the fingerprint).

   Under the environment's deployment rules, allow only trusted branches
   that you intend to deploy. A branch controls its workflow and can access
   the deployment key if permitted. Never commit the private key.
   [GitHub environment settings](https://docs.github.com/en/actions/how-tos/deploy/configure-and-manage-deployments/manage-environments)

5. Verify the key, rsync, and the existing destination without changing it:

   ```sh
   ssh -i ~/.ssh/randomcatbot-deploy -o IdentitiesOnly=yes \
     -o UserKnownHostsFile="$PWD/randomcatbot-known_hosts" \
     -o GlobalKnownHostsFile=/dev/null -o StrictHostKeyChecking=yes \
     -o BatchMode=yes scsbot@ssh-scsbot.alwaysdata.net \
     'command -v rsync && test -d /home/scsbot/cattg && test ! -L /home/scsbot/cattg && test -w /home/scsbot/cattg'
   ```

   The destination must be a writable directory, not a symlink.
   Then run **preview** in GitHub before choosing **apply**.
   [Running a workflow manually](https://docs.github.com/en/actions/how-tos/manage-workflow-runs/manually-run-a-workflow)
