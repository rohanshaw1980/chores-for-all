# Chores for All

Family chores, points and approvals for Home Assistant. Kids tick off jobs on their own device or a shared screen, parents approve from a phone notification, and points build up in a bank-style statement.

**Version 0.1.0, phase 1:** chores, approvals, points, bonuses and deductions, statements, and notifications.
**Coming in phase 2:** the rewards shop with cart, timed rewards linked to automations, goals with a thermometer gauge, scorecards with star ratings, avatars, and the weekly summary.

---

## 1. Install

Pick **one** of these.

### Option A: copy the folder (quickest)

1. Unzip `chores-for-all.zip`.
2. Copy the `custom_components/chores_for_all` folder into your Home Assistant `config/custom_components/` folder. You should end up with `config/custom_components/chores_for_all/manifest.json`.
   - **From Windows:** if you have the *Samba share* add-on, open `\\homeassistant.local\config` in File Explorer and drag the folder in.
   - **Or:** use the *Studio Code Server* add-on and drag the folder into `custom_components` in its file list.
3. Restart Home Assistant (**Settings → System → Restart**).

### Option B: HACS from GitHub (gives one-click updates)

1. In HACS, open the **⋮** menu → **Custom repositories**.
2. Repository: `https://github.com/rohanshaw1980/chores-for-all`, type **Integration** → **Add**.
3. Search HACS for **Chores for All** → **Download**, then restart Home Assistant.

## 2. Turn it on

**Settings → Devices & services → + Add integration →** search **Chores for All** → **Submit**.

A **Chores** item (broom icon) appears in the sidebar for everyone.

## 3. Set up your family (Chores → Settings → Family)

1. **+ Add person** for each family member:
   - **Role**: Parent or Kid.
   - **Home Assistant login**: the login they use in the HA app. This is how Chores knows who's looking.
   - **Send notifications to**: their phone or tablet, e.g. `mobile_app_rohans_samsung`. Parents get Approve/Reject notifications here, and kids get their reminders here.
2. **Shared screens**: create an HA login for the lounge tablet and wall panels (e.g. a user called *Lounge*) under **Settings → People → Users**, then tick it here. Shared screens show every kid's jobs for today and can tick them off, but can't make requests.

## 4. Add chores (Chores → Settings → Chores)

- **How often**: every day, weekly on chosen days, monthly, or once.
- **Appears at**: when the chore can be started. Before this, kids see a countdown.
- **Deadline**: either *due by a set time* or *time allowed* (e.g. 60 minutes).
- **Assigned to**: tick everyone who should do it. Each person ticks off their own.

## How a chore works

| Stage | What happens |
| --- | --- |
| Coming up (grey) | Countdown to start. Kids can ask to **do it early**. |
| To do (blue) | Countdown to the deadline. A reminder goes to the kid 30 min before it's due, with a **Request more time** button. |
| Late (orange) | Due time has passed but it can still be ticked off for 60 min. It's worth 50% of the points (set in General). |
| Waiting for approval (purple) | Parents get a notification with **Approve / Reject**. |
| Done (green) | Points added. |
| Missed (red) | Kids can **ask to redo** it within 24 h. If approved, they get the same amount of time again. |

If you reject a completed chore, it goes back on the list and its deadline moves out 1 hour.

You can change all of these timings in **Settings → General**.

## Using it on dashboards and other panels

- **Whole app on a wall panel**: log the panel into the shared screen login and open `http://<your-ha>:8123/chores-for-all`.
- **Card on any dashboard**: Edit dashboard → Add card → **Chores for All** (or YAML `type: custom:chores-for-all-card`). The card shows the logged-in person's jobs, or all kids on a shared screen.

### Entities you can use in automations

| Entity | State | Useful attributes |
| --- | --- | --- |
| `sensor.chores_<name>_points` | points balance | `chores_outstanding_today`, `chores_late_now`, `chores_missed_today`, `chores_pending_approval` |
| `sensor.chores_pending_approvals` | number waiting for a parent | `requests` |

### Events

Every change fires `chores_for_all_event` with a `type`. The types are: `chore_warning`, `chore_completed`, `chore_approved`, `chore_rejected`, `chore_missed`, `request_created` and `points_changed`. Each event includes `member`, `chore` and `due`.

Example: flash the Crestron light bar when a chore goes late.

```yaml
automation:
  - alias: Chore warning on lounge panel
    triggers:
      - trigger: event
        event_type: chores_for_all_event
        event_data:
          type: chore_warning
    actions:
      - action: light.turn_on
        target:
          entity_id: light.crestron_light_bar
        data:
          color_name: orange
```

### Actions (services)

- `chores_for_all.add_points`: member, points, reason
- `chores_for_all.deduct_points`: member, points, reason. Points never go below zero.

## Troubleshooting

- **No notifications**: check **Settings → Family**. Each person needs *Send notifications to* set. Then check **Settings → System → Logs** for `Chores for All: notify.… not found`.
- **"This login isn't linked to anyone yet"**: link that login to a person, or tick it as a shared screen.
- Data is stored in `config/.storage/chores_for_all.data` and is included in normal HA backups.
