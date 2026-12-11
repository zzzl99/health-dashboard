"""Validate the two allowed public outputs and ignore timestamp-only changes."""
import copy
import json
import pathlib
import subprocess


def meaningful(data, filename):
    data = copy.deepcopy(data)
    if filename == 'data.json':
        for field in ('fetchedAt', 'syncMode'):
            data.pop(field, None)
    else:
        data.pop('attemptedAt', None)
        for day in data.get('days', []):
            day.pop('fetchedAt', None)
    return data


def check():
    changed = []
    for filename, required in (
        ('data.json', {'days', 'fetchedAt', 'planStart', 'planEnd'}),
        ('heart-rate.json', {'daily', 'days', 'latest', 'resolution'}),
    ):
        path = 'docs/' + filename
        dest = pathlib.Path(path)
        prior = subprocess.check_output(['git', 'show', 'HEAD:' + path])
        before, after = json.loads(prior), json.loads(dest.read_bytes())
        if not required <= after.keys() or not after['days'] or after.get('errors'):
            raise SystemExit('Incomplete public summary; leaving previous deployment unchanged.')
        if filename == 'heart-rate.json' and before.get('latest'):
            if not after.get('latest') or after['latest']['time'] < before['latest']['time']:
                raise SystemExit('New heart-rate snapshot is older than the current one.')
        if meaningful(before, filename) != meaningful(after, filename):
            changed.append(path)
        else:
            dest.write_bytes(prior)
    print(bool(changed).__str__().lower())


if __name__ == '__main__':
    check()
