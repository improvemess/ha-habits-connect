# Improvemess Habits for Home Assistant

Custom integration that shows [Improvemess Habits](https://github.com/improvemess/habits) in Home
Assistant through [habits-connect](https://github.com/improvemess/habits-connect): see whether a
habit is done, watch streaks, and record entries from automations.

**Early version.** It is tested against a mocked server only, not on a running Home Assistant
([#111](https://github.com/improvemess/habits-connect/issues/111),
[#7](https://github.com/improvemess/ha-habits-connect/issues/7)).

## Requirements

- Home Assistant 2026.10 or newer
- [My Home Assistant](https://my.home-assistant.io/) (part of `default_config`): the server only
  redirects there after sign-in
- A habits-connect instance with the fixed `home-assistant` client, `GET /api/v1/me` and the
  `today` parameter; version 5.4.0 or newer for joint habits. The default is `https://connect.habits.improvemess.com`.
- The Habits app with the friends feature

## Installation

1. In HACS, open the menu, choose **Custom repositories**, add
   `https://github.com/improvemess/ha-habits-connect` with type **Integration**.
2. Install **Improvemess Habits** and restart Home Assistant.

The client library is not on PyPI yet. Home Assistant installs it from GitHub, so it needs `git`
and access to github.com.

## Setup

1. **Settings > Devices & services > Add integration > Improvemess Habits**.
2. Fill in:

   | Field | Meaning |
   | --- | --- |
   | Server URL | Address of the habits-connect instance (https) |
   | Allow recording entries | Lets the action below send entries |

3. On the sign-in page, create a connect code or enter the one you already use. To record entries,
   tick the box for writing there too.

**Only habits shared with the connected service appear.** This includes your own: add the service as
a friend in the app (the page `<server>/friend` leads you through it) and share habits with it.

To change write access later, use **Reconfigure** on the integration. If the access expires (for
example after 30 days offline) or is revoked, Home Assistant asks you to sign in again.

## What you get

One device per shared habit:

| Entity | Meaning |
| --- | --- |
| Done today (`binary_sensor`) | Today has a successful entry. For numbers: a value above 0, the target is not considered |
| Current streak | Days in a row |
| Completion rate (30 days) | Share of the last 30 days with a successful entry |
| Last entry | Date of the latest entry |
| Share status (diagnostic) | Whether the habit can be read. "Share again": share it once more in the app |

Joint habits, which count as done only when every member did them, have two more entities. "Done
today" stays what the person sharing the habit recorded.

| Entity | Meaning |
| --- | --- |
| Jointly done today (`binary_sensor`) | Every member did it. Members with a skip or pause are not expected |
| Missing members | Members who have not (yet) done it |

Both are about the day, week, month or year containing today. Both are `unknown` if the phone of the
person sharing the habit has sent no result, which does not mean that it was missed.

Habits shared later appear by themselves; habits no longer shared are removed.

### Updates

The integration asks the server every 5 minutes. The phone of a habit's owner usually syncs within
15 minutes, so changes can take that long to show.

### Action `habits_connect.set_entry`

Asks the owner's phone to record a day. The owner has to allow writing for the habit. The answer is
`pending`: the phone decides later, so the sensors change only after its next sync.

| Field | Meaning |
| --- | --- |
| `device_id` | The habit |
| `date` | Default: today |
| `done`, `amount`, `duration`, `time_of_day` | The value that fits the habit; at least one |
| `mode` | `set` (default) or `add` |
| `request_id` | Only to retry an unconfirmed send, so nothing is recorded twice |

## Examples

Remind me in the evening:

```yaml
automation:
  - alias: Running reminder
    triggers:
      - trigger: time
        at: "19:00:00"
    conditions:
      - condition: state
        entity_id: binary_sensor.running_done_today
        state: "off"
    actions:
      - action: notify.notify
        data:
          message: Not run yet today.
```

Record a habit from a button (replace the ids):

```yaml
automation:
  - alias: Record reading
    triggers:
      - trigger: state
        entity_id: input_button.read
    actions:
      - action: habits_connect.set_entry
        data:
          device_id: 0123456789abcdef
          done: true
```

## Privacy and limits

- Habit names and values are stored unencrypted in the Home Assistant database and its backups. The
  habits are end-to-end encrypted only up to the habits-connect server.
- Streak and completion rate ignore the habit's frequency: a habit planned three times a week has no
  streak over its rest days.
- Nothing is ever removed from the server by this integration.

## Removal

1. **Settings > Devices & services > Improvemess Habits**, menu of the entry, **Delete**.
2. Remove the download in HACS and restart.

The connect code and the shares stay on the server. To delete them, sign in on `<server>/friend`.

## Development

```bash
python3.14 -m venv .venv && . .venv/bin/activate
pip install -r requirements_test.txt
ruff check . && ruff format --check . && mypy && pytest
```

Apache-2.0.
