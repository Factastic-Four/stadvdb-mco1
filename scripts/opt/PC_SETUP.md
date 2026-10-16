# Running the benchmark on a separate Ubuntu or Debian PC

The PC starts from a fresh clone. Everything the run needs is in git except the
`.env` file and the cleaned data, which you copy from the Mac (step 6).

Before you start, on the Mac: commit and push the optimization work to the branch you
will check out in step 4. A fresh clone only gets what is pushed. The branch must
contain `scripts/opt/`, `schema/optimizations.sql`, `schema/summary_tables.sql`,
`schema/drop_optimizations.sql`, `src/mco1/hostinfo.py` and
`src/mco1/api/queries/summary.py`.

Replace `USER` and `PC` with your user name and the PC's address.

## 1. Install Docker Engine and the compose plugin

Ubuntu (for Debian, replace `ubuntu` with `debian` in the two URLs below and use
`$VERSION_CODENAME`):

```
sudo apt-get update
sudo apt-get install -y ca-certificates curl git rsync tmux
sudo install -m 0755 -d /etc/apt/keyrings
sudo curl -fsSL https://download.docker.com/linux/ubuntu/gpg -o /etc/apt/keyrings/docker.asc
sudo chmod a+r /etc/apt/keyrings/docker.asc
echo "deb [arch=$(dpkg --print-architecture) signed-by=/etc/apt/keyrings/docker.asc] https://download.docker.com/linux/ubuntu $(. /etc/os-release && echo "${UBUNTU_CODENAME:-$VERSION_CODENAME}") stable" | sudo tee /etc/apt/sources.list.d/docker.list > /dev/null
sudo apt-get update
sudo apt-get install -y docker-ce docker-ce-cli containerd.io docker-buildx-plugin docker-compose-plugin
```

## 2. Let your user run docker

```
sudo usermod -aG docker $USER
newgrp docker
docker run --rm hello-world
docker compose version
```

If `docker` still says permission denied, log out and back in.

## 3. Install uv

```
curl -LsSf https://astral.sh/uv/install.sh | sh
source $HOME/.local/bin/env
uv --version
```

`uv` fetches the right Python (3.11 or newer) by itself the first time you run it.

## 4. Clone the repo and check out the branch

```
git clone git@github.com:Factastic-Four/stadvdb-mco1.git
cd stadvdb-mco1
git checkout feature/reports
git log --oneline -3
```

Use `https://github.com/Factastic-Four/stadvdb-mco1.git` instead if the PC has no SSH
key for GitHub. Check that `ls scripts/opt` shows `run_all.sh`. If it does not, the
branch does not have the optimization work: push it from the Mac, or check out the
branch that has it.

## 5. Create `.env`

```
cp .env.example .env
sed -i 's/your_database_user/mco1/g; s/your_database_password/mco1/g; s/your_database_name/mco1/g' .env
```

These are the same values the Mac uses. Do not change them: the baseline compares
runs on the same settings.

## 6. Get the data

Option A, copy it from the Mac (about 3.1 GB). Run this **on the Mac**, in the repo:

```
rsync -avh --progress data/clean/ USER@PC:~/stadvdb-mco1/data/clean/
rsync -avh --progress data/taxi_zone_lookup.csv USER@PC:~/stadvdb-mco1/data/
```

Option B, build it on the PC. `DATA_DOWNLOAD_URL` does not exist in this repo, so
there is no download link to configure. If `data/clean/` is empty, the setup step
downloads the TLC files and cleans them itself with `scripts/etl/build_clean.py`. That
needs internet and takes a long time (the yellow file is large). Skip step 6 and go on
to step 7.

Check the files are there:

```
ls -lh data/clean
```

You should see `green_taxi.csv` (about 75 MB) and `yellow_taxi.csv` (about 3 GB).

## 7. Load the database

```
uv run python -m mco1.setup --full --skip-optimizations
```

- `--full` loads green and yellow. Without it only the green file is loaded and the
  row count will be wrong.
- `--skip-optimizations` skips the indexes and summary tables, because `run_all.sh`
  builds them for each stage anyway.
- Check you have at least 20 GB free first: `df -h /var/lib/docker`.

The first run starts the `mco1-db` container with the same settings as on the Mac
(`docker-compose.yml`: shared_buffers 256MB), and loading takes a while.

## 8. Check the row count

```
docker exec mco1-db psql -U mco1 -d mco1 -Atc "select count(*) from warehouse.fact_trip"
```

It must print `20806646`. If it does not, stop: the baseline is for exactly that
data.

## 9. Start the benchmark in tmux

Nothing else may run: only the `mco1-db` container should be up (`docker ps`).

```
tmux new -s bench
```

Look at the plan first, then start. `systemd-inhibit` keeps the PC from sleeping for
as long as the run lasts:

```
./scripts/opt/run_all.sh --dry-run
systemd-inhibit --what=sleep:idle --who=bench --why="optimization run" ./scripts/opt/run_all.sh
```

Quick version (about 45 to 75 minutes):

```
systemd-inhibit --what=sleep:idle --who=bench --why="optimization run" ./scripts/opt/run_all.sh --quick
```

One stage only: add `--stage 1`, `--stage 2` or `--stage 3`.

The script refuses to start if another container is running, or if the Postgres
settings differ from the baseline defaults (shared_buffers 256MB, work_mem 4MB,
effective_cache_size 4GB, max_parallel_workers_per_gather 2, jit on). It prints what
differs. Pass `--allow-settings` only if you want to run anyway; the results will not
be comparable with the baseline.

The environment check at the start prints and saves the OS, CPU, RAM, disk type,
Docker version, whether Docker is Desktop or Engine, the container memory limit, and
the Postgres version and settings (`notes/bench/opt1_env_check.json`). On Linux
Docker Engine there is no VM memory cap, so the Docker memory shown is the host RAM
and the container limit is "none" unless you set one.

## 10. Disconnect and come back

Detach without stopping the run: press `Ctrl-b`, then `d`. You can close the SSH
session.

```
tmux ls
tmux attach -t bench
tail -f notes/bench/run_all.log
```

## 11. Turn off sleep

`systemd-inhibit` above covers the run. If you want sleep off for the whole session
(for example on a laptop), either:

```
sudo systemctl mask sleep.target suspend.target hibernate.target hybrid-sleep.target
```

and undo it afterwards with `sudo systemctl unmask sleep.target suspend.target hibernate.target hybrid-sleep.target`,
or on GNOME:

```
gsettings set org.gnome.settings-daemon.plugins.power sleep-inactive-ac-type 'nothing'
```

On a laptop also keep the lid open, or set `HandleLidSwitch=ignore` in
`/etc/systemd/logind.conf` and run `sudo systemctl restart systemd-logind`. Plug the
charger in.

## 12. Bring the results back to the Mac

Run this **on the Mac**, in the repo. It puts the PC results in their own folder so
nothing on the Mac is overwritten:

```
rsync -avh --progress USER@PC:~/stadvdb-mco1/notes/bench/ notes/bench-linux/
```

To see what would be copied first, add `--dry-run`. If you want them merged into
`notes/bench/` instead, copy into that folder, but only if the Mac has not produced its
own `baseline_final/` yet.

The PC is different hardware from the Mac, so its numbers are a separate baseline. Do
not compare them with the Mac's. The `baseline_final/README.md` it writes records the
host it ran on.

## Optional: the cold-cache run

`notes/bench/cold_bench.py` restarts the container and drops the page cache before each
query. Dropping the cache runs `docker run --privileged`, which works with Docker
Engine for a user in the `docker` group, and does not work with rootless Docker. If it
fails the script prints a warning and records `vm_cache_dropped=False`, so those runs
are not truly cold. `run_all.sh` does not use it.
