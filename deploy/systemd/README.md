# systemd timers (docs/01-SPEC.md section 6)

Times are in `Asia/Ho_Chi_Minh` (set TZ in the service). cron is not used.

```bash
sudo cp deploy/systemd/*.service deploy/systemd/*.timer /etc/systemd/system/
sudo systemctl daemon-reload
sudo systemctl enable --now \
    storyforge-observe-yt-reporting.timer storyforge-observe-yt-analytics.timer \
    storyforge-observe-tiktok-poll.timer storyforge-observe-trends.timer storyforge-observe-enforcement.timer \
    storyforge-advise-score.timer storyforge-advise-rules.timer storyforge-advise-report.timer \
    storyforge-comply-watcher.timer storyforge-publish-check.timer
sudo systemctl enable --now storyforge-worker.service
systemctl list-timers 'storyforge-*'
journalctl -u storyforge-advise-report -n 50       # structured log
systemctl start storyforge-advise-rules             # re-run a single job
```

| Timer | Time | Job |
|---|---|---|
| observe-yt-reporting | 02:00 | download Reporting API CSV, retry 3 |
| observe-yt-analytics | 03:00 | retention curve → `retention` |
| observe-tiktok-poll | 03:30 | TikTok snapshot → `tiktok_snap` |
| observe-trends | 04:00 | multi-region mostPopular + autocomplete → `trend_raw` |
| advise-score | 04:30 | score topics → `trend_scores` |
| observe-enforcement | every 2 hours | G3 on videos in their first 7 days |
| advise-rules | 05:00 | generate findings |
| advise-report | 06:00 | morning report via Telegram |
| comply-watcher | 07:00 | RSS + diff, open items awaiting review |
| publish-check | every hour at :30 | make public the YouTube videos past the safety window |

`storyforge-worker.service` (not a timer) runs continuously: `systemctl enable --now storyforge-worker`.
Pause the queue with `python -m storyforge.core.queue pause`, no need to stop the service.
Assumes installation in `/opt/storyforge`, venv `.venv`, user `storyforge`, Postgres on the same machine (or Docker).

Before copying to the server: `python scripts/check_units.py` checks ExecStart against real modules, OnCalendar
against the schedule table here and docs/01-SPEC.md section 6, and the mandatory keys — a substitute for
`systemd-analyze verify` on machines without systemd (`tests/test_deploy_units.py` runs with pytest). Trying it on a real VPS is still outstanding.
