# mywant-event-ticket-plugin

MyWant custom type for watching an event's ticket sale on Ticketmaster.

It watches; it never buys. Sign-in and payment stay with you, and whether you
actually secured a ticket is answered by you on the card — that answer is what
finishes the want.

## Installation

```bash
mywant custom install onelittlenightmusic/mywant-event-ticket-plugin
```

Then put a Ticketmaster API key (free, from https://developer.ticketmaster.com/)
into `~/.mywant/config.yaml`:

```yaml
environments:
  TICKETMASTER_API_KEY: <your key>
```

## Usage

```yaml
metadata:
  name: watch_tokyo_jazz
  type: event_ticket
spec:
  params:
    event: Tokyo Jazz Festival
    country: JP
```

## What it reports

`announced` (発売前) → `presale` (先行受付中) → `on_sale` (発売中) → `closed` (受付終了),
plus `canceled` / `postponed` / `rescheduled`.

The Discovery API reports no inventory, so "残りわずか" and "完売" are deliberately
absent — the card never claims what the source cannot say.

`venue`, `city`, `starts_at` and `price_min` are exposable, so a route want, a
forecast want and a budget want can all be pointed at the same 催し.

The watch tightens itself as the sale approaches: hourly normally, every 5
minutes from two hours out, every 15 seconds in the last quarter hour.

## Requirements

- Python 3.10+ (standard library only)
- `TICKETMASTER_API_KEY`
