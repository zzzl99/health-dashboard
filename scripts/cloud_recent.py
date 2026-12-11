"""Update the dashboard's existing minute aggregates without a full backfill."""
import datetime as dt
import os

from cloud_sync import CLOUD, SECRET_NAMES, prepare_credentials


def merge(prior, now, points, latest):
    if not points:
        return prior
    days = {day['date']: day for day in prior.get('days', [])}
    daily = {day['date']: day for day in prior.get('daily', [])}
    grouped = {}
    for point in points:
        date = dt.datetime.fromtimestamp(point[0] / 1000, now.tzinfo).date().isoformat()
        grouped.setdefault(date, {})[point[0]] = point
    for date, changes in grouped.items():
        old = days.get(date, {})
        if date in daily and date not in days:
            continue
        minutes = {point[0]: point for point in old.get('points', [])}
        minutes.update(changes)
        merged = [minutes[key] for key in sorted(minutes)]
        if old.get('points') == merged:
            continue
        days[date] = {'date': date, 'points': merged, 'fetchedAt': now.isoformat()}
        n = sum(point[4] for point in merged)
        daily[date] = {
            'date': date, 'mean': round(sum(p[1] * p[4] for p in merged) / n, 2),
            'min': min(p[2] for p in merged), 'max': max(p[3] for p in merged), 'samples': n,
        }
    old_latest = prior.get('latest')
    if old_latest and (not latest or old_latest['time'] > latest['time']):
        latest = old_latest
    result = dict(prior, latest=latest, errors={})
    cutoff = (now.date() - dt.timedelta(days=6)).isoformat()
    result['days'] = [days[k] for k in sorted(days) if k >= cutoff]
    result['daily'] = [daily[k] for k in sorted(daily)[-180:]]
    if result == prior:
        return prior
    result['attemptedAt'] = now.isoformat()
    return result


def main():
    os.umask(0o077)
    credentials = {name: os.environ.pop(name, '') for name in SECRET_NAMES}
    prepare_credentials(credentials, CLOUD)
    os.environ['HEALTH_PRIVATE_DIR'] = str(CLOUD)
    import health_client as h
    from heart_rate import aggregate, OUTPUT, TZ

    now = dt.datetime.now(TZ)
    start = now.replace(second=0, microsecond=0) - dt.timedelta(hours=2)
    prior = h.read(OUTPUT, {})
    if not prior.get('days'):
        raise RuntimeError('A full refresh is required before an incremental run')
    rows = h.pages('dataTypes/heart-rate/dataPoints', 'dataPoints', {
        'filter': f'heart_rate.sample_time.physical_time >= "{start.isoformat()}" AND heart_rate.sample_time.physical_time < "{now.isoformat()}"',
        'pageSize': 2000, 'dataSourceFamily': 'users/me/dataSourceFamilies/google-wearables',
    })
    points, _, latest = aggregate(rows)
    result = merge(prior, now, points, latest)
    if result != prior:
        h.save(OUTPUT, result)
    print('Incremental heart-rate check completed.')


if __name__ == '__main__':
    try:
        main()
    except Exception:
        raise SystemExit('Incremental health refresh failed; no API details are logged.')
